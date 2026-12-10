"""Export a saved scope in one pass: every section read once, assets, links and a coverage report.

    docmem export --db DB SCOPE OUT_DIR [--match TEXT] [--workers N] [--check-only] [--resume]
                  [--min-documents-ok PCT] [--min-sections-ok PCT]

OUT_DIR receives:

    plan.json         the scope's documents in export order, pinned when the export starts (--resume uses it)
    documents.jsonl   one record per document, in scope order (Visio, SharePoint DOCX, Excel, PDF, ...)
    sections.jsonl    one record per indexed section, with its verified text and read status
    links.json        direct source links, with fragment-to-heading resolution (links.tsv: flat view)
    coverage.json     counts of documents, sections, links and assets by status (coverage.md: readable)
    terms.json        the database's index terms: ID prefixes, learned aliases, merged concepts (docmem vault
                      matches them in the exported text) and ontology classifications of the exported items
    assets/NNNNNN/    text.md, Visio shapes/connectors/vision text, original.vsdx, preview.png,
                      rendered/ (cached Word/PDF extraction with its images), media.json (a wiki article's
                      images, galleries, infoboxes and tables by section; media/ thumbnails with --media-width)

Each worker reads one document: the source is fetched once (docmem caches the extracted text per
revision) and every section is a slice of it, checked against its indexed hash. --check-only reads and
verifies everything but writes no text or assets. Exit 0 on success, 3 when a --min-* threshold is not
met, 2 on usage errors.
"""

import argparse
import asyncio
import json
import re
import shutil
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit

from . import docx_pdf, facts, linked_documents, mediawiki, sources, store, wiki_media
from .document_cursor import PRIORITY, original_uri, source_type, visio_attachments
from .section_cursor import read_section, section_inventories

VISIO_TEXT = (
    ("shapes", re.compile(r"^(Shapes|Shape text)$", re.I)),
    ("connectors", re.compile(r"^(Connections|Connectors and labels)$", re.I)),
    ("vision", re.compile(r"^AI-generated description$", re.I)),
)
ASSET_FILES = {"original": "original.vsdx", "preview": "preview.png"}
LINK_COLUMNS = ("source_title", "source_uri", "source_section", "source_line", "link_text", "target",
                "fragment", "status", "indexed_destination_uris", "destination_section_statuses", "target_url")


async def plan(graph, scope):
    """The scope's documents in export order, with their source type and original location."""
    entries = scope["documents"]
    nodes = await graph.get_nodes([d["doc_id"] for d in entries]) if entries else []
    display_urls = {str(n["id"]): store.node_props(n).get("url", "") for n in nodes}
    file_names = {str(n["id"]): store.node_props(n).get("file_name", "") for n in nodes}
    rows = [{**entry, "source_type": source_type(entry["title"], entry["uri"]),
             "original_uri": original_uri(entry, display_urls.get(entry["doc_id"], "")),
             "file_name": file_names.get(entry["doc_id"], "")}
            for entry in entries]
    rows.sort(key=lambda r: (PRIORITY[r["source_type"]], r["title"].casefold(), r["uri"], r["doc_id"]))
    return rows


def document_status(inventory_status, sections):
    if inventory_status != "ok":
        return inventory_status
    if not sections:
        return "no_sections"
    statuses = {s["status"] for s in sections if s["status"] != "no_passages"}
    if not statuses:
        return "no_passages"
    return statuses.pop() if len(statuses) == 1 else "partial"


def _download(url, path, size):
    try:
        data = sources.fetch(url)
    except Exception as exc:  # network errors of any kind are reported, not raised
        return "failed", f"{type(exc).__name__}: {exc}"
    if not data or (size is not None and len(data) != int(size)):
        return "failed", "empty or size mismatch"
    path.write_bytes(data)
    return "saved", None


def write_assets(record, sections, directory, media_width=0):
    """Text, Visio section text, Visio files and the rendered Word/PDF extraction of one document."""
    directory.mkdir(parents=True, mode=0o700)
    from .vault import own_text  # a section's text holds its subsections: write each part once
    texts = [s["text"] for s in own_text([dict(s) for s in sections]) if s["status"] == "ok" and s.get("text")]
    if texts:
        path = directory / "text.md"
        path.write_text("\n\n".join(t.rstrip() for t in texts) + "\n", encoding="utf-8")
        record["text_path"] = str(path)
    if record["source_type"] == "visio":
        for name, heading in VISIO_TEXT:
            parts = [f"# {s['path']}\n\n{s['text'].rstrip()}" for s in sections
                     if s["status"] == "ok" and s.get("text") and heading.match(s["path"].rsplit(" › ", 1)[-1])]
            if parts:
                path = directory / f"{name}.txt"
                path.write_text("\n\n".join(parts) + "\n", encoding="utf-8")
                record.setdefault("visio_text_paths", {})[name] = str(path)
    attachments = []
    for index, item in enumerate(visio_attachments(record)):
        path = directory / ASSET_FILES.get(item["kind"], f"attachment-{index}")
        status, error = _download(item["uri"], path, item.get("size"))
        attachments.append({**item, "download_status": status,
                            **({"local_path": str(path)} if status == "saved" else {"error": error})})
    record["attachments"] = attachments
    if record["uri"].startswith(("docmem-docx://", "docmem-pdf://")):
        path = directory / "rendered"
        try:
            status = docx_pdf.extract_assets(record["uri"], path)
        except (OSError, ValueError, SystemExit) as exc:
            status = f"failed: {exc}"
        record["rendered_assets"] = {"status": "saved" if status == "ok" else status,
                                     **({"local_path": str(path)} if status == "ok" else {})}
    if any(str(s.get("extractor", "")).startswith("wikiplain/") for s in sections):
        write_wiki_media(record, sections, directory, media_width)


MEDIA_TRIES = 2  # a thumbnail is optional: the vault links the wiki's own when none was saved
MEDIA_GIVE_UP = 5  # downloads refused in a row before the rest of a document's thumbnails are skipped
MEDIA_MAX_BYTES = 3 * 1024 * 1024
IMAGE_MAGIC = ((b"\x89PNG", "png"), (b"\xff\xd8", "jpg"), (b"GIF8", "gif"))


def _image_ext(data):
    for magic, ext in IMAGE_MAGIC:
        if data.startswith(magic):
            return ext
    return "webp" if data[:4] == b"RIFF" and data[8:12] == b"WEBP" else None


def wiki_index(uri):
    """The index.php of a wiki revision URI (None for other sources)."""
    m = mediawiki.INDEX_URI.match(uri)
    return m.group("index") if m else None


def write_wiki_media(record, sections, directory, width=0):
    """media.json: the images, galleries, infoboxes and tables of a wiki article, by section (wiki_media), from
    the revision the index holds. With width, each image's thumbnail is saved under media/."""
    sha = next((s.get("doc_sha256") for s in sections if s.get("doc_sha256")), None)
    index = wiki_index(record["uri"])
    try:
        text, status = sources.revision_wikitext(record["uri"], sha)
    except (OSError, ValueError, sources.SourceUnavailable) as exc:
        text, status = None, f"failed: {type(exc).__name__}"
    if status != "ok" or index is None:
        record["wiki_media"] = {"status": status if status != "ok" else "unsupported"}
        return
    found = wiki_media.extract(record["title"], text)
    saved, failed, local, failures_in_a_row = 0, 0, {}, 0
    for item in found["media"]:
        name = item["file"]
        item["file_url"] = wiki_media.file_url(index, name)
        item["page_url"] = wiki_media.page_url(index, name)
        if width and name not in local and failures_in_a_row >= MEDIA_GIVE_UP:
            local[name] = None
            item["error"] = "skipped: the wiki refused the previous downloads"
            failed += 1
        elif width and name not in local:
            local[name] = None
            try:
                data = sources.fetch(wiki_media.file_url(index, name, width), tries=MEDIA_TRIES)
            except Exception as exc:  # network errors of any kind are reported, not raised
                data, item["error"] = None, f"{type(exc).__name__}: {exc}"[:200]
            ext = _image_ext(data or b"")
            if ext and len(data) > MEDIA_MAX_BYTES:  # an animated GIF's thumbnail is the whole animation
                ext, item["error"] = None, f"thumbnail is {len(data) // 1024} KB, over {MEDIA_MAX_BYTES // 1024} KB"
            failures_in_a_row = 0 if ext or (data and "error" in item) else failures_in_a_row + 1
            if ext:
                stem = re.sub(r"[^\w.-]+", "_", name.rsplit(".", 1)[0])[:80].strip("_") or "file"
                path = directory / "media" / f"{len(local):03d}-{stem}.{ext}"
                path.parent.mkdir(exist_ok=True, mode=0o700)
                path.write_bytes(data)
                local[name] = f"media/{path.name}"
                saved += 1
            else:
                failed += 1
        if local.get(name):
            item["local"] = local[name]
    (directory / "media.json").write_text(json.dumps(found, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    record["wiki_media"] = {"status": "ok", "media": len(found["media"]), "tables": len(found["tables"]),
                            "files": len({m["file"] for m in found["media"]}),
                            **({"thumbnails_saved": saved, "thumbnails_failed": failed} if width else {})}


def export_document(number, row, inventory, out, check_only, media_width=0):
    started = time.perf_counter()
    inventory_status, rows = inventory
    sections = [read_section(r, 0) for r in rows]
    counts = Counter(s["status"] for s in sections)
    record = {**row, "number": number, "status": document_status(inventory_status, sections),
              "sections": len(sections), "section_status": dict(sorted(counts.items())),
              "chars": sum(len(s["text"]) for s in sections)}
    if not check_only:
        write_assets(record, sections, out / "assets" / f"{number:06d}", media_width)
    if check_only:
        sections = [{k: v for k, v in s.items() if k != "text"} | {"chars": len(s["text"])} for s in sections]
    record["seconds"] = round(time.perf_counter() - started, 3)
    return record, sections


def target_url(link):
    """Where a link points on the web: the URL itself, or the wiki page of a wiki link (None if unknown).

    A wiki link resolves against the wiki of its source revision; links from local bridges have no public
    page and get None."""
    target, fragment = link["target"], link["fragment"]
    if link["kind"] == "url":
        return target
    if link["kind"] != "wiki":
        return None
    match = mediawiki.INDEX_URI.match(link["source_uri"])
    if not match:
        return None
    index = match.group("index")
    host = urlsplit(index).hostname or ""
    if host in ("localhost", "127.0.0.1", "::1"):
        return None
    page = quote(target.replace(" ", "_"), safe="/:(),'!*-._~")
    anchor = "#" + quote(fragment.replace(" ", "_"), safe="/:(),'!*-._~") if fragment else ""
    if host.endswith(".wikipedia.org"):
        return f"https://{host}/wiki/{page}{anchor}"
    return f"{index}?title={page}{anchor}"


def links_tsv(links):
    def cell(value):
        return "" if value is None else str(value).replace("\t", " ").replace("\n", " ")
    lines = ["\t".join(LINK_COLUMNS)]
    for link in links:
        lines.append("\t".join(cell(v) for v in (
            link["source_title"], link["source_uri"], link["source_path"], link["source_line"], link["anchor"],
            link["target"], link["fragment"], link["status"],
            " | ".join(d["uri"] for d in link["destinations"]),
            " | ".join(d["section_status"] for d in link["destinations"] if "section_status" in d),
            link.get("target_url"))))
    return "\n".join(lines) + "\n"


def coverage(scope_name, documents, links, check_only):
    doc_status = Counter(d["status"] for d in documents)
    by_type = {}
    for d in documents:
        by_type.setdefault(d["source_type"], Counter())[d["status"]] += 1
    sec_status = Counter()
    for d in documents:
        sec_status.update(d["section_status"])
    readable = sum(sec_status.values()) - sec_status.get("no_passages", 0)
    link_status = Counter(link["status"] for link in links)
    destinations = Counter()
    fragments = Counter()
    for link in links:
        dest = link["destinations"]
        if not dest:
            destinations["not_indexed_with_url" if link.get("target_url") else "not_indexed_without_url"] += 1
        elif any(d["in_export"] for d in dest):
            destinations["in_export"] += 1
        else:
            destinations["indexed_outside_export"] += 1
        if link["fragment"]:
            fragments[dest[0].get("section_status", "unresolved") if dest else "no_destination"] += 1
    assets = Counter()
    for d in documents:
        for a in d.get("attachments", []):
            assets[a["download_status"]] += 1
        if "rendered_assets" in d:
            assets["saved" if d["rendered_assets"]["status"] == "saved" else "failed"] += 1
    media = Counter()
    for d in documents:
        wm = d.get("wiki_media")
        if wm:
            media[f"documents_{wm['status'].split(':')[0]}"] += 1
            for k in ("media", "tables", "files", "thumbnails_saved", "thumbnails_failed"):
                media[k] += wm.get(k, 0)
    problems = [{"number": d["number"], "title": d["title"], "uri": d["uri"], "source_type": d["source_type"],
                 "status": d["status"], "section_status": d["section_status"]}
                for d in documents if d["status"] != "ok"]
    return {
        "scope": scope_name,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "check_only": check_only,
        "documents": {"total": len(documents), "by_status": dict(sorted(doc_status.items())),
                      "ok_pct": _pct(doc_status.get("ok", 0), len(documents)),
                      "by_source_type": {k: dict(sorted(v.items())) for k, v in sorted(by_type.items())}},
        "sections": {"total": sum(sec_status.values()), "by_status": dict(sorted(sec_status.items())),
                     "with_text": readable, "ok_pct": _pct(sec_status.get("ok", 0), readable)},
        "links": {"total": len(links), "by_status": dict(sorted(link_status.items())),
                  "destinations": dict(sorted(destinations.items())),
                  "fragments": dict(sorted(fragments.items()))},
        "assets": dict(sorted(assets.items())),
        "wiki_media": dict(sorted(media.items())),
        "problems": problems,
    }


def _pct(part, whole):
    return round(100.0 * part / whole, 2) if whole else 100.0


def coverage_markdown(cov, limit=50):
    def table(counter):
        return "\n".join(f"| {k} | {v} |" for k, v in counter.items()) or "| (none) | 0 |"
    docs, secs, links = cov["documents"], cov["sections"], cov["links"]
    out = [f"# Coverage: {cov['scope']}", "",
           f"Generated {cov['generated_at']}" + (" (check only: no text or assets written)" if cov["check_only"] else ""),
           "", f"## Documents: {docs['total']} ({docs['ok_pct']}% ok)", "", "| status | count |", "|---|---|",
           table(docs["by_status"]), "", "| source type | statuses |", "|---|---|"]
    out += [f"| {t} | {', '.join(f'{k} {v}' for k, v in s.items())} |" for t, s in docs["by_source_type"].items()]
    out += ["", f"## Sections: {secs['total']} ({secs['with_text']} with text, {secs['ok_pct']}% of those read ok)",
            "", "| status | count |", "|---|---|", table(secs["by_status"]),
            "", f"## Links: {links['total']}", "", "| destination | count |", "|---|---|", table(links["destinations"]),
            "", "| heading fragment | count |", "|---|---|", table(links["fragments"]),
            "", "## Assets", "", "| status | count |", "|---|---|", table(cov["assets"]), "",
            "## Wiki media (images, galleries, infoboxes, tables)", "", "| item | count |", "|---|---|",
            table(cov.get("wiki_media", {})), "",
            f"## Documents not fully ok: {len(cov['problems'])}", ""]
    for p in cov["problems"][:limit]:
        detail = ", ".join(f"{k} {v}" for k, v in p["section_status"].items()) or "no sections"
        out.append(f"- `{p['status']}` {p['title']} ({p['source_type']}; {detail}) — {p['uri']}")
    if len(cov["problems"]) > limit:
        out.append(f"- ... {len(cov['problems']) - limit} more in coverage.json")
    return "\n".join(out) + "\n"


def _read_jsonl(path):
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            break  # an interrupted write: everything after it is redone
    return rows


def _rewrite_jsonl(path, rows):
    tmp = path.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    tmp.replace(path)


async def resolve_scope(graph, db, name, match):
    try:
        return facts.load_scope(db, name)
    except SystemExit:
        if not match:
            raise
    data = await facts.build_scope(graph, titles=[match], topics=[match])
    data["name"] = name
    facts._write_private_json(facts.scope_path(db, name), data)
    print(f"Saved scope {name!r}: {len(data['documents'])} documents matching {match!r} "
          "(title and keyword matches; curate the scope for exact membership)", file=sys.stderr)
    return data


def export(graph, db, scope_name, out, *, match=None, workers=4, check_only=False, resume=False, progress=True,
           media_width=0):
    docs_path, sections_path, plan_path = out / "documents.jsonl", out / "sections.jsonl", out / "plan.json"
    done = []
    if resume:
        if not plan_path.exists():
            raise SystemExit(f"docmem export: {out} has no plan.json to resume")
        pinned = json.loads(plan_path.read_text(encoding="utf-8"))
        if pinned["scope"] != scope_name:
            raise SystemExit(f"docmem export: {out} is an export of scope {pinned['scope']!r}")
        rows = pinned["documents"]
        done = _read_jsonl(docs_path)
        finished = {d["uri"] for d in done}
        _rewrite_jsonl(docs_path, done)
        _rewrite_jsonl(sections_path, [s for s in _read_jsonl(sections_path) if s["uri"] in finished])
        numbers = {f"{d['number']:06d}" for d in done}
        for leftover in (out / "assets").glob("*") if (out / "assets").exists() else ():
            if leftover.name not in numbers:  # assets of a document that did not finish
                shutil.rmtree(leftover)
    else:
        if out.exists() and any(out.iterdir()):
            raise SystemExit(f"docmem export: {out} is not empty (pass --resume to continue an export)")
        scope = asyncio.run(resolve_scope(graph, db, scope_name, match))
        rows = asyncio.run(plan(graph, scope))
        if not rows:
            raise SystemExit(f"docmem export: scope {scope_name!r} has no documents")
        out.mkdir(parents=True, exist_ok=True, mode=0o700)
        plan_path.write_text(json.dumps({"scope": scope_name, "documents": rows}, ensure_ascii=False, indent=1) + "\n",
                             encoding="utf-8")
    finished = {d["uri"] for d in done}
    todo = [(n, row) for n, row in enumerate(rows, 1) if row["uri"] not in finished]
    inventories = asyncio.run(section_inventories(graph, [row["uri"] for _, row in todo]))
    total = len(rows)
    started = time.perf_counter()
    if progress:
        print(f"Exporting {len(todo)} of {total} documents from scope {scope_name!r} to {out} "
              f"with {workers} workers", file=sys.stderr, flush=True)
    with docs_path.open("a", encoding="utf-8") as docs_file, \
            sections_path.open("a", encoding="utf-8") as sections_file, \
            ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        results = pool.map(lambda item: export_document(item[0], item[1], inventories[item[1]["uri"]], out,
                                                        check_only, media_width), todo)
        for record, sections in results:
            for section in sections:
                sections_file.write(json.dumps(section, ensure_ascii=False) + "\n")
            sections_file.flush()
            docs_file.write(json.dumps(record, ensure_ascii=False) + "\n")
            docs_file.flush()
            done.append(record)
            if progress:
                print(f"[{record['number']}/{total}] {record['status']:<11} {record['title']} "
                      f"({record['sections']} sections, {record['seconds']}s)", file=sys.stderr, flush=True)
    done.sort(key=lambda d: d["number"])
    _rewrite_jsonl(docs_path, done)
    links = asyncio.run(linked_documents.export_links(graph, [d["uri"] for d in done]))
    for link in links["links"]:
        link["target_url"] = target_url(link)
    (out / "links.json").write_text(json.dumps(links, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "links.tsv").write_text(links_tsv(links["links"]), encoding="utf-8")
    items = {str(r["doc_id"]): {"uri": r["uri"]} for r in rows if r.get("doc_id")}
    for line in sections_path.read_text(encoding="utf-8").splitlines():
        sid = json.loads(line).get("section_id")
        if sid:
            items[str(sid)] = {"section_id": sid}
    (out / "terms.json").write_text(json.dumps(asyncio.run(index_terms(graph, items)), ensure_ascii=False,
                                               indent=1) + "\n", encoding="utf-8")
    cov = coverage(scope_name, done, links["links"], check_only)
    cov["seconds"] = round(time.perf_counter() - started, 3)
    (out / "coverage.json").write_text(json.dumps(cov, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "coverage.md").write_text(coverage_markdown(cov), encoding="utf-8")
    return cov


async def index_terms(graph, items=None):
    """The terms the database already indexes by: controlled-ID prefixes, learned aliases (catalog),
    concepts that `docmem improve` merged across documents (with their other names) and the ontology
    concepts `docmem classify` linked the exported documents and sections to (with the scores).

    items: {node id: {"uri": ...} or {"section_id": ...}} of the exported documents and sections."""
    from . import catalog, improve, ontology
    try:
        learned = sorted(catalog.active_terms(graph.root, graph).values(), key=str.casefold)
    except (AttributeError, OSError):  # a graph without a catalog
        learned = []
    try:
        rows = await improve.load(graph, "DocConcept")
    except Exception:  # no concept nodes at all
        rows = []
    concepts, by_id = [], {}
    for r in rows:
        if ontology._is_skos_concept(r):
            by_id[str(r.get("id"))] = r
            continue
        try:
            aliases = json.loads(r.get("aliases") or "[]")
        except ValueError:
            aliases = []
        if r.get("name"):
            concepts.append({"name": r["name"], "kind": r.get("kind", ""), "aliases": aliases,
                             "n_docs": r.get("n_docs", 0)})
    concepts.sort(key=lambda c: c["name"].casefold())
    classified = defaultdict(list)
    if items and by_id:
        for src, dst, _, props in graph.edges(rels=[ontology.ABOUT], src=list(items)):
            if str(dst) in by_id and str(src) in items:
                classified[str(dst)].append({**items[str(src)], "score": props.get("score")})
    onto = [{"name": by_id[c]["name"], "scheme": by_id[c].get("scheme", ""), "level": by_id[c].get("level"),
             "definition": by_id[c].get("definition", ""), "items": its}
            for c, its in classified.items()]
    onto.sort(key=lambda c: (c["scheme"], c["name"].casefold()))
    return {"id_prefixes": store.id_prefixes(), "learned": learned, "concepts": concepts, "ontology": onto}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="docmem export", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("scope", help="saved scope name")
    parser.add_argument("out", type=Path, help="output directory (new or empty, or an earlier export with --resume)")
    parser.add_argument("--match", help="when the scope does not exist, save it from title and keyword matches of TEXT")
    parser.add_argument("--workers", type=int, default=4, help="documents read in parallel (default 4)")
    parser.add_argument("--check-only", action="store_true", help="read and verify everything; write no text or assets")
    parser.add_argument("--resume", action="store_true", help="continue an interrupted export in OUT")
    parser.add_argument("--min-documents-ok", type=float, metavar="PCT", help="exit 3 below this share of ok documents")
    parser.add_argument("--min-sections-ok", type=float, metavar="PCT",
                        help="exit 3 below this share of ok sections (of sections with text)")
    parser.add_argument("--quiet", action="store_true", help="no per-document progress on stderr")
    parser.add_argument("--media-width", type=int, default=0, metavar="PX",
                        help="save a PX-wide thumbnail of every wiki image (default 0: list images and link them)")
    args = parser.parse_args(argv)
    if args.workers < 1:
        parser.error("--workers must be at least 1")
    try:
        store.configure(args.db)
        sources.enable_disk_cache(args.db)
        sources.begin_query()
        cov = export(store.kb_(), args.db, args.scope, args.out, match=args.match, workers=args.workers,
                     check_only=args.check_only, resume=args.resume, progress=not args.quiet,
                     media_width=args.media_width)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    except SystemExit as exc:
        if not isinstance(exc.code, str):
            raise
        parser.error(exc.code.removeprefix("docmem export: "))
    summary = {"out": str(args.out), "documents": cov["documents"]["total"],
               "documents_ok_pct": cov["documents"]["ok_pct"], "sections": cov["sections"]["total"],
               "sections_ok_pct": cov["sections"]["ok_pct"], "links": cov["links"]["total"],
               "problems": len(cov["problems"]), "seconds": cov["seconds"]}
    print(json.dumps(summary, ensure_ascii=False))
    failed = [name for name, limit, value in (
        ("documents", args.min_documents_ok, cov["documents"]["ok_pct"]),
        ("sections", args.min_sections_ok, cov["sections"]["ok_pct"])) if limit is not None and value < limit]
    if failed:
        print(f"docmem export: below the --min-*-ok threshold for {', '.join(failed)}; see {args.out}/coverage.md",
              file=sys.stderr)
        raise SystemExit(3)
