"""Read a fixed scope in document order without advancing shared state."""

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

from . import confluence, documents, media, mediawiki, sources, store
from .facts import _sessions_dir, _write_private_json, load_scope


def source_type(title, uri):
    filenames = tuple(
        documents.filename_from_source(value.removeprefix("File:")).lower()
        for value in (title, uri)
    )
    scheme = urlsplit(uri).scheme
    sharepoint = title.startswith("SharePoint/") or (urlsplit(uri).hostname or "").endswith(".sharepoint.com")
    if any(name.endswith(".vsdx") for name in filenames):
        return "visio"
    if scheme == "docmem-docx" or (sharepoint and any(name.endswith(".docx") for name in filenames)):
        return "sharepoint-docx"
    if any(name.endswith((".xlsx", ".xlsm")) for name in filenames):
        return "excel"
    if scheme == "docmem-pdf" or any(name.endswith(".pdf") for name in filenames):
        return "pdf"
    if sharepoint or scheme == "docmem-structured":
        return "sharepoint"
    if title.startswith(("Polarion/", "PolarionItem/")) or "/polarion/" in urlsplit(uri).path:
        return "polarion"
    if confluence.URI.fullmatch(uri):
        return "confluence"
    return "other"


PRIORITY = {
    kind: rank
    for rank, kind in enumerate(
        ("visio", "sharepoint-docx", "excel", "pdf", "sharepoint", "polarion", "confluence", "other")
    )
}


def original_uri(entry, display_url):
    source = sources._sharepoint_identity(entry["title"])
    if source:
        return source
    uri = entry["uri"]
    if confluence.URI.fullmatch(uri):
        return uri.split("?", 1)[0]
    if display_url:
        parsed = urlsplit(display_url)
        if parsed.scheme in ("http", "https") and parsed.hostname not in ("localhost", "127.0.0.1", "::1"):
            return display_url
    if uri.startswith("file://"):
        return uri
    parsed = urlsplit(uri)
    if parsed.scheme in ("http", "https") and parsed.hostname not in ("localhost", "127.0.0.1", "::1"):
        return uri
    return None


def snapshot_path(db, snapshot, kind="documents"):
    return _sessions_dir(db) / f"{snapshot}.{kind}.json"


def save_snapshot(db, caller, scope_name, rows, kind="documents"):
    snapshot = uuid4().hex
    _write_private_json(snapshot_path(db, snapshot, kind), {"caller": caller, "scope": scope_name, "documents": rows})
    return snapshot


async def start(graph, db, caller, scope_name):
    scope = load_scope(db, scope_name)
    entries = scope["documents"]
    nodes = await graph.get_nodes([d["doc_id"] for d in entries]) if entries else []
    display_urls = {str(n["id"]): store.node_props(n).get("url", "") for n in nodes}
    file_names = {str(n["id"]): store.node_props(n).get("file_name", "") for n in nodes}
    rows = [
        {
            **entry,
            "source_type": source_type(entry["title"], entry["uri"]),
            "original_uri": original_uri(entry, display_urls.get(entry["doc_id"], "")),
            "file_name": file_names.get(entry["doc_id"], ""),
        }
        for entry in entries
    ]
    rows.sort(key=lambda row: (PRIORITY[row["source_type"]], row["title"].casefold(), row["uri"], row["doc_id"]))
    snapshot = save_snapshot(db, caller, scope_name, rows)
    return snapshot, rows, 0


def resume(db, caller, scope_name, cursor, kind="documents"):
    match = re.fullmatch(r"([a-f0-9]{32}):([0-9]{1,12})", cursor)
    if not match:
        raise ValueError("invalid document cursor")
    snapshot, offset = match.groups()
    try:
        manifest = json.loads(snapshot_path(db, snapshot, kind).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError("unknown document cursor") from None
    if manifest["caller"] != caller or manifest["scope"] != scope_name:
        raise ValueError("document cursor belongs to a different caller or scope")
    rows = manifest["documents"]
    if int(offset) > len(rows):
        raise ValueError("document cursor is past the end")
    return snapshot, rows, int(offset)


def visio_attachments(row):
    uri = urlsplit(row["uri"])
    if (
        row["source_type"] != "visio"
        or not row["title"].startswith("File:")
        or uri.path != "/w/index.php"
        or uri.hostname not in ("localhost", "127.0.0.1", "::1")
    ):
        return []
    api = urlunsplit((uri.scheme, uri.netloc, "/w/api.php", "", ""))
    try:
        publication = media.resolve(mediawiki.Site(api), row["title"])
    except (ValueError, OSError, sources.SourceUnavailable):
        return []
    if publication["revision_uri"] != row["uri"]:
        return []
    return [
        {"kind": kind, "uri": publication[kind]["url"], "size": publication[kind]["size"]}
        for kind in ("original", "preview")
    ]


async def read_document(graph, row):
    try:
        data = await documents.document(graph, row["uri"])
    except documents.DocumentNotFound:
        return {**row, "status": "missing", "passages": [], "attachments": []}
    except SystemExit as exc:
        # Source readers use SystemExit for missing credentials or source configuration.
        if not isinstance(exc.code, str):
            raise
        return {**row, "status": "unavailable", "error": exc.code, "passages": [], "attachments": []}
    passages = data["passages"]
    statuses = {p["status"] for p in passages}
    if not statuses:
        status = "no_passages"
    elif len(statuses) == 1:
        status = statuses.pop()
    else:
        status = "partial"
    return {**row, "status": status, "passages": passages, "attachments": visio_attachments(row)}


async def next_document(graph, db, caller, scope_name, cursor="", *, metadata_only=False, progress=False):
    if cursor in ("", "0"):
        if progress:
            print(f"Loading saved scope {scope_name!r}…", file=sys.stderr, flush=True)
        snapshot, rows, offset = await start(graph, db, caller, scope_name)
    else:
        snapshot, rows, offset = resume(db, caller, scope_name, cursor)
    if offset == len(rows):
        return {"document": None, "next_cursor": None, "done": True}

    row = rows[offset]
    if progress:
        action = "Listing" if metadata_only else "Reading"
        print(f"{action} {offset + 1}/{len(rows)}: {row['title']}", file=sys.stderr, flush=True)
    document = {**row, "status": "metadata_only"} if metadata_only else await read_document(graph, row)
    return {"document": document, "next_cursor": f"{snapshot}:{offset + 1}", "done": False}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="docmem get-next-document", description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("caller")
    parser.add_argument("scope")
    parser.add_argument("cursor", nargs="?", default="")
    parser.add_argument("--metadata-only", action="store_true", help="skip source read-back and attachment lookup")
    parser.add_argument("--progress", action="store_true", help="log the document being read to stderr")
    args = parser.parse_args(argv)
    if not args.caller.strip():
        parser.error("caller must not be empty")
    try:
        store.configure(args.db)
        if not args.metadata_only:
            sources.enable_disk_cache(args.db)
            sources.begin_query()
        result = asyncio.run(next_document(
            store.kb_(), args.db, args.caller, args.scope, args.cursor, metadata_only=args.metadata_only,
            progress=args.progress,
        ))
    except Exception as exc:
        parser.error(str(exc))
    except SystemExit as exc:
        if not isinstance(exc.code, str):
            raise
        parser.error(exc.code)
    print(json.dumps(result, ensure_ascii=False))
    if result["done"]:
        raise SystemExit(1)
