"""Small-agent researcher facade for docmem: ``find``, ``read``, ``trace``, and ``note``.

Designed for small or context-limited LLM agents (e.g. Gemma 4 E2B/E4B) that need to navigate
large engineering KBs and gather verified citations for system modeling without memorizing 40
subcommands, 25 flags, or 120-character URIs.

Key design choices:
- Short session handles (``H1``, ``H2``, ...) stored in ``<db>/.sessions/<session>.json``.
- ``find`` and ``trace`` do ZERO upstream URI reads and return compact, token-budgeted output.
- ``read`` performs verified read-back (``status == 'ok'``), marks the handle/URI as already read
  in the session, and prints a citation-ready block + concrete ``Next:`` commands.
- ``note`` gives forgetful agents a tiny evidence scratchpad of verified facts + citations.
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from urllib.parse import unquote

from filelock import FileLock

from . import catalog, identifiers, sources, store, sysmap

DEFAULT_SESSION = "default"
_HANDLE_RE = re.compile(r"^H(\d+)$", re.IGNORECASE)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _safe_session_name(name: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9_.\-]", "_", str(name or DEFAULT_SESSION).strip())
    return clean or DEFAULT_SESSION


def _session_path(db: Path, session: str) -> Path:
    d = Path(db) / ".sessions"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{_safe_session_name(session)}.json"


def _session_lock(db: Path, session: str) -> FileLock:
    p = _session_path(db, session)
    return FileLock(str(p.with_suffix(".lock")))


def load_session(db: Path, session: str = DEFAULT_SESSION) -> dict:
    p = _session_path(db, session)
    if not p.exists():
        return {"next_id": 1, "handles": {}, "read_keys": [], "notes": [], "last_query": ""}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("next_id", 1)
            data.setdefault("handles", {})
            data.setdefault("read_keys", [])
            data.setdefault("notes", [])
            data.setdefault("last_query", "")
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return {"next_id": 1, "handles": {}, "read_keys": [], "notes": [], "last_query": ""}


def save_session(db: Path, session: str, data: dict) -> None:
    p = _session_path(db, session)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(p)


def _alloc_handle(sess: dict, item: dict) -> str:
    """Reuse an existing handle for the same passage_id/uri+offset, or allocate ``H<n>``."""
    pid = str(item.get("id") or "")
    uri = str(item.get("uri") or "")
    offset = int(item.get("offset") or 0)
    for h, existing in sess["handles"].items():
        if pid and existing.get("id") == pid:
            existing.update({k: v for k, v in item.items() if v not in (None, "")})
            return h
        if not pid and uri and existing.get("uri") == uri and int(existing.get("offset") or 0) == offset:
            return h
    h = f"H{sess['next_id']}"
    sess["next_id"] += 1
    sess["handles"][h] = dict(item)
    return h


def _read_key(item: dict) -> str:
    return f"{item.get('uri', '')}#{item.get('section_offset', item.get('offset', 0))}"


MAX_HITS_PER_DOC = 3
_URL_RE = re.compile(r"https?://[^\s)\]>\"']{60,}")


def shorten_urls(text: str) -> str:
    """``text`` with every long URL cut to its host: page exports carry image and redirect URLs that
    are hundreds of characters long and say nothing about the subject."""
    return _URL_RE.sub(lambda m: "/".join(m.group(0).split("/")[:3]) + "/…", text)


def doc_label(uri: str, path: str = "") -> str:
    """What names a document in a listing: the last two path parts of a file (the folder often names the
    variant: ``unit_b/cards.csv``), else its title."""
    if uri.startswith("file://"):
        return "/".join(unquote(uri).rstrip("/").split("/")[-2:])
    return path.split(" › ")[0] if path else unquote(uri).rsplit("/", 1)[-1]


def _same_view(a: dict, b: dict) -> bool:
    """Whether reading ``a`` also shows ``b``: the same section, short or with the two passages close."""
    if a.get("uri") != b.get("uri") or a.get("path") != b.get("path"):
        return False
    if a.get("section_offset") != b.get("section_offset"):
        return False
    near = abs(int(a.get("offset") or 0) - int(b.get("offset") or 0)) <= 3000
    return near or 0 < int(a.get("section_length") or 0) <= 6000


def _fold(hits: list[dict], limit: int, reserve: list[dict] = ()) -> list[dict]:
    """The first ``limit`` hits that show something new: one per section view (the others' lines go to
    ``also_lines``) and at most `MAX_HITS_PER_DOC` per document while other documents have hits.
    ``reserve`` hits take the last places."""
    out: list[dict] = []
    spare: list[dict] = []
    per_doc: dict[str, int] = {}
    reserve = [r for r in reserve if all(str(r["id"]) != str(h["id"]) for h in hits[: limit])]
    room = max(1, limit - len(reserve))
    for h in hits:
        twin = next((o for o in out + spare if str(o["id"]) == str(h["id"]) or _same_view(o, h)), None)
        if twin is not None:
            if str(twin["id"]) != str(h["id"]):
                twin.setdefault("also_lines", []).append(int(h.get("line") or 0))
            continue
        uri = str(h.get("uri") or "")
        if per_doc.get(uri, 0) >= MAX_HITS_PER_DOC and h.get("match_source") != "controlled_id":
            spare.append(dict(h))
            continue
        per_doc[uri] = per_doc.get(uri, 0) + 1
        out.append(dict(h))
    return (out + spare)[:room] + list(reserve)


def _snippet(hit: dict, query: str, width: int = 170) -> str:
    """The line of a hit's passage that shares most words with ``query``, for a document on this disk
    only (a search never fetches a remote source). Empty when the file is gone or has changed."""
    uri = str(hit.get("uri") or "")
    if not uri.startswith("file://"):
        return ""
    try:
        text, status = sources.read_span(
            uri, int(hit.get("offset") or 0), int(hit.get("length") or 0), hit.get("sha256") or None,
            extractor=hit.get("extractor") or None, doc_sha256=hit.get("doc_sha256") or None,
            title=str(hit.get("path") or "").split(" › ")[0])
    except (OSError, ValueError):
        return ""
    if status != "ok":
        return ""
    words = {w for w in re.findall(r"\w+", query.lower()) if len(w) > 2}
    best, best_score = "", -1
    for line in shorten_urls(text).splitlines():
        line = re.sub(r"\s+", " ", re.sub(r"!\[[^\]]*\]\([^)]*\)", "", line)).strip(" #|-*")
        score = sum(1 for w in words if w in line.lower())
        if line and score > best_score:
            best, best_score = line, score
    return best[: width - 1] + "…" if len(best) > width else best


def _short_doc(uri: str, path: str) -> str:
    if path:
        return path.split(" › ")[0]
    return uri.rsplit("/", 1)[-1] if "/" in uri else uri


# ---------------------------------------------------------------- find


async def find(
    kb,
    query: str,
    *,
    session: str = DEFAULT_SESSION,
    limit: int = 8,
    no_learn: bool = False,
    no_ontology: bool = False,
    scope: str | None = None,
    snippets: bool = False,
) -> dict:
    """Zero-URI-read local search combining catalog (IDs, learned aliases, entities) +
    hybrid vector/BM25/hierarchy retrieval + (when loaded) SKOS ontology pivot.
    Assigns short handles ``H1``, ``H2``, ... With ``snippets``, each hit in a file on this disk also
    carries its best matching line; remote sources are still never read."""
    from . import ask, facts, ontology, trace_log

    q = str(query or "").strip()
    if not q:
        return {"query": q, "session": session, "hits": [], "concepts": []}

    allowed_uris = facts.load_scope_uris(kb.root, scope) if scope else None
    fetch_k = limit * 4  # more than shown: hits in one section are folded into one line below

    # 1. Fast local catalog lookup (controlled IDs, learned aliases, engineering entities)
    cat = await catalog.lookup(kb, q, limit=fetch_k, record_hit=not no_learn)
    if allowed_uris is not None:
        cat["hits"] = [h for h in cat.get("hits") or [] if h.get("uri") in allowed_uris]
    trace_log.emit("surf.find.catalog", min_level=2, query=q, scope=scope, hits=len(cat.get("hits") or []))

    # 2. Semantic + BM25 + hierarchy retrieval (whichever indexes exist in this KB)
    use_kw = (kb.root / "system").exists()
    use_hier = await kb.has_collection(store.UNITS)
    try:
        if use_kw:
            ret_hits, ret_timing = await ask.hybrid(q, fetch_k, kb.root, use_hierarchy=use_hier)
        elif use_hier:
            from . import hierarchy

            ret_hits, ret_timing = await hierarchy.hierarchical_retrieve(kb, kb, q, fetch_k, fetch_k)
        else:
            ret_hits, ret_timing = await ask.retrieve(q, fetch_k, fetch_k)
        if allowed_uris is not None:
            ret_hits = [h for h in ret_hits if h.get("uri") in allowed_uris]
        trace_log.emit(
            "surf.find.retrieve",
            min_level=2,
            scope=scope,
            use_kw=use_kw,
            use_hier=use_hier,
            hits=len(ret_hits),
            timing=ret_timing,
        )
    except Exception as exc:
        import traceback as _tb

        trace_log.emit(
            "surf.find.retrieval_error",
            min_level=1,
            use_kw=use_kw,
            use_hier=use_hier,
            error_type=type(exc).__name__,
            error=str(exc),
            traceback=_tb.format_exc(),
        )
        ret_hits = []

    # 3. Optional zero-URI-read SKOS ontology pivot (default-on when a scheme is loaded)
    use_ont = (not no_ontology) and await ontology.has_ontology(kb, kb)
    pivot_hits: list[dict] = []
    matched_concepts: list[str] = []
    if use_ont:
        try:
            expanded, _, picks = await ask.expand_pivot(q, list(ret_hits), 4 if allowed_uris else 2, None, 2, kb.root)
            matched_concepts = [label for _, label in picks]
            pivot_hits = expanded[len(ret_hits):]
            if allowed_uris is not None:
                pivot_hits = [h for h in pivot_hits if h.get("uri") in allowed_uris]
            trace_log.emit(
                "surf.find.ontology_pivot",
                min_level=2,
                scope=scope,
                concepts=matched_concepts,
                pivot_hits=len(pivot_hits),
            )
        except Exception as exc:
            import traceback as _tb

            trace_log.emit(
                "surf.find.ontology_error",
                min_level=1,
                error_type=type(exc).__name__,
                error=str(exc),
                traceback=_tb.format_exc(),
            )
            pivot_hits = []

    # Merge. Lead with what names the subject outright: controlled IDs in the query, and a query that *is* a
    # learned alias or an entity's name. An alias or entity that only occurs somewhere in the query is a
    # hint: it may add up to two hits after the best search hits, never push them down the list.
    tag = "hybrid" if use_kw else ("hierarchy" if use_hier else "vector")
    ret_rank = {str(rh["id"]): idx for idx, rh in enumerate(ret_hits)}
    cat_hits = sorted(
        cat["hits"],
        key=lambda ch: (-float(ch.get("score") or 0.0), ret_rank.get(str(ch["id"]), 10_000)),
    )
    q_norm = catalog.norm_term(q)
    ids = [ch for ch in cat_hits if ch["match_source"] == "controlled_id"]
    named = [ch for ch in cat_hits if ch["match_source"] != "controlled_id"
             and catalog.norm_term(ch.get("matched_term") or "") == q_norm]
    lead_ids = {id(ch) for ch in ids + named}
    hints = [ch for ch in cat_hits if id(ch) not in lead_ids and str(ch["id"]) not in ret_rank]

    def cat_tag(ch):
        return {**ch, "source_tag": ch["match_source"] + (f":{ch['matched_term']}" if ch.get("matched_term") else "")}

    ret_tagged = [{**rh, "source_tag": tag} for rh in ret_hits]
    pivot_tagged = []
    for ph in pivot_hits:
        via_list = ph.get("via") or []
        label = via_list[0].removeprefix("pivot: ") if via_list else (matched_concepts[0] if matched_concepts else "ontology")
        pivot_tagged.append({**ph, "source_tag": f"concept:{label}"})
    lead = [cat_tag(ch) for ch in ids + named[: limit if not ret_tagged else limit // 2]]
    hinted = [cat_tag(ch) for ch in hints[: limit if not ret_tagged else 2]]
    top = max(1, limit // 2)
    merged = _fold(lead + ret_tagged[:top] + hinted + ret_tagged[top:], limit, reserve=_fold(pivot_tagged, 2))

    # Attach short summaries and ontology concept breadcrumbs for matched sections/docs (zero URI reads)
    summaries_by_sec: dict[str, str] = {}
    concepts_by_item: dict[str, list[dict]] = {}
    sec_of: dict[str, str] = {}
    doc_of: dict[str, str] = {}
    if merged:
        pids = [str(m["id"]) for m in merged]
        sec_of = {str(p): str(s) for p, s, _, _ in kb.edges(rels=["section"], src=pids)}
        if sec_of:
            sec_ids = list(set(sec_of.values()))
            sum_edges = kb.edges(rels=["section"], dst=sec_ids, src_type="DocSummary")
            if sum_edges:
                sum_nodes = {
                    str(n["id"]): store.node_props(n)
                    for n in await kb.get_nodes([str(s) for s, _, _, _ in sum_edges])
                }
                for sm_id, sec_id, _, _ in sum_edges:
                    txt = str(sum_nodes.get(str(sm_id), {}).get("text") or "").strip()
                    if txt and sec_id not in summaries_by_sec:
                        summaries_by_sec[sec_id] = txt
            if use_ont:
                doc_of = {str(s): str(f) for s, f, _, _ in kb.edges(rels=["doc"], src=sec_ids)}
                concepts_by_item = await ontology.concept_breadcrumbs(
                    kb, sec_ids + list(set(doc_of.values())), max_per_item=2
                )
        for m in merged:
            sid = sec_of.get(str(m["id"]), "")
            if sid in summaries_by_sec:
                m["summary"] = summaries_by_sec[sid]
            if use_ont and sid:
                crumbs = concepts_by_item.get(sid) or concepts_by_item.get(doc_of.get(sid, ""), [])
                if crumbs:
                    m["concepts"] = [c["breadcrumb"] for c in crumbs]

    roles = sysmap.document_notes(kb.root)
    with _session_lock(kb.root, session):
        sess = load_session(kb.root, session)
        sess["last_query"] = q
        read_set = set(sess.get("read_keys") or [])
        out_hits = []
        for m in merged:
            h = _alloc_handle(sess, {
                "id": str(m["id"]),
                "uri": m.get("uri", ""),
                "path": m.get("path", ""),
                "offset": int(m.get("offset") or 0),
                "length": int(m.get("length") or 0),
                "line": int(m.get("line") or 0),
                "end_line": int(m.get("end_line") or 0),
                "sha256": m.get("sha256", ""),
                "section_offset": int(m.get("section_offset") or 0),
                "section_length": int(m.get("section_length") or 0),
                "extractor": m.get("extractor", ""),
                "doc_sha256": m.get("doc_sha256", ""),
            })
            out_hits.append({
                "handle": h,
                "id": str(m["id"]),
                "source_tag": m.get("source_tag", ""),
                "uri": m.get("uri", ""),
                "doc": doc_label(m.get("uri", ""), m.get("path", "")),
                "role": roles.get(m.get("uri", ""), ""),
                "snippet": _snippet(m, q) if snippets else "",
                "also_lines": sorted(set(m.get("also_lines") or []))[:6],
                "path": m.get("path", ""),
                "line": int(m.get("line") or 0),
                "already_read": _read_key(m) in read_set,
                "summary": m.get("summary", ""),
                "description": m.get("description", ""),
                "concepts": m.get("concepts", []),
            })
        save_session(kb.root, session, sess)

    return {"query": q, "session": session, "hits": out_hits, "concepts": matched_concepts}


def format_find(res: dict, db: Path) -> str:
    hits = res["hits"]
    q = res["query"]
    sess = res["session"]
    if not hits:
        return (
            f'No matches for "{q}" (session: {sess}).\n'
            "Try:\n"
            "  - A shorter keyword or part number (e.g. ITM-1042, REQ-01)\n"
            "  - A broader subsystem name\n"
            f'  - docmem find --db "{db}" "<broader term>"'
        )
    lines = [f'Query: "{q}" ({len(hits)} hits, session: {sess}, zero URI reads)']
    if res.get("concepts"):
        lines.append("Matched concepts: " + ", ".join(res["concepts"]))
    for h in hits:
        flag = " (already read)" if h["already_read"] else ""
        lines.append(f"  {h['handle']:<4} [{h['source_tag']}]  {h['path'] or h['doc']} (line {h['line']}){flag}")
        info = [f"in {h['doc']}" + (f": {h['role']}" if h.get("role") else "")] if h["doc"] != h["path"] or h.get("role") else []
        if h.get("also_lines"):
            info.append(f"also lines {', '.join(map(str, h['also_lines']))}")
        if info:
            lines.append("       " + "; ".join(info))
        if h.get("snippet"):
            lines.append(f"       > {h['snippet']}")
        if h.get("concepts"):
            lines.append("       concepts: " + " | ".join(h["concepts"]))
        hint = h.get("summary") or h.get("description")
        if hint:
            lines.append(f"       {hint[:160]}")
    first = hits[0]["handle"]
    lines.append("Next:")
    lines.append(f'  docmem read --db "{db}" {first}')
    lines.append(f'  docmem trace --db "{db}" {first}')
    return "\n".join(lines)


# ---------------------------------------------------------------- read


async def _resolve_target(kb, target: str, session: str) -> tuple[str, dict | None]:
    """Resolve ``H1``, a passage UUID, or a document URI to ``(handle_label, item_dict)``."""
    t = str(target or "").strip()
    m = _HANDLE_RE.match(t)
    if m:
        h = f"H{m.group(1)}"
        sess = load_session(kb.root, session)
        item = sess["handles"].get(h)
        return h, item

    # Try as passage node ID
    nodes = await kb.get_nodes([t])
    if nodes:
        n = store.node_props(nodes[0])
        if n.get("type") == "DocPassage":
            item = {
                "id": str(n["id"]),
                "uri": n.get("name", ""),
                "path": n.get("path", ""),
                "offset": int(n.get("offset") or 0),
                "length": int(n.get("length") or 0),
                "line": int(n.get("line") or 0),
                "end_line": int(n.get("end_line") or 0),
                "sha256": n.get("sha256", ""),
                "section_offset": int(n.get("section_offset") or 0),
                "section_length": int(n.get("section_length") or 0),
                "extractor": n.get("extractor", ""),
                "doc_sha256": n.get("doc_sha256", ""),
            }
            return t, item

    # Try as document URI -> first passage of that document
    passages = sorted(await store.nodes_of(kb, "DocPassage", [t]), key=lambda x: x.get("offset", 0))
    if passages:
        p = passages[0]
        return t, {
            "id": str(p["id"]),
            "uri": p.get("name", t),
            "path": p.get("path", ""),
            "offset": int(p.get("offset") or 0),
            "length": int(p.get("length") or 0),
            "line": int(p.get("line") or 0),
            "end_line": int(p.get("end_line") or 0),
            "sha256": p.get("sha256", ""),
            "section_offset": int(p.get("section_offset") or 0),
            "section_length": int(p.get("section_length") or 0),
            "extractor": p.get("extractor", ""),
            "doc_sha256": p.get("doc_sha256", ""),
        }
    # As the system map names sources: `unit_b/cards.csv:5` is the passage that holds that line,
    # `unit_b/cards.csv` (or a title) the whole document
    m = re.match(r"^(.+?)(?::(\d+))?$", t)
    if m:
        uris = [str(r["name"]) for r in kb._rows(kb._nodes, "type = 'DocFile'")]
        tail = m.group(1).lstrip("/")
        found = [u for u in uris if u == m.group(1) or unquote(u).endswith("/" + tail)]
        if len(found) != 1:
            titles = [store.node_props(n) for n in await store.nodes_of(kb, "DocFile", uris)] if not found else []
            found = [n["name"] for n in titles if n.get("title") == m.group(1)]
        if len(found) == 1:
            ps = sorted(await store.nodes_of(kb, "DocPassage", found), key=lambda x: int(x.get("line") or 0))
            at = [p for p in ps if int(p.get("line") or 0) <= int(m.group(2) or 0)] or ps[:1]
            if at:
                label, item = await _resolve_target(kb, str(at[-1]["id"]), session)
                return label, item and {**item, "whole": m.group(2) is None}
    return t, None


def _section_window(item: dict, max_bytes: int) -> tuple[int, int, bool, bool]:
    """The byte span ``read`` shows for a hit: its whole section when that fits in ``max_bytes``,
    else a ``max_bytes`` window of the section that holds the matched passage (a quarter of the
    window before it), so a hit deep in a long section is never cut off. Returns
    ``(offset, length, cut_before, cut_after)``."""
    p_off = int(item.get("offset") or 0)
    p_len = int(item.get("length") or 0)
    sec_len = int(item.get("section_length") or 0)
    if sec_len <= 0:
        return p_off, min(p_len, max_bytes), False, p_len > max_bytes
    sec_off = int(item.get("section_offset") or 0)
    sec_end = sec_off + sec_len
    if sec_len <= max_bytes:
        return sec_off, sec_len, False, False
    inside = sec_off <= p_off < sec_end
    start = max(sec_off, p_off - max_bytes // 4) if inside else sec_off
    end = min(sec_end, start + max_bytes)
    start = max(sec_off, end - max_bytes)
    return start, end - start, start > sec_off, end < sec_end


def _mark_cuts(text: str, cut_before: bool, cut_after: bool) -> str:
    """Drop the partial first/last line of a cut window and say where the section goes on."""
    if cut_before:
        nl = text.find("\n")
        text = "[... section starts earlier ...]\n" + (text[nl + 1:] if nl >= 0 else text)
    if cut_after:
        nl = text.rfind("\n")
        text = (text[:nl] if nl > 0 else text) + "\n[... section continues; pass --max-bytes N or --full ...]"
    return text


async def read_target(
    kb,
    target: str,
    *,
    session: str = DEFAULT_SESSION,
    full: bool = False,
    raw: bool = False,
    max_bytes: int = 6000,
    no_learn: bool = False,
) -> dict:
    """Read and verify the enclosing section (or full document with ``full=True``) for a handle,
    passage ID, or URI; a document's name as the map gives it means the whole document. Marks the source as read in the session and records verified hits."""
    label, item = await _resolve_target(kb, target, session)
    if item is None:
        return {"error": f"Unknown handle/URI/passage_id: {target!r}", "target": target}

    sources.begin_query()
    uri = item["uri"]
    title = _short_doc(uri, item.get("path", ""))

    if full or item.get("whole"):
        passages = sorted(await store.nodes_of(kb, "DocPassage", [uri]), key=lambda x: x.get("offset", 0))
        chunks = []
        status = "ok"
        total = 0
        for p in passages:
            txt, st = sources.read_span(
                uri,
                int(p["offset"]),
                int(p["length"]),
                p.get("sha256"),
                extractor=p.get("extractor") or None,
                doc_sha256=p.get("doc_sha256") or None,
                title=title,
            )
            if st != "ok":
                status = st
                break
            if total + len(txt.encode("utf-8")) > max_bytes and chunks:
                chunks.append("... [truncated; pass --max-bytes N for more]")
                break
            chunks.append(txt)
            total += len(txt.encode("utf-8"))
        text = "\n\n".join(chunks)
    else:
        # URLs are shortened in what is shown, so a section full of them can be read from a wider window
        wide = _section_window(item, max_bytes * 2)
        off, ln, cut_before, cut_after = wide if not raw else _section_window(item, max_bytes)
        whole_passage = int(item.get("section_length") or 0) <= 0 and not cut_after
        sha = (item.get("sha256") or None) if whole_passage else None
        text, status = sources.read_span(
            uri,
            off,
            ln,
            sha,
            extractor=item.get("extractor") or None,
            doc_sha256=item.get("doc_sha256") or None,
            title=title,
        )
        if status == "ok" and not raw and len(shorten_urls(text).encode("utf-8")) > max_bytes:
            # few URLs to shorten: the plain window (cut from the verified text just read)
            o2, l2, cut_before, cut_after = _section_window(item, max_bytes)
            text = text.encode("utf-8")[o2 - off : o2 - off + l2].decode("utf-8", "ignore")
        if status == "ok":
            text = _mark_cuts(text, cut_before, cut_after)

    with _session_lock(kb.root, session):
        sess = load_session(kb.root, session)
        rk = _read_key(item)
        if status == "ok" and rk not in sess["read_keys"]:
            sess["read_keys"].append(rk)
        last_q = sess.get("last_query") or ""
        if label in sess["handles"]:
            sess["handles"][label]["status"] = status
        save_session(kb.root, session, sess)

    if not no_learn and status == "ok" and last_q and item.get("id"):
        q_low = catalog.norm_term(last_q)
        if len(q_low) >= 2 and q_low in catalog.norm_term(text or ""):
            catalog.record_learned(
                kb.root,
                last_q,
                [str(item["id"])],
                uri_by_id={str(item["id"]): uri},
                sha_by_id={str(item["id"]): item.get("doc_sha256", "")},
                source="read",
            )

    # Attach compact zero-URI-read linked passages so small agents can hop directly without an extra trace turn
    related = []
    if status == "ok" and item.get("id"):
        tr = await trace_target(kb, label, session=session, limit=4)
        related = tr.get("incoming") or []

    return {
        "handle": label,
        "status": status,
        "uri": uri,
        "path": item.get("path", ""),
        "line": int(item.get("line") or 0),
        "text": (text or "") if raw else shorten_urls(text or ""),
        "session": session,
        "related": related,
    }


def format_read(res: dict, db: Path) -> str:
    if "error" in res:
        return (
            f"Error: {res['error']}\n"
            f'Run `docmem find --db "{db}" "<query>"` first to get valid handles (H1, H2, ...).'
        )
    h = res["handle"]
    st = res["status"]
    lines = [
        f"=== {h} [status: {st}] ===",
        f"Source: {res['path']} (line {res['line']})",
        f"URI: {res['uri']}",
    ]
    if st != "ok":
        lines.append("WARNING: read-back failed (source changed or unavailable) — do NOT cite this passage; record as a gap.")
    else:
        lines.append("---")
        lines.append(res["text"].strip())
        lines.append("---")
    related = res.get("related") or []
    if related:
        lines.append("Linked passages (zero URI reads):")
        for r in related:
            via = f" via {r['via']}" if r.get("via") else ""
            lines.append(f"  {r['handle']:<4} {r['path']} (line {r['line']}){via}")
    lines.append("Next:")
    if related:
        lines.append(f'  docmem read --db "{db}" {related[0]["handle"]}')
    lines.append(f'  docmem trace --db "{db}" {h}')
    lines.append(f'  docmem note --db "{db}" "<verified fact>" --from {h}')
    return "\n".join(lines)


# ---------------------------------------------------------------- trace


async def trace_target(
    kb,
    target: str,
    *,
    session: str = DEFAULT_SESSION,
    limit: int = 12,
    no_ontology: bool = False,
) -> dict:
    """Zero-URI-read local graph trace from a handle, controlled ID, or URI:
    shows outgoing links, incoming references, ontology concepts, and mentioned engineering entities."""
    label, item = await _resolve_target(kb, target, session)

    # Also allow tracing directly by controlled ID (e.g. ITM-1042)
    if item is None:
        id_hits = identifiers.mentions(target)
        if id_hits:
            norm_id = id_hits[0]["target"]
            t_node = store.target("id", norm_id)
            in_edges = kb.edges(rels=["links_to"], dst=[str(t_node.id)], src_type="DocPassage")
            pids = [str(s) for s, _, _, _ in in_edges][:limit]
            p_nodes = {str(n["id"]): store.node_props(n) for n in await kb.get_nodes(pids)}
            refs = []
            with _session_lock(kb.root, session):
                sess = load_session(kb.root, session)
                for pid in pids:
                    n = p_nodes.get(pid)
                    if not n:
                        continue
                    h = _alloc_handle(sess, {
                        "id": pid,
                        "uri": n.get("name", ""),
                        "path": n.get("path", ""),
                        "offset": int(n.get("offset") or 0),
                        "length": int(n.get("length") or 0),
                        "line": int(n.get("line") or 0),
                        "end_line": int(n.get("end_line") or 0),
                        "sha256": n.get("sha256", ""),
                        "section_offset": int(n.get("section_offset") or 0),
                        "section_length": int(n.get("section_length") or 0),
                        "extractor": n.get("extractor", ""),
                        "doc_sha256": n.get("doc_sha256", ""),
                    })
                    refs.append({"handle": h, "path": n.get("path", ""), "line": int(n.get("line") or 0), "uri": n.get("name", "")})
                save_session(kb.root, session, sess)
            return {"target": norm_id, "kind": "controlled_id", "outgoing": [], "incoming": refs, "entities": [], "concepts": []}
        return {"error": f"Unknown handle/ID/URI: {target!r}", "target": target}

    pid = str(item["id"])
    uri = item["uri"]

    # Outgoing links from this passage
    out_edges = kb.edges(rels=["links_to", catalog.ALIAS_REL], src=[pid])
    out_tids = sorted({str(d) for _, d, _, _ in out_edges})
    out_nodes = {str(n["id"]): store.node_props(n) for n in await kb.get_nodes(out_tids)} if out_tids else {}
    outgoing = [
        {
            "kind": out_nodes[str(d)].get("kind", rel),
            "name": out_nodes[str(d)].get("name", ""),
            "anchor": (props or {}).get("anchor", ""),
        }
        for _, d, rel, props in out_edges
        if str(d) in out_nodes
    ][:limit]

    # Other passages linking to the same targets (or to this document's self-target)
    related_pids: list[tuple[str, str]] = []
    if out_tids:
        for src, dst, _, _ in kb.edges(rels=["links_to", catalog.ALIAS_REL], dst=out_tids, src_type="DocPassage"):
            if str(src) != pid:
                tname = out_nodes.get(str(dst), {}).get("name", "")
                related_pids.append((str(src), tname))

    # Incoming links to this document
    f_nodes = await store.nodes_of(kb, "DocFile", [uri])
    f_id = str(f_nodes[0]["id"]) if f_nodes else ""
    if f_id:
        self_tids = [str(d) for _, d, _, _ in kb.edges(rels=["is_target"], src=[f_id])]
        if self_tids:
            for src, _, _, _ in kb.edges(rels=["links_to"], dst=self_tids, src_type="DocPassage"):
                if str(src) != pid:
                    related_pids.append((str(src), "links to this doc"))

    # SKOS ontology concepts + sibling cross-doc hops (zero URI reads, default-on when loaded)
    concepts: list[str] = []
    if not no_ontology:
        from . import ontology

        if await ontology.has_ontology(kb, kb):
            sec_ids = [str(d) for _, d, _, _ in kb.edges(rels=["section"], src=[pid])]
            lookup_ids = sec_ids + ([f_id] if f_id else [])
            crumbs_map = await ontology.concept_breadcrumbs(kb, lookup_ids, max_per_item=3)
            chosen: list[dict] = []
            seen_c: set[str] = set()
            for lid in lookup_ids:
                for c in crumbs_map.get(lid, []):
                    if c["id"] not in seen_c:
                        seen_c.add(c["id"])
                        chosen.append(c)
            concepts = [c["breadcrumb"] for c in chosen[:3]]
            if chosen:
                cids = [c["id"] for c in chosen[:2]]
                cname_by_id = {c["id"]: c["name"] for c in chosen[:2]}
                peer_secs = await ontology.sections_with_concepts(kb, cids)
                peer_docs = await ontology.docs_with_concepts(kb, cids)
                added_ont = 0
                for cid in cids:
                    if added_ont >= 3:
                        break
                    s_pids = await ontology.passages_of_sections(kb, [s for s in peer_secs.get(cid, []) if s not in sec_ids])
                    d_pids = await ontology.passages_of_docs(kb, [d for d in peer_docs.get(cid, []) if d != f_id])
                    cand_pids = [p for ps in s_pids.values() for p in ps[:1]] + [p for ps in d_pids.values() for p in ps[:1]]
                    for rpid in cand_pids:
                        if rpid != pid and added_ont < 3:
                            related_pids.append((rpid, f"concept:{cname_by_id[cid]}"))
                            added_ont += 1

    dedup_rel: dict[str, str] = {}
    for rpid, via in related_pids:
        dedup_rel.setdefault(rpid, via)
    rel_ids = list(dedup_rel)[:limit]
    rel_nodes = {str(n["id"]): store.node_props(n) for n in await kb.get_nodes(rel_ids)} if rel_ids else {}

    incoming = []
    with _session_lock(kb.root, session):
        sess = load_session(kb.root, session)
        for rpid in rel_ids:
            n = rel_nodes.get(rpid)
            if not n:
                continue
            h = _alloc_handle(sess, {
                "id": rpid,
                "uri": n.get("name", ""),
                "path": n.get("path", ""),
                "offset": int(n.get("offset") or 0),
                "length": int(n.get("length") or 0),
                "line": int(n.get("line") or 0),
                "end_line": int(n.get("end_line") or 0),
                "sha256": n.get("sha256", ""),
                "section_offset": int(n.get("section_offset") or 0),
                "section_length": int(n.get("section_length") or 0),
                "extractor": n.get("extractor", ""),
                "doc_sha256": n.get("doc_sha256", ""),
            })
            incoming.append({
                "handle": h,
                "via": dedup_rel[rpid],
                "path": n.get("path", ""),
                "line": int(n.get("line") or 0),
                "uri": n.get("name", ""),
            })
        save_session(kb.root, session, sess)

    # Entities mentioned in this passage
    ent_edges = kb.edges(rels=["mentions"], src=[pid])
    ent_ids = sorted({str(d) for _, d, _, _ in ent_edges})
    ent_nodes = {str(n["id"]): store.node_props(n) for n in await kb.get_nodes(ent_ids)} if ent_ids else {}
    entities = [
        {
            "name": ent_nodes[eid].get("name", ""),
            "kind": ent_nodes[eid].get("kind", ""),
            "description": ent_nodes[eid].get("description", ""),
        }
        for eid in ent_ids
        if eid in ent_nodes
    ][:limit]

    return {
        "target": label,
        "path": item.get("path", ""),
        "uri": uri,
        "outgoing": outgoing,
        "incoming": incoming,
        "entities": entities,
        "concepts": concepts,
    }


def format_trace(res: dict, db: Path) -> str:
    if "error" in res:
        return (
            f"Error: {res['error']}\n"
            f'Run `docmem find --db "{db}" "<query>"` first or pass a controlled ID (e.g. ITM-1042).'
        )
    lines = [f"Trace for {res['target']}" + (f" ({res['path']})" if res.get("path") else "") + " [zero URI reads]"]
    if res.get("concepts"):
        lines.append("Concepts: " + " | ".join(res["concepts"]))
    if res["entities"]:
        lines.append("Entities:")
        for e in res["entities"]:
            desc = f" — {e['description']}" if e.get("description") else ""
            lines.append(f"  - {e['name']} ({e['kind']}){desc}")
    if res["outgoing"]:
        lines.append("Links / IDs referenced:")
        for o in res["outgoing"]:
            lines.append(f"  -> [{o['kind']}] {o['name']}")
    if res["incoming"]:
        lines.append("Related / referencing passages:")
        for r in res["incoming"]:
            via = f" via {r['via']}" if r.get("via") else ""
            lines.append(f"  {r['handle']:<4} {r['path']} (line {r['line']}){via}")
        lines.append("Next:")
        lines.append(f'  docmem read --db "{db}" {res["incoming"][0]["handle"]}')
    if not (res.get("concepts") or res["entities"] or res["outgoing"] or res["incoming"]):
        lines.append("  (no graph links, concepts, or entities recorded for this item)")
    return "\n".join(lines)


# ---------------------------------------------------------------- note


def add_or_show_notes(
    db: Path,
    *,
    session: str = DEFAULT_SESSION,
    fact: str | None = None,
    from_handle: str | None = None,
    clear: bool = False,
) -> dict:
    with _session_lock(db, session):
        sess = load_session(db, session)
        if clear:
            sess["notes"] = []
            save_session(db, session, sess)
            return {"session": session, "cleared": True, "notes": [], "read_count": len(sess["read_keys"])}
        if fact:
            citation = None
            if from_handle:
                m = _HANDLE_RE.match(from_handle.strip())
                h = f"H{m.group(1)}" if m else from_handle.strip()
                item = sess["handles"].get(h)
                if item:
                    citation = {
                        "handle": h,
                        "path": item.get("path", ""),
                        "line": item.get("line", 0),
                        "uri": item.get("uri", ""),
                        "status": item.get("status", "unread"),
                    }
            sess["notes"].append({"fact": fact.strip(), "citation": citation, "ts": _now_iso()})
            save_session(db, session, sess)
        return {
            "session": session,
            "notes": list(sess["notes"]),
            "read_count": len(sess["read_keys"]),
            "handles_count": len(sess["handles"]),
        }


def format_notes(res: dict) -> str:
    if res.get("cleared"):
        return f"Cleared notes for session '{res['session']}'."
    notes = res["notes"]
    lines = [f"Session '{res['session']}': {len(notes)} pinned facts, {res['read_count']} sections read"]
    if not notes:
        lines.append("  (no facts pinned yet; use `docmem note --db <KB> \"<fact>\" --from H1`)")
    for i, n in enumerate(notes, 1):
        cit = n.get("citation")
        if cit:
            lines.append(f"  {i}. {n['fact']}")
            lines.append(f"     cite: {cit['handle']} | {cit['path']} (line {cit['line']}) [{cit['status']}] | {cit['uri']}")
        else:
            lines.append(f"  {i}. {n['fact']} (no citation attached)")
    return "\n".join(lines)


# ---------------------------------------------------------------- CLI entry points


def add_db_argument(ap: argparse.ArgumentParser) -> None:
    """``--db``, or the DOCMEM_DB environment variable: an agent then writes no path and no ``$KB``
    (which some agent sandboxes refuse to run)."""
    env = os.environ.get("DOCMEM_DB")
    ap.add_argument("--db", type=Path, default=Path(env) if env else None, required=not env,
                    help="the knowledge base folder (default: $DOCMEM_DB)")


def find_main(argv=None) -> None:
    ap = argparse.ArgumentParser(
        prog="docmem find",
        description="Fast zero-URI-read search returning compact handles (H1, H2, ...) for small agents.",
    )
    add_db_argument(ap)
    ap.add_argument("query")
    ap.add_argument("-k", "--limit", type=int, default=8)
    ap.add_argument("--session", default=DEFAULT_SESSION, help="session name for short handles and read tracking")
    ap.add_argument("--scope", default=None, help="limit results to documents in a named scope (`docmem scope save`)")
    ap.add_argument("--no-learn", action="store_true", help="do not increment learned-index hit counters")
    ap.add_argument("--no-ontology", action="store_true", help="disable SKOS ontology concept pivot and breadcrumbs")
    ap.add_argument("--no-snippets", action="store_true", help="do not show a line of each hit in a local file")
    ap.add_argument("--json", action="store_true", help="emit JSON instead of compact text")
    a = ap.parse_args(argv)
    store.configure(a.db)
    res = asyncio.run(
        find(
            store.kb_(),
            a.query,
            session=a.session,
            limit=a.limit,
            no_learn=a.no_learn,
            no_ontology=a.no_ontology,
            scope=a.scope,
            snippets=not a.no_snippets,
        )
    )
    print(json.dumps(res, ensure_ascii=False, indent=2) if a.json else format_find(res, a.db))


def read_main(argv=None) -> None:
    ap = argparse.ArgumentParser(
        prog="docmem read",
        description="Read and verify one or more sections (or full documents) by short handle (H1 H2 ...), passage ID, or URI.",
    )
    add_db_argument(ap)
    ap.add_argument("targets", nargs="+", help="one or more short handles (H1 H2 ...), passage IDs, or document URIs")
    ap.add_argument("--session", default=DEFAULT_SESSION)
    ap.add_argument("--full", action="store_true", help="read the whole document instead of just the section")
    ap.add_argument("--max-bytes", type=int, default=6000)
    ap.add_argument("--raw", action="store_true", help="show long URLs in full instead of shortened to their host")
    ap.add_argument("--no-learn", action="store_true", help="do not record verified hits into the learned index")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    store.configure(a.db)
    sources.enable_disk_cache(a.db)
    kb = store.kb_()

    async def _read_all():
        return [
            await read_target(
                kb,
                t,
                session=a.session,
                full=a.full,
                raw=a.raw,
                max_bytes=a.max_bytes,
                no_learn=a.no_learn,
            )
            for t in a.targets
        ]

    results = asyncio.run(_read_all())
    if a.json:
        payload = results[0] if len(results) == 1 else {"items": results}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print("\n\n".join(format_read(r, a.db) for r in results))


async def outline_target(kb, target: str, *, session: str = DEFAULT_SESSION) -> dict:
    """Zero-URI-read table of contents for a document (identified by handle H1, passage ID, or URI)."""
    label, item = await _resolve_target(kb, target, session)
    if item is None:
        return {"error": f"Unknown handle/ID/URI: {target!r}", "target": target}
    uri = item["uri"]
    f_nodes = await store.nodes_of(kb, "DocFile", [uri])
    if not f_nodes:
        return {"error": f"Document not indexed: {uri!r}", "target": target}
    doc = f_nodes[0]
    f_id = str(doc["id"])
    sec_ids = [str(s) for s, _, _, _ in kb.edges(rels=["doc"], dst=[f_id])]
    sec_nodes = [store.node_props(n) for n in await kb.get_nodes(sec_ids)] if sec_ids else []
    sec_nodes.sort(key=lambda n: int(n.get("offset") or 0))

    # Map each section to its first passage so we can allocate a readable handle (zero URI reads)
    p_edges = kb.edges(rels=["section"], dst=sec_ids, src_type="DocPassage") if sec_ids else []
    pids_by_sec: dict[str, list[str]] = {}
    for p, s, _, _ in p_edges:
        pids_by_sec.setdefault(str(s), []).append(str(p))
    all_pids = [pid for ps in pids_by_sec.values() for pid in ps]
    p_nodes = {str(n["id"]): store.node_props(n) for n in await kb.get_nodes(all_pids)} if all_pids else {}

    sections_out = []
    with _session_lock(kb.root, session):
        sess = load_session(kb.root, session)
        read_set = set(sess.get("read_keys") or [])
        for sn in sec_nodes:
            sid = str(sn["id"])
            ps = [p_nodes[p] for p in pids_by_sec.get(sid, []) if p in p_nodes]
            ps.sort(key=lambda n: int(n.get("offset") or 0))
            handle = None
            already_read = False
            if ps:
                first_p = ps[0]
                item_d = {
                    "id": str(first_p["id"]),
                    "uri": first_p.get("name", uri),
                    "path": first_p.get("path", sn.get("path", "")),
                    "offset": int(first_p.get("offset") or 0),
                    "length": int(first_p.get("length") or 0),
                    "line": int(first_p.get("line") or 0),
                    "end_line": int(first_p.get("end_line") or 0),
                    "sha256": first_p.get("sha256", ""),
                    "section_offset": int(first_p.get("section_offset") or sn.get("offset") or 0),
                    "section_length": int(first_p.get("section_length") or sn.get("length") or 0),
                    "extractor": first_p.get("extractor", ""),
                    "doc_sha256": first_p.get("doc_sha256", ""),
                }
                handle = _alloc_handle(sess, item_d)
                already_read = _read_key(item_d) in read_set
            sections_out.append(
                {
                    "handle": handle,
                    "path": sn.get("path", ""),
                    "line": int(sn.get("line") or 0),
                    "passages": len(ps),
                    "already_read": already_read,
                }
            )
        save_session(kb.root, session, sess)

    return {
        "target": label,
        "title": doc.get("title", ""),
        "uri": uri,
        "section_count": len(sections_out),
        "sections": sections_out,
    }


def format_outline(res: dict, db: Path) -> str:
    if "error" in res:
        return f"Error: {res['error']}"
    lines = [
        f"Outline: {res['title']} ({res['section_count']} sections, zero URI reads)",
        f"URI: {res['uri']}",
    ]
    first_h = None
    for s in res["sections"]:
        h = s["handle"] or "----"
        if first_h is None and s["handle"]:
            first_h = s["handle"]
        flag = " (already read)" if s["already_read"] else ""
        lines.append(f"  {h:<4} {s['path']} (line {s['line']}, {s['passages']}p){flag}")
    if first_h:
        lines.append("Next:")
        lines.append(f'  docmem read --db "{db}" {first_h}')
    return "\n".join(lines)


def outline_main(argv=None) -> None:
    ap = argparse.ArgumentParser(
        prog="docmem outline",
        description="Zero-URI-read table of contents for a document (assigns short handles H... to each section).",
    )
    add_db_argument(ap)
    ap.add_argument("target", help="short handle (H1), passage ID, or document URI")
    ap.add_argument("--session", default=DEFAULT_SESSION)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    store.configure(a.db)
    res = asyncio.run(outline_target(store.kb_(), a.target, session=a.session))
    print(json.dumps(res, ensure_ascii=False, indent=2) if a.json else format_outline(res, a.db))


def trace_main(argv=None) -> None:
    ap = argparse.ArgumentParser(
        prog="docmem trace",
        description="Zero-URI-read graph trace (links, concepts, references, entities) from a handle, ID, or URI.",
    )
    add_db_argument(ap)
    ap.add_argument("target", help="short handle (H1, H2, ...), controlled ID (ITM-1042), or URI")
    ap.add_argument("-k", "--limit", type=int, default=12)
    ap.add_argument("--session", default=DEFAULT_SESSION)
    ap.add_argument("--no-ontology", action="store_true", help="disable SKOS ontology concepts and concept-sibling hops")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    store.configure(a.db)
    res = asyncio.run(trace_target(store.kb_(), a.target, session=a.session, limit=a.limit, no_ontology=a.no_ontology))
    print(json.dumps(res, ensure_ascii=False, indent=2) if a.json else format_trace(res, a.db))


def note_main(argv=None) -> None:
    ap = argparse.ArgumentParser(
        prog="docmem note",
        description="Pin or list verified facts with citations in a lightweight research session scratchpad.",
    )
    add_db_argument(ap)
    ap.add_argument("fact", nargs="?", default=None, help="verified fact to pin (omit to list notes)")
    ap.add_argument("--from", dest="from_handle", default=None, help="source handle (e.g. H1) for citation")
    ap.add_argument("--session", default=DEFAULT_SESSION)
    ap.add_argument("--clear", action="store_true", help="clear all notes in this session")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    res = add_or_show_notes(
        a.db, session=a.session, fact=a.fact, from_handle=a.from_handle, clear=a.clear
    )
    print(json.dumps(res, ensure_ascii=False, indent=2) if a.json else format_notes(res))
