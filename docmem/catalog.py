"""Engineering catalog and demand-driven learned index for docmem.

Provides fast, zero-URI-read local lookups over:
- Controlled part/spec identifiers (``DocTarget(kind='id')``),
- Demand-driven learned terms/aliases (``DocTarget(kind='alias')`` + append-only sidecar
  ``learned_index.jsonl`` so read queries never create Lance version churn),
- Engineering LLM entities (``DocEntity``, optionally embedded in ``DocEntity_name`` for fuzzy
  synonym/misspelling recall), summaries, and topics.

Learned terms are automatically scanned in every newly indexed or re-examined passage, and search
hit counts are tracked in ``catalog_stats.json`` so rarely used terms can be pruned cleanly.
"""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re

from filelock import FileLock

from . import enrich as en
from . import identifiers, sources, store

SIDECAR_NAME = "learned_index.jsonl"
STATS_NAME = "catalog_stats.json"
LOCK_NAME = ".catalog.lock"
ALIAS_REL = "alias_for"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def norm_term(term: str) -> str:
    return re.sub(r"\s+", " ", str(term or "")).strip().lower()


_STOPWORDS = frozenset(
    "a an and are as at be by can do does for from has have how in into is it its of on or that the their "
    "there these this to was were what when where which who why will with".split())


def learnable(term: str) -> bool:
    """Whether a search may teach the catalog ``term``: a name, an acronym, an ID, or a phrase of at least
    two content words. A plain single word ("card", "status") is not: it fits passages all over a KB, and
    keyword search already finds it. ``catalog pin`` still accepts any term."""
    words = [w for w in re.findall(r"[^\W_][\w.\-/]*", str(term or "")) if w.lower() not in _STOPWORDS]
    if len(words) >= 2:
        return True
    return bool(words) and (any(c.isdigit() for c in words[0]) or any(c.isupper() for c in words[0][1:]))


def whole_words(needle: str, text: str) -> bool:
    """Whether ``needle`` occurs in ``text`` at word boundaries (both normalized)."""
    n = norm_term(needle)
    return bool(n) and re.search(rf"(?<!\w){re.escape(n)}(?!\w)", norm_term(text)) is not None


def _sidecar_path(db: Path) -> Path:
    return Path(db) / SIDECAR_NAME


def _stats_path(db: Path) -> Path:
    return Path(db) / STATS_NAME


def _lock(db: Path) -> FileLock:
    return FileLock(str(Path(db) / LOCK_NAME))


def _read_stats_unlocked(db: Path) -> dict[str, dict]:
    p = _stats_path(db)
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _write_stats_unlocked(db: Path, stats: dict[str, dict]) -> None:
    p = _stats_path(db)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(p)


def _read_sidecar_unlocked(db: Path) -> list[dict]:
    p = _sidecar_path(db)
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


# ---------------------------------------------------------------- demand-driven sidecar


def record_learned(
    db: Path,
    term: str,
    passage_ids: Sequence[str],
    *,
    uri_by_id: dict[str, str] | None = None,
    sha_by_id: dict[str, str] | None = None,
    source: str = "ask",
) -> int:
    """Append verified ``(term -> passage_id)`` promotions to the sidecar log (zero Lance writes)."""
    display = re.sub(r"\s+", " ", str(term or "")).strip()
    norm = norm_term(display)
    if len(norm) < 2 or not passage_ids or (source != "pin" and not learnable(display)):
        return 0
    pids = [str(p) for p in dict.fromkeys(passage_ids) if str(p)]
    if not pids:
        return 0
    ts = _now_iso()
    uri_map = uri_by_id or {}
    sha_map = sha_by_id or {}
    db = Path(db)
    with _lock(db):
        with _sidecar_path(db).open("a", encoding="utf-8") as f:
            for pid in pids:
                rec = {
                    "op": "learn",
                    "term": display,
                    "norm": norm,
                    "passage_id": pid,
                    "uri": uri_map.get(pid, ""),
                    "doc_sha256": sha_map.get(pid, ""),
                    "source": source,
                    "ts": ts,
                }
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        stats = _read_stats_unlocked(db)
        entry = stats.get(norm) or {"term": display, "hits": 0, "created_at": ts, "last_used": ts}
        entry["term"] = entry.get("term") or display
        entry["hits"] = int(entry.get("hits", 0)) + 1
        entry["last_used"] = ts
        stats[norm] = entry
        _write_stats_unlocked(db, stats)
    return len(pids)


def record_hits(db: Path, norms: Iterable[str]) -> None:
    """Increment search hit counters for matched learned terms (zero Lance writes)."""
    clean = sorted({norm_term(n) for n in norms if norm_term(n)})
    if not clean:
        return
    ts = _now_iso()
    db = Path(db)
    with _lock(db):
        stats = _read_stats_unlocked(db)
        changed = False
        for n in clean:
            entry = stats.get(n)
            if entry is None:
                entry = {"term": n, "hits": 0, "created_at": ts, "last_used": ts}
            entry["hits"] = int(entry.get("hits", 0)) + 1
            entry["last_used"] = ts
            stats[n] = entry
            changed = True
        if changed:
            _write_stats_unlocked(db, stats)


def _flat_row(r: dict) -> dict:
    props = json.loads(r["props"] or "{}") if isinstance(r.get("props"), str) else {}
    return {**props, "id": r["id"], "name": r["name"], "type": r["type"]}


def active_terms(db: Path, kb=None) -> dict[str, str]:
    """All active learned terms ``{norm: display_term}`` from both Lance and pending sidecar."""
    terms: dict[str, str] = {}
    if kb is not None:
        for r in kb._rows(kb._nodes, "type = 'DocTarget'"):
            props = _flat_row(r)
            if props.get("kind") == "alias":
                name = str(props.get("name") or "").strip()
                n = norm_term(name)
                if n:
                    terms.setdefault(n, name)
    db = Path(db)
    with _lock(db):
        for rec in _read_sidecar_unlocked(db):
            if rec.get("op") == "learn":
                n = norm_term(rec.get("norm") or rec.get("term") or "")
                if n:
                    terms.setdefault(n, str(rec.get("term") or n))
    return terms


def compile_term_pattern(terms: dict[str, str]) -> re.Pattern[str] | None:
    """Compile one case-insensitive boundary regex for all active learned terms."""
    clean = [t for t in terms.values() if t and len(norm_term(t)) >= 2]
    if not clean:
        return None
    ordered = sorted(set(clean), key=len, reverse=True)
    body = "|".join(re.escape(t) for t in ordered)
    return re.compile(rf"(?<![A-Za-z0-9_])(?:{body})(?![A-Za-z0-9_])", re.IGNORECASE)


def scan_learned_terms(
    text: str,
    terms: dict[str, str],
    pattern: re.Pattern[str] | None = None,
) -> list[tuple[str, str]]:
    """Return unique ``(norm, display_term)`` pairs from ``terms`` occurring in ``text``."""
    if not text or not terms:
        return []
    pat = pattern if pattern is not None else compile_term_pattern(terms)
    if pat is None:
        return []
    found: dict[str, str] = {}
    for m in pat.finditer(text):
        n = norm_term(m.group(0))
        if n in terms and n not in found:
            found[n] = terms[n]
    return list(found.items())


def learned_links_for_passages(
    passages: Sequence,
    raw_passages: Sequence[dict],
    terms: dict[str, str],
) -> tuple[list, list[tuple]]:
    """Scan ``raw_passages`` for all active learned ``terms`` and build ``DocTarget(kind='alias')``
    nodes + ``alias_for`` edges ``(passage.id, target.id, 'alias_for', ...)``."""
    if not terms or not passages:
        return [], []
    pat = compile_term_pattern(terms)
    if pat is None:
        return [], []
    targets: dict[str, object] = {}
    edges: list[tuple] = []
    for p, raw in zip(passages, raw_passages):
        text = raw.get("text") or ""
        for norm, display in scan_learned_terms(text, terms, pat):
            t = store.target("alias", display)
            targets.setdefault(t.key, t)
            t = targets[t.key]
            edges.append((
                str(p.id),
                str(t.id),
                ALIAS_REL,
                {"term": display, "norm": norm, "source": "scan"},
            ))
    return list(targets.values()), edges


async def flush(kb) -> dict:
    """Batch-flush pending learned aliases from ``learned_index.jsonl`` into Lance in one commit."""
    db = kb.root
    with _lock(db):
        events = _read_sidecar_unlocked(db)
        if not events:
            return {"flushed_edges": 0, "flushed_terms": 0, "dropped_stale": 0}
        # Deduplicate (norm, passage_id) keeping latest display/source.
        pairs: dict[tuple[str, str], dict] = {}
        for rec in events:
            if rec.get("op") != "learn":
                continue
            n = norm_term(rec.get("norm") or rec.get("term") or "")
            pid = str(rec.get("passage_id") or "")
            if n and pid:
                pairs[(n, pid)] = rec

        if not pairs:
            _sidecar_path(db).unlink(missing_ok=True)
            return {"flushed_edges": 0, "flushed_terms": 0, "dropped_stale": 0}

        all_pids = sorted({pid for _, pid in pairs})
        existing_pids = {str(n["id"]) for n in await kb.get_nodes(all_pids)}
        targets: dict[str, object] = {}
        edges: list[tuple] = []
        dropped = 0
        for (n, pid), rec in pairs.items():
            if pid not in existing_pids:
                dropped += 1
                continue
            display = str(rec.get("term") or n)
            t = store.target("alias", display)
            targets.setdefault(t.key, t)
            t = targets[t.key]
            edges.append((
                pid,
                str(t.id),
                ALIAS_REL,
                {"term": display, "norm": n, "source": rec.get("source", "ask")},
            ))
        if targets or edges:
            await kb.add_data_points(
                [],
                graph_only=True,
                graph_only_points=list(targets.values()),
                custom_edges=edges,
            )
        _sidecar_path(db).unlink(missing_ok=True)
    return {
        "flushed_edges": len(edges),
        "flushed_terms": len(targets),
        "dropped_stale": dropped,
    }


async def prune_learned(
    kb,
    *,
    min_hits: int = 2,
    unused_days: float | None = None,
    dry_run: bool = False,
    common_only: bool = False,
) -> dict:
    """Remove rarely used learned terms (and their ``DocTarget(kind='alias')`` nodes + edges). With
    ``common_only``, remove instead the plain words older versions learned (see `learnable`), however
    often they were used."""
    db = kb.root
    cutoff = (
        datetime.now(timezone.utc) - timedelta(days=unused_days)
        if unused_days is not None
        else None
    )

    alias_nodes: dict[str, dict] = {}
    for r in kb._rows(kb._nodes, "type = 'DocTarget'"):
        props = _flat_row(r)
        if props.get("kind") == "alias":
            n = norm_term(props.get("name") or "")
            if n:
                alias_nodes[n] = {"id": str(r["id"]), "term": props.get("name", n)}

    with _lock(db):
        stats = _read_stats_unlocked(db)
        sidecar = _read_sidecar_unlocked(db)
        all_norms = set(alias_nodes) | {
            norm_term(e.get("norm") or e.get("term") or "")
            for e in sidecar
            if e.get("op") == "learn"
        }
        to_prune: list[str] = []
        for n in sorted(all_norms):
            st = stats.get(n) or {}
            hits = int(st.get("hits", 0))
            low_hits = hits < min_hits
            too_old = False
            if cutoff is not None and st.get("last_used"):
                try:
                    last = datetime.fromisoformat(st["last_used"])
                    if last.tzinfo is None:
                        last = last.replace(tzinfo=timezone.utc)
                    too_old = last < cutoff
                except ValueError:
                    too_old = False
            if common_only:
                disp = str(st.get("term") or (alias_nodes.get(n) or {}).get("term") or n)
                if learnable(disp):
                    continue
                to_prune.append(n)
            elif low_hits or too_old:
                to_prune.append(n)

        if dry_run or not to_prune:
            return {
                "dry_run": dry_run,
                "pruned_terms": to_prune,
                "pruned_count": len(to_prune),
                "kept_count": len(all_norms) - len(to_prune),
            }

        prune_set = set(to_prune)
        node_ids = [alias_nodes[n]["id"] for n in to_prune if n in alias_nodes]
        if node_ids:
            await kb.delete_nodes(node_ids)

        kept_events = [
            e
            for e in sidecar
            if norm_term(e.get("norm") or e.get("term") or "") not in prune_set
        ]
        sp = _sidecar_path(db)
        if kept_events:
            sp.write_text(
                "\n".join(json.dumps(e, ensure_ascii=False) for e in kept_events) + "\n",
                encoding="utf-8",
            )
        else:
            sp.unlink(missing_ok=True)

        for n in to_prune:
            stats.pop(n, None)
        _write_stats_unlocked(db, stats)

    return {
        "dry_run": False,
        "pruned_terms": to_prune,
        "pruned_count": len(to_prune),
        "kept_count": len(all_norms) - len(to_prune),
    }


def catalog_stats(kb) -> dict:
    """Summary of controlled IDs, learned aliases (with search hit counts), entities, and pending sidecar."""
    db = kb.root
    id_targets = 0
    alias_targets = 0
    for r in kb._rows(kb._nodes, "type = 'DocTarget'"):
        k = _flat_row(r).get("kind")
        if k == "id":
            id_targets += 1
        elif k == "alias":
            alias_targets += 1
    with _lock(db):
        stats = _read_stats_unlocked(db)
        pending = len(_read_sidecar_unlocked(db))
    ent_vec_tbl = kb._vectors(store.ENTITIES)
    top_learned = sorted(
        (
            {
                "term": v.get("term", k),
                "norm": k,
                "hits": int(v.get("hits", 0)),
                "last_used": v.get("last_used", ""),
            }
            for k, v in stats.items()
        ),
        key=lambda x: (-x["hits"], x["term"]),
    )
    return {
        "id_prefixes": store.id_prefixes(),
        "embed_entities": store.embed_entities_enabled(),
        "controlled_id_targets": id_targets,
        "flushed_alias_targets": alias_targets,
        "pending_sidecar_events": pending,
        "entities": kb.count_nodes("DocEntity"),
        "entity_vectors": ent_vec_tbl.count_rows() if ent_vec_tbl is not None else 0,
        "summaries": kb.count_nodes("DocSummary"),
        "topics": kb.count_nodes("DocTopic"),
        "learned_terms": top_learned,
    }


# ---------------------------------------------------------------- fast zero-URI-read lookup


async def lookup(
    kb,
    query: str,
    *,
    limit: int = 20,
    record_hit: bool = True,
    entity_vector_limit: int = 8,
    entity_max_distance: float = 0.45,
) -> dict:
    """Fast local catalog lookup with ZERO upstream URI reads.

    Matches controlled IDs, learned aliases (flushed + pending sidecar), engineering ``DocEntity``
    nodes (exact/substring + optional ``DocEntity_name`` vector search), and ``DocSummary`` nodes,
    returning ranked ``DocPassage`` pointers.
    """
    q_norm = norm_term(query)
    if not q_norm:
        return {"query": query, "hits": [], "matched_learned": []}

    # passage_id -> best hit record
    by_pid: dict[str, dict] = {}
    matched_learned: set[str] = set()

    def add_candidate(
        pid: str,
        *,
        source: str,
        matched_term: str,
        priority: float,
        entity_kind: str = "",
        description: str = "",
    ) -> None:
        prev = by_pid.get(pid)
        if prev is None or priority > prev["_priority"]:
            by_pid[pid] = {
                "id": pid,
                "match_source": source,
                "matched_term": matched_term,
                "entity_kind": entity_kind,
                "description": description,
                "_priority": priority,
            }

    # 1. Controlled IDs mentioned in the query (exact, highest priority)
    id_hits = identifiers.mentions(query)
    if id_hits:
        tids = [str(store.target("id", m["target"]).id) for m in id_hits]
        id_name = {str(store.target("id", m["target"]).id): m["target"] for m in id_hits}
        for src, dst, _, _ in kb.edges(rels=["links_to"], dst=tids, src_type="DocPassage"):
            add_candidate(
                str(src),
                source="controlled_id",
                matched_term=id_name.get(str(dst), ""),
                priority=100.0,
            )

    # 2. Learned aliases (flushed DocTarget(kind='alias') + unflushed sidecar)
    terms = active_terms(kb.root, kb)
    matched_norms: list[str] = []
    for n, display in terms.items():
        if n == q_norm or whole_words(n, q_norm) or whole_words(q_norm, n):
            matched_norms.append(n)
    if matched_norms:
        matched_learned.update(matched_norms)
        alias_tids = [str(store.target("alias", terms[n]).id) for n in matched_norms]
        alias_name = {str(store.target("alias", terms[n]).id): terms[n] for n in matched_norms}
        for src, dst, _, _ in kb.edges(rels=[ALIAS_REL], dst=alias_tids, src_type="DocPassage"):
            term_disp = alias_name.get(str(dst), "")
            exact = norm_term(term_disp) == q_norm
            add_candidate(
                str(src),
                source="learned_alias",
                matched_term=term_disp,
                priority=95.0 if exact else 85.0,
            )
        # Also include pending sidecar links not yet flushed to Lance
        with _lock(kb.root):
            for rec in _read_sidecar_unlocked(kb.root):
                if rec.get("op") != "learn":
                    continue
                rn = norm_term(rec.get("norm") or rec.get("term") or "")
                if rn in matched_learned:
                    pid = str(rec.get("passage_id") or "")
                    if pid:
                        add_candidate(
                            pid,
                            source="learned_alias",
                            matched_term=str(rec.get("term") or rn),
                            priority=95.0 if rn == q_norm else 85.0,
                        )
        if record_hit:
            record_hits(kb.root, matched_norms)

    # 3. Engineering DocEntity nodes (exact/substring match + optional DocEntity_name vector search)
    matched_ent_ids: dict[str, tuple[float, dict]] = {}
    for r in kb._rows(kb._nodes, "type = 'DocEntity'"):
        props = _flat_row(r)
        ename = norm_term(props.get("name") or "")
        edesc = norm_term(props.get("description") or "")
        if not ename:
            continue
        if ename == q_norm:
            matched_ent_ids[str(r["id"])] = (80.0, props)
        elif whole_words(q_norm, ename) or whole_words(ename, q_norm):
            matched_ent_ids[str(r["id"])] = (70.0, props)
        elif len(q_norm) >= 3 and q_norm in edesc:
            matched_ent_ids.setdefault(str(r["id"]), (55.0, props))

    if await kb.has_collection(store.ENTITIES):
        vec_hits = await kb.search(store.ENTITIES, query_text=query, limit=entity_vector_limit)
        close = [h for h in vec_hits if h.score <= entity_max_distance]
        if close:
            ent_nodes = {
                str(n["id"]): store.node_props(n)
                for n in await kb.get_nodes([h.id for h in close])
            }
            for h in close:
                props = ent_nodes.get(str(h.id))
                if props is None:
                    continue
                score_prio = max(40.0, 75.0 * (1.0 - float(h.score)))
                prev = matched_ent_ids.get(str(h.id))
                if prev is None or score_prio > prev[0]:
                    matched_ent_ids[str(h.id)] = (score_prio, props)

    if matched_ent_ids:
        for src, dst, _, _ in kb.edges(
            rels=["mentions"], dst=list(matched_ent_ids), src_type="DocPassage"
        ):
            prio, props = matched_ent_ids[str(dst)]
            add_candidate(
                str(src),
                source="entity",
                matched_term=str(props.get("name") or ""),
                priority=prio,
                entity_kind=str(props.get("kind") or ""),
                description=str(props.get("description") or ""),
            )

    if not by_pid:
        return {"query": query, "hits": [], "matched_learned": sorted(matched_learned)}

    # Resolve passage node metadata locally (zero URI reads)
    nodes = {
        str(n["id"]): store.node_props(n)
        for n in await kb.get_nodes(list(by_pid))
    }
    ranked = sorted(
        (rec for pid, rec in by_pid.items() if pid in nodes),
        key=lambda r: (-r["_priority"], r["id"]),
    )[:limit]

    hits = []
    for rank, rec in enumerate(ranked, 1):
        n = nodes[rec["id"]]
        hits.append({
            "rank": rank,
            "id": rec["id"],
            "uri": n.get("name", ""),
            "path": n.get("path", ""),
            "offset": n.get("offset", 0),
            "length": n.get("length", 0),
            "line": n.get("line", 0),
            "end_line": n.get("end_line", 0),
            "sha256": n.get("sha256", ""),
            "section_offset": n.get("section_offset", 0),
            "section_length": n.get("section_length", 0),
            "extractor": n.get("extractor", ""),
            "doc_sha256": n.get("doc_sha256", ""),
            "match_source": rec["match_source"],
            "matched_term": rec["matched_term"],
            "entity_kind": rec["entity_kind"],
            "description": rec["description"],
            "score": round(rec["_priority"], 2),
        })
    return {"query": query, "hits": hits, "matched_learned": sorted(matched_learned)}


# ---------------------------------------------------------------- upgrade-enrichment


async def upgrade_enrichment(
    db: Path,
    *,
    api_base: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
    enrich_words: int = 900,
    enrich_concurrency: int = 2,
    json_mode: bool = True,
    embed_entities: bool | None = None,
    force: bool = False,
    limit: int = 0,
    dry_run: bool = False,
) -> dict:
    """Re-read existing indexed documents as if for the first time, upgrading them to
    engineering-native ``enrich/3`` entities/summaries/topics while also re-scanning controlled IDs
    and all active learned terms."""
    import time

    t0 = time.time()
    store.configure(db)
    sources.enable_disk_cache(db)
    sources.begin_query()
    kb = store.kb_()

    do_embed_entities = store.embed_entities_enabled() if embed_entities is None else bool(embed_entities)
    DocFile, DocSection, DocPassage, DocEntity, DocSummary, DocTopic, DocGap, *_ = store.models()

    raw_files, _ = await kb.get_filtered_graph_data([{"type": ["DocFile"]}], include_edges=False)
    files = [store.node_props({"id": nid, **props}) for nid, props in raw_files]
    todo_files = [
        f
        for f in sorted(files, key=lambda x: x.get("name", ""))
        if force or not str(f.get("enriched_by", "")).startswith(f"{en.ENRICH_SCHEMA_VERSION}:")
    ]
    if limit:
        todo_files = todo_files[:limit]

    summary = {
        "schema_version": en.ENRICH_SCHEMA_VERSION,
        "embed_entities": do_embed_entities,
        "docs_total": len(files),
        "docs_selected": len(todo_files),
        "docs_upgraded": 0,
        "docs_unavailable": 0,
        "entities": 0,
        "summaries": 0,
        "relations": 0,
        "id_links": 0,
        "learned_links": 0,
        "seconds": 0.0,
    }
    if dry_run or not todo_files:
        summary["seconds"] = round(time.time() - t0, 2)
        return summary

    enricher = en.Enricher(
        api_base,
        api_key,
        model,
        enrich_concurrency,
        en.Budget(),
        json_mode=json_mode,
    )
    terms = active_terms(kb.root, kb)
    term_pat = compile_term_pattern(terms)
    sec_of = {str(p): str(s) for p, s, _, _ in kb.edges(rels=["section"])}

    try:
        for fdict in todo_files:
            uri = fdict["name"]
            passages = sorted(
                await store.nodes_of(kb, "DocPassage", [uri]),
                key=lambda x: x["offset"],
            )
            sections = {
                str(s["id"]): s for s in await store.nodes_of(kb, "DocSection", [uri])
            }
            if not passages:
                continue

            raw_passages: list[dict] = []
            valid_passages: list[dict] = []
            unavailable = False
            for p in passages:
                title = fdict.get("title") or p["path"].split(" › ")[0]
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
                valid_passages.append(p)
                raw_passages.append({"text": text, "offset": p["offset"], "length": p["length"]})

            if not valid_passages:
                if unavailable:
                    summary["docs_unavailable"] += 1
                continue

            # Delete previous enrichment artifacts (DocEntity, DocSummary, DocGap) for this URI
            old_ents = [n["id"] for n in await store.nodes_of(kb, "DocEntity", [uri])]
            old_sums = [n["id"] for n in await store.nodes_of(kb, "DocSummary", [uri])]
            old_gaps = [n["id"] for n in await store.nodes_of(kb, "DocGap", [uri])]
            # Also find entities stored with doc_uri == uri (DocEntity.name is entity name, not uri)
            for r in kb._rows(kb._nodes, "type = 'DocEntity'"):
                if _flat_row(r).get("doc_uri") == uri:
                    old_ents.append(str(r["id"]))
            old_ents = list(dict.fromkeys(old_ents))
            delete_ids = list(dict.fromkeys(old_ents + old_sums + old_gaps))

            paths = [p["path"] for p in valid_passages]
            wanted = set(range(len(valid_passages)))
            groups = list(en.groups(paths, raw_passages, enrich_words, wanted))
            results = await asyncio.gather(
                *(enricher.group(fdict.get("title", uri), g, raw_passages) for g in groups)
            )

            f_node = DocFile(
                id=str(fdict["id"]),
                name=uri,
                key=fdict["key"],
                title=fdict.get("title", ""),
                sha256=fdict.get("sha256", ""),
                size=int(fdict.get("size", 0)),
                mtime=float(fdict.get("mtime", 0.0)),
                url=fdict.get("url", ""),
                enriched_by=enricher.version,
            )

            embed_points: list = []
            graph_points: list = [f_node]
            custom_edges: list[tuple] = []
            ents: dict[str, object] = {}
            topics: list[str] = []

            def make_section_dp(sec_id: str):
                sd = sections[sec_id]
                return DocSection(
                    id=sec_id,
                    name=sd["name"],
                    key=sd["key"],
                    path=sd["path"],
                    level=int(sd.get("level", 1)),
                    offset=int(sd.get("offset", 0)),
                    length=int(sd.get("length", 0)),
                    line=int(sd.get("line", 1)),
                    doc=f_node,
                )

            def get_entity(name: str, kind: str = "other", description: str = ""):
                k = en.norm(name)
                if k not in ents:
                    ents[k] = DocEntity(
                        name=name,
                        key=store.key("entity", uri, k),
                        kind=kind,
                        description=description,
                        doc_uri=uri,
                    )
                    summary["entities"] += 1
                elif description and not ents[k].description:
                    ents[k].description = description
                return ents[k]

            for g, (rec, reason) in zip(groups, results):
                if rec is None:
                    for path, part, idx in g:
                        sid = sec_of.get(str(valid_passages[idx[0]]["id"]))
                        if sid and sid in sections:
                            sec_dp = make_section_dp(sid)
                            graph_points.append(
                                DocGap(
                                    name=uri,
                                    key=store.key("gap", uri, sec_dp.key, part, "enrich"),
                                    kind="enrich",
                                    reason=reason or "",
                                    path=path,
                                    part=part,
                                    section=sec_dp,
                                )
                            )
                    continue
                where = {(path, part): idx for path, part, idx in g}
                for sm in rec["summaries"]:
                    idx = where.get((sm["path"], sm["part"]))
                    if idx:
                        sid = sec_of.get(str(valid_passages[idx[0]]["id"]))
                        if sid and sid in sections:
                            sec_dp = make_section_dp(sid)
                            embed_points.append(
                                DocSummary(
                                    name=uri,
                                    key=store.key("summary", uri, sec_dp.key, sm["part"]),
                                    text=sm["text"],
                                    part=sm["part"],
                                    section=sec_dp,
                                )
                            )
                            summary["summaries"] += 1
                for e in rec["entities"]:
                    ent = get_entity(e["name"], e["type"], e["description"])
                    for i in e["passages"]:
                        custom_edges.append((str(valid_passages[i]["id"]), str(ent.id), "mentions", {}))
                for r in rec["relations"]:
                    s_, t_ = get_entity(r["source"]), get_entity(r["target"])
                    props = {"edge_text": f"{s_.name} {r['relation'].replace('_', ' ')} {t_.name}"}
                    if r["passages"]:
                        props["passage_key"] = valid_passages[r["passages"][0]]["key"]
                    custom_edges.append((str(s_.id), str(t_.id), r["relation"], props))
                    summary["relations"] += 1
                topics.extend(rec["topics"])

            if topics:
                seen_t: dict[str, str] = {}
                for t in topics:
                    seen_t.setdefault(en.norm(t), t)
                topic_dps = [DocTopic(name=t, key=store.key("topic", k)) for k, t in seen_t.items()]
                embed_points.extend(topic_dps)
                for td in topic_dps:
                    custom_edges.append((str(f_node.id), str(td.id), "topics", {}))

            if do_embed_entities:
                embed_points.extend(ents.values())
            else:
                graph_points.extend(ents.values())

            # Re-scan controlled IDs and active learned terms in every re-examined passage
            target_nodes: dict[str, object] = {}
            for p, raw in zip(valid_passages, raw_passages):
                text = raw["text"]
                for m in identifiers.mentions(text):
                    t = store.target("id", m["target"])
                    target_nodes.setdefault(t.key, t)
                    t = target_nodes[t.key]
                    custom_edges.append((
                        str(p["id"]),
                        str(t.id),
                        "links_to",
                        {"anchor": m["anchor"], "edge_text": f"{m['anchor']} -> {m['target']}"},
                    ))
                    summary["id_links"] += 1
                for norm, display in scan_learned_terms(text, terms, term_pat):
                    t = store.target("alias", display)
                    target_nodes.setdefault(t.key, t)
                    t = target_nodes[t.key]
                    custom_edges.append((
                        str(p["id"]),
                        str(t.id),
                        ALIAS_REL,
                        {"term": display, "norm": norm, "source": "upgrade"},
                    ))
                    summary["learned_links"] += 1
            graph_points.extend(target_nodes.values())

            with kb.writing():
                if delete_ids:
                    await kb.delete_nodes(delete_ids)
                if old_ents and await kb.has_collection(store.ENTITIES):
                    await kb.delete_data_points(store.ENTITIES, old_ents)
                if old_sums and await kb.has_collection("DocSummary_text"):
                    await kb.delete_data_points("DocSummary_text", old_sums)
                await kb.add_data_points(
                    embed_points,
                    graph_only=not embed_points,
                    graph_only_points=graph_points,
                    custom_edges=custom_edges or None,
                )
            summary["docs_upgraded"] += 1
    finally:
        await enricher.close() if hasattr(enricher, 'close') else await enricher.client.close()

    summary["enrich_usage"] = enricher.budget.as_dict()
    summary["seconds"] = round(time.time() - t0, 2)
    return summary


# ---------------------------------------------------------------- CLI


def catalog_main(argv=None) -> None:
    """CLI entry point for ``docmem catalog``."""
    ap = argparse.ArgumentParser(
        prog="docmem catalog",
        description="Fast zero-URI-read catalog lookup and demand-driven learned index management.",
    )
    sub = ap.add_subparsers(dest="action", required=True)

    p_lookup = sub.add_parser("lookup", help="search controlled IDs, learned aliases, and entities locally")
    p_lookup.add_argument("--db", type=Path, required=True)
    p_lookup.add_argument("query")
    p_lookup.add_argument("-k", "--limit", type=int, default=20)
    p_lookup.add_argument("--no-learn", action="store_true", help="do not increment search hit counters")

    p_pin = sub.add_parser("pin", help="pin a verified term -> passage_id alias into the learned index")
    p_pin.add_argument("--db", type=Path, required=True)
    p_pin.add_argument("term")
    p_pin.add_argument("passage_ids", nargs="+")

    p_flush = sub.add_parser("flush", help="batch-flush pending learned aliases into Lance")
    p_flush.add_argument("--db", type=Path, required=True)

    p_stats = sub.add_parser("stats", help="show catalog counts and learned-term hit counts")
    p_stats.add_argument("--db", type=Path, required=True)

    p_prune = sub.add_parser("prune", help="remove rarely used learned terms")
    p_prune.add_argument("--db", type=Path, required=True)
    p_prune.add_argument("--min-hits", type=int, default=2, help="prune terms with fewer than N hits (default: 2)")
    p_prune.add_argument("--unused-days", type=float, default=None, help="also prune terms unused for N days")
    p_prune.add_argument("--common", action="store_true",
                         help="prune only plain single words (e.g. \"card\") that older versions learned")
    p_prune.add_argument("--dry-run", action="store_true", help="show what would be pruned without modifying")

    a = ap.parse_args(argv)
    store.configure(a.db)
    kb = store.kb_()

    if a.action == "lookup":
        res = asyncio.run(lookup(kb, a.query, limit=a.limit, record_hit=not a.no_learn))
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif a.action == "pin":
        n = record_learned(kb.root, a.term, a.passage_ids, source="pin")
        print(json.dumps({"pinned": n, "term": a.term}, ensure_ascii=False, indent=2))
    elif a.action == "flush":
        res = asyncio.run(flush(kb))
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif a.action == "stats":
        print(json.dumps(catalog_stats(kb), ensure_ascii=False, indent=2))
    elif a.action == "prune":
        res = asyncio.run(
            prune_learned(kb, min_hits=a.min_hits, unused_days=a.unused_days, dry_run=a.dry_run,
                          common_only=a.common)
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))


def upgrade_enrichment_main(argv=None) -> None:
    """CLI entry point for ``docmem upgrade-enrichment``."""
    ap = argparse.ArgumentParser(
        prog="docmem upgrade-enrichment",
        description="Re-read existing documents and upgrade them to engineering-native enrich/3.",
    )
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--api-base", default=None, help="OpenAI-compatible base URL (or DOCMEM_API_BASE)")
    ap.add_argument("--api-key", default=None, help="API key (or DOCMEM_API_KEY)")
    ap.add_argument("--model", default=None, help="chat model (or DOCMEM_MODEL)")
    ap.add_argument("--enrich-words", type=int, default=900)
    ap.add_argument("--enrich-concurrency", type=int, default=2)
    ap.add_argument("--no-json-mode", action="store_true")
    ap.add_argument(
        "--no-embed-entities",
        action="store_true",
        help="keep DocEntity nodes graph-only (overrides docmem.json embed_entities)",
    )
    ap.add_argument("--force", action="store_true", help="re-enrich even documents already on enrich/3")
    ap.add_argument("--limit", type=int, default=0, help="upgrade at most N documents (0 = all)")
    ap.add_argument("--dry-run", action="store_true", help="report how many documents would be upgraded")
    a = ap.parse_args(argv)
    embed_opt = False if a.no_embed_entities else None
    res = asyncio.run(
        upgrade_enrichment(
            a.db,
            api_base=a.api_base or os.environ.get("DOCMEM_API_BASE"),
            api_key=a.api_key or os.environ.get("DOCMEM_API_KEY"),
            model=a.model or os.environ.get("DOCMEM_MODEL"),
            enrich_words=a.enrich_words,
            enrich_concurrency=a.enrich_concurrency,
            json_mode=not a.no_json_mode,
            embed_entities=embed_opt,
            force=a.force,
            limit=a.limit,
            dry_run=a.dry_run,
        )
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
