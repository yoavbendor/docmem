"""Collect the facts for a request: code runs the job, the model only picks numbers from lists.

A small local model cannot plan a research session, keep its results in mind and write a complete answer. It can say
which of thirty numbered lines answer a request. So this command searches, opens documents, compares tables and prints;
the model picks components, documents and lines, and words up to three searches. Every line in the result is copied from
a source verified on read-back (or from the system map, which cites its source): the model cannot change a value.

    docmem gather --db ./kb "Which RF links does unit B have, at which frequencies?"

The model is DOCMEM_API_BASE/DOCMEM_MODEL, the command in DOCMEM_LLM_CMD, or the bundled local Gemma."""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import time

from . import documents, mapstore, store, surf, sysmap

SYSTEM = "You help a librarian select from numbered lists for a technical request. You answer only with JSON."
CHUNK_LINES = 40  # lines offered in one call
CHUNK_CHARS = 9_000  # and their length: fits a context of 4,096 tokens
LINE_CHARS = 420
MAX_COMPONENTS = 6
MAX_DOCUMENTS = 4
MAX_PASSAGES = 10
DOCUMENT_LINES = 240  # of a document opened as an authority
NEAREST = 160  # lines the model sees, nearest to the request first chosen by the index's embedding model
SHORT_TABLE = 45  # rows up to which a table opened as an authority is offered whole
FINAL = 60  # picked lines above which they are selected once more, against each other
COMPARING = re.compile(r"\b(differ\w*|compar\w*|versus|vs|between|changed?|changes|unlike|(does|do|did|has|have) not|"
                       r"doesn't|don't|instead|in common|same|both|than)\b", re.I)


class Picker:
    """Asks the model for numbers from a list, and for searches."""

    def __init__(self, chat, request: str):
        self.chat, self.request, self.calls, self.failed = chat, request, 0, 0

    def _ask(self, prompt: str, max_tokens: int) -> str:
        self.calls += 1
        try:
            return self.chat.complete(SYSTEM, prompt, max_tokens)
        except ValueError:  # an empty reply: nothing picked from this list
            self.failed += 1
            return ""

    def pick(self, title: str, items: list[str], task: str, most: int = 25) -> list[int]:
        """Indexes of the picked items. A reply cut off in the middle still counts up to there."""
        from . import llm

        if not items:
            return []
        listing = "\n".join(f"{i}. {x[:LINE_CHARS]}" for i, x in enumerate(items, 1))
        reply = self._ask(f"{title}\n{listing}\n\nRequest: {self.request}\n\n{task} At most {most}. "
                          'Reply with JSON only: {"pick": [numbers]}', 200)
        if not reply:
            return []
        nums: list[int] | None = None
        if "{" in reply or reply.lstrip().startswith(("[", "```")):
            snippet = reply[reply.find("{"):] if "{" in reply else reply
            try:
                obj = llm.parse_json(snippet)
                if isinstance(obj, dict):
                    raw = obj.get("pick")
                    if not isinstance(raw, list):
                        self.failed += 1
                        return []
                    nums = [int(x) - 1 for x in raw if isinstance(x, (int, float)) and not isinstance(x, bool)]
                elif isinstance(obj, list):
                    nums = [int(x) - 1 for x in obj if isinstance(x, (int, float)) and not isinstance(x, bool)]
                else:
                    self.failed += 1
                    return []
            except ValueError:
                pass
        if nums is None:
            m = re.search(r'"pick"\s*:\s*\[([^\]]*)', reply)
            if m:
                rest = m.group(1)
            elif "[" in reply and "{" not in reply and reply.lstrip().startswith("["):
                rest = reply.partition("[")[2].split("]")[0]
            else:
                self.failed += 1
                return []
            nums = [int(x) - 1 for x in re.findall(r"-?\d+", rest)]
        return [i for i in dict.fromkeys(nums) if 0 <= i < len(items)][:most]

    def searches(self) -> list[str]:
        from . import llm

        reply = self._ask(f"Request: {self.request}\n\nWrite three short searches, 2 to 5 words each, for different parts "
                          'of what is asked. Reply with JSON only: {"searches": ["", "", ""]}', 200)
        if not reply:
            return []
        found: list[str] | None = None
        if "{" in reply or reply.lstrip().startswith(("[", "```")):
            snippet = reply[reply.find("{"):] if "{" in reply else reply
            try:
                obj = llm.parse_json(snippet)
                raw = obj.get("searches") if isinstance(obj, dict) else obj if isinstance(obj, list) else None
                if isinstance(raw, list):
                    found = [str(x).strip() for x in raw if isinstance(x, str) and 3 <= len(x.strip()) <= 80]
                else:
                    return []
            except ValueError:
                pass
        if found is None:
            m = re.search(r'"searches"\s*:\s*\[(.*)', reply, re.S)
            rest = m.group(1) if m else (reply.partition("[")[2] if reply.lstrip().startswith("[") else "")
            found = re.findall(r'"([^"]{3,80})"', rest)
        return list(dict.fromkeys(found))[:3]


def _chunks(items: list[dict], lines: int = CHUNK_LINES) -> list[list[dict]]:
    out, size = [[]], 0
    for x in items:
        n = min(len(x["text"]), LINE_CHARS) + 6
        if out[-1] and (len(out[-1]) >= lines or size + n > CHUNK_CHARS):
            out.append([])
            size = 0
        out[-1].append(x)
        size += n
    return [c for c in out if c]


def _pieces(text: str) -> list[str]:
    """A long line of prose as groups of sentences, none longer than what the model is shown."""
    if len(text) <= LINE_CHARS:
        return [text]
    out = [""]
    for s in re.split(r"(?<=[.!?;])\s+", text):
        if out[-1] and len(out[-1]) + len(s) > LINE_CHARS * 0.7:
            out.append("")
        out[-1] = f"{out[-1]} {s}".strip()
    return out


async def _lines(kb, uri: str, label: str, path: str | None = None) -> list[dict]:
    """The verified lines of a document, or of its section ``path``, each with its place."""
    doc = await documents.document(kb, uri)
    ps = [p for p in doc["passages"] if path is None or p["path"] == path]
    rows = any(str(p["path"]).startswith("Rows of ") for p in ps)
    return [{"text": piece, "source": f"{label}:{n}"} for n, t in sysmap.numbered_lines(ps, rows=rows).items()
            for piece in _pieces(t.strip())]


async def _nearest(kb, queries: list[str], items: list[dict], n: int) -> list[dict]:
    """``n`` lines in their old order: the best three of every source, then each query's nearest in turn. Every part of
    a request gets its share, not only the part with the most text about it."""
    if len(items) <= n:
        return items
    import numpy as np

    vecs = np.asarray(await kb.embed_text([*queries, *(x["text"] for x in items)]), dtype=np.float32)
    vecs /= np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-9
    near = vecs[len(queries):] @ vecs[:len(queries)].T
    taken, per = set(), {}
    for i in np.argsort(-near.max(axis=1)):
        doc = _documents(items[i]["source"])
        if per.setdefault(doc, 0) < 3 and len(taken) < n:
            per[doc] += 1
            taken.add(int(i))
    for ranked in zip(*(np.argsort(-near[:, q]) for q in range(len(queries)))):
        for i in ranked:
            if len(taken) < n:
                taken.add(int(i))
    return [x for i, x in enumerate(items) if i in taken]


def _merged(items: list[dict]) -> list[dict]:
    """The same statement in several documents (a shared row of each version's table) is one line with all places."""
    by: dict[str, dict] = {}
    for x in items:
        text = re.sub(r"^Row \d+: ", "", x["text"])
        if text in by:
            if x["source"] not in by[text]["source"].split(", "):
                by[text]["source"] += f", {x['source']}"
        else:
            by[text] = {**x, "text": text}
    return list(by.values())


def _documents(source: str) -> str:
    return ", ".join(dict.fromkeys(re.sub(r":\d+$", "", s) for s in source.split(", ")))


def table(lines: list[dict]) -> dict[str, dict[str, str]]:
    """The rows of a structured table (`Row 5: name=x; mass=3`) by their first column."""
    out = {}
    for x in lines:
        m = re.match(r"Row \d+: (.*)", x["text"])
        cells = dict(kv.split("=", 1) for kv in m.group(1).split("; ") if "=" in kv) if m else {}
        if cells:
            out[next(iter(cells.values()))] = cells
    return out


def compare(a: str, rows_a: dict, b: str, rows_b: dict) -> list[dict]:
    """What differs between two tables with the same first column: work for code, not for a small model."""
    first = [next(iter(next(iter(r.values())))) if r else None for r in (rows_a, rows_b)]
    if None in first or first[0] != first[1]:
        return []

    def said(rows, keys):
        return ", ".join(k + (f" ({list(rows[k].values())[1]})" if len(rows[k]) > 1 else "") for k in keys) or "none"

    both = [k for k in rows_a if k in rows_b]
    diff = {k: [f"{c} {rows_a[k].get(c, '-')} / {rows_b[k].get(c, '-')}" for c in dict.fromkeys([*rows_a[k], *rows_b[k]])
                if rows_a[k].get(c) != rows_b[k].get(c)] for k in both}
    texts = [f"In {a} but not in {b}: {said(rows_a, [k for k in rows_a if k not in rows_b])}",
             f"In {b} but not in {a}: {said(rows_b, [k for k in rows_b if k not in rows_a])}",
             f"Different values, {a} / {b}: " + ("; ".join(f"{k}: {', '.join(d)}" for k, d in diff.items() if d) or "none"),
             f"The same in both: {', '.join(k for k, d in diff.items() if not d) or 'none'}"]
    return [{"text": t, "source": f"{a} and {b}, compared by docmem"} for t in texts]


def _named(cs: dict, names: list[str], request: str, variants: set[str]) -> list[str]:
    """Components that the request names. A variant's name or an unimportant card is no help here."""
    words = f" {sysmap._key(request)} "
    hits = [n for n in names if sysmap._key(n) not in variants and cs[n]["facts"]
            and any(len(sysmap._key(x)) > 2 and f" {sysmap._key(x)} " in words for x in [n, *cs[n]["names"]])]
    return sorted(hits, key=lambda n: -len(cs[n]["facts"]))[:4]


def _card(db, name: str) -> list[dict]:
    out = []
    in_conflicts = False
    for ln in sysmap.render_card(db, name).splitlines():
        if ln.startswith("## "):
            in_conflicts = ln.strip() == "## Sources that disagree"
            continue
        m = re.match(r"- (?:[AF][0-9a-f]+ )?(.*)", ln)
        if m:
            src = re.findall(r"`([^`]+)`", m.group(1))
            text = re.sub(r"\s*\(`[^`]+`(?:\s+vs\s+`[^`]+`)+\)", "", m.group(1))
            text = re.sub(r"\s*`[^`]+`,?", "", text).strip()
            item = {"text": f"{name}: {text}", "source": ", ".join(src) or f"map card {name}"}
            if in_conflicts:
                item["conflict"] = True
            out.append(item)
    return out


def _symbolic_diff(fb, va: str, vb: str) -> list[dict]:
    from . import query as qmod

    d = qmod.diff_variants(fb, va, vb)
    lines: list[tuple[str, list[str]]] = []
    if d["only_in_a"]:
        names = ", ".join(f"{x['part']} (x{x['count']})" for x in d["only_in_a"])
        lines.append((f"In {d['variant_a']} but not in {d['variant_b']}: {names}", [x["source"] for x in d["only_in_a"] if x["source"]]))
    if d["only_in_b"]:
        names = ", ".join(f"{x['part']} (x{x['count']})" for x in d["only_in_b"])
        lines.append((f"In {d['variant_b']} but not in {d['variant_a']}: {names}", [x["source"] for x in d["only_in_b"] if x["source"]]))
    for x in d["count_diffs"]:
        lines.append((f"{x['part']} count: {d['variant_a']} x{x['count_a']} / {d['variant_b']} x{x['count_b']}", x["sources"]))
    for x in d["attribute_diffs"]:
        srcs = [s for s in (x["source_a"], x["source_b"]) if s]
        lines.append((f"{x['part']} {x['attribute']}: {d['variant_a']}={x['val_a']} / {d['variant_b']}={x['val_b']}", srcs))
    if not lines:
        return []
    all_srcs = ", ".join(dict.fromkeys(s for _, ss in lines for s in ss)) or "system map"
    return [{"text": txt, "source": (", ".join(dict.fromkeys(ss)) if idx > 0 and ss else all_srcs)}
            for idx, (txt, ss) in enumerate(lines)]


def _symbolic_offered(fb, chosen: list[str]) -> list[dict]:
    from . import query as qmod

    out: list[dict] = []
    seen_cf: set[tuple[str, str, str, str]] = set()
    for name in chosen:
        atom = qmod._resolve_entity_atom(fb, name)
        if not atom:
            continue
        # Unit- & bound-aware deterministic conflicts
        for (part, attr, var, id1, val1, id2, val2) in fb.rows("attr_conflict"):
            if part != atom or (part, attr, id1, id2) in seen_cf:
                continue
            seen_cf.add((part, attr, id1, id2))
            s1 = fb.provenance.get(id1, {}).get("source", "")
            s2 = fb.provenance.get(id2, {}).get("source", "")
            src = ", ".join(dict.fromkeys(s for s in (s1, s2) if s)) or f"map card {name}"
            out.append({"text": f"{name}: {attr} disagrees [{var}]: {val1} vs {val2}", "source": src, "conflict": True})
        # Multi-hop interface chains (>= 2 hops, which single cards do not show)
        for path in qmod.trace_paths(fb, atom)["paths"][:8]:
            if len(path["hops"]) >= 2:
                chain = path["from"] + " " + " ".join(
                    f"--[{h['medium'] or h['name'] or 'link'}]--> {h['to']}" for h in path["hops"]
                )
                src = ", ".join(dict.fromkeys(path["sources"])) or f"map card {name}"
                out.append({"text": f"{name} path: {chain}", "source": src})
        # Hierarchical SI rollups rooted at this component
        for (root, attr, var, tot, dim, status), pnode in fb.rows("budget_rollup").items():
            if root != atom:
                continue
            srcs = [fb.provenance[fid]["source"] for fid in pnode.fact_ids() if fid in fb.provenance and fb.provenance[fid].get("source")]
            src = ", ".join(dict.fromkeys(srcs)) or f"map card {name}"
            out.append({"text": f"{name}: {attr} subtree total [{var}]: {tot:g} ({dim}, {status})", "source": src})
    return out


async def gather(kb, chat, request: str, *, session: str = "gather", scope: str | None = None, log=None) -> dict:
    """The facts for ``request`` with their sources, and how they were found."""
    from . import query as qmod

    log = log or (lambda *a: None)
    began, ask = time.monotonic(), Picker(chat, request)
    data = mapstore.joined(kb.root)
    joined = sysmap.Joined(data)
    cs = sysmap.cards(kb.root, joined)
    has_map = bool(mapstore.records(kb.root))
    fb = qmod.load_kb(kb.root, scope=scope) if has_map else None
    offered: list[dict] = []  # everything the model will select from
    whole: list[dict] = []  # short tables: a complete list stays complete

    # which components: named in the request, then picked from the map
    names = [n for n in dict.fromkeys(joined.name(x) for x in data.get("main", [])) if n in cs]
    names += [n for n in sorted(cs, key=lambda n: -len(cs[n]["facts"])) if n not in names and len(cs[n]["facts"]) > 2][:40]
    variants = {sysmap._key(x) for v in data.get("variants", []) for x in [v["name"], *v.get("aliases", [])]}
    chosen = _named(cs, names, request, variants)
    chosen += [names[i] for i in ask.pick(
        "The components of a technical system:", [n + (f" ({', '.join(cs[n]['names'][:3])})" if cs[n]["names"] else "") for n in names],
        "Pick the numbers of the components whose data sheets are needed to answer, the most important first.", MAX_COMPONENTS)]
    chosen = list(dict.fromkeys(chosen))[:MAX_COMPONENTS + 2]
    log(f"components: {', '.join(chosen) or 'none'}")

    # which documents: authorities named by the map are opened in full
    uris = {r["label"]: r["uri"] for r in mapstore.documents(kb.root)}
    auth = [d for d in data.get("key_documents", []) if d["document"] in uris]
    opened = [auth[i]["document"] for i in ask.pick(
        "The documents that are the authority for something:", [f"{d['document']}: {d['for']}" for d in auth],
        "Pick the numbers of the documents to open. To compare versions, pick the list of each version. None if none fits.",
        MAX_DOCUMENTS)]
    tables: dict[str, dict] = {}
    fully_opened: set[str] = set()
    loaded_sources: set[str] = set()
    for label in opened:
        all_ls = await _lines(kb, uris[label], label)
        tables[label] = table(all_ls)
        ls = all_ls[:DOCUMENT_LINES]
        if len(all_ls) <= DOCUMENT_LINES:
            fully_opened.add(label)
        loaded_sources.update(x["source"] for x in ls)
        if tables[label] and len(all_ls) <= SHORT_TABLE:
            whole += all_ls
        else:
            offered += ls
    log(f"documents: {', '.join(opened) or 'none'}")
    # a comparison is asked for by its words, or by naming two versions
    asked = f" {sysmap._key(request)} "
    versions = [v["name"] for v in data.get("variants", []) if any(f" {sysmap._key(x)} " in asked for x in [v["name"], *v.get("aliases", [])])]
    compared = [] if len(versions) < 2 and not COMPARING.search(request) else [
        x for i, a in enumerate(opened) for b in opened[i + 1:] for x in compare(a, tables[a], b, tables[b])]
    if not compared and fb is not None:
        all_vars = [v["name"] for v in data.get("variants", []) if v.get("name")]
        pair = versions[:2] if len(versions) >= 2 else (all_vars if COMPARING.search(request) and len(all_vars) == 2 else [])
        if len(pair) == 2:
            compared = _symbolic_diff(fb, pair[0], pair[1])

    # searches
    searches = [request, *ask.searches()]
    found = [(await surf.find(kb, s, session=session, no_learn=True, scope=scope)).get("hits", []) for s in searches]
    hits: list[dict] = []
    for rank in range(max(map(len, found), default=0)):
        hits += [h[rank] for h in found if rank < len(h)]
    log(f"searches: {'; '.join(searches[1:]) or 'the request itself'}")
    seen: set = set()
    for h in hits:
        key = (h["uri"], h["path"])
        if key in seen or h["doc"] in fully_opened or len(seen) >= MAX_PASSAGES:
            continue
        sec_lines = await _lines(kb, h["uri"], h["doc"], h["path"])
        if h["doc"] in opened:
            sec_lines = [x for x in sec_lines if x["source"] not in loaded_sources]
            if not sec_lines:
                continue
        seen.add(key)
        offered += sec_lines[:100]
        loaded_sources.update(x["source"] for x in sec_lines[:100])
    for n in chosen:
        offered += _card(kb.root, n)
    if fb is not None and chosen:
        offered += _symbolic_offered(fb, chosen)
    offered += [{"text": f"{v['name']}: {v['summary']}", "source": "map, variants"} for v in data.get("variants", []) if v.get("summary")]

    whole_sources = {x["source"] for x in whole}

    # which lines: every list once, then the picked ones against each other
    def select(items: list[dict], task: str, most: int, size: int) -> list[dict]:
        out = []
        for part in _chunks(items, size):
            n_whole = sum(1 for x in part if any(s in whole_sources for s in x["source"].split(", ")))
            cap = min(len(part), most + n_whole) if n_whole else most
            title = "Lines from " + ", ".join(dict.fromkeys(_documents(x["source"]) for x in part))[:300] + ":"
            out += [part[i] for i in ask.pick(title, [x["text"] for x in part], task, cap)]
        return out

    total = len(offered) + len(whole)
    offered = _merged(whole + await _nearest(kb, [*searches, *(f"{n}: {request}" for n in chosen)], offered, NEAREST))
    log(f"{total} lines found, the nearest {len(offered)} to select from")
    kept = select(offered, "Pick the numbers of all lines that state something the request asks for, also lines that disagree "
                  "with each other. None if no line does.", 25, CHUNK_LINES)
    first = len(kept)
    for _ in range(2):
        if len(kept) > FINAL:
            kept = select(kept, "Pick the numbers of the facts that directly answer the request or a part of it. Leave out facts "
                          "that only mention its words. None if none does.", 15, 30)
    conflicts = [x for x in kept if x.get("conflict")]
    return {"request": request, "facts": [x for x in kept if not x.get("conflict")], "compared": compared, "conflicts": conflicts,
            "components": chosen, "documents": opened, "searches": searches[1:], "offered": total, "selected_first": first,
            "calls": ask.calls, "failed_calls": ask.failed, "seconds": round(time.monotonic() - began, 1)}


def render(res: dict) -> str:
    out = [f"# Facts for: {res['request']}", ""]
    if res["compared"]:
        out += ["## Compared"] + [f"- {x['text']}" for x in res["compared"]] + [f"Source: {res['compared'][0]['source']}", ""]
    by: dict[str, list[dict]] = {}
    for x in res["facts"]:
        by.setdefault(_documents(x["source"]), []).append(x)
    for doc, xs in by.items():
        out += [f"## {doc}"] + [f"- {x['text']} `{x['source']}`" for x in xs] + [""]
    if res["conflicts"]:
        out += ["## Sources that disagree"] + [f"- {x['text']}" for x in res["conflicts"]] + [""]
    if not (res["facts"] or res["compared"]):
        out += ["No line in the knowledge base was selected for this request.", ""]
    out += [f"Selected from {res['offered']} lines. Searched: {'; '.join(res['searches']) or 'the request itself'}. "
            f"Opened: {', '.join(res['documents']) or 'none'}. Cards: {', '.join(res['components']) or 'none'}.",
            "A small model made the selection: a fact that is not here may still be in the knowledge base (`docmem find`)."]
    if res["failed_calls"]:
        out.append(f"{res['failed_calls']} of {res['calls']} selections gave no usable reply, so something may be missing.")
    return "\n".join(out)


def main(argv=None) -> None:
    from . import llm, sources

    ap = argparse.ArgumentParser(prog="docmem gather", description=__doc__.split("\n\n")[0],
                                 epilog="The model is DOCMEM_API_BASE/DOCMEM_MODEL, the command in DOCMEM_LLM_CMD, or local Gemma.")
    surf.add_db_argument(ap)
    ap.add_argument("request", help="the question or subject, in one or two sentences")
    ap.add_argument("--session", default="gather", help="session for the search handles")
    ap.add_argument("--scope", default=None, help="search only documents in a named scope")
    ap.add_argument("--model")
    ap.add_argument("--api-base")
    ap.add_argument("--api-key")
    ap.add_argument("--llm", choices=["local"], help="use the local Gemma even when an API is configured")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--quiet", action="store_true", help="no progress on standard error")
    a = ap.parse_args(argv)
    store.configure(a.db)
    sources.enable_disk_cache(a.db)
    sources.begin_query()
    chat = llm.open_chat(a.api_base, a.api_key, a.model, llm_preset=a.llm)
    log = None if a.quiet else lambda *x: print("docmem gather:", *x, file=sys.stderr, flush=True)
    res = asyncio.run(gather(store.kb_(), chat, a.request, session=a.session, scope=a.scope, log=log))
    print(json.dumps(res, ensure_ascii=False, indent=1) if a.json else render(res))


if __name__ == "__main__":
    main()
