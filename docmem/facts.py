"""Scoped working sets (`docmem scope`) and verified modeling fact generation (`docmem next-fact`).

Designed for large multi-project corporate KBs where a modeling agent (e.g. Haiku / GPT authoring
`rsysdsl` Rust SysML v2 models) needs clean, project-scoped, provenance-verified engineering facts
one at a time without wading through unrelated programs or builds.

Key design guarantees:
- **Zero passage text in Lance:** scope manifests and fact cursors store only document URIs,
  structured engineering claims, and verified byte-range provenance pointers under `<db>/.sessions/`.
- **Deterministic quote & number verification:** every LLM-extracted fact MUST carry a verbatim
  `evidence_quote` from a `[status: ok]` passage; facts whose quote or numeric value does not appear
  in the verified passage are rejected and logged to `DOCMEM_TRACE` before ever being emitted.
- **Model-agnostic:** works with local Gemma 4 (`--llm gemma-gpu` / `gemma-cpu`) or any corporate
  OpenAI/Anthropic-compatible gateway (`DOCMEM_API_BASE`, `DOCMEM_MODEL`, `DOCMEM_AUTH=token-cmd`).
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import time
from typing import Any

from filelock import FileLock

from . import ontology, sources, store, trace_log

FACT_KINDS = ("part", "attribute", "connection", "requirement", "state")

_WS_RE = re.compile(r"\s+")
_NUM_RE = re.compile(r"(?<![A-Za-z0-9_])-?\d+(?:\.\d+)?(?![A-Za-z0-9_])")
_COMMA_NUM_RE = re.compile(r"(?<=\d),(?=\d)")
_WORD_RE = re.compile(r"\b[a-z]+\b")
_MEASUREMENT_RE = re.compile(
    r"(?<![A-Za-z0-9_])(\d+(?:,\d{3})*(?:\.\d+)?)\s*"
    r"(?:kg|g|lb|lbs|N|kN|MN|lbf|m|cm|mm|km|ft|in|nmi|s|ms|us|µs|microseconds|seconds|hours|V|mV|A|Ah|W|kW|psi|bar|Hz|kHz|MHz|bits|words|%)\b",
    re.IGNORECASE,
)
_NUMBER_WORDS: dict[str, int] = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
    "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90, "hundred": 100,
}

EXTRACT_SYSTEM = (
    "You extract atomic systems-engineering facts from ONE verified document passage/window for SysML v2 modeling.\n"
    "Return ONLY raw JSON (no markdown fences): {\"facts\": [ ... ]}.\n"
    "Each item in \"facts\" MUST have:\n"
    "  - \"kind\": one of \"part\", \"attribute\", \"connection\", \"requirement\", \"state\"\n"
    "  - \"subject\": component, subsystem, or mission name\n"
    "  - \"scope_tag\": specific mission/variant/build if the text narrows it, else \"common\"\n"
    "  - \"claim\": one concise factual engineering sentence\n"
    "  - \"fields\": object with only explicitly stated structured fields (e.g. name, parent, value, unit, "
    "from, to, interface, id, constraint, on_event, to_state); omit anything not stated\n"
    "  - \"evidence_quote\": an EXACT verbatim substring (15-160 chars) copied from the text proving the claim.\n"
    "Rules:\n"
    "- NEVER invent numbers, units, IDs, or interfaces not explicitly in the text.\n"
    "- Decompose compound sentences and EVERY bullet or specification line: emit one fact per sentence or "
    "bullet that states a component, physical parameter, interface, state transition, or requirement.\n"
    "- Skip historical trivia, dates, or biography.\n"
    "- If the text has no concrete engineering facts, return {\"facts\": []}."
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _safe_name(name: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9_.\-]", "_", str(name or "default").strip())
    return clean or "default"


def _sessions_dir(db: Path) -> Path:
    d = Path(db) / ".sessions"
    d.mkdir(parents=True, exist_ok=True)
    return d


def scope_path(db: Path, name: str) -> Path:
    return _sessions_dir(db) / f"{_safe_name(name)}.scope.json"


def facts_path(db: Path, name: str) -> Path:
    return _sessions_dir(db) / f"{_safe_name(name)}.facts.json"


def _write_private_json(path: Path, payload: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(path)


def load_scope(db: Path, name: str) -> dict:
    p = scope_path(db, name)
    if not p.exists():
        raise SystemExit(
            f"docmem: unknown scope {name!r} in {db} (create one with `docmem scope --db {db} save {name} ...`)"
        )
    return json.loads(p.read_text(encoding="utf-8"))


def load_scope_uris(db: Path, name: str) -> set[str]:
    """Return the set of allowed document URIs for a named scope."""
    data = load_scope(db, name)
    return {str(d["uri"]) for d in data.get("documents", []) if d.get("uri")}


# ---------------------------------------------------------------- scope builder (zero LLM, zero URI reads)


async def build_scope(
    kb,
    *,
    titles: list[str] = (),
    uris: list[str] = (),
    uri_prefixes: list[str] = (),
    concepts: list[str] = (),
    topics: list[str] = (),
    exclude_titles: list[str] = (),
    exclude_uris: list[str] = (),
    follow_links: bool = False,
    max_hops: int = 1,
) -> dict:
    """Select a focused subset of indexed DocFiles deterministically (zero LLM, zero URI reads)."""
    all_docs = await ontology.nodes_of_type(kb, "DocFile")
    by_id = {str(d["id"]): d for d in all_docs}
    selected: dict[str, str] = {}  # doc_id -> basis

    def add(did: str, basis: str) -> None:
        if did in by_id and did not in selected:
            selected[did] = basis

    for u in uris:
        for did, d in by_id.items():
            if str(d.get("name") or "") == u:
                add(did, "uri")

    for pref in uri_prefixes:
        for did, d in by_id.items():
            if str(d.get("name") or "").startswith(pref):
                add(did, f"uri_prefix:{pref}")

    for t in titles:
        tl = t.casefold()
        for did, d in by_id.items():
            if tl in str(d.get("title") or "").casefold():
                add(did, f"title:{t}")

    if concepts:
        c_nodes = [
            n for n in await ontology.nodes_of_type(kb, "DocConcept") if ontology._is_skos_concept(n)
        ]
        c_terms = [c.casefold() for c in concepts]
        roots = [
            str(n["id"])
            for n in c_nodes
            if any(ct in str(n.get("name") or "").casefold() for ct in c_terms)
        ]
        if roots:
            cids = list(ontology.narrower_descendants(kb, roots))
            for cid, fids in (await ontology.docs_with_concepts(kb, cids)).items():
                for fid in fids:
                    add(fid, "concept")
            sec_map = await ontology.sections_with_concepts(kb, cids)
            sids = sorted({s for ss in sec_map.values() for s in ss})
            if sids:
                for _, fid, _, _ in kb.edges(rels=["doc"], src=sids):
                    add(str(fid), "concept")

    if topics:
        t_terms = [t.casefold() for t in topics]
        for did, d in by_id.items():
            if any(tt in str(d.get("title") or "").casefold() for tt in t_terms):
                add(did, "topic")
        kw_dir = kb.root / "system"
        if kw_dir.exists():
            from .keywords import KeywordIndex

            kw = KeywordIndex(kb.root, create=False)
            pids = sorted({pid for term in topics for pid, _ in kw.search(term, k=50)})
            if pids:
                doc_of_p = await ontology.docs_of_passages(kb, pids)
                for fid in doc_of_p.values():
                    add(fid, "topic_kw")

    # Optional outgoing link expansion up to max_hops
    if follow_links and max_hops > 0 and selected:
        all_doc_edges = kb.edges(rels=["doc"])
        sec_to_doc = {str(s): str(f) for s, f, _, _ in all_doc_edges}
        p_to_sec = {str(p): str(s) for p, s, _, _ in kb.edges(rels=["section"], src_type="DocPassage")}
        target_docs: dict[str, set[str]] = {}
        for fid, tid, _, _ in kb.edges(rels=["is_target"]):
            target_docs.setdefault(str(tid), set()).add(str(fid))
        adj: dict[str, set[str]] = {}
        for src, tid, _, _ in kb.edges(rels=["links_to"]):
            s_str = str(src)
            owner = sec_to_doc.get(p_to_sec.get(s_str, ""), s_str)
            if owner in by_id:
                adj.setdefault(owner, set()).update(target_docs.get(str(tid), ()))
        frontier = set(selected)
        for hop in range(1, max_hops + 1):
            nxt: set[str] = set()
            for did in frontier:
                for peer in adj.get(did, ()):
                    if peer not in selected and peer in by_id:
                        selected[peer] = f"link_hop_{hop}"
                        nxt.add(peer)
            frontier = nxt
            if not frontier:
                break

    # Apply explicit exclusions (e.g. exclude unrelated missions/variants)
    ex_titles = [t.casefold() for t in exclude_titles]
    ex_uris = set(exclude_uris)
    kept: list[dict] = []
    for did, basis in selected.items():
        d = by_id[did]
        uri = str(d.get("name") or "")
        title = str(d.get("title") or "")
        if uri in ex_uris:
            continue
        if any(et in title.casefold() for et in ex_titles):
            continue
        kept.append({"doc_id": did, "uri": uri, "title": title, "basis": basis})
    kept.sort(key=lambda x: (x["title"].casefold(), x["uri"]))

    # Count sections & passages in the scope
    kept_ids = [d["doc_id"] for d in kept]
    sec_count = len(kb.edges(rels=["doc"], dst=kept_ids)) if kept_ids else 0
    return {
        "created_at": _now_iso(),
        "document_count": len(kept),
        "section_count": sec_count,
        "documents": kept,
    }


# ---------------------------------------------------------------- deterministic quote & number guard


def _norm_ws(text: str) -> str:
    return _WS_RE.sub(" ", text).strip().casefold()


def verify_quote_in_text(quote: str, text: str) -> bool:
    """True when ``quote`` (whitespace-normalized, case-insensitive) occurs verbatim in ``text``."""
    nq = _norm_ws(quote)
    if len(nq) < 8:
        return False
    return nq in _norm_ws(text)


def _extract_numeric_tokens(obj: Any) -> list[str]:
    nums: list[str] = []
    if isinstance(obj, bool) or obj is None:
        return nums
    if isinstance(obj, (int, float)):
        s = f"{obj:g}"
        nums.append(s)
        return nums
    if isinstance(obj, str):
        cleaned = _COMMA_NUM_RE.sub("", obj)
        nums.extend(_NUM_RE.findall(cleaned))
        return nums
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("id", "scope_tag"):
                continue
            nums.extend(_extract_numeric_tokens(v))
    elif isinstance(obj, list):
        for item in obj:
            nums.extend(_extract_numeric_tokens(item))
    return nums


# Fields that name things rather than measure them: digits there are designators ("Model 40",
# "P-7", "SN-1042"), which the enclosing document/section title may establish without the passage
# repeating them.
_NAME_FIELDS = frozenset({"name", "parent", "from", "to", "interface", "on_event", "to_state", "component", "part"})


def verify_numbers_in_text(fields: dict, text: str, context: str = "") -> tuple[bool, str | None]:
    """Ensure any numeric value claimed in ``fields`` appears in ``text`` (or matches a scaled SI form
    or spelled-out English number word such as ``one``, ``two``, ``five``). Numbers inside name-like
    fields (``_NAME_FIELDS``) are also accepted when they occur in ``context`` (document title and
    section path)."""
    if not isinstance(fields, dict):
        return True, None
    if context:
        ctx_nums = set(_NUM_RE.findall(_COMMA_NUM_RE.sub("", context)))
        name_nums = set(_extract_numeric_tokens({k: v for k, v in fields.items() if k in _NAME_FIELDS}))
        fields = {k: v for k, v in fields.items() if k not in _NAME_FIELDS}
        unresolved = sorted(n for n in name_nums if n not in ctx_nums)
        if unresolved:
            fields["__names__"] = unresolved
    norm_text = _COMMA_NUM_RE.sub("", text)
    text_nums = set(_NUM_RE.findall(norm_text))
    for w in _WORD_RE.findall(text.casefold()):
        if w in _NUMBER_WORDS:
            text_nums.add(str(_NUMBER_WORDS[w]))
    text_floats: list[float] = []
    for tn in text_nums:
        try:
            text_floats.append(float(tn))
        except ValueError:
            pass
    for tok in _extract_numeric_tokens(fields):
        if tok in text_nums:
            continue
        try:
            val = float(tok)
        except ValueError:
            continue
        # Allow exact decimal or standard metric scaling (e.g. 0.0001 s <-> 100 us, 0.5 ms <-> 0.0005 s)
        matched = False
        for tf in text_floats:
            if tf == val:
                matched = True
                break
            if val != 0.0 and tf != 0.0:
                ratio = abs(tf / val)
                for scale in (1.0, 1e3, 1e6, 1e9, 1e-3, 1e-6, 1e-9):
                    if abs(ratio - scale) / scale < 1e-6:
                        matched = True
                        break
            if matched:
                break
        if not matched:
            return False, tok
    return True, None


def _parse_json_response(raw: str) -> dict:
    txt = raw.strip()
    if txt.startswith("```"):
        txt = re.sub(r"^```(?:json)?\s*", "", txt)
        txt = re.sub(r"\s*```$", "", txt)
    start = txt.find("{")
    end = txt.rfind("}")
    if start >= 0 and end > start:
        try:
            data = json.loads(txt[start : end + 1])
            if isinstance(data, dict):
                return data
        except json.JSONDecodeError:
            pass
    # Salvage every complete fact object. Small models (e.g. Gemma 4 E2B) often emit one
    # `{"facts": [...]}` wrapper per fact, bare fact objects followed by stray `]}`, or hit
    # max_tokens mid-array; keeping only the first object silently dropped most verified facts.
    facts_out = _salvage_fact_objects(txt)
    if facts_out:
        return {"facts": facts_out}
    data = json.loads(txt[start : end + 1] if start >= 0 and end > start else txt)
    return data if isinstance(data, dict) else {"facts": []}


def _salvage_fact_objects(txt: str) -> list[dict]:
    """Collect every complete fact-like JSON object in ``txt`` (in order), unwrapping
    ``{"facts": [...]}`` wrappers and skipping truncated or malformed fragments."""
    dec = json.JSONDecoder()
    out: list[dict] = []
    pos = 0
    while True:
        i = txt.find("{", pos)
        if i < 0:
            break
        try:
            obj, nxt = dec.raw_decode(txt, i)
        except json.JSONDecodeError:
            pos = i + 1  # descend into a truncated wrapper to reach its complete inner objects
            continue
        pos = nxt
        if isinstance(obj, dict) and isinstance(obj.get("facts"), list):
            out.extend(f for f in obj["facts"] if isinstance(f, dict))
        elif isinstance(obj, dict) and "kind" in obj:
            out.append(obj)
    return out


def _group_passage_windows(passages: list[dict], max_window_chars: int = 1200) -> list[list[dict]]:
    """Group passages into compact windows (<= ``max_window_chars``) so small models keep high recall."""
    windows: list[list[dict]] = []
    cur: list[dict] = []
    cur_len = 0
    for p in passages:
        txt = (p.get("text") or "").strip()
        if not txt:
            continue
        if cur and cur_len + len(txt) + 2 > max_window_chars:
            windows.append(cur)
            cur = [p]
            cur_len = len(txt)
        else:
            cur.append(p)
            cur_len += len(txt) + (2 if len(cur) > 1 else 0)
    if cur:
        windows.append(cur)
    return windows


def _variant_pattern(name: str) -> re.Pattern:
    """A variant name as a whole word: ``P40`` must not match inside ``P40.5`` or ``P400``."""
    return re.compile(r"(?<![A-Za-z0-9])" + re.escape(name.strip()) + r"(?![A-Za-z0-9]|\.\d)", re.IGNORECASE)


def variant_tag(variants, *, section_path: str = "", doc_title: str = "", uri: str = "") -> str | None:
    """The variant a section belongs to, read from the document structure alone: the section path (most
    specific), then the document title, then the file's parent folder (``variant_b/config.yaml``). A level
    naming exactly one variant decides; a level naming several (a comparison) or none passes to the next.
    None when no level names exactly one."""
    names = [v for v in (variants or []) if v and v.strip()]
    if not names:
        return None
    folder = ""
    if uri.startswith("file://"):
        parts = uri.rstrip("/").split("/")
        folder = parts[-2] if len(parts) >= 2 else ""
    for text in (section_path, doc_title, folder):
        if not text:
            continue
        hits = {v for v in names if _variant_pattern(v).search(text)}
        # a longer name that contains a shorter one ("P40 HD" vs "P40") counts once, as the longer
        hits = {v for v in hits if not any(o != v and v.lower() in o.lower() for o in hits)}
        if len(hits) == 1:
            return hits.pop()
        if len(hits) > 1:
            return None
    return None


def apply_variant_tags(facts: list[dict], variants) -> None:
    """Set ``scope_tag`` from the document structure where it names one variant (``scope_tag_basis`` =
    ``structure``); otherwise keep the extractor's tag (``model``)."""
    for f in facts:
        prov = f.get("provenance") or {}
        tag = variant_tag(variants, section_path=prov.get("section_path", ""), doc_title=prov.get("doc_title", ""),
                          uri=prov.get("uri", ""))
        if tag:
            f["scope_tag"], f["scope_tag_basis"] = tag, "structure"
        else:
            f.setdefault("scope_tag_basis", "model")


def _verify_raw_items(
    items: list,
    *,
    doc_title: str,
    section_path: str,
    passages: list[dict],
    combined: str,
) -> tuple[list[dict], list[dict]]:
    verified: list[dict] = []
    rejected: list[dict] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind") or "").strip().lower()
        if kind not in FACT_KINDS:
            rejected.append({"reason": f"invalid_kind:{kind}", "item": item})
            continue
        subject = str(item.get("subject") or "").strip()
        claim = str(item.get("claim") or "").strip()
        quote = str(item.get("evidence_quote") or "").strip()
        fields = item.get("fields") if isinstance(item.get("fields"), dict) else {}
        if not subject or not claim or not quote:
            rejected.append({"reason": "missing_required_field", "item": item})
            continue

        # Match the verbatim quote against a specific verified passage to attach exact byte-range provenance
        matched_p = None
        for p in passages:
            if verify_quote_in_text(quote, p["text"]):
                matched_p = p
                break
        if matched_p is None and verify_quote_in_text(quote, combined):
            matched_p = passages[0]
        if matched_p is None:
            rejected.append({"reason": "quote_not_found_in_source", "quote": quote, "claim": claim})
            continue

        context = f"{doc_title} {section_path}"
        nums_ok, bad_num = verify_numbers_in_text(fields, matched_p["text"], context)
        if not nums_ok:
            nums_ok, bad_num = verify_numbers_in_text(fields, combined, context)
        if not nums_ok:
            rejected.append({"reason": f"number_not_in_source:{bad_num}", "claim": claim, "fields": fields})
            continue

        verified.append(
            {
                "kind": kind,
                "subject": subject,
                "scope_tag": str(item.get("scope_tag") or "common").strip() or "common",
                "claim": claim,
                "fields": fields,
                "evidence_quote": quote,
                "provenance": {
                    "uri": matched_p["uri"],
                    "doc_title": doc_title,
                    "section_path": section_path,
                    "line": int(matched_p.get("line") or 0),
                    "offset": int(matched_p.get("offset") or 0),
                    "length": int(matched_p.get("length") or 0),
                    "sha256": matched_p.get("sha256", ""),
                    "status": "ok",
                },
            }
        )
    return verified, rejected


def _uncovered_measurements(window_text: str, verified: list[dict]) -> list[str]:
    """Return measured values in ``window_text`` not yet mentioned in any verified fact."""
    covered_blob = _COMMA_NUM_RE.sub(
        "",
        " ".join(
            f"{f.get('claim', '')} {f.get('evidence_quote', '')} {json.dumps(f.get('fields', {}))}"
            for f in verified
        ),
    )
    covered_nums = set(_NUM_RE.findall(covered_blob))
    missing: list[str] = []
    seen: set[str] = set()
    for m in _MEASUREMENT_RE.finditer(window_text):
        num = _COMMA_NUM_RE.sub("", m.group(1))
        full = m.group(0).strip()
        if num not in covered_nums and num not in seen:
            seen.add(num)
            missing.append(full)
    return missing


def _extract_facts_from_section(
    chat,
    *,
    doc_title: str,
    section_path: str,
    passages: list[dict],
    kind_filter: str | None = None,
    max_window_chars: int = 1200,
    enable_coverage_followup: bool = True,
) -> tuple[list[dict], list[dict]]:
    """Call the configured LLM across compact passage windows of ONE verified section and
    deterministically verify every fact.

    Returns ``(verified_facts, rejected_facts)``.
    """
    windows = _group_passage_windows(passages, max_window_chars=max_window_chars)
    if not windows:
        return [], []

    kind_hint = (
        f"Focus especially on `{kind_filter}` facts, but keep the schema exact.\n"
        if kind_filter and kind_filter != "all"
        else ""
    )

    all_verified: list[dict] = []
    all_rejected: list[dict] = []
    seen_keys: set[tuple[str, str, str]] = set()

    for win_idx, win_passages in enumerate(windows):
        combined = "\n\n".join(p["text"].strip() for p in win_passages if p.get("text"))
        if not combined.strip():
            continue
        user_msg = (
            f"Document: {doc_title}\n"
            f"Section: {section_path}\n"
            f"{kind_hint}\n"
            f"--- VERIFIED TEXT ---\n{combined}\n--- END ---"
        )
        raw = chat.complete(EXTRACT_SYSTEM, user_msg, max_tokens=16384)
        try:
            parsed = _parse_json_response(raw)
        except Exception as exc:
            trace_log.emit(
                "facts.parse_error",
                min_level=1,
                section_path=section_path,
                window=win_idx,
                error=str(exc),
                raw_preview=raw[:300],
            )
            all_rejected.append({"reason": f"json_parse_error: {exc}", "section_path": section_path})
            continue

        win_v, win_r = _verify_raw_items(
            parsed.get("facts") or [],
            doc_title=doc_title,
            section_path=section_path,
            passages=win_passages,
            combined=combined,
        )
        all_rejected.extend(win_r)
        for f in win_v:
            dk = _fact_dedup_key(f)
            if dk not in seen_keys:
                seen_keys.add(dk)
                all_verified.append(f)

        # Deterministic coverage check: if >= 3 measured values in this window were missed, run one targeted follow-up
        if enable_coverage_followup:
            missing = _uncovered_measurements(combined, win_v)
            if len(missing) >= 3:
                followup_msg = (
                    f"Document: {doc_title}\n"
                    f"Section: {section_path}\n"
                    f"Extract atomic facts for these engineering specifications that were missed: "
                    f"{', '.join(missing[:12])}.\n\n"
                    f"--- VERIFIED TEXT ---\n{combined}\n--- END ---"
                )
                try:
                    raw2 = chat.complete(EXTRACT_SYSTEM, followup_msg, max_tokens=16384)
                    parsed2 = _parse_json_response(raw2)
                    v2, r2 = _verify_raw_items(
                        parsed2.get("facts") or [],
                        doc_title=doc_title,
                        section_path=section_path,
                        passages=win_passages,
                        combined=combined,
                    )
                    all_rejected.extend(r2)
                    for f in v2:
                        dk = _fact_dedup_key(f)
                        if dk not in seen_keys:
                            seen_keys.add(dk)
                            all_verified.append(f)
                except Exception as exc:
                    trace_log.emit(
                        "facts.followup_error",
                        min_level=1,
                        section_path=section_path,
                        window=win_idx,
                        error=str(exc),
                    )
    return all_verified, all_rejected


def _load_facts_state(db: Path, scope_name: str, *, reset: bool = False) -> dict:
    p = facts_path(db, scope_name)
    if p.exists() and not reset:
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, json.JSONDecodeError):
            pass
    return {
        "scope": scope_name,
        "updated_at": _now_iso(),
        "sections_done": [],
        "queue": [],
        "emitted": [],
        "rejected_count": 0,
        "llm_calls": 0,
        "unavailable": [],
    }


def _fact_dedup_key(f: dict) -> tuple[str, str, str]:
    return (
        str(f.get("kind") or "").lower(),
        str(f.get("subject") or "").strip().lower(),
        _norm_ws(str(f.get("claim") or "")),
    )


async def next_fact(
    kb,
    scope_name: str,
    chat,
    *,
    kind: str = "all",
    batch: int = 1,
    reset: bool = False,
    max_sections_per_call: int = 5,
    section_prefixes: list[str] | None = None,
    variants: list[str] | None = None,
    only_variant: str | None = None,
) -> dict:
    """Return the next ``batch`` verified modeling facts from ``scope_name``, mining unread sections
    on demand with ``chat`` and verifying every quote/number deterministically.

    ``section_prefixes`` targets the miner: only sections whose path starts with one of the prefixes
    (e.g. ``"P-series datasheet › Variants"``) are mined, and only their queued facts are returned.

    ``variants`` (product names) tags each returned fact with the variant its section, document or folder
    names (``variant_tag``); ``only_variant`` returns only facts tagged with that variant or ``common``."""
    if batch < 1:
        raise ValueError("batch must be >= 1")
    scope = load_scope(kb.root, scope_name)
    doc_list = scope.get("documents") or []
    doc_ids = [d["doc_id"] for d in doc_list]
    doc_title_by_id = {d["doc_id"]: d["title"] for d in doc_list}
    doc_order = {d["doc_id"]: idx for idx, d in enumerate(doc_list)}

    # Collect all DocSections in the scope in deterministic document + offset order
    sec_edges = kb.edges(rels=["doc"], dst=doc_ids) if doc_ids else []
    sec_to_doc = {str(s): str(f) for s, f, _, _ in sec_edges}
    sec_ids = sorted(sec_to_doc)
    sec_nodes = {str(n["id"]): store.node_props(n) for n in await kb.get_nodes(sec_ids)} if sec_ids else {}
    ordered_secs = sorted(
        sec_ids,
        key=lambda sid: (
            doc_order.get(sec_to_doc.get(sid, ""), 10_000),
            int(sec_nodes.get(sid, {}).get("offset") or 0),
        ),
    )

    lock = FileLock(str(facts_path(kb.root, scope_name).with_suffix(".lock")))
    with lock:
        state = _load_facts_state(kb.root, scope_name, reset=reset)
        done_set = set(state.get("sections_done") or [])
        seen_keys = {_fact_dedup_key(f) for f in (state.get("emitted") or []) + (state.get("queue") or [])}

        prefixes = [p.strip() for p in (section_prefixes or []) if p and p.strip()]

        def in_target(path: str) -> bool:
            return not prefixes or any(str(path or "").startswith(p) for p in prefixes)

        def matches(f: dict) -> bool:
            f_path = (f.get("provenance") or {}).get("section_path") or ""
            v_ok = not only_variant or f.get("scope_tag", "common") in ("common", only_variant)
            return (kind == "all" or f.get("kind") == kind) and in_target(f_path) and v_ok

        def pop_matching(limit: int) -> list[dict]:
            picked_now: list[dict] = []
            remaining: list[dict] = []
            if variants:
                apply_variant_tags(state["queue"], variants)
            for f in state["queue"]:
                if len(picked_now) < limit and matches(f):
                    picked_now.append(f)
                else:
                    remaining.append(f)
            state["queue"] = remaining
            return picked_now

        picked = pop_matching(batch)
        mined_now = 0
        while len(picked) < batch and mined_now < max_sections_per_call:
            unread = [sid for sid in ordered_secs if sid not in done_set
                      and in_target(str(sec_nodes.get(sid, {}).get("path") or ""))]
            if not unread:
                break
            sid = unread[0]
            done_set.add(sid)
            state["sections_done"].append(sid)
            mined_now += 1

            sec = sec_nodes.get(sid, {})
            sec_path = str(sec.get("path") or "")
            doc_id = sec_to_doc.get(sid, "")
            doc_title = doc_title_by_id.get(doc_id, sec_path.split(" › ")[0] if sec_path else "")

            p_edges = kb.edges(rels=["section"], dst=[sid], src_type="DocPassage")
            pids = [str(p) for p, _, _, _ in p_edges]
            if not pids:
                continue
            p_nodes = [store.node_props(n) for n in await kb.get_nodes(pids)]
            p_nodes.sort(key=lambda n: int(n.get("offset") or 0))

            verified_passages: list[dict] = []
            for pn in p_nodes:
                uri = str(pn.get("name") or "")
                text, status = sources.read_span(
                    uri,
                    int(pn.get("offset") or 0),
                    int(pn.get("length") or 0),
                    pn.get("sha256") or None,
                    extractor=pn.get("extractor") or None,
                    doc_sha256=pn.get("doc_sha256") or None,
                    title=doc_title or None,
                )
                if status == "ok" and text.strip():
                    verified_passages.append(
                        {
                            "id": str(pn["id"]),
                            "uri": uri,
                            "offset": int(pn.get("offset") or 0),
                            "length": int(pn.get("length") or 0),
                            "line": int(pn.get("line") or 0),
                            "sha256": pn.get("sha256", ""),
                            "text": text,
                        }
                    )
                elif status != "ok":
                    state["unavailable"].append({"uri": uri, "section_path": sec_path, "status": status})

            if not verified_passages:
                continue

            t0 = time.perf_counter()
            v_facts, rej = _extract_facts_from_section(
                chat,
                doc_title=doc_title,
                section_path=sec_path,
                passages=verified_passages,
                kind_filter=kind,
            )
            state["llm_calls"] = int(state.get("llm_calls") or 0) + 1
            state["rejected_count"] = int(state.get("rejected_count") or 0) + len(rej)
            added = 0
            for f in v_facts:
                dk = _fact_dedup_key(f)
                if dk not in seen_keys:
                    seen_keys.add(dk)
                    state["queue"].append(f)
                    added += 1

            trace_log.emit(
                "facts.mine_section",
                min_level=1,
                scope=scope_name,
                section_path=sec_path,
                passages_ok=len(verified_passages),
                verified=added,
                rejected=len(rej),
                rejected_reasons=[r.get("reason") for r in rej[:5]],
                duration_ms=round((time.perf_counter() - t0) * 1000, 1),
            )
            need = batch - len(picked)
            if need > 0:
                picked.extend(pop_matching(need))

        for f in picked:
            f["fact_id"] = f"F{len(state['emitted']) + 1}"
            state["emitted"].append(f)
        state["updated_at"] = _now_iso()
        _write_private_json(facts_path(kb.root, scope_name), state)

        # Only work this call could still return counts: sections outside --section and queued facts of
        # another kind or variant are left for other calls, so they must not keep `done` false.
        remaining_secs = sum(1 for sid in ordered_secs if sid not in done_set
                             and in_target(str(sec_nodes.get(sid, {}).get("path") or "")))
        remaining_queued = sum(1 for f in state["queue"] if matches(f))
        done = (not picked) and (remaining_secs == 0) and (remaining_queued == 0)
        trace_log.emit(
            "facts.emit",
            min_level=1,
            scope=scope_name,
            kind=kind,
            returned=len(picked),
            done=done,
            remaining_sections=remaining_secs,
            remaining_queued=remaining_queued,
            total_emitted=len(state["emitted"]),
            total_rejected=state["rejected_count"],
        )
        return {
            "scope": scope_name,
            "kind": kind,
            "done": done,
            "facts": picked,
            "progress": {
                "sections_mined": len(done_set),
                "sections_total": len(ordered_secs),
                "queued_facts": len(state["queue"]),
                "emitted_facts": len(state["emitted"]),
                "rejected_facts": state["rejected_count"],
                "llm_calls": state["llm_calls"],
            },
        }


def export_kg_json(db: Path, scope_name: str, out_path: Path) -> dict:
    """Export accumulated verified facts in a scope to `rsysdsl reconcile`'s `KgExport` JSON format."""
    state = _load_facts_state(db, scope_name)
    all_facts = list(state.get("emitted") or []) + list(state.get("queue") or [])
    by_subj: dict[str, dict] = {}
    for f in all_facts:
        subj = str(f.get("subject") or "").strip()
        if not subj:
            continue
        ent = by_subj.setdefault(
            subj,
            {
                "docs_covered": [],
                "doc_count": 0,
                "aliases_observed": {},
                "total_passage_hits": 0,
            },
        )
        prov = f.get("provenance") or {}
        doc_title = str(prov.get("doc_title") or prov.get("uri") or "").strip()
        if doc_title and doc_title not in ent["docs_covered"]:
            ent["docs_covered"].append(doc_title)
            ent["doc_count"] = len(ent["docs_covered"])
        ent["total_passage_hits"] += 1
        ent["aliases_observed"][subj] = ent["aliases_observed"].get(subj, 0) + 1
    conflicts = [
        {"kind": "unavailable_source", **u} for u in (state.get("unavailable") or [])
    ]
    payload = {
        "engine": f"docmem next-fact (scope={scope_name})",
        "entities": by_subj,
        "conflicts_and_gaps": conflicts,
        "facts": all_facts,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"exported_to": str(out_path), "entities": len(by_subj), "facts": len(all_facts)}


# ---------------------------------------------------------------- CLI entry points


async def scope_sections(kb, scope_name: str) -> list[dict]:
    """Every section of a scope, in document + offset order, with its verified passage text.

    Zero LLM. Each entry: ``{"path", "doc_title", "line", "text", "passages": [{"line", "text"}]}``.
    Sections whose passages cannot be read back (changed or unavailable sources) are left out."""
    scope = load_scope(kb.root, scope_name)
    doc_list = scope.get("documents") or []
    doc_ids = [d["doc_id"] for d in doc_list]
    doc_title_by_id = {d["doc_id"]: d["title"] for d in doc_list}
    doc_order = {d["doc_id"]: idx for idx, d in enumerate(doc_list)}
    sec_edges = kb.edges(rels=["doc"], dst=doc_ids) if doc_ids else []
    sec_to_doc = {str(s): str(f) for s, f, _, _ in sec_edges}
    sec_ids = sorted(sec_to_doc)
    sec_nodes = {str(n["id"]): store.node_props(n) for n in await kb.get_nodes(sec_ids)} if sec_ids else {}
    ordered = sorted(
        sec_ids,
        key=lambda sid: (doc_order.get(sec_to_doc.get(sid, ""), 10_000), int(sec_nodes.get(sid, {}).get("offset") or 0)),
    )
    out: list[dict] = []
    for sid in ordered:
        sec = sec_nodes.get(sid, {})
        sec_path = str(sec.get("path") or "")
        doc_title = doc_title_by_id.get(sec_to_doc.get(sid, ""), sec_path.split(" › ")[0] if sec_path else "")
        pids = [str(p) for p, _, _, _ in kb.edges(rels=["section"], dst=[sid], src_type="DocPassage")]
        if not pids:
            continue
        p_nodes = sorted((store.node_props(n) for n in await kb.get_nodes(pids)), key=lambda n: int(n.get("offset") or 0))
        passages = []
        for pn in p_nodes:
            text, status = sources.read_span(
                str(pn.get("name") or ""),
                int(pn.get("offset") or 0),
                int(pn.get("length") or 0),
                pn.get("sha256") or None,
                extractor=pn.get("extractor") or None,
                doc_sha256=pn.get("doc_sha256") or None,
                title=doc_title or None,
            )
            if status == "ok" and text.strip():
                passages.append({"line": int(pn.get("line") or 0), "text": text})
        if passages:
            out.append({
                "path": sec_path,
                "doc_title": doc_title,
                "line": passages[0]["line"],
                "text": "\n".join(p["text"] for p in passages),
                "passages": passages,
            })
    return out


def scope_main(argv=None) -> None:
    ap = argparse.ArgumentParser(
        prog="docmem scope",
        description="Create, inspect, or delete named project working sets (zero LLM, zero URI reads).",
    )
    ap.add_argument("--db", type=Path, required=True)
    sub = ap.add_subparsers(dest="cmd", required=True)

    sv = sub.add_parser("save", help="create or overwrite a named document scope")
    sv.add_argument("name", help="scope name (e.g. pump_line, sys_a_b0)")
    sv.add_argument("--title", action="append", default=[], help="case-insensitive document title substring (repeatable)")
    sv.add_argument("--uri", action="append", default=[], help="exact document URI (repeatable)")
    sv.add_argument("--uri-prefix", action="append", default=[], help="document URI / space / folder prefix (repeatable)")
    sv.add_argument("--concept", action="append", default=[], help="SKOS concept label (includes narrower descendants)")
    sv.add_argument("--topic", action="append", default=[], help="keyword / title topic term (repeatable)")
    sv.add_argument("--exclude-title", action="append", default=[], help="exclude titles containing substring (repeatable)")
    sv.add_argument("--exclude-uri", action="append", default=[], help="exclude exact document URI (repeatable)")
    sv.add_argument("--follow-links", action="store_true", help="expand outgoing graph links from matched docs")
    sv.add_argument("--max-hops", type=int, default=1, help="link hops when --follow-links is set (default: 1)")

    sh = sub.add_parser("show", help="show documents in a saved scope")
    sh.add_argument("name")

    sub.add_parser("list", help="list saved scopes in this KB")

    ss = sub.add_parser("sections", help="every section of a scope with its verified text (JSON, zero LLM)")
    ss.add_argument("name")

    dl = sub.add_parser("delete", help="delete a saved scope and its fact cursor")
    dl.add_argument("name")

    a = ap.parse_args(argv)
    if a.cmd == "list":
        d = _sessions_dir(a.db)
        names = sorted(p.name.removesuffix(".scope.json") for p in d.glob("*.scope.json"))
        print(json.dumps({"scopes": names}, indent=2))
        return
    if a.cmd == "show":
        print(json.dumps(load_scope(a.db, a.name), ensure_ascii=False, indent=2))
        return
    if a.cmd == "sections":
        store.configure(a.db)
        sources.enable_disk_cache(a.db)
        secs = asyncio.run(scope_sections(store.kb_(), a.name))
        print(json.dumps({"scope": a.name, "sections": secs}, ensure_ascii=False, indent=2))
        return
    if a.cmd == "delete":
        removed = []
        for p in (scope_path(a.db, a.name), facts_path(a.db, a.name)):
            if p.exists():
                p.unlink()
                removed.append(str(p))
        print(json.dumps({"deleted": a.name, "files_removed": removed}, indent=2))
        return

    store.configure(a.db)
    kb = store.kb_()
    data = asyncio.run(
        build_scope(
            kb,
            titles=a.title,
            uris=a.uri,
            uri_prefixes=a.uri_prefix,
            concepts=a.concept,
            topics=a.topic,
            exclude_titles=a.exclude_title,
            exclude_uris=a.exclude_uri,
            follow_links=a.follow_links,
            max_hops=a.max_hops,
        )
    )
    data["name"] = a.name
    _write_private_json(scope_path(a.db, a.name), data)
    trace_log.emit(
        "scope.save",
        min_level=1,
        scope=a.name,
        documents=data["document_count"],
        sections=data["section_count"],
    )
    print(json.dumps(data, ensure_ascii=False, indent=2))


def next_fact_main(argv=None) -> None:
    ap = argparse.ArgumentParser(
        prog="docmem next-fact",
        description="Generate the next verified, provenance-backed modeling fact(s) from a named scope.",
    )
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--scope", required=True, help="named scope created by `docmem scope save`")
    ap.add_argument("--kind", choices=("all",) + FACT_KINDS, default="all", help="filter by fact kind")
    ap.add_argument("--batch", type=int, default=1, help="number of facts to return (default: 1)")
    ap.add_argument("--max-sections", type=int, default=5, help="max unread sections to mine in one call")
    ap.add_argument("--reset", action="store_true", help="reset the fact cursor and start from the first section")
    ap.add_argument("--section", action="append", default=[], metavar="PATH_PREFIX",
                    help="only mine/return facts from sections whose path starts with this prefix "
                         "(repeatable), e.g. --section \"P-series datasheet › Variants\"")
    ap.add_argument("--variants", default="", metavar="A,B,...",
                    help="product variant names: tag each fact with the variant its section, document title or "
                         "folder names (else the extractor's tag, usually `common`)")
    ap.add_argument("--variant", default=None, metavar="NAME",
                    help="return only facts tagged with this variant or `common` (implies it is in --variants)")
    ap.add_argument("--export-kg", type=Path, help="export accumulated verified facts to a KgExport JSON file and exit")
    ap.add_argument("--llm", choices=("api", "local", "gemma-cpu", "gemma-gpu"), help="model preset (defaults to external API if DOCMEM_API_BASE is set, else bundled local gemma4:e2b)")
    ap.add_argument("--api-base", default=None)
    ap.add_argument("--api-key", default=None)
    ap.add_argument("--model", default=None)
    ap.add_argument("--no-think", action="store_true", help="disable model reasoning/thinking tokens (reasoning_effort=none)")
    ap.add_argument("--json", action="store_true", help="emit JSON instead of compact text")
    a = ap.parse_args(argv)

    if a.export_kg is not None:
        print(json.dumps(export_kg_json(a.db, a.scope, a.export_kg), indent=2))
        return

    if a.no_think:
        os.environ["DOCMEM_REASONING_EFFORT"] = "none"

    selected_auth = None
    if a.llm and a.llm != "local":
        from .crawl import check_local_llm, llm_config

        a.api_base, a.model, selected_auth = llm_config(a.llm, a.api_base, a.model)
        if a.llm.startswith("gemma-"):
            check_local_llm(a.api_base, a.model)

    store.configure(a.db)
    sources.enable_disk_cache(a.db)
    from .llm import open_chat

    chat = open_chat(a.api_base, a.api_key, a.model, auth=selected_auth, llm_preset=a.llm)
    res = asyncio.run(
        next_fact(
            store.kb_(),
            a.scope,
            chat,
            kind=a.kind,
            batch=a.batch,
            reset=a.reset,
            max_sections_per_call=a.max_sections,
            section_prefixes=a.section,
            variants=[v.strip() for v in a.variants.split(",") if v.strip()] + ([a.variant] if a.variant else []),
            only_variant=a.variant,
        )
    )
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return
    if not res["facts"]:
        p = res["progress"]
        print(
            f"No more matching facts in scope '{res['scope']}' (done={res['done']}, "
            f"sections={p['sections_mined']}/{p['sections_total']}, emitted={p['emitted_facts']}, rejected={p['rejected_facts']})."
        )
        return
    for f in res["facts"]:
        prov = f["provenance"]
        print(f"=== {f['fact_id']} [{f['kind']}] ({f['scope_tag']}) {f['subject']} ===")
        print(f"Claim:  {f['claim']}")
        if f.get("fields"):
            print(f"Fields: {json.dumps(f['fields'], ensure_ascii=False)}")
        print(f"Quote:  \"{f['evidence_quote']}\"")
        print(f"Source: {prov['section_path']} (line {prov['line']}) [{prov['status']}] | {prov['uri']}")
    p = res["progress"]
    print(
        f"Progress: sections {p['sections_mined']}/{p['sections_total']} | "
        f"emitted {p['emitted_facts']} | queued {p['queued_facts']} | rejected {p['rejected_facts']}"
    )
