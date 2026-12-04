"""Multi-level hierarchical embeddings: atomic units (sentences / table rows / list items / vision
blocks), passages, section centroids, and page centroids — all byte-range attributed, never storing
source text in the database, and upgradable in place on any existing kb1 store.

    docmem upgrade-hierarchy --db ./kb [--centroids-only] [--limit N]
"""

import argparse
import asyncio
import hashlib
import json
import re
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

from . import sources, store

# Common abbreviations whose trailing period does not end a sentence.
_ABBREV = frozenset({
    "fig", "figs", "sec", "secs", "no", "nos", "eq", "eqs", "ref", "refs", "tab", "ch", "app",
    "e.g", "i.e", "vs", "etc", "al", "dr", "mr", "mrs", "ms", "prof", "jr", "sr", "st", "rev",
    "ver", "vol", "pp", "ed", "eds", "approx", "min", "max", "typ", "nom", "u.s", "u.k", "u.s.a",
})

_LIST_ITEM = re.compile(r"^(?:[-*+]|\d+[.)])\s+")
_TABLE_SEP = re.compile(r"^\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)*\|?\s*$")
_VISION_HEADING = re.compile(r"^###\s+Visual content\s+—.*\(vision\)\s*$", re.MULTILINE)
_SENT_END = re.compile(r'([.!?])(["\'\)\]]*)(\s+)(?=[A-Z0-9(\["\'`])')

# Default hierarchical grading weights (sum to 1.0).
W_UNIT = 0.50
W_PASSAGE = 0.30
W_SECTION = 0.12
W_FILE = 0.08


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _is_abbrev(text: str, dot_pos: int) -> bool:
    """True when the period at ``dot_pos`` ends an abbreviation, initial, decimal, or dotted identifier."""
    if dot_pos + 1 < len(text) and text[dot_pos + 1].isdigit():
        return True
    # Walk backwards to find the token before the period.
    i = dot_pos - 1
    while i >= 0 and (text[i].isalnum() or text[i] in ".-_"):
        i -= 1
    token = text[i + 1 : dot_pos]
    if not token:
        return False
    low = token.lower()
    if low in _ABBREV:
        return True
    # Single uppercase initial like "C." or "J."
    if len(token) == 1 and token.isupper():
        return True
    # Multi-dot abbreviation like "U.S." or "e.g."
    if "." in token and all(len(part) <= 2 for part in token.split(".") if part):
        return True
    # Version / dotted number like "v1.2" or "3.5"
    if any(ch.isdigit() for ch in token) and "." in token:
        return True
    return False


def split_sentences(text: str, base_offset: int) -> list[tuple[int, int, str]]:
    """Split prose ``text`` into ``(byte_offset, byte_length, sentence_text)`` spans."""
    if not text.strip():
        return []
    cuts = [0]
    for m in _SENT_END.finditer(text):
        if m.group(1) == "." and _is_abbrev(text, m.start()):
            continue
        cuts.append(m.end())
    cuts.append(len(text))

    out = []
    for a, b in zip(cuts, cuts[1:]):
        chunk = text[a:b]
        lead = len(chunk) - len(chunk.lstrip())
        trail = len(chunk) - len(chunk.rstrip())
        start = a + lead
        end = b - trail
        if end <= start:
            continue
        sent = text[start:end]
        byte_off = base_offset + len(text[:start].encode("utf-8"))
        byte_len = len(sent.encode("utf-8"))
        out.append((byte_off, byte_len, sent))
    return out


def _is_vision_context(path: str, text: str) -> bool:
    low = path.lower()
    return (
        "(vision)" in low
        or "ai-generated description" in low
        or bool(_VISION_HEADING.search(text))
    )


def _split_blocks(text: str) -> list[tuple[int, str]]:
    """Split passage text into top-level blocks (preserving fenced code blocks intact)."""
    blocks = []
    lines = text.splitlines(keepends=True)
    pos = 0
    buf = []
    buf_start = 0
    in_fence = False

    def flush():
        nonlocal buf
        if not buf:
            return
        chunk = "".join(buf)
        lead = len(chunk) - len(chunk.lstrip())
        trail = len(chunk) - len(chunk.rstrip())
        s = buf_start + lead
        e = buf_start + len(chunk) - trail
        if e > s:
            blocks.append((s, text[s:e]))
        buf = []

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("```"):
            if not in_fence:
                if not buf:
                    buf_start = pos
                buf.append(line)
                in_fence = True
            else:
                buf.append(line)
                in_fence = False
                flush()
            pos += len(line)
            continue
        if in_fence:
            buf.append(line)
            pos += len(line)
            continue
        if not stripped:
            flush()
        else:
            if not buf:
                buf_start = pos
            buf.append(line)
        pos += len(line)
    flush()
    return blocks


def _cut_table_block(block: str, block_byte_offset: int, path: str, origin: str) -> list[dict] | None:
    """If ``block`` is a Markdown table, emit one atomic unit per data row with header context."""
    lines = block.splitlines(keepends=True)
    if len(lines) < 3 or "|" not in lines[0] or not _TABLE_SEP.match(lines[1]):
        return None
    header = lines[0].strip()
    out = []
    rel = len(lines[0].encode("utf-8")) + len(lines[1].encode("utf-8"))
    for line in lines[2:]:
        raw_line = line.rstrip("\r\n")
        if raw_line.strip():
            lead = len(raw_line) - len(raw_line.lstrip())
            row_text = raw_line[lead:].rstrip()
            off = block_byte_offset + rel + len(raw_line[:lead].encode("utf-8"))
            raw = row_text.encode("utf-8")
            out.append({
                "kind": "vision" if origin == "generated_vision" else "table_row",
                "origin": origin,
                "offset": off,
                "length": len(raw),
                "sha256": _sha256(raw),
                "embed_text": f"{path}\n\n{header}\n{row_text}",
            })
        rel += len(line.encode("utf-8"))
    return out or None


def _cut_list_block(block: str, block_byte_offset: int, path: str, origin: str) -> list[dict] | None:
    """If ``block`` is a bullet/numbered list, emit one atomic unit per item (or sentences if >80 words)."""
    lines = block.splitlines(keepends=True)
    if not _LIST_ITEM.match(lines[0]):
        return None
    items = []
    cur_start = 0
    cur_parts = []
    rel = 0
    for line in lines:
        if _LIST_ITEM.match(line) and cur_parts:
            items.append((cur_start, "".join(cur_parts)))
            cur_start = rel
            cur_parts = [line]
        else:
            if not cur_parts:
                cur_start = rel
            cur_parts.append(line)
        rel += len(line.encode("utf-8"))
    if cur_parts:
        items.append((cur_start, "".join(cur_parts)))

    out = []
    for rel_off, item_raw in items:
        item = item_raw.strip()
        if not item:
            continue
        lead = len(item_raw) - len(item_raw.lstrip())
        item_off = block_byte_offset + rel_off + len(item_raw[:lead].encode("utf-8"))
        if len(item.split()) > 80:
            for s_off, s_len, s_text in split_sentences(item, item_off):
                raw = s_text.encode("utf-8")
                out.append({
                    "kind": "vision" if origin == "generated_vision" else "list_item",
                    "origin": origin,
                    "offset": s_off,
                    "length": s_len,
                    "sha256": _sha256(raw),
                    "embed_text": f"{path}\n\n{s_text}",
                })
        else:
            raw = item.encode("utf-8")
            out.append({
                "kind": "vision" if origin == "generated_vision" else "list_item",
                "origin": origin,
                "offset": item_off,
                "length": len(raw),
                "sha256": _sha256(raw),
                "embed_text": f"{path}\n\n{item}",
            })
    return out or None


def cut_units(
    passage_text: str,
    passage_offset: int,
    path: str,
    *,
    origin: str = "source_extraction",
) -> list[dict]:
    """Deterministically cut a passage into atomic units with exact UTF-8 byte ranges and SHA-256.

    Each returned dict has ``kind``, ``origin``, ``offset``, ``length``, ``sha256``, ``embed_text``.
    The ``embed_text`` is used for vector embedding and never persisted to the database.
    """
    if not passage_text or not passage_text.strip():
        return []
    in_vision = origin == "generated_vision" or _is_vision_context(path, "")
    units = []
    for char_start, block in _split_blocks(passage_text):
        block_byte_offset = passage_offset + len(passage_text[:char_start].encode("utf-8"))
        if _VISION_HEADING.match(block.strip()):
            in_vision = True
            continue
        cur_origin = "generated_vision" if in_vision else origin

        if block.startswith("```"):
            raw = block.encode("utf-8")
            units.append({
                "kind": "code",
                "origin": cur_origin,
                "offset": block_byte_offset,
                "length": len(raw),
                "sha256": _sha256(raw),
                "embed_text": f"{path}\n\n{block}",
            })
            continue

        # Structured JSON row (XLSX table row or ARXML element).
        if block.startswith("{") and block.endswith("}"):
            try:
                val = json.loads(block)
            except (json.JSONDecodeError, ValueError):
                val = None
            if isinstance(val, dict) and ({"worksheet", "row", "cells"} <= val.keys() or {"path", "attributes"} <= val.keys()):
                kind = "table_row" if "worksheet" in val else "xml_element"
                raw = block.encode("utf-8")
                units.append({
                    "kind": kind,
                    "origin": cur_origin,
                    "offset": block_byte_offset,
                    "length": len(raw),
                    "sha256": _sha256(raw),
                    "embed_text": f"{path}\n\n{block}",
                })
                continue

        table_units = _cut_table_block(block, block_byte_offset, path, cur_origin)
        if table_units is not None:
            units.extend(table_units)
            continue

        list_units = _cut_list_block(block, block_byte_offset, path, cur_origin)
        if list_units is not None:
            units.extend(list_units)
            continue

        for s_off, s_len, s_text in split_sentences(block, block_byte_offset):
            raw = s_text.encode("utf-8")
            units.append({
                "kind": "vision" if cur_origin == "generated_vision" else "sentence",
                "origin": cur_origin,
                "offset": s_off,
                "length": s_len,
                "sha256": _sha256(raw),
                "embed_text": f"{path}\n\n{s_text}",
            })
    return units


# ---------------------------------------------------------------- centroids (free, offline)


def _mean_unit_vec(vecs: list[np.ndarray], iters: int = 10, eps: float = 1e-5) -> np.ndarray | None:
    """Robust centroid via Weiszfeld geometric median on the unit sphere (smoothly down-weights
    boilerplate/outlier passages without hard-dropping any passage)."""
    if not vecs:
        return None
    X = np.stack(vecs, axis=0).astype(np.float32)
    norms = np.linalg.norm(X, axis=1, keepdims=True)
    X = np.where(norms > 0, X / np.maximum(norms, eps), X)
    c = np.mean(X, axis=0)
    nc = float(np.linalg.norm(c))
    if nc == 0.0:
        return c.astype(np.float32)
    c = c / nc
    if len(X) <= 2:
        return c.astype(np.float32)
    for _ in range(iters):
        d = np.linalg.norm(X - c, axis=1)
        w = 1.0 / np.maximum(d, eps)
        c_new = (w[:, None] * X).sum(axis=0) / w.sum()
        nc = float(np.linalg.norm(c_new))
        if nc == 0.0:
            break
        c_new = c_new / nc
        if float(np.linalg.norm(c_new - c)) < eps:
            c = c_new
            break
        c = c_new
    return c.astype(np.float32)


def build_centroids(kb) -> dict:
    """Compute L2-normalized section and file centroids from existing passage vectors (zero embed calls)."""
    t0 = time.time()
    ptable = kb._vectors(store.PASSAGES)
    if ptable is None or ptable.count_rows() == 0:
        return {"sections": 0, "files": 0, "seconds": 0.0}

    rows = ptable.query().limit(None).select(["id", "vector"]).to_list()
    pvecs = {str(r["id"]): np.asarray(r["vector"], dtype=np.float32) for r in rows}

    sec_of = {str(p): str(s) for p, s, _, _ in kb.edges(rels=["section"])}
    doc_of = {str(s): str(f) for s, f, _, _ in kb.edges(rels=["doc"])}

    by_sec: dict[str, list[np.ndarray]] = defaultdict(list)
    by_file: dict[str, list[np.ndarray]] = defaultdict(list)
    for pid, vec in pvecs.items():
        sid = sec_of.get(pid)
        if sid:
            by_sec[sid].append(vec)
            fid = doc_of.get(sid)
            if fid:
                by_file[fid].append(vec)

    sec_items = [(sid, v) for sid, vs in by_sec.items() if (v := _mean_unit_vec(vs)) is not None]
    file_items = [(fid, v) for fid, vs in by_file.items() if (v := _mean_unit_vec(vs)) is not None]

    # Remove stale centroid rows for deleted sections/files, then upsert current ones.
    for coll, keep_ids in ((store.SECTION_CENTROIDS, {i for i, _ in sec_items}),
                           (store.FILE_CENTROIDS, {i for i, _ in file_items})):
        tbl = kb._vectors(coll)
        if tbl is not None:
            existing = {str(r["id"]) for r in tbl.query().limit(None).select(["id"]).to_list()}
            stale = list(existing - keep_ids)
            if stale:
                asyncio.run(kb.delete_data_points(coll, stale)) if not _in_loop() else None

    kb.upsert_vectors(store.SECTION_CENTROIDS, sec_items)
    kb.upsert_vectors(store.FILE_CENTROIDS, file_items)
    return {
        "sections": len(sec_items),
        "files": len(file_items),
        "seconds": round(time.time() - t0, 2),
    }


def _in_loop() -> bool:
    try:
        asyncio.get_running_loop()
        return True
    except RuntimeError:
        return False


async def build_centroids_async(kb) -> dict:
    """Async-safe wrapper around ``build_centroids`` that also prunes stale centroid ids."""
    t0 = time.time()
    ptable = kb._vectors(store.PASSAGES)
    if ptable is None or ptable.count_rows() == 0:
        return {"sections": 0, "files": 0, "seconds": 0.0}

    rows = ptable.query().limit(None).select(["id", "vector"]).to_list()
    pvecs = {str(r["id"]): np.asarray(r["vector"], dtype=np.float32) for r in rows}

    sec_of = {str(p): str(s) for p, s, _, _ in kb.edges(rels=["section"])}
    doc_of = {str(s): str(f) for s, f, _, _ in kb.edges(rels=["doc"])}

    by_sec: dict[str, list[np.ndarray]] = defaultdict(list)
    by_file: dict[str, list[np.ndarray]] = defaultdict(list)
    for pid, vec in pvecs.items():
        sid = sec_of.get(pid)
        if sid:
            by_sec[sid].append(vec)
            fid = doc_of.get(sid)
            if fid:
                by_file[fid].append(vec)

    sec_items = [(sid, v) for sid, vs in by_sec.items() if (v := _mean_unit_vec(vs)) is not None]
    file_items = [(fid, v) for fid, vs in by_file.items() if (v := _mean_unit_vec(vs)) is not None]

    for coll, keep_ids in ((store.SECTION_CENTROIDS, {i for i, _ in sec_items}),
                           (store.FILE_CENTROIDS, {i for i, _ in file_items})):
        tbl = kb._vectors(coll)
        if tbl is not None:
            existing = {str(r["id"]) for r in tbl.query().limit(None).select(["id"]).to_list()}
            stale = list(existing - keep_ids)
            if stale:
                await kb.delete_data_points(coll, stale)

    kb.upsert_vectors(store.SECTION_CENTROIDS, sec_items)
    kb.upsert_vectors(store.FILE_CENTROIDS, file_items)
    return {
        "sections": len(sec_items),
        "files": len(file_items),
        "seconds": round(time.time() - t0, 2),
    }


# ---------------------------------------------------------------- DocUnit write / delete


def build_passage_units(items: list[dict]) -> tuple[list, list[tuple]]:
    """Cut atomic ``DocUnit`` DataPoints and their ``unit_of`` edges for ``items`` without writing.

    Each item must have: ``uri``, ``passage_id``, ``section_id``, ``file_id``, ``path``,
    ``offset``, ``text``, ``extractor``, ``doc_sha256`` (optional ``origin``).
    """
    DocUnit = store.unit_model()
    points = []
    edges = []
    for it in items:
        raw_units = cut_units(
            it["text"],
            it["offset"],
            it["path"],
            origin=it.get("origin", "source_extraction"),
        )
        seen_occ: dict[tuple[str, str], int] = defaultdict(int)
        for u in raw_units:
            occ = seen_occ[(u["sha256"], u["kind"])]
            seen_occ[(u["sha256"], u["kind"])] += 1
            ukey = store.key("unit", it["uri"], it["passage_id"], u["sha256"], u["kind"], occ)
            dp = DocUnit(
                name=it["uri"],
                key=ukey,
                kind=u["kind"],
                origin=u["origin"],
                path=it["path"],
                offset=u["offset"],
                length=u["length"],
                sha256=u["sha256"],
                passage_id=str(it["passage_id"]),
                section_id=str(it.get("section_id", "")),
                file_id=str(it.get("file_id", "")),
                extractor=it.get("extractor", ""),
                doc_sha256=it.get("doc_sha256", ""),
                embed_text=u["embed_text"],
            )
            points.append(dp)
            edges.append((str(dp.id), str(it["passage_id"]), "unit_of", {}))
    return points, edges


async def index_passage_units(kb, items: list[dict]) -> int:
    """Cut and index atomic ``DocUnit``s for a list of passage dicts.

    Returns number of DocUnits written.
    """
    points, edges = build_passage_units(items)
    if not points:
        return 0
    await kb.add_data_points(points, custom_edges=edges)
    return len(points)


async def delete_units_for_passages(kb, passage_ids: list[str]) -> int:
    """Delete all DocUnit nodes, edges, and vectors belonging to ``passage_ids``."""
    if not passage_ids:
        return 0
    unit_edges = kb.edges(rels=["unit_of"], dst=[str(p) for p in passage_ids])
    unit_ids = sorted({str(src) for src, _, _, _ in unit_edges})
    if not unit_ids:
        return 0
    await kb.delete_data_points(store.UNITS, unit_ids)
    await kb.delete_nodes(unit_ids)
    return len(unit_ids)


# ---------------------------------------------------------------- in-place upgrade


async def upgrade_hierarchy(
    db: Path,
    *,
    centroids_only: bool = False,
    limit: int = 0,
    batch_size: int = 1000,
    no_ontology: bool = False,
) -> dict:
    """Upgrade an existing kb1 database in place with section/file centroids and DocUnit vectors."""
    if batch_size <= 0:
        raise ValueError(f"batch_size must be positive, got {batch_size}")
    t0 = time.time()
    store.configure(db)
    sources.enable_disk_cache(db)
    sources.begin_query()
    kb = store.kb_()

    centroids = await build_centroids_async(kb)
    summary = {
        "centroids": centroids,
        "docs_processed": 0,
        "docs_skipped_done": 0,
        "docs_unavailable": 0,
        "passages_cut": 0,
        "units_written": 0,
        "batches": 0,
        "seconds": 0.0,
    }
    if not no_ontology:
        from . import ontology

        ont_stats = await ontology.classify_all_loaded(kb)
        if ont_stats:
            summary["ontology"] = ont_stats
    if centroids_only:
        summary["seconds"] = round(time.time() - t0, 2)
        return summary

    # Find passages that already have at least one DocUnit.
    covered_passages = {str(dst) for _, dst, _, _ in kb.edges(rels=["unit_of"])}
    sec_of = {str(p): str(s) for p, s, _, _ in kb.edges(rels=["section"])}
    doc_of = {str(s): str(f) for s, f, _, _ in kb.edges(rels=["doc"])}

    # Group all DocPassage nodes by document URI.
    raw_passages, _ = await kb.get_filtered_graph_data([{"type": ["DocPassage"]}], include_edges=False)
    all_passages = [store.node_props({"id": nid, **props}) for nid, props in raw_passages]
    by_uri: dict[str, list[dict]] = defaultdict(list)
    for p in all_passages:
        by_uri[p["name"]].append(p)

    pending_points: list = []
    pending_edges: list[tuple] = []

    async def flush_units() -> None:
        nonlocal pending_points, pending_edges
        if not pending_points:
            return
        await kb.add_data_points(pending_points, custom_edges=pending_edges)
        summary["units_written"] += len(pending_points)
        summary["batches"] += 1
        pending_points, pending_edges = [], []
        store.log(
            f"docmem upgrade-hierarchy: {summary['docs_processed']} docs, "
            f"{summary['passages_cut']} passages -> {summary['units_written']} units "
            f"({summary['batches']} batches), {time.time() - t0:.0f}s"
        )

    doc_count = 0
    for uri, plist in sorted(by_uri.items()):
        todo = [p for p in plist if str(p["id"]) not in covered_passages]
        if not todo:
            summary["docs_skipped_done"] += 1
            continue
        if limit and doc_count >= limit:
            break
        doc_items = []
        unavailable = False
        for p in sorted(todo, key=lambda x: x["offset"]):
            title = p["path"].split(" › ")[0]
            text, status = sources.read_span(
                uri,
                p["offset"],
                p["length"],
                p.get("sha256"),
                extractor=p.get("extractor") or None,
                doc_sha256=p.get("doc_sha256") or None,
                title=title,
            )
            if status != "ok":
                unavailable = True
                continue
            sid = sec_of.get(str(p["id"]), "")
            fid = doc_of.get(sid, "")
            doc_items.append({
                "uri": uri,
                "passage_id": str(p["id"]),
                "section_id": sid,
                "file_id": fid,
                "path": p["path"],
                "offset": p["offset"],
                "text": text,
                "extractor": p.get("extractor", ""),
                "doc_sha256": p.get("doc_sha256", ""),
            })
        if doc_items:
            pts, eds = build_passage_units(doc_items)
            pending_points.extend(pts)
            pending_edges.extend(eds)
            summary["docs_processed"] += 1
            summary["passages_cut"] += len(doc_items)
            doc_count += 1
            if len(pending_points) >= batch_size:
                await flush_units()
        elif unavailable:
            summary["docs_unavailable"] += 1

    await flush_units()
    summary["seconds"] = round(time.time() - t0, 2)
    return summary


# ---------------------------------------------------------------- multi-level retrieval


def _cosine_sim(a: np.ndarray, b: np.ndarray) -> float:
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


async def _sims_for(vector, collection: str, qvec: np.ndarray, ids: list[str]) -> dict[str, float]:
    """Exact cosine similarity for specific ``ids`` in ``collection``."""
    if not ids or not await vector.has_collection(collection):
        return {}
    rows = await vector.retrieve(collection, sorted(set(ids)), include_vector=True)
    out = {}
    for r in rows:
        vec = (r.payload or {}).get("vector")
        if vec is not None:
            out[str(r.id)] = _cosine_sim(qvec, np.asarray(vec, dtype=np.float32))
    return out


async def hierarchical_retrieve(
    graph,
    vector,
    question: str,
    k: int,
    candidates: int | None = None,
):
    """Multi-level retrieval combining DocUnit, DocPassage, DocSection_centroid, and DocFile_centroid.

    Returns ``(hits, timing)`` in the exact same shape as ``ask.retrieve``, with ``best_unit`` and
    ``hierarchy_scores`` attached to each hit.
    """
    t0 = time.time()
    qvec = np.asarray(vector.embedder.embed([question])[0], dtype=np.float32)
    t_embed = time.time() - t0

    want = candidates or k
    has_units = await vector.has_collection(store.UNITS)
    has_sec_c = await vector.has_collection(store.SECTION_CENTROIDS)
    has_file_c = await vector.has_collection(store.FILE_CENTROIDS)

    t_s = time.time()
    p_hits = await vector.search(store.PASSAGES, query_vector=qvec, limit=max(want * 4, 30))
    u_hits = await vector.search(store.UNITS, query_vector=qvec, limit=max(want * 6, 48)) if has_units else []
    s_hits = await vector.search(store.SECTION_CENTROIDS, query_vector=qvec, limit=max(want * 3, 24)) if has_sec_c else []
    f_hits = await vector.search(store.FILE_CENTROIDS, query_vector=qvec, limit=max(want * 2, 16)) if has_file_c else []
    t_search = time.time() - t_s

    t_g = time.time()
    # Map cosine distance -> similarity in [-1, 1] (Lance cosine distance is 1 - cos_sim).
    p_sim: dict[str, float] = {str(r.id): 1.0 - float(r.score) for r in p_hits}
    s_sim: dict[str, float] = {str(r.id): 1.0 - float(r.score) for r in s_hits}
    f_sim: dict[str, float] = {str(r.id): 1.0 - float(r.score) for r in f_hits}

    # Resolve DocUnit hits -> their parent passages and best unit metadata.
    best_unit_by_passage: dict[str, dict] = {}
    unit_nodes = {}
    if u_hits:
        uids = [str(r.id) for r in u_hits]
        unit_nodes = {str(n["id"]): store.node_props(n) for n in await graph.get_nodes(uids)}
        for r in u_hits:
            uid = str(r.id)
            un = unit_nodes.get(uid)
            if not un:
                continue
            pid = str(un.get("passage_id", ""))
            if not pid:
                continue
            sim = 1.0 - float(r.score)
            prev = best_unit_by_passage.get(pid)
            if prev is None or sim > prev["score"]:
                best_unit_by_passage[pid] = {
                    "id": uid,
                    "kind": un.get("kind", "sentence"),
                    "origin": un.get("origin", "source_extraction"),
                    "offset": un["offset"],
                    "length": un["length"],
                    "sha256": un["sha256"],
                    "score": round(sim, 4),
                }

    cand_pids = sorted(set(p_sim) | set(best_unit_by_passage))
    if not cand_pids:
        return [], {
            "embed_ms": round(t_embed * 1000, 1),
            "lance_search_ms": round(t_search * 1000, 1),
            "graph_lookup_ms": 0.0,
            "vector_ms": round((t_embed + t_search) * 1000, 1),
            "total_ms": round((time.time() - t0) * 1000, 1),
        }

    # Fill missing passage similarities for candidates discovered via DocUnit.
    missing_pids = [pid for pid in cand_pids if pid not in p_sim]
    if missing_pids:
        p_sim.update(await _sims_for(vector, store.PASSAGES, qvec, missing_pids))

    # Resolve section_id and file_id for every candidate passage.
    sec_of = {str(p): str(s) for p, s, _, _ in graph.edges(rels=["section"], src=cand_pids)}
    sids = sorted(set(sec_of.values()))
    doc_of = {str(s): str(f) for s, f, _, _ in graph.edges(rels=["doc"], src=sids)} if sids else {}
    fids = sorted(set(doc_of.values()))

    # Fill missing section/file centroid similarities so every candidate is graded consistently.
    if has_sec_c:
        missing_sids = [s for s in sids if s not in s_sim]
        if missing_sids:
            s_sim.update(await _sims_for(vector, store.SECTION_CENTROIDS, qvec, missing_sids))
    if has_file_c:
        missing_fids = [f for f in fids if f not in f_sim]
        if missing_fids:
            f_sim.update(await _sims_for(vector, store.FILE_CENTROIDS, qvec, missing_fids))

    # Grade each candidate passage across all available levels.
    scored = []
    for pid in cand_pids:
        sp = p_sim.get(pid, 0.0)
        su = best_unit_by_passage[pid]["score"] if pid in best_unit_by_passage else sp
        sid = sec_of.get(pid, "")
        fid = doc_of.get(sid, "")
        ss = s_sim.get(sid, sp) if has_sec_c else sp
        sf = f_sim.get(fid, ss) if has_file_c else ss

        if has_units:
            combined = W_UNIT * su + W_PASSAGE * sp + W_SECTION * ss + W_FILE * sf
        elif has_sec_c or has_file_c:
            combined = 0.85 * sp + 0.10 * ss + 0.05 * sf
        else:
            combined = sp
        scored.append((combined, pid, {"unit": round(su, 4), "passage": round(sp, 4),
                                       "section": round(ss, 4), "file": round(sf, 4)}))

    scored.sort(key=lambda x: -x[0])
    top = scored[:want]
    top_ids = [pid for _, pid, _ in top]
    nodes = {str(n["id"]): store.node_props(n) for n in await graph.get_nodes(top_ids)}

    hits = []
    for combined, pid, hscores in top:
        n = nodes.get(pid)
        if n is None:
            continue
        hit = {
            "distance": round(1.0 - combined, 4),
            **{k_: n[k_] for k_ in (
                "id", "name", "path", "offset", "length", "line", "end_line", "sha256",
                "section_offset", "section_length")},
            "extractor": n.get("extractor", ""),
            "doc_sha256": n.get("doc_sha256", ""),
            "hierarchy_scores": hscores,
        }
        if pid in best_unit_by_passage:
            hit["best_unit"] = best_unit_by_passage[pid]
        hits.append(hit)

    for i, h in enumerate(hits, 1):
        h["rank"] = i
        h["uri"] = h.pop("name")

    t_graph = time.time() - t_g
    from . import trace_log

    if trace_log.enabled(2):
        trace_log.emit(
            "hierarchy.retrieve",
            min_level=2,
            question=question[:160],
            has_units=has_units,
            has_sec_centroids=has_sec_c,
            has_file_centroids=has_file_c,
            raw_counts={"unit": len(u_hits), "passage": len(p_hits), "section": len(s_hits), "file": len(f_hits)},
            candidates=len(cand_pids),
            returned=len(hits),
            top_scores=[{"rank": h["rank"], "path": h.get("path"), "scores": h.get("hierarchy_scores")} for h in hits[:3]],
        )
    return hits, {
        "embed_ms": round(t_embed * 1000, 1),
        "lance_search_ms": round(t_search * 1000, 1),
        "graph_lookup_ms": round(t_graph * 1000, 1),
        "vector_ms": round((t_embed + t_search) * 1000, 1),
        "total_ms": round((time.time() - t0) * 1000, 1),
    }


# ---------------------------------------------------------------- CLI


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="docmem upgrade-hierarchy",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument(
        "--centroids-only",
        action="store_true",
        help="only build DocSection_centroid and DocFile_centroid (offline, zero source reads)",
    )
    ap.add_argument(
        "--limit",
        type=int,
        default=0,
        help="at most N documents to cut into DocUnits in this run (0 = all)",
    )
    ap.add_argument(
        "--batch",
        type=int,
        default=1000,
        help="DocUnits per store write and embedding batch (default: 1000)",
    )
    ap.add_argument(
        "--no-ontology",
        action="store_true",
        help="skip automatic SKOS ontology classification after building centroids",
    )
    a = ap.parse_args(argv)
    summary = asyncio.run(
        upgrade_hierarchy(
            a.db,
            centroids_only=a.centroids_only,
            limit=a.limit,
            batch_size=a.batch,
            no_ontology=a.no_ontology,
        )
    )
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
