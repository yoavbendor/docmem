"""Indexer: read the scanner's JSON lines on stdin and store them in docmem's store (docmem.kb), keeping
vectors and provenance, not text.

    docmem scan docs/ | docmem index --db ./kb

Run it again after editing files: a document whose SHA-256 is unchanged is skipped; in a changed one
only new passages are embedded (a passage is identified by its file, its bytes' hash and which
occurrence of them it is) and those whose heading path changed (the path is part of what is embedded),
passages still present get their new offsets, and what is gone (passages, sections, their summaries and
gaps, the document's old links) is deleted from the graph and the vector tables. With --prune, files under
the scanned roots that the scan no longer saw are removed from the index. The result is the index a fresh
run over the same files would give (link targets that nothing links to any more may remain).
"""
import argparse
import asyncio
import json
import os
import sys
import time
from collections import defaultdict
from pathlib import Path

from . import PROTOCOL, images, readers, store
from .keywords import KeywordIndex
from .store import log


class Stats(dict):
    def __missing__(self, k):
        return 0


# the nodes whose name is the document's URI
DOC_TYPES = ("DocFile", "DocSection", "DocPassage", "DocSummary", "DocGap")


async def stored_files(graph) -> dict[str, str]:
    """{DocFile id: sha256} of every document in the store, with a blank hash for one whose passages were written
    but not its file (the run was cut off between the two) or by another version of their reader."""
    DocFile = store.models()[0]
    files, _ = await graph.get_filtered_graph_data([{"type": ["DocFile"]}])
    stored = {i: props.get("sha256", "") for i, props in files}
    old = set().union(*(uris for e, uris in graph.extractors().items() if readers.outdated(e)))
    for uri in graph.names("DocPassage") - {props["name"] for _, props in files} | old:
        cut = DocFile(name=uri, key=store.key("file", uri), title="", sha256="", size=0, mtime=0)
        stored[cut.id] = ""
    return stored


async def plan_doc(graph, doc: dict, sections: list[dict], passages: list[dict], force: bool, st: Stats,
                   gap_paths: set | None = None, links: list[dict] | None = None,
                   stored: dict[str, str] | None = None):
    """The writes for one scanned document: {"embed", "graph", "delete", ...}, or None when it is unchanged.
    With gap_paths (a refresh), an unchanged document is not skipped: its passages in those sections are
    enriched again, and nothing is re-embedded. ``stored`` (``stored_files``, read once for a whole run)
    lets an unchanged or a new document do without a lookup of its own."""
    DocFile, DocSection, DocPassage, *_ = store.models()
    uri = doc["uri"]
    f = DocFile(name=uri, key=store.key("file", uri), title=doc["title"], sha256=doc["sha256"],
                size=doc["size"], mtime=doc["mtime"], url=doc.get("url", ""),
                file_name=doc.get("file_name", ""))
    if stored is not None and stored.get(f.id) == doc["sha256"] and not force and not gap_paths:
        st["docs_unchanged"] += 1
        return None
    old = defaultdict(dict)  # type -> {id: properties} of what the index holds for this document
    if stored is None or f.id in stored:
        for n in await store.nodes_of(graph, DOC_TYPES, [uri]):
            old[n["type"]][n["id"]] = n
    old_file, old_pas, old_secs = old["DocFile"].get(f.id), old["DocPassage"], old["DocSection"]
    if old_file and not f.file_name:  # a re-index that does not know the file name keeps the one stored
        f.file_name = old_file.get("file_name", "")
    # a blank hash, or passages without a file: a run was cut off while it wrote this document, so what is stored
    # may lack vectors or keywords
    force = force or bool(old_pas if old_file is None else not old_file.get("sha256"))
    unchanged = (bool(old_file) and old_file.get("sha256") == doc["sha256"] and not force
                 and not any(readers.outdated(p.get("extractor")) for p in old_pas.values()))
    if unchanged and not gap_paths:
        st["docs_unchanged"] += 1
        return None

    sec_by_path, secs, seen = {}, [], {}
    for s in sections:
        p = " › ".join(s["path"])
        n = seen[p] = seen.get(p, -1) + 1  # repeated heading paths stay distinct
        node = DocSection(name=uri, key=store.key("section", uri, p, n), path=p, level=s["level"],
                          offset=s["offset"], length=s["length"], line=s["line"], doc=f)
        secs.append(node)
        sec_by_path.setdefault(p, []).append(node)

    def section_for(path: str, offset: int):
        cands = sec_by_path.get(path) or []
        best = None
        for c in cands:
            if c.offset <= offset < c.offset + c.length:
                best = c
        if best is None:  # text before the first heading: a section up to that heading (or the whole file)
            end = min((s.offset for s in secs if s.offset > offset), default=doc["size"])
            best = DocSection(name=uri, key=store.key("section", uri, path, "lead"), path=path, level=0,
                              offset=0, length=end, line=1, doc=f)
            secs.append(best)
            # kept beside the headed sections of the same path (a page whose first heading is its title): the
            # passages under that heading stay in it
            sec_by_path.setdefault(path, []).append(best)
        return best

    pas, occ = [], {}
    for p in passages:
        path = " › ".join(p["path"])
        n = occ[p["sha256"]] = occ.get(p["sha256"], -1) + 1
        sec = section_for(path, p["offset"])
        pas.append(DocPassage(name=uri, key=store.key("passage", uri, p["sha256"], n), path=path,
                              offset=p["offset"], length=p["length"], line=p["line"], end_line=p["end_line"],
                              sha256=p["sha256"], embed_text=f"{path}\n\n{p['text']}",
                              section_offset=sec.offset, section_length=sec.length,
                              extractor=doc.get("extractor", ""), doc_sha256=doc["sha256"], section=sec))

    if unchanged and {p.id for p in pas} == old_pas.keys():
        # a refresh: graph writes only, keep its earlier enrichment
        st["docs_refreshed"] += 1
        st["passages_kept"] += len(pas)
        link_nodes, link_edges = plan_links(doc, f, pas, links or [], st)
        f.enriched_by = old_file.get("enriched_by", "")
        gaps = {i for i, p in enumerate(pas) if p.path in gap_paths}
        return {"embed": [], "graph": pas + secs + [f] + link_nodes, "delete": [], "file": f, "passages": pas,
                "raw": passages, "new": gaps, "units": gaps, "edges": link_edges}
    st["docs_changed" if old_file else "docs_new"] += 1

    # a passage kept its text but may have a new heading path, which is embedded with it
    new = {i for i, p in enumerate(pas) if force or p.id not in old_pas or old_pas[p.id].get("path") != p.path}
    embed = [p for i, p in enumerate(pas) if i in new]
    keep = [p for i, p in enumerate(pas) if i not in new]
    sec_embed = [s for s in secs if force or s.id not in old_secs]
    sec_keep = [s for s in secs if not force and s.id in old_secs]
    pas_gone = sorted(old_pas.keys() - {p.id for p in pas})
    secs_gone = sorted(old_secs.keys() - {s.id for s in secs})
    st["passages_embedded"] += len(embed)
    st["passages_kept"] += len(keep)
    link_nodes, link_edges = plan_links(doc, f, pas, links or [], st)
    delete = pas_gone + secs_gone
    if derived := old["DocSummary"].keys() | old["DocGap"].keys():  # each hangs off a section, maybe one that is gone
        attached = graph.edges(rels=["section"], src=derived, dst={s.id for s in secs})
        delete += sorted(derived - {src for src, *_ in attached})
    st["nodes_deleted"] += len(delete)
    return {"embed": embed + sec_embed + [f], "graph": keep + sec_keep + link_nodes, "delete": delete, "file": f,
            "edges": link_edges, "delete_edges": stale_edges(graph, f, pas, link_edges) if old_file else [],
            # the keyword index takes each new passage's text once, and forgets the passages that are gone
            "kw_add": [(p.id, passages[i]["text"]) for i, p in enumerate(pas) if force or p.id not in old_pas],
            # (a forced run forgets them all, which also repairs a damaged keyword index)
            "kw_del": sorted(old_pas) if force else pas_gone,
            "passages": pas, "raw": passages, "new": new, "units": set(range(len(pas)))}


def stale_edges(graph, f, pas, link_edges) -> list[tuple]:
    """The edges an earlier version of the document left that this one does not have: a passage in its former
    section, and what the file itself links to, is about or is categorised in. Edges other commands add
    (concepts, topics, learned aliases, assertions) are not touched."""
    current = {(p.id, p.section.id, "section") for p in pas} | {(s, d, rel) for s, d, rel, _ in link_edges}
    found = graph.edges(rels=["section", "is_target", "in_category", "links_to"], src=[f.id, *(p.id for p in pas)])
    return [(s, d, rel) for s, d, rel, _ in found
            if (rel == "section" or s == f.id) and (s, d, rel) not in current]


def plan_links(doc, f, pas, links, st: Stats):
    """DocTarget nodes and edges for a document's link records: passage -links_to-> target (the anchor
    text on the edge; a link outside every passage hangs off the file), file -in_category-> category,
    and file -is_target-> the target the document itself is (its title or URI)."""
    import bisect

    starts = [p.offset for p in pas]
    nodes, edges = {}, []
    me = store.self_target(doc)
    nodes[me.key] = me
    edges.append((str(f.id), str(me.id), "is_target", {"edge_text": f"{f.title} is {me.name}"}))
    # A derived document and its bridge page also answer to their SharePoint URL.
    from . import sources
    source_url = sources._sharepoint_identity(doc.get('title', '')) or doc.get('url', '')
    if source_url.startswith(('http://', 'https://')):
        alias = store.target('url', source_url.split('#', 1)[0])
        nodes[alias.key] = alias
        edges.append((str(f.id), str(alias.id), 'is_target', {'edge_text': f'{f.title} is {alias.name}'}))
    for ln in links:
        target_name = ln['target']
        if ln['kind'] == 'url':
            from urllib.parse import urlsplit
            parsed = urlsplit(target_name)
            if (parsed.hostname or '').lower().endswith('.sharepoint.com'):
                target_name = sources._sharepoint_identity('SharePoint/' + target_name.removeprefix('https://')) or target_name
            elif (parsed.path.startswith('/polarion') or
                  (os.environ.get('DOCMEM_POLARION_URL') and
                   parsed.hostname == urlsplit(os.environ['DOCMEM_POLARION_URL']).hostname)) and ln.get('fragment'):
                target_name += '#' + ln['fragment']
        t = store.target(ln["kind"], target_name)
        if t.key == me.key:
            continue  # a link to the document itself
        nodes.setdefault(t.key, t)
        t = nodes[t.key]
        if ln["kind"] == "category":
            edges.append((str(f.id), str(t.id), "in_category", {"edge_text": f"{f.title} in {t.name}"}))
            continue
        i = bisect.bisect_right(starts, ln["offset"]) - 1
        src = pas[i] if i >= 0 and ln["offset"] < pas[i].offset + pas[i].length else f
        props = {"edge_text": f"{ln.get('anchor') or t.name} -> {t.name}", "anchor": ln.get("anchor", "")}
        if ln.get("fragment"):
            props["fragment"] = ln["fragment"]
        edges.append((str(src.id), str(t.id), "links_to", props))
    st["links"] += len(links)
    st["link_targets"] += len(nodes) - 1
    return list(nodes.values()), edges


async def enrich_plans(plans, enricher, a, st: Stats):
    """Run the enrichment calls of a window of documents concurrently and turn the replies into
    DataPoints and edges on each plan (mutating its passages' mentions and its file's topics)."""
    from . import enrich as en

    DocFile, DocSection, DocPassage, DocEntity, DocSummary, DocTopic, DocGap, *_ = store.models()
    jobs = []
    for plan in plans:
        texts = plan["raw"]
        paths = [p.path for p in plan["passages"]]
        for g in en.groups(paths, texts, a.enrich_words, plan["new"]):
            jobs.append((plan, g))
    results = await asyncio.gather(*(enricher.group(plan["file"].title, g, plan["raw"]) for plan, g in jobs))
    for plan in plans:
        plan.setdefault("edges", [])
        plan.setdefault("topics", [])
        plan.setdefault("ents", {})
    for (plan, g), (rec, reason) in zip(jobs, results):
        f, pas = plan["file"], plan["passages"]
        uri = f.name

        def gap_for(path, part, idx, why):
            sec = pas[idx[0]].section
            return DocGap(name=uri, key=store.key("gap", uri, sec.key, part, "enrich"), kind="enrich",
                          reason=why or "", path=path, part=part, section=sec)

        if rec is None:
            plan["embed"] += [gap_for(path, part, idx, reason) for path, part, idx in g]
            st["enrich_gap_sections"] += len(g)
            continue
        st["enrich_groups"] += 1
        # a section enriched now closes its earlier gap, if any
        plan["delete"] += [str(gap_for(path, part, idx, "").id) for path, part, idx in g]
        where = {(path, part): idx for path, part, idx in g}
        for sm in rec["summaries"]:
            idx = where.get((sm["path"], sm["part"]))
            if idx:
                sec = pas[idx[0]].section
                plan["embed"].append(DocSummary(name=uri, key=store.key("summary", uri, sec.key, sm["part"]),
                                                text=sm["text"], part=sm["part"], section=sec))
                st["summaries"] += 1
        ents = plan["ents"]

        def entity(name, kind="other", description=""):
            k = en.norm(name)
            if k not in ents:
                ents[k] = DocEntity(name=name, key=store.key("entity", uri, k), kind=kind, description=description,
                                    doc_uri=uri)
                st["entities"] += 1
            elif description and not ents[k].description:
                ents[k].description = description
            return ents[k]

        for e in rec["entities"]:
            ent = entity(e["name"], e["type"], e["description"])
            for i in e["passages"]:
                if all(m.id != ent.id for m in pas[i].mentions):
                    pas[i].mentions.append(ent)
        for r in rec["relations"]:
            s_, t_ = entity(r["source"]), entity(r["target"])
            props = {"edge_text": f"{s_.name} {r['relation'].replace('_', ' ')} {t_.name}"}
            if r["passages"]:
                props["passage_key"] = pas[r["passages"][0]].key
            plan["edges"].append((str(s_.id), str(t_.id), r["relation"], props))
            st["relations"] += 1
        plan["topics"] += rec["topics"]
    embed_ents = not getattr(a, "no_embed_entities", False) and store.embed_entities_enabled()
    for plan in plans:
        f = plan["file"]
        if plan["topics"]:
            seen = {}
            for t in plan["topics"]:
                seen.setdefault(en.norm(t), t)
            f.topics = [DocTopic(name=t, key=store.key("topic", k)) for k, t in seen.items()]
        f.enriched_by = enricher.version
        if embed_ents:
            plan["embed"] += list(plan["ents"].values())
        else:
            plan["graph"] += list(plan["ents"].values())


async def reopen(graph, file_ids: list[str]):
    """Blank the stored hash of documents about to change: if the write is cut off, the next run does them again,
    whichever version of the file it then finds."""
    DocFile = store.models()[0]
    files = [DocFile(**{**{k: v for k, v in f.items() if k in DocFile.model_fields}, "sha256": ""})
             for f in await graph.get_nodes(file_ids)]
    if files:
        await graph.add_data_points(files, graph_only=True)


async def write(plan_embed, plan_graph, delete_ids, st: Stats, edges=None, *, delete_edges=(), changing=(),
                before_deletes=None, before_nodes=None):
    """One store write: the new points are embedded first, so a failing embedding server leaves the store as it
    was; then, under the store's lock, deletions and a single batched vector/edge/node upsert. ``changing`` are
    the DocFiles already stored that it changes; the callbacks write the keyword index at the two points where
    a cut leaves nothing behind."""
    graph, vector = await store.engines()
    t = time.time()
    batch = graph.prepare(plan_embed, plan_graph, edges)
    with graph.writing():
        await reopen(graph, list(changing))
        if before_deletes:
            before_deletes()
        if delete_ids:
            from . import hierarchy

            await hierarchy.delete_units_for_passages(graph, delete_ids)
            await graph.delete_points(delete_ids)
        if delete_edges:
            await graph.delete_edge_triples(delete_edges)
        graph.commit(batch, before_nodes)
    st["batches"] += 1
    st["store_seconds"] += time.time() - t


async def prune(graph, roots: list[str], seen: set[str], st: Stats, kw: KeywordIndex | None = None):
    files, _ = await graph.get_filtered_graph_data([{"type": ["DocFile"]}], include_edges=False)
    # (a run cut off within a new document leaves passages without a file)
    indexed = {props["name"] for _, props in files} | graph.names("DocPassage") | graph.names("DocImage")
    gone = sorted(uri for uri in indexed - seen
                  if any(uri == r or uri.startswith(r.rstrip("/") + "/") for r in roots))
    if not gone:
        return
    nodes = await store.nodes_of(graph, (*DOC_TYPES, "DocImage"), gone)
    passage_ids = [n["id"] for n in nodes if n["type"] == "DocPassage"]
    entities, _ = await graph.get_filtered_graph_data([{"type": ["DocEntity"]}])  # named by entity, not by URI
    removed = set(gone)
    if kw:
        kw.delete(passage_ids)
        kw.flush()
    # the files go in the last write: until then a rerun still finds them gone
    await write([], [], [n["id"] for n in nodes if n["type"] != "DocFile"]
                + [i for i, props in entities if props.get("doc_uri") in removed], st)
    await write([], [], [n["id"] for n in nodes if n["type"] == "DocFile"], st)
    st["docs_removed"] += len(gone)


class Pending:
    """The writes of the documents planned since the last flush."""

    def __init__(self):
        self.embed, self.graph, self.delete, self.edges, self.delete_edges = [], [], [], [], []
        self.kw_add, self.kw_del, self.unit_items = [], [], []
        self.files: dict[str, str] = {}  # DocFile id -> sha256
        self.uris: set[str] = set()

    def __bool__(self):
        return bool(self.embed or self.graph or self.delete)

    def add(self, plan: dict) -> None:
        for name in ("embed", "graph", "delete", "edges", "delete_edges", "kw_add", "kw_del"):
            getattr(self, name).extend(plan.get(name, ()))
        self.files[plan["file"].id] = plan["file"].sha256
        self.uris.add(plan["file"].name)


async def run(lines, a):
    from . import catalog, identifiers

    graph, vector = await store.engines()
    st = Stats(batches=0)
    t0 = time.time()
    kw = None if a.no_keywords else KeywordIndex(a.db, create=True)
    do_hierarchy = bool(getattr(a, "hierarchy", False)) or await vector.has_collection(store.UNITS)
    learned_terms = catalog.active_terms(a.db, graph)
    stored = await stored_files(graph)
    pend = Pending()
    doc, sections, passages, links, pictures = None, [], [], [], []
    stored_images = defaultdict(dict)  # document -> {id: DocImage}
    for x in graph._nodes_where(types=["DocImage"]):
        stored_images[x["name"]][x["id"]] = x
    scan_end = None
    window = []
    enricher = None
    if a.enrich:
        from . import enrich as en

        enricher = en.Enricher(a.api_base, a.api_key, a.model, a.enrich_concurrency,
                               en.Budget(a.enrich_max_calls, a.enrich_max_tokens), json_mode=not a.no_json_mode,
                               auth=getattr(a, 'enrich_auth', None))

    async def drain_window():
        nonlocal window
        if enricher and window:
            t = time.time()
            await enrich_plans(window, enricher, a, st)
            st["enrich_seconds"] += time.time() - t
        for plan in window:
            pend.add(plan)
            pas = plan["passages"]
            raw = plan["raw"]
            if learned_terms:
                alias_nodes, alias_edges = catalog.learned_links_for_passages(pas, raw, learned_terms)
                pend.graph += alias_nodes
                pend.edges += alias_edges
                st["learned_links"] += len(alias_edges)
            # Ensure controlled-part IDs in newly seen passages are also indexed even if scanner omitted them.
            id_nodes: dict[str, object] = {}
            for p, rp in zip(pas, raw):
                for m in identifiers.mentions(rp.get("text") or ""):
                    t_node = store.target("id", m["target"])
                    id_nodes.setdefault(t_node.key, t_node)
                    t_node = id_nodes[t_node.key]
                    pend.edges.append((
                        str(p.id),
                        str(t_node.id),
                        "links_to",
                        {"anchor": m["anchor"], "edge_text": f"{m['anchor']} -> {m['target']}"},
                    ))
            pend.graph += list(id_nodes.values())
            if do_hierarchy:
                f = plan["file"]
                for i in sorted(plan["units"]):
                    p = pas[i]
                    pend.unit_items.append({
                        "uri": p.name,
                        "passage_id": str(p.id),
                        "section_id": str(p.section.id),
                        "file_id": str(f.id),
                        "path": p.path,
                        "offset": p.offset,
                        "text": raw[i]["text"],
                        "extractor": p.extractor,
                        "doc_sha256": p.doc_sha256,
                    })
        window = []

    async def flush():
        nonlocal pend
        if not pend:
            return
        batch, pend = pend, Pending()
        unit_count = 0
        if batch.unit_items:
            from . import hierarchy

            embedded = {p.id for p in batch.embed if p.type == "DocPassage"}
            units, moved, unit_edges, gone = hierarchy.refresh_passage_units(graph, batch.unit_items, embedded)
            batch.embed += units
            batch.graph += moved
            batch.edges += unit_edges
            batch.delete += gone
            unit_count = len(units)

        def forget_keywords():
            kw.delete(batch.kw_del)
            kw.flush()

        def add_keywords():
            for pid, text in batch.kw_add:
                kw.add(pid, text)
            kw.flush()

        await write(batch.embed, batch.graph, batch.delete, st, batch.edges, delete_edges=batch.delete_edges,
                    changing=[i for i in batch.files if i in stored],
                    before_deletes=forget_keywords if kw else None, before_nodes=add_keywords if kw else None)
        stored.update(batch.files)
        st["units_embedded"] += unit_count
        log(f"docmem index: {st['docs_new'] + st['docs_changed'] + st['docs_unchanged']} docs, "
            f"{st['passages_embedded']} passages embedded, {st['passages_kept']} kept, "
            f"{time.time() - t0:.0f}s")

    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        r = json.loads(line)
        t = r.get("type")
        if t == "scan_start":
            if r.get("protocol") != PROTOCOL:
                raise SystemExit(f"docmem index: stream protocol {r.get('protocol')}, expected {PROTOCOL}")
        elif t == "doc":
            doc, sections, passages, links, pictures = r, [], [], [], []
        elif t == "section":
            sections.append(r)
        elif t == "passage":
            passages.append(r)
        elif t == "link":
            links.append(r)
        elif t == "image":
            pictures.append(r)
        elif t == "end":
            if doc is None or r["uri"] != doc["uri"]:
                raise SystemExit(f"docmem index: line {n}: 'end' without its 'doc'")
            if doc["uri"] in pend.uris or any(doc["uri"] == plan["file"].name for plan in window):
                await drain_window()  # the same document twice in one stream: plan it against its first version
                await flush()
            if "images" in doc:
                embed, keep, gone = images.plan(doc, pictures, stored_images.pop(doc["uri"], {}), a.force)
                pend.embed += embed
                pend.graph += keep
                pend.delete += gone
                st["images_embedded"] += len(embed)
                st["images_deleted"] += len(gone)
                for x in embed + keep:  # the same document may come again
                    stored_images[doc["uri"]][x.id] = x.model_dump()
            plan = await plan_doc(graph, doc, sections, passages, a.force, st,
                                  (getattr(a, "gaps", None) or {}).get(doc["uri"]), links, stored)
            doc = None
            if plan:
                window.append(plan)
            if len(window) >= (a.enrich_window if enricher else 1):
                await drain_window()
            if len(pend.embed) + len(pend.graph) >= a.batch:
                await flush()
        elif t == "scan_end":
            scan_end = r
        else:
            raise SystemExit(f"docmem index: line {n}: unknown record type {t!r}")
    await drain_window()
    await flush()
    if a.prune:
        if scan_end is None:
            raise SystemExit("docmem index: --prune needs a complete scan (no scan_end record)")
        await prune(graph, scan_end["roots"], set(scan_end["uris"]), st, kw)
    graph.index_lookups()
    if do_hierarchy or await vector.has_collection(store.SECTION_CENTROIDS):
        from . import hierarchy

        st["centroids"] = await hierarchy.build_centroids_async(graph)
    if not getattr(a, "no_ontology", False):
        from . import ontology

        ont_stats = await ontology.classify_all_loaded(graph)
        if ont_stats:
            st["ontology"] = ont_stats
    st["seconds"] = round(time.time() - t0, 1)
    st["store_seconds"] = round(st["store_seconds"], 1)
    if kw:
        kw.tidy()
        st["keywords"] = kw.stats()
    if enricher:
        st["enrich_seconds"] = round(st["enrich_seconds"], 1)
        st["enrich_usage"] = enricher.budget.as_dict()
        await enricher.close() if hasattr(enricher, 'close') else await enricher.client.close()
    print(json.dumps(dict(st)))
    return dict(st)


def parser(prog="docmem index", doc=__doc__):
    ap = argparse.ArgumentParser(prog=prog, description=doc, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--embed", help="embedding model for a new index: fastembed:<model> (default "
                    "fastembed:BAAI/bge-small-en-v1.5) or openai:<model> on --api-base")
    ap.add_argument("--embed-dims", type=int)
    ap.add_argument("--api-base", default=None, help="OpenAI-compatible base URL (or DOCMEM_API_BASE)")
    ap.add_argument("--api-key", default=None, help="API key (or DOCMEM_API_KEY)")
    ap.add_argument("--batch", type=int, default=1000, help="DataPoints per store write")
    ap.add_argument("--force", action="store_true", help="re-index documents whose hash is unchanged")
    ap.add_argument("--prune", action="store_true", help="remove indexed files the scan no longer saw")
    enrichment = ap.add_mutually_exclusive_group()
    enrichment.add_argument("--enrich", dest="enrich", action="store_true", default=True,
                            help="extract summaries, entities, relations and topics with the chat model (default)")
    enrichment.add_argument("--no-enrich", dest="enrich", action="store_false",
                            help="skip graph LLM enrichment")
    ap.add_argument("--model", help="chat model for --enrich (or DOCMEM_MODEL)")
    ap.add_argument("--enrich-words", type=int, default=900, help="passage words per enrichment call")
    ap.add_argument("--enrich-concurrency", type=int, default=2, help="enrichment calls in flight")
    ap.add_argument("--enrich-window", type=int, default=8, help="documents enriched together")
    ap.add_argument("--enrich-max-calls", type=int, help="stop calling after this many (the rest become gaps)")
    ap.add_argument("--enrich-max-tokens", type=int, help="stop after this many prompt+completion tokens")
    ap.add_argument("--no-json-mode", action="store_true", help="the server does not take response_format")
    ap.add_argument("--no-keywords", action="store_true",
                    help="do not build the keyword (BM25) index; passages it would have covered are not searchable "
                         "by kwsearch, so re-index into a new --db to add them later")
    ap.add_argument("--hierarchy", action="store_true",
                    help="also index atomic units (sentences, table rows, list items, vision blocks) and "
                         "section/page centroids for multi-level retrieval")
    ap.add_argument("--no-embed-entities", action="store_true",
                    help="keep DocEntity nodes graph-only (overrides docmem.json embed_entities)")
    ap.add_argument("--no-ontology", action="store_true",
                    help="skip automatic SKOS ontology classification after indexing")
    return ap


def main(argv=None):
    ap = parser()
    ap.add_argument("input", nargs="?", type=Path, help="read this JSONL file instead of stdin")
    a = ap.parse_args(argv)
    store.configure(a.db, a.embed, a.embed_dims, a.api_base or os.environ.get("DOCMEM_API_BASE"),
                    a.api_key or os.environ.get("DOCMEM_API_KEY"), create=True)
    if a.input:
        with open(a.input, encoding="utf-8") as lines:
            asyncio.run(run(lines, a))
    else:
        asyncio.run(run(sys.stdin, a))


if __name__ == "__main__":
    main()
