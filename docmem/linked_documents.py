"""Explore recorded links between indexed documents without revisiting cycles."""

import argparse
import asyncio
import json
from collections import deque
from pathlib import Path
from urllib.parse import unquote

from . import rebuild, store

EXPLICIT_KINDS = {"wiki", "url", "confluence", "file"}


def heading_key(value):
    return " ".join(unquote(value).replace("_", " ").split()).casefold()


async def export_links(graph, uris):
    """Export direct source-authored links from the selected revisions, without traversing them."""
    uris = sorted(set(uris))
    files = await store.nodes_of(graph, "DocFile", uris) if uris else []
    selected = {str(n["id"]): n for n in files}
    if not selected:
        return {"documents": [], "missing_documents": uris, "links": []}
    sections = {str(s): str(d) for s, d, _, _ in graph.edges(rels=["doc"], dst=selected)}
    owners = {str(p): str(s) for p, s, _, _ in
              (graph.edges(rels=["section"], dst=sections, src_type="DocPassage") if sections else [])}
    raw = graph.edges(rels=["links_to"], src=[*selected, *owners])
    target_ids = {str(t) for _, t, _, _ in raw}
    targets = {
        str(n["id"]): store.node_props(n) for n in await graph.get_nodes(sorted(target_ids))
    } if target_ids else {}
    raw = [(str(p), str(t), props) for p, t, _, props in raw
           if targets.get(str(t), {}).get("kind") in EXPLICIT_KINDS]
    wanted = {t for _, t, _ in raw}
    destinations = {}
    for d, t, _, _ in (graph.edges(rels=["is_target"]) if wanted else []):
        if str(t) in wanted:
            destinations.setdefault(str(t), set()).add(str(d))

    dest_ids = set().union(*destinations.values()) if destinations else set()
    passage_ids = {p for p, _, _ in raw if p in owners}
    data_ids = sorted(dest_ids | passage_ids)
    nodes = {str(n["id"]): store.node_props(n) for n in await graph.get_nodes(data_ids)} if data_ids else {}

    anchored = {d for _, t, props in raw if props.get("fragment") for d in destinations.get(t, ())}
    anchored_sections = {str(s): str(d) for s, d, _, _ in
                         (graph.edges(rels=["doc"], dst=anchored) if anchored else [])}
    headings = {}
    if anchored_sections:
        for node in await graph.get_nodes(sorted(anchored_sections)):
            section = store.node_props(node)
            path = section["path"]
            key = (anchored_sections[str(node["id"])], heading_key(path.rsplit(" › ", 1)[-1]))
            headings.setdefault(key, []).append({"section_id": str(node["id"]), "path": path,
                                                  "line": section.get("line")})

    links = []
    for src, target, props in raw:
        section_id = owners.get(src)
        doc = selected[sections[section_id] if section_id else src]
        passage = nodes.get(src, {})
        fragment = props.get("fragment") or ""
        matches = []
        for dest in sorted(destinations.get(target, ())):
            node = nodes.get(dest, {})
            if node.get("type") != "DocFile":
                continue
            item = {"uri": node["name"], "title": node["title"], "in_export": dest in selected}
            if fragment:
                candidates = headings.get((dest, heading_key(fragment)), [])
                item["section_status"] = "resolved" if len(candidates) == 1 else "ambiguous" if candidates else "unresolved"
                item["section_candidates"] = candidates
            matches.append(item)
        links.append({"source_uri": doc["name"], "source_title": doc["title"],
                      "source_section_id": section_id, "source_path": passage.get("path"),
                      "source_line": passage.get("line"), "anchor": props.get("anchor", ""),
                      "target": targets[target]["name"], "kind": targets[target]["kind"],
                      "fragment": fragment, "destinations": matches,
                      "status": "resolved" if len(matches) == 1 else "ambiguous" if matches else "unresolved"})
    found = sorted({n["name"] for n in files})
    return {"documents": found, "missing_documents": sorted(set(uris) - set(found)),
            "links": sorted(links, key=lambda r: (r["source_uri"], r["source_line"] or 0, r["target"], r["fragment"], r["anchor"]))}


async def traverse(graph, root_uri, direction='outgoing'):
    if direction not in ('outgoing', 'incoming', 'both'):
        raise ValueError('invalid direction')
    rows, edges = await graph.get_graph_data()
    nodes = {str(i): store.node_props({'id': i, **props}) for i, props in rows}
    files = {i: node for i, node in nodes.items() if node.get('type') == 'DocFile'}
    file_uri = {i: rebuild.original_uri(n['name']) for i, n in files.items()}
    root = rebuild.original_uri(root_uri)
    if root not in file_uri.values():
        raise ValueError('indexed root URI not found')
    titles = {}
    for i, node in files.items():
        titles.setdefault(file_uri[i], node.get('title', ''))
    sections = {s: d for s, d, rel, _ in edges if rel == 'doc' and d in files}
    owners = {s: sections[d] for s, d, rel, _ in edges if rel == 'section' and d in sections}
    owners.update({i: i for i in files})
    targets = {}
    for src, dst, rel, _ in edges:
        if rel == 'is_target' and src in files:
            targets.setdefault(dst, set()).add(file_uri[src])
    outgoing, incoming, unresolved = {}, {}, {}
    for src, dst, rel, props in edges:
        if rel != 'links_to' or src not in owners:
            continue
        origin = file_uri[owners[src]]
        target = nodes.get(dst, {})
        if target.get('kind') not in EXPLICIT_KINDS:
            continue
        evidence = {'source': origin, 'target': target.get('name', ''),
                    'kind': target.get('kind', ''), 'anchor': props.get('anchor', ''),
                    'fragment': props.get('fragment', ''),
                    'source_uri': nodes[src].get('name', origin),
                    'source_path': nodes[src].get('path', ''),
                    'line': nodes[src].get('line')}
        destinations = targets.get(dst, set())
        if not destinations:
            unresolved.setdefault(origin, []).append(evidence)
        for dest in destinations:
            if origin == dest:
                continue
            record = {**evidence, 'destination': dest}
            outgoing.setdefault(origin, []).append(record)
            incoming.setdefault(dest, []).append(record)
    visited = {root}
    queue = deque([root])
    documents = [{'uri': root, 'title': titles[root], 'distance': 0}]
    distance = {root: 0}
    found_edges = []
    found_unresolved = []
    while queue:
        uri = queue.popleft()
        if direction in ('outgoing', 'both'):
            found_unresolved.extend(unresolved.get(uri, []))
        candidates = []
        if direction in ('outgoing', 'both'):
            candidates.extend((e, e['destination']) for e in outgoing.get(uri, []))
        if direction in ('incoming', 'both'):
            candidates.extend((e, e['source']) for e in incoming.get(uri, []))
        for edge, other in candidates:
            found_edges.append(edge)
            if other not in visited:
                visited.add(other)
                distance[other] = distance[uri] + 1
                documents.append({'uri': other, 'title': titles[other], 'distance': distance[other]})
                queue.append(other)
    # A bidirectional traversal may encounter the same directed link from both ends.
    unique = {json.dumps(e, sort_keys=True, ensure_ascii=False): e for e in found_edges}
    return {'root': root, 'direction': direction, 'documents': documents,
            'links': list(unique.values()), 'unresolved': found_unresolved}


def main(argv=None):
    parser = argparse.ArgumentParser(prog='docmem linked-documents', description=__doc__)
    parser.add_argument('--db', type=Path, required=True)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument('--uri', help='indexed source or derived document URI')
    selection.add_argument('--export-jsonl', type=Path, help='export direct outgoing links for a document export JSONL')
    parser.add_argument('--direction', choices=('outgoing', 'incoming', 'both'), default='outgoing')
    args = parser.parse_args(argv)
    store.configure(args.db)
    if args.export_jsonl:
        if args.direction != 'outgoing':
            parser.error('--export-jsonl exports direct outgoing links')
        with args.export_jsonl.open(encoding='utf-8') as stream:
            uris = [json.loads(line)['uri'] for line in stream if line.strip()]
        result = asyncio.run(export_links(store.kb_(), uris))
    else:
        result = asyncio.run(traverse(store.kb_(), args.uri, args.direction))
    print(json.dumps(result, ensure_ascii=False, indent=2))
