"""Read indexed document sections with the same verified read-back as DocMem read."""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from . import sources, store
from .document_cursor import resume, save_snapshot


async def section_inventories(graph, uris):
    """{uri: (status, rows)} for many revisions with a fixed number of graph queries.

    status is "ok", "missing" (no indexed DocFile) or "ambiguous" (more than one)."""
    uris = list(dict.fromkeys(uris))
    docs = await store.nodes_of(graph, "DocFile", uris) if uris else []
    by_uri = {}
    for doc in docs:
        by_uri.setdefault(doc["name"], []).append(doc)
    single = {uri: found[0] for uri, found in by_uri.items() if len(found) == 1}
    doc_ids = {str(doc["id"]): uri for uri, doc in single.items()}
    owner = {str(s): str(d) for s, d, _, _ in (graph.edges(rels=["doc"], dst=list(doc_ids)) if doc_ids else [])}
    ids = sorted(owner)
    sections = [store.node_props(n) for n in await graph.get_nodes(ids)] if ids else []
    owners = (graph.edges(rels=["section"], dst=ids, src_type="DocPassage") if ids else [])
    passages = {
        str(n["id"]): store.node_props(n)
        for n in await graph.get_nodes(sorted({str(p) for p, _, _, _ in owners}))
    } if owners else {}
    first = {}
    for pid, sid, _, _ in owners:
        p = passages.get(str(pid))
        if p and (str(sid) not in first or (p["offset"], p["id"]) < (first[str(sid)]["offset"], first[str(sid)]["id"])):
            first[str(sid)] = p

    rows = {uri: [] for uri in single}
    for section in sorted(sections, key=lambda n: (int(n.get("offset") or 0), str(n["id"]))):
        sid = str(section["id"])
        uri = doc_ids[owner[sid]]
        passage = first.get(sid)
        row = {"section_id": sid, "uri": uri, "title": single[uri]["title"], "path": section["path"],
               "line": section.get("line"), "offset": section.get("offset"), "length": section.get("length")}
        if passage:
            length = int(passage.get("section_length") or 0)
            row.update({
                "offset": passage["section_offset"] if length else passage["offset"],
                "length": length or passage["length"],
                "extractor": passage.get("extractor"),
                "doc_sha256": passage.get("doc_sha256"),
                "passage_sha256": None if length else passage.get("sha256"),
            })
        rows[uri].append(row)
    result = {}
    for uri in uris:
        if uri in single:
            result[uri] = ("ok", rows[uri])
        else:
            result[uri] = ("ambiguous" if by_uri.get(uri) else "missing", [])
    return result


async def section_inventory(graph, uri):
    status, rows = (await section_inventories(graph, [uri]))[uri]
    if status == "ambiguous":
        raise ValueError(f"ambiguous indexed revision: {uri}")
    return status, rows


def read_section(row, max_bytes):
    if "extractor" not in row:
        return {**row, "status": "no_passages", "text": "", "truncated": False}
    length = row["length"]
    limit = min(length, max_bytes) if max_bytes else length
    try:
        text, status = sources.read_span(
            row["uri"], row["offset"], limit, row["passage_sha256"] if limit == length else None,
            extractor=row["extractor"] or None, doc_sha256=row["doc_sha256"] or None,
            title=row["path"].split(" › ")[0],
        )
    except (OSError, SystemExit) as exc:
        return {**row, "status": "unavailable", "text": "", "truncated": False, "error": str(exc)}
    return {**row, "status": status, "text": text if status == "ok" else "",
            "truncated": status == "ok" and limit < length}


async def next_section(graph, db, caller, uri, cursor="", *, max_bytes=0):
    if cursor in ("", "0"):
        status, rows = await section_inventory(graph, uri)
        snapshot = save_snapshot(db, caller, uri, rows, kind="sections")
        offset = 0
    else:
        snapshot, rows, offset = resume(db, caller, uri, cursor, kind="sections")
        status = "ok"
    if offset == len(rows):
        return {"section": None, "next_cursor": None, "done": True, "document_status": status}
    return {"section": read_section(rows[offset], max_bytes),
            "next_cursor": f"{snapshot}:{offset + 1}", "done": False, "document_status": status}


async def all_sections(graph, uri, max_bytes):
    status, rows = await section_inventory(graph, uri)
    return {"uri": uri, "document_status": status, "sections": [read_section(row, max_bytes) for row in rows]}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="docmem get-next-section", description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--max-bytes", type=int, default=0, help="limit section text (0 reads the full indexed section)")
    parser.add_argument("--all", action="store_true", help="return all sections of this document in one JSON object")
    parser.add_argument("caller")
    parser.add_argument("uri", help="indexed document revision URI")
    parser.add_argument("cursor", nargs="?", default="")
    args = parser.parse_args(argv)
    if args.max_bytes < 0 or (args.all and args.cursor not in ("", "0")):
        parser.error("use a nonnegative byte limit and omit continuation cursors with --all")
    try:
        store.configure(args.db)
        sources.enable_disk_cache(args.db)
        sources.begin_query()
        graph = store.kb_()
        result = asyncio.run(
            all_sections(graph, args.uri, args.max_bytes) if args.all else
            next_section(graph, args.db, args.caller, args.uri, args.cursor, max_bytes=args.max_bytes)
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    except SystemExit as exc:
        if not isinstance(exc.code, str):
            raise
        parser.error(exc.code)
    print(json.dumps(result, ensure_ascii=False))
    if result.get("done"):
        sys.exit(1)
