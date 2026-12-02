"""Explore recorded links between indexed documents without revisiting cycles."""

import argparse
import asyncio
import json
from collections import deque
from pathlib import Path

from . import rebuild, store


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
        if target.get('kind') not in ('wiki', 'url', 'confluence', 'file'):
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
    parser.add_argument('--uri', required=True, help='indexed source or derived document URI')
    parser.add_argument('--direction', choices=('outgoing', 'incoming', 'both'), default='outgoing')
    args = parser.parse_args(argv)
    store.configure(args.db)
    print(json.dumps(asyncio.run(traverse(store.kb_(), args.uri, args.direction)),
                     ensure_ascii=False, indent=2))
