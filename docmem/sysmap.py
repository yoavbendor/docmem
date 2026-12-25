"""The system map (`docmem map`): what the documents of a KB say about the system, by component.

Search finds passages for someone who already knows what to ask. The map is for the step before: which
variants and components exist, which document is the authority for what, what is known about each component,
where sources disagree and what no source covers.

    docmem map build                 read new and changed documents, one model call each, then join them
    docmem map show                  the overview: short whatever the size of the KB
    docmem map show "inlet pump"   the card of one component: every fact with its source line
    docmem map add "..." --about "inlet pump" --from H3      a reader adds what the map lacks

It lives in ``<db>/map``: ``docs/<key>.json`` holds the record of one document (claims and line numbers, no
passage text), ``joined.json`` what joining them decided (names, variants, conflicts, gaps) and
``added.jsonl`` what readers added. Three rules keep a growing map from going wrong:

- every number in a claim must be on the lines it cites, else the claim is dropped (`check_numbers`);
- an addition needs a passage its reader has read back, and is marked stale when that document changes;
- the map never changes how search ranks.
"""

from __future__ import annotations

import argparse
import asyncio
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import time

from filelock import FileLock, Timeout

from . import catalog, store

VERSION = "map/2"
CHUNK_CHARS = 24_000
JOIN_NAMES = 250  # component names per joining call
CONFLICT_CHARS = 24_000
TRIAGE_FROM = 60  # a collection this large is sorted before it is read
TRIAGE_DOCS = 150
PAGE_CHARS = 20_000  # of a section shown in full: what an agent's tool returns in one piece
LONG_CARD = 80  # facts from which a card says how to get only some of them

EXTRACT = """You read one technical document for a librarian and record what it says about the system it describes. The lines are numbered. Reply with one JSON object only:
{"role": "<what this document is, at most 12 words>",
 "authority_for": ["<only if it is the complete list or official definition of something: what, e.g. 'complete parts list of unit B'; else empty>"],
 "variants": ["<variant or version of the whole system this document is limited to; its folder often tells; empty when it holds for all or is a shared base>"],
 "components": [{"name": "", "kind": "system|subsystem|assembly|part|software|signal|other", "parent": "<what it is part of, if stated>", "variants": [], "count": <number or null>, "line": <n>}],
 "facts": [{"about": "<component name>", "attribute": "<short name>", "value": "<value with unit, or a short statement>", "variants": [], "line": <n>}],
 "interfaces": [{"name": "", "from": "", "to": "", "medium": "<bus, protocol, signal, connector>", "details": "<addresses, frequencies, rates>", "line": <n>}],
 "open": ["<what the document says is undecided, planned, failed or broken in the system>"]}
Rules:
- A component is something an engineer would draw as a block: equipment, a part, a program. A register, data field, message, file, class or setting is not a component: record it as a fact about the component it belongs to, often the one subject of the whole document.
- Complete for parts: every row of a table of parts and every item of a parts list is a component, with its properties as facts. Members of a numbered series (Pump 1 to Pump 4) with equal properties may be one component with a count; give their individual addresses in one fact.
- An interface joins two things, or leaves the system. A message or register definition alone is a fact.
- One fact per stated property: values, counts, materials, part numbers, versions, processors, software, modes and states, limits, status, problems found in use, dates of delivery or operation.
- Long register, signal or telemetry listings: do not copy each entry. Use a few facts that say what the listing covers (which quantities, units, rates), the states and modes it defines, and any entry marked special (only for one variant, override, deprecated).
- A component name is a short noun phrase as the document uses it, without variant names in it. A part's revision (v2.1) is a fact, not a variant.
- Give the line a fact stands on. Use only this document. Skip navigation menus, thanks, and legal text."""

TRIAGE = """You choose which documents of a collection to read in full for a map of one technical system. You see each document's name and its section headings. Reply with one JSON object only:
{"subject": "<the system the collection is about, at most 20 words>",
 "read": [<numbers of the documents that describe the system: its parts, vehicles, equipment, software, ground equipment, missions or versions, tests, interfaces, operation>],
 "background": [<numbers of documents with general knowledge or neighbouring systems>]}
Rules:
- Every number you leave out counts as off topic: people, places, politics, companies, films, books, general science.
- When a subject is given, judge by it and repeat it.
- When you cannot tell what a document is, put it under "read"."""

JOIN = """You join the component names found in the documents of one technical document collection. Reply with one JSON object only:
{"variants": [{"name": "<the name people use>", "aliases": ["<every string of the variant list that means it>"], "summary": "<at most 25 words>"}],
 "components": [{"name": "<the best name>", "aliases": ["<every other name in the list for the same thing>"], "parent": "<its parent's best name or empty>"}]}
Rules:
- Put two names together only when they are certainly the same thing: spelling, abbreviation, singular/plural, code name and display name, members of one numbered series ("valve_1", "Valve 2") under the series name ("Valve").
- A part and the assembly it sits on stay apart. A variant is not a component.
- Variants are versions of the whole system. Leave out strings that are file names, shared bases, missions, part revisions, and versions of one component ("only of <component>"). A summary says only what the lists show; leave it empty when they show nothing.
- "components" lists only entries that have aliases or a parent. Names already known keep their best name; if two known names mean the same thing, give one of them with the other among its aliases."""

OVERVIEW = """You write the first page of a system map from the records of all documents in one technical collection. Reply with one JSON object only:
{"system": "<what the system is and how it is built, three sentences>",
 "main": ["<component names from the list, most important first, at most 45: what a block diagram of the system would show>"],
 "key_documents": [{"document": "<label from the list>", "for": "<what to use it for, at most 15 words>"}],
 "not_covered": ["<a subject an engineer needs to model this system that no document or attribute in the lists covers>"]}
Rules:
- "main": equipment, parts and programs. No registers, messages, files or settings.
- "key_documents": at most 15, best first. Name the complete parts list of each variant, each variant's own page, and the definition of each main component. Leave out index and navigation pages.
- "not_covered": at most 8, only subjects absent from the lists, such as mass, power budget, bit rate."""

CONFLICTS = """Each block lists what the documents of one collection state about one component. Every statement has an ID, the variant it applies to, and its document. Find statements that cannot both be true of the same thing in the same variant: different values, processors, counts, versions or states. Reply with one JSON object only:
{"conflicts": [{"about": "<component>", "ids": ["F1", "F2"], "what": "<the disagreement, at most 25 words, with both values>"}]}
Not a conflict: different variants, a statement that adds detail to another, the same value in other units or wording, two parts of one component. A small numeric difference for the same quantity is a conflict. Use a document's date or status only to describe a conflict, not to hide it. If there are none, reply {"conflicts": []}."""


# ---------------------------------------------------------------- storage


def _dir(db) -> Path:
    return Path(db) / "map"


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)


def _read(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _lock(db, name: str = ".lock") -> FileLock:
    _dir(db).mkdir(parents=True, exist_ok=True)
    return FileLock(str(_dir(db) / name))


@asynccontextmanager
async def _only_build(db, log):
    """One build of a map at a time: a second one waits, then finds the documents the first has read. The lock
    is not the one of `add`, so readers can add while a build runs; it goes when its process ends, however."""
    lock, told = _lock(db, ".build.lock"), False
    while True:
        try:
            lock.acquire(timeout=0)
            break
        except Timeout:
            if not told:
                log("docmem map: another build of this map is running; waiting for it to finish")
                told = True
            await asyncio.sleep(0.5)
    try:
        yield
    finally:
        lock.release()


def _doc_file(db, uri: str) -> Path:
    return _dir(db) / "docs" / (hashlib.sha256(uri.encode()).hexdigest()[:20] + ".json")


def records(db) -> list[dict]:
    """The stored records of all documents, ordered by label."""
    recs = [_read(p, None) for p in sorted((_dir(db) / "docs").glob("*.json"))]
    return sorted((r for r in recs if r), key=lambda r: r["label"])


def added(db) -> list[dict]:
    p = _dir(db) / "added.jsonl"
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def document_notes(db) -> dict[str, str]:
    """uri -> what the document is and is the authority for, one line, for search listings."""
    out = {}
    for r in records(db):
        note = r["role"]
        if r["authority_for"]:
            note += "; authority for " + ", ".join(r["authority_for"][:2])
        if note:
            out[r["uri"]] = note[:180]
    return out


# ---------------------------------------------------------------- one document


def numbered_lines(passages: list[dict], rows: bool = False) -> dict[int, str]:
    """line number -> text of a document's verified passages. In a table (``rows``) each ``Row N:`` has
    its own number, which is the line of the CSV file."""
    from .surf import shorten_urls

    out: dict[int, str] = {}
    for p in passages:
        if p["status"] != "ok":
            continue
        at = int(p.get("line") or 1)
        for i, text in enumerate(p["text"].split("\n")):
            m = re.match(r"Row (\d+): ", text) if rows else None
            text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", shorten_urls(text)).rstrip()
            if text.strip(" *-+#"):
                out[int(m.group(1)) if m else at + i] = text
    return out


_THOUSANDS_RE = re.compile(r"^-?\d{1,3}(?:,\d{3})+(?:\.\d+)?$")


def _number_forms(text: str) -> list[set[str]]:
    """For each number of a text the plain values it may stand for: ``0x0C`` is 0xc, ``5.20`` is 5.2,
    ``1,200`` is 1200 (not 1.2); ``1,25`` (not a 3-digit thousands group) is 1.25."""
    out = []
    for m in re.finditer(r"0[xX][0-9a-fA-F]+|(?<![A-Za-z0-9_.])-\d+(?:[.,]\d+)*|\d+(?:[.,]\d+)*", text):
        t = m.group(0).lower()
        forms = {hex(int(t, 16))} if t.startswith("0x") else set()
        if not forms:
            if "," in t:
                candidates = (t.replace(",", ""),) if _THOUSANDS_RE.match(t) else (t.replace(",", "."),)
            else:
                candidates = (t,)
            for form in candidates:
                try:
                    val = float(form)
                    if val == 0:
                        val = 0.0
                    forms.add(f"{val:.12g}")
                except ValueError:  # 1.2.0, a version
                    forms.add(t)
        out.append(forms)
    return out


def _numbers(text: str) -> set[str]:
    return set().union(*_number_forms(text))


_WORD_NUMBERS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}


def number_index(source: str) -> tuple[set[str], str]:
    """Precompute the numbers and squeezed text of ``source`` for repeated ``check_numbers`` calls."""
    have = _numbers(source) | {_WORD_NUMBERS[w] for w in re.findall(r"[a-z]+", source.lower()) if w in _WORD_NUMBERS}
    squeezed = re.sub(r"[\s_\-]+", "", source.lower())
    return have, squeezed


def check_numbers(
    claim: str,
    source: str,
    *,
    have: set[str] | None = None,
    squeezed: str | None = None,
    source_low: str | None = None,
) -> str | None:
    """The first number of ``claim`` that ``source`` does not contain, or None. Only values are checked:
    a number inside a name (``STM32``) is part of a word and must be there as that word."""
    if have is None or squeezed is None:
        have, squeezed = number_index(source)
    for m in re.finditer(r"(?<![A-Za-z0-9_.])-[0-9][\w.,]*|[A-Za-z_]*\d[\w.,]*", claim):
        word = m.group(0).rstrip(".,")
        named = re.match(r"(?!0[xX])[A-Za-z_]+", word) is not None  # STM32F439: the word itself must be there
        if named:
            token = re.sub(r"[\s_\-]+", "", word.lower())
            if token not in squeezed:
                return word
            if source_low is None:
                source_low = source.lower()
            pat = r"(?<![a-z0-9])" + r"[\s_-]*".join(map(re.escape, token)) + r"(?![a-z0-9]|_[a-z0-9]|\.\d)"
            if re.search(pat, source_low) is None:
                return word
        elif any(not forms & have for forms in _number_forms(word)):
            return word
    return None


def _strings(v) -> list[str]:
    v = v if isinstance(v, list) else [v] if v else []
    return [re.sub(r"\s+", " ", str(x)).strip() for x in v if str(x).strip()]


def _text(v) -> str:
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip()


def checked_record(obj: dict, lines: dict[int, str]) -> dict:
    """The model's reply cleaned up and held against the document: a claim whose numbers are not on its
    line moves to the line that has them, or is dropped (counted in ``rejected``)."""
    out = {"role": _text(obj.get("role")), "authority_for": _strings(obj.get("authority_for")),
           "variants": _strings(obj.get("variants")), "components": [], "facts": [], "interfaces": [],
           "open": _strings(obj.get("open")), "rejected": 0}
    whole = "\n".join(lines.values())
    order = sorted(lines)

    def near(n: int) -> str:
        return "\n".join(lines[k] for k in order if abs(k - n) <= 2)

    def place(claim: str, line) -> int | None:
        try:
            n = int(line)
        except (TypeError, ValueError):
            n = order[0] if order else 1
        if check_numbers(claim, near(n)) is None and near(n):
            return n
        for k in order:
            if _numbers(claim) and check_numbers(claim, lines[k]) is None:
                return k
        # several lines together may carry the claim (a series' addresses): keep the model's line
        return n if check_numbers(claim, whole) is None and near(n) else None

    for c in obj.get("components") or []:
        name = _text(c.get("name")) if isinstance(c, dict) else ""
        if name:
            count = c.get("count")
            out["components"].append({
                "name": name[:80], "kind": _text(c.get("kind")) or "other", "parent": _text(c.get("parent"))[:80],
                "variants": _strings(c.get("variants")), "line": place("", c.get("line")) or 1,
                "count": count if isinstance(count, int) and count > 0 else None})
    for f in obj.get("facts") or []:
        if not isinstance(f, dict) or not _text(f.get("about")) or not _text(f.get("value")):
            continue
        n = place(_text(f["value"]), f.get("line"))
        if n is None:
            out["rejected"] += 1
            continue
        out["facts"].append({"about": _text(f["about"])[:80], "attribute": _text(f.get("attribute"))[:60],
                             "value": _text(f["value"])[:300], "variants": _strings(f.get("variants")), "line": n})
    for i in obj.get("interfaces") or []:
        if not isinstance(i, dict) or not (_text(i.get("name")) or _text(i.get("medium"))):
            continue
        n = place(_text(i.get("details")), i.get("line"))
        if n is None:
            out["rejected"] += 1
            continue
        out["interfaces"].append({**{k: _text(i.get(k))[:200] for k in ("name", "from", "to", "medium", "details")},
                                  "line": n})
    return out


def _chunks(lines: dict[int, str]) -> list[list[int]]:
    out, cur, size = [], [], 0
    for n in sorted(lines):
        if cur and size + len(lines[n]) > CHUNK_CHARS:
            out.append(cur)
            cur, size = [], 0
        cur.append(n)
        size += len(lines[n]) + 7
    return out + ([cur] if cur else [])


def extract(chat, label: str, lines: dict[int, str], others: str = "") -> dict:
    """Read one document with the model: one call per `CHUNK_CHARS` of text."""
    rec: dict = {}
    parts = _chunks(lines)
    for i, part in enumerate(parts):
        head = f"Other documents of the collection, for orientation: {others}\n\n" * bool(others) + f"Document: {label}" + (f" (part {i + 1} of {len(parts)})" if len(parts) > 1 else "")
        body = "\n".join(f"{n}: {lines[n]}" for n in part)
        got = checked_record(_ask(chat, EXTRACT, f"{head}\n\n{body}"), {n: lines[n] for n in part})
        if not rec:
            rec = got
        else:
            for k in ("authority_for", "variants", "components", "facts", "interfaces", "open"):
                rec[k] += [x for x in got[k] if x not in rec[k]]
            rec["rejected"] += got["rejected"]
    return rec


def _ask(chat, system: str, user: str) -> dict:
    from .llm import parse_json

    for attempt in range(2):
        try:
            obj = parse_json(chat.complete(system, user, 16_000))
            if isinstance(obj, dict):
                return obj
            raise ValueError("the model did not answer with a JSON object")
        except ValueError:
            if attempt:
                raise
    return {}


# ---------------------------------------------------------------- joining


def _key(name: str) -> str:
    """A name without case and punctuation: ``inlet_pump`` and ``Inlet Pump`` are the same."""
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


def _stem(name: str) -> str:
    """The key of a series member without its number: ``pump_2`` and ``Pump 1`` give ``pump``."""
    k = _key(name)
    return re.sub(r"\s+\d+$", "", k) or k


class Joined:
    """The names, variants, conflicts and gaps on which the records were joined, with lookups."""

    def __init__(self, data: dict):
        self.data = data
        self.canon: dict[str, str] = {}
        for c in data.get("components", []):
            for n in [c["name"], *c.get("aliases", [])]:
                self.canon.setdefault(_key(n), c["name"])
        # "Pump 1" joined under "Pump" makes a series: "Pump 7" belongs to it too. Numbers that nobody joined
        # tell things apart (Mission 11, Mission 12).
        self.series = {_stem(n): c["name"] for c in data.get("components", []) for n in c.get("aliases", [])
                       if _stem(n) != _key(n) and _stem(n) == _key(c["name"])}
        self.variant: dict[str, str] = {}
        for v in data.get("variants", []):
            for n in [v["name"], *v.get("aliases", [])]:
                self.variant.setdefault(re.sub(r"[^a-z0-9]+", "", n.lower()), v["name"])

    def name(self, raw: str) -> str:
        return self.canon.get(_key(raw)) or self.series.get(_stem(raw)) or raw

    def variants(self, raw: list[str], known: bool = False) -> list[str]:
        """The best names of the variants; with ``known`` only those the join recognised as variants."""
        out = []
        for v in raw:
            best = self.variant.get(re.sub(r"[^a-z0-9]+", "", v.lower()))
            v = best or ("" if known and self.variant else v)
            if v and v not in out:
                out.append(v)
        return out


def cards(db, joined: Joined | None = None, extra: list[dict] | None = None) -> dict[str, dict]:
    """component name -> {variants, parents, kinds, docs, names, facts, interfaces}, from the records and
    what readers added. Facts have stable IDs, so a conflict or a correction can name them."""
    joined = joined or Joined(_read(_dir(db) / "joined.json", {}))
    out: dict[str, dict] = {}
    canon_of_key: dict[str, str] = {}

    def card(raw: str) -> dict:
        name = joined.name(raw)
        name = canon_of_key.setdefault(_key(name), name)
        c = out.setdefault(name, {"name": name, "variants": {}, "parent": "", "kind": "", "docs": [], "names": [],
                                  "facts": [], "interfaces": []})
        if raw != name and raw not in c["names"]:
            c["names"].append(raw)
        return c

    def touch(c: dict, label: str, variants: list[str], count=None):
        if label not in c["docs"]:
            c["docs"].append(label)
        for v in variants:
            c["variants"][v] = max(c["variants"].get(v) or 0, count or 0)

    parents = {joined.name(c["name"]): joined.name(c["parent"])
               for c in joined.data.get("components", []) if c.get("parent")}
    for r in records(db):
        doc_variants = joined.variants(r["variants"], known=True)
        series: dict[str, int] = {}
        for x in r["components"]:
            series[joined.name(x["name"])] = series.get(joined.name(x["name"]), 0) + (x["count"] or 1)
        for x in r["components"]:
            c = card(x["name"])
            n = series[joined.name(x["name"])]
            touch(c, r["label"], joined.variants(x["variants"], known=True) or doc_variants, n if n > 1 else None)
            c["kind"] = c["kind"] or x["kind"]
            c["parent"] = c["parent"] or parents.get(c["name"], "") or (joined.name(x["parent"]) if x["parent"] else "")
        members: dict[str, set[str]] = {}  # the numbered members of a series this document names
        for f in r["facts"]:
            members.setdefault(_stem(f["about"]), set()).add(re.sub(r"[^a-z0-9]+", " ", f["about"].lower()).strip())
        for f in r["facts"]:
            c = card(f["about"])
            vs = joined.variants(f["variants"]) or doc_variants
            touch(c, r["label"], [])
            fid = "F" + hashlib.sha256(
                f"{r['uri']}|{f['line']}|{','.join(vs)}|{f['about']}|{f['attribute']}|{f['value']}".encode()
            ).hexdigest()[:10]
            subject = f["about"] if len(members[_stem(f["about"])]) > 1 and re.search(r"\d$", f["about"]) else ""
            c["facts"].append({"id": fid, "attribute": f["attribute"], "value": f["value"], "variants": vs,
                               "subject": subject, "source": f"{r['label']}:{f['line']}", "doc": r["label"]})
        for i in r["interfaces"]:
            item = {**i, "variants": doc_variants, "source": f"{r['label']}:{i['line']}"}
            for end in {joined.name(i["from"]), joined.name(i["to"])} - {""}:
                card(end)["interfaces"].append(item)
    for a in added(db) if extra is None else extra:
        if a["kind"] == "fact" and a.get("about"):
            c = card(a["about"])
            for v in joined.variants(a.get("variants") or [], known=True):
                c["variants"].setdefault(v, 0)
            for src in a["sources"]:
                touch(c, src["label"], [])
            c["facts"].append({"id": a["id"], "attribute": "", "value": a["text"], "subject": "",
                               "variants": joined.variants(a.get("variants") or []),
                               "source": ", ".join(s["at"] for s in a["sources"]), "doc": a["sources"][0]["label"]})
    return out


def _names(db) -> dict[str, dict]:
    """Every component name of the records with its documents, attributes, parent and kinds."""
    seen: dict[str, dict] = {}
    for r in records(db):
        for x in r["components"]:
            e = seen.setdefault(x["name"], {"docs": set(), "attrs": set(), "parent": "", "kinds": set()})
            e["docs"].add(r["label"])
            e["kinds"].add(x["kind"])
            e["parent"] = e["parent"] or x["parent"]
        for f in r["facts"]:
            e = seen.setdefault(f["about"], {"docs": set(), "attrs": set(), "parent": "", "kinds": set()})
            e["docs"].add(r["label"])
            e["attrs"].add(f["attribute"])
    return seen


def _to_join(names: list[str], seen: dict[str, dict]) -> list[str]:
    """In a large collection, the names that can have a twin, the most used first: names of several documents,
    abbreviations, and names that share a rare word with another. The others stay as they are."""
    by_word: dict[str, set[str]] = {}
    for n in names:
        for w in set(_key(n).split()):
            by_word.setdefault(w, set()).add(n)
    twin = [n for n in names if len(seen[n]["docs"]) > 1 or re.fullmatch(r"[A-Z][A-Z0-9/\-]{1,7}", n)
            or any(1 < len(by_word[w]) <= 12 for w in _key(n).split() if len(w) > 2)]
    twin.sort(key=lambda n: (-len(seen[n]["docs"]), -len(seen[n]["attrs"]), n))
    return twin


def _absorb(entries: list[dict]) -> list[dict]:
    """Entries of which one names another among its aliases become one entry."""
    out: list[dict] = []
    for e in entries:
        host = next((o for o in out if e["name"] in o["aliases"] or o["name"] in e["aliases"]), None)
        if host is None:
            out.append(e)
        else:
            host["aliases"] = sorted({*host["aliases"], *e["aliases"], e["name"]} - {host["name"]})
            for k, v in e.items():
                host[k] = host.get(k) or v
    return out


def _join_names(chat, db, old: dict) -> dict:
    """One call per `JOIN_NAMES` component names; each sees the names already decided."""
    recs, seen = records(db), _names(db)
    names, spelled = [], set()
    for n in sorted(seen, key=lambda n: -len(seen[n]["docs"])):  # one spelling of each name is enough
        if seen[n]["kinds"] != {"signal"} and _key(n) not in spelled:
            spelled.add(_key(n))
            names.append(n)
    if len(names) > JOIN_NAMES:
        names = _to_join(names, seen)
    names[:JOIN_NAMES] = sorted(names[:JOIN_NAMES], key=lambda n: (_key(n), n))  # the main names decide first
    names[JOIN_NAMES:] = sorted(names[JOIN_NAMES:], key=lambda n: (_key(n), n))
    if len(names) <= JOIN_NAMES:  # one call sees all names: join afresh, or early names stay split for ever
        old = {}
    raw = sorted({v for r in recs for v in [*r["variants"], *(v for c in r["components"] for v in c["variants"])]})
    where = {}
    for v in raw:
        docs = sorted({r["label"] for r in recs if v in r["variants"]})[:3]
        of = sorted({c["name"] for r in recs for c in r["components"] if v in c["variants"]})[:4]
        where[v] = ", ".join(docs) or f"only of {', '.join(of)}"
    data = {"variants": [dict(v) for v in old.get("variants", [])],
            "components": [dict(c) for c in old.get("components", [])]}
    for at in range(0, max(1, len(names)), JOIN_NAMES):
        listing = "\n".join(
            f"- {n}" + (f" (part of {seen[n]['parent']})" if seen[n]["parent"] else "")
            + f" | {', '.join(sorted(a for a in seen[n]['attrs'] if a)[:8])} | {', '.join(sorted(seen[n]['docs'])[:4])}"
            for n in names[at:at + JOIN_NAMES])
        words = {w for n in names[at:at + JOIN_NAMES] for w in _key(n).split() if len(w) > 2}
        near = [c for i, c in enumerate(data["components"])
                if i < 100 or words & {w for n in [c["name"], *c.get("aliases", [])] for w in _key(n).split()}]
        known = "\n".join(f"- {c['name']}: {', '.join(c.get('aliases', [])[:6])}" for c in near[:300])
        obj = _ask(chat, JOIN, "Variant strings found (documents limited to them):\n"
                   + ("\n".join(f"- {v} ({where[v]})" for v in raw[:200]) or "- none")
                   + f"\n\nVariants already known: {', '.join(v['name'] for v in data['variants']) or 'none'}"
                   + f"\nNames already known:\n{known or '- none'}\n\n"
                   + f"Component names (name | attributes stated | documents):\n{listing}")
        for kind, keep in (("variants", "summary"), ("components", "parent")):
            by_name = {e["name"]: e for e in data[kind]}
            for x in obj.get(kind) or []:
                if isinstance(x, dict) and _text(x.get("name")):
                    e = by_name.setdefault(_text(x["name"]), {"name": _text(x["name"]), "aliases": [], keep: ""})
                    e["aliases"] = sorted({*e["aliases"], *_strings(x.get("aliases"))} - {e["name"]})
                    e[keep] = _text(x.get(keep)) or e.get(keep, "")
            data[kind] = _absorb(list(by_name.values()))
    return data


def _overview(chat, db, data: dict) -> dict:
    """What matters in the whole collection: one call over the documents' roles and the largest cards."""
    cs = [c for c in cards(db, Joined(data), extra=[]).values() if c["kind"] != "signal"]
    cs.sort(key=lambda c: (-len(c["docs"]), -len(c["facts"])))
    recs = sorted(records(db), key=lambda r: -len(r["facts"]))
    docs = "\n".join(f"- {r['label']}: {r['role']}; {len(r['facts'])} facts" + (f"; for {', '.join(r['variants'])}" if r["variants"] else "")
                     + (f"; authority for {'; '.join(r['authority_for'][:2])}" if r["authority_for"] else "") for r in recs[:200])
    comps = "\n".join(f"- {c['name']} ({c['kind'] or 'other'}; {_variants(c['variants']) or 'variant not stated'}): "
                      f"{', '.join(sorted({f['attribute'] for f in c['facts'] if f['attribute']})[:8])}" for c in cs[:300])
    obj = _ask(chat, OVERVIEW, "Variants:\n" + "\n".join(f"- {v['name']}: {v['summary']}" for v in data["variants"])
               + f"\n\nDocuments:\n{docs}\n\nComponents (kind; variants): attributes stated\n{comps}")
    labels, names = {r["label"] for r in recs}, {c["name"] for c in cs}
    return {"system": _text(obj.get("system")), "main": [n for n in _strings(obj.get("main")) if n in names],
            "key_documents": [{"document": _text(d.get("document")).strip("`"), "for": _text(d.get("for"))}
                              for d in obj.get("key_documents") or []
                              if isinstance(d, dict) and _text(d.get("document")).strip("`") in labels],
            "not_covered": _strings(obj.get("not_covered"))}


def _find_conflicts(chat, db, data: dict, old: dict, workers: int) -> list[dict]:
    """Ask for contradictions within each component stated by two sources or more. Blocks that did not
    change since the last build keep their answer."""
    blocks = []
    for c in cards(db, Joined(data), extra=[]).values():
        if len({f["source"] for f in c["facts"]}) < 2:
            continue
        blocks.append(f"## {c['name']}\n" + "\n".join(
            f"{f['id']} [{', '.join(f['variants']) or 'variant not stated'}] {f['subject'] + ' ' if f['subject'] else ''}"
            f"{f['attribute']}: {f['value']} ({f['source']})" for f in c["facts"]))
    packs, cur = [], ""
    for b in blocks:
        if cur and len(cur) + len(b) > CONFLICT_CHARS:
            packs.append(cur)
            cur = ""
        cur += b + "\n\n"
    packs += [cur] if cur else []
    cache = old.get("conflict_cache", {})
    keys = [hashlib.sha256(p.encode()).hexdigest()[:16] for p in packs]

    def run(i):
        if keys[i] in cache:
            return cache[keys[i]]
        got = []
        known = set(re.findall(r"^(F[0-9a-f]{6,10}) ", packs[i], re.M))
        for x in _ask(chat, CONFLICTS, packs[i]).get("conflicts") or []:
            ids = [f for f in _strings(x.get("ids")) if f in known] if isinstance(x, dict) else []
            if len(set(ids)) >= 2:
                got.append({"about": _text(x.get("about")), "ids": ids, "what": _text(x.get("what"))})
        return got

    with ThreadPoolExecutor(workers) as ex:
        found = list(ex.map(run, range(len(packs))))
    data["conflict_cache"] = dict(zip(keys, found))
    return [c for part in found for c in part]


# ---------------------------------------------------------------- build


async def _triage(kb, chat, files: list[dict], about: str, log) -> dict[str, str]:
    """uri -> read | background | off, decided from names and headings, `TRIAGE_DOCS` documents per call.
    Kept in ``triage.json``; only documents it does not know yet are judged, unless the subject changed."""
    from .surf import doc_label

    path = _dir(kb.root) / "triage.json"
    old = _read(path, {})
    if about and about != old.get("subject"):
        old = {"subject": about}
    kept = {f["name"]: old["documents"][f["name"]] for f in files if f["name"] in old.get("documents", {})}
    subject, new = old.get("subject", ""), [f for f in files if f["name"] not in kept]
    if new:
        heads: dict[str, list[tuple]] = {}
        wanted = {f["name"] for f in new}
        for n in map(store.node_props, await store.nodes_of(kb, "DocSection", sorted(wanted))):
            path_ = str(n.get("path") or "").split(" › ")
            if len(path_) == 2:  # the chapters; the title is in the label
                heads.setdefault(n["name"], []).append((int(n.get("offset") or 0), path_[1]))
        for at in range(0, len(new), TRIAGE_DOCS):
            part = new[at:at + TRIAGE_DOCS]
            listing = "\n".join(f"{i}. {doc_label(f['name'], str(f.get('title') or ''))}: {', '.join(h for _, h in sorted(heads.get(f['name'], []))[:10])[:260]}"
                                for i, f in enumerate(part, 1))
            obj = _ask(chat, TRIAGE, f"Subject: {subject or 'not given, infer it'}\n\nDocuments:\n{listing}")
            subject = subject or _text(obj.get("subject"))
            nums = {k: {int(x) for x in obj.get(k) or [] if str(x).isdigit()} for k in ("read", "background")}
            for i, f in enumerate(part, 1):
                kept[f["name"]] = "read" if i in nums["read"] else "background" if i in nums["background"] else "off"
        with _lock(kb.root):
            _write(path, {"subject": subject, "documents": kept})
        n = list(kept.values())
        log(f"docmem map: subject: {subject}; {n.count('read')} documents to read, {n.count('background')} background, {n.count('off')} off topic")
    return kept


def _auth_errors() -> tuple[type[BaseException], ...]:
    errs: list[type[BaseException]] = []
    for mod_name in ("openai", "anthropic"):
        try:
            mod = __import__(mod_name)
        except ImportError:
            continue
        for attr in ("AuthenticationError", "PermissionDeniedError", "CredentialsError"):
            cls = getattr(mod, attr, None)
            if isinstance(cls, type) and issubclass(cls, BaseException):
                errs.append(cls)
    return tuple(errs)


def _transient_errors() -> tuple[type[BaseException], ...]:
    from . import sources

    errs: list[type[BaseException]] = [ValueError, OSError, TimeoutError, ConnectionError, sources.SourceUnavailable]
    try:
        import http.client

        errs.append(http.client.HTTPException)
    except ImportError:
        pass
    for mod_name in ("openai", "anthropic"):
        try:
            mod = __import__(mod_name)
        except ImportError:
            continue
        cls = getattr(mod, "APIError", None)
        if isinstance(cls, type) and issubclass(cls, BaseException):
            errs.append(cls)
    return tuple(errs)


async def build(kb, chat, *, workers: int = 4, only: str = "", limit: int = 0, force: bool = False,
                join: bool = True, about: str = "", every: bool = False, log=store.log) -> dict:
    """Bring the map up to date: read the documents that are new or changed since the last build (those
    whose path contains ``only``, at most ``limit``), drop those gone, then join. Interrupted, it keeps
    every document it finished. A large collection is first sorted (`_triage`), and only documents about its
    subject are read, unless ``every``. While another build of the same map runs, it waits."""
    async with _only_build(kb.root, log):
        return await _build(kb, chat, workers=workers, only=only, limit=limit, force=force, join=join, about=about,
                            every=every, log=log)


async def _build(kb, chat, *, workers: int, only: str, limit: int, force: bool, join: bool, about: str, every: bool,
                 log) -> dict:
    from . import documents, sources
    from .local_llm import LocalChat
    from .surf import doc_label

    if isinstance(chat, LocalChat):
        workers = 1
    workers = max(1, workers)
    sources.begin_query()

    db, t0 = kb.root, time.time()
    files = [store.node_props(n) for n in await store.nodes_of(
        kb, "DocFile", [str(r["name"]) for r in kb._rows(kb._nodes, "type = 'DocFile'")])]
    have = {r["uri"]: r for r in records(db)}
    st = {"documents": len(files), "read": 0, "unchanged": 0, "removed": 0, "failed": 0, "empty": 0, "claims_rejected": 0}
    for uri in set(have) - {f["name"] for f in files}:
        _doc_file(db, uri).unlink(missing_ok=True)
        st["removed"] += 1
    sort = await _triage(kb, chat, files, about, log) if (about or len(files) >= TRIAGE_FROM) and not every else {}
    if sort:
        st["not_read"] = sum(sort[f["name"]] != "read" for f in files)
    todo = []
    for f in sorted(files, key=lambda f: f["name"]):
        old = have.get(f["name"])
        if not force and old and old["sha256"] == f.get("sha256") and old["version"] == VERSION:
            st["unchanged"] += 1
        elif sort.get(f["name"], "read") != "read":
            continue
        elif only.lower() in f["name"].lower() or only.lower() in str(f.get("title") or "").lower():
            todo.append(f)
    todo = todo[:limit] if limit else todo
    others = ", ".join(doc_label(f["name"], str(f.get("title") or "")) for f in files[:150])
    texts: dict[str, dict[int, str]] = {}
    auth_errs = _auth_errors()
    transient_errs = _transient_errors()

    def one(f):
        lines = texts.pop(f["name"])
        label = doc_label(f["name"], str(f.get("title") or ""))
        base = {"uri": f["name"], "label": label, "sha256": f.get("sha256"), "version": VERSION,
                "read_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        if sum(map(len, lines.values())) < 40:
            return {**base, **checked_record({"role": "nearly empty"}, {})}, None
        try:
            return {**base, **extract(chat, label, lines, others)}, None
        except auth_errs:
            raise
        except transient_errs as e:
            return None, f"{label}: {e}"

    todo.sort(key=lambda f: -int(f.get("size") or 0))  # the long ones first, so that none is left to run alone
    done = 0
    with ThreadPoolExecutor(workers) as ex:
        waiting: dict = {}
        queue = list(todo)
        while queue or waiting:
            while queue and len(waiting) < 2 * workers:  # texts are loaded as they are needed
                f = queue.pop(0)
                label = doc_label(f["name"], str(f.get("title") or ""))
                try:
                    d = await documents.document(kb, f["name"])
                except (ValueError, OSError, sources.SourceUnavailable) as e:
                    done += 1
                    st["failed"] += 1
                    log(f"docmem map: not read: {label}: {e}"[:300])
                    continue
                lines = numbered_lines(
                    d["passages"], rows=any(str(p["path"]).startswith("Rows of ") for p in d["passages"]))
                if not lines and any(p.get("status") == "unavailable" for p in d["passages"]):
                    done += 1
                    st["failed"] += 1
                    log(f"docmem map: not read: {label}: source unavailable"[:300])
                    continue
                texts[f["name"]] = lines
                waiting[ex.submit(one, f)] = f
            if not waiting:
                continue
            for job in wait(waiting, return_when=FIRST_COMPLETED).done:
                f, (rec, err) = waiting.pop(job), job.result()
                done += 1
                if rec is None:
                    st["failed"] += 1
                    log(f"docmem map: not read: {err}"[:300])
                    continue
                _write(_doc_file(db, f["name"]), rec)
                st["empty" if rec["role"] == "nearly empty" else "read"] += 1
                st["claims_rejected"] += rec["rejected"]
                log(f"docmem map: [{done}/{len(todo)}] {rec['label']}: {len(rec['components'])} components, {len(rec['facts'])} facts")
    if join and records(db):
        joined_path = _dir(db) / "joined.json"
        old = _read(joined_path, {})
        docs_newer = bool(old) and joined_path.exists() and any(
            p.stat().st_mtime_ns > joined_path.stat().st_mtime_ns for p in (_dir(db) / "docs").glob("*.json")
        )
        if st["read"] or st["removed"] or not old or force or docs_newer:
            data = _join_names(chat, db, {} if force else old)
            log(f"docmem map: names joined, {len(data['variants'])} variants ({time.time() - t0:.0f} s)")
            data.update(_overview(chat, db, data))
            log(f"docmem map: overview written, looking for conflicts ({time.time() - t0:.0f} s)")
            data["conflicts"] = _find_conflicts(chat, db, data, {} if force else old, workers)
            data["built_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            with _lock(db):
                _write(joined_path, data)
    cs = cards(db)
    st.update(components=len(cs), facts=sum(len(c["facts"]) for c in cs.values()),
              conflicts=len(_read(_dir(db) / "joined.json", {}).get("conflicts", [])), added=len(added(db)),
              model_calls=chat.usage["calls"], seconds=round(time.time() - t0, 1))
    return st


# ---------------------------------------------------------------- additions


async def add(kb, text: str, *, about: str = "", handles: list[str] = (), session: str = "default",
              variants: list[str] = (), kind: str = "fact", target: str = "", searched: list[str] = ()) -> dict:
    """Add what a reader found: a ``fact``, a ``conflict`` (two sources), a ``gap`` (three searches that
    found nothing) or ``wrong`` (a map entry its source contradicts). Returns {"added": id} or {"error"}."""
    from . import documents, sources, surf

    text = _text(text)
    if len(text) < 8:
        return {"error": "say what the source states in a short sentence"}
    if len(text) > 400:
        return {"error": "one fact per addition, at most 400 characters"}
    if kind in ("fact", "conflict") and not about:
        return {"error": "--about names the component the statement is about"}
    if kind == "gap" and len({catalog.norm_term(s) for s in searched if s.strip()}) < 3:
        return {"error": "a gap needs three different searches that found nothing: --searched \"...\" three times"}
    if kind == "wrong" and target not in known_ids(kb.root):
        return {"error": f"--wrong {target}: no such entry in the map (`docmem map show \"<component>\"` lists the IDs)"}
    need = {"fact": 1, "wrong": 1, "conflict": 2, "gap": 0}[kind]
    handles = list(dict.fromkeys(h.upper() for h in handles))
    if len(handles) < need:
        return {"error": f"a {kind} needs {need} --from handle(s) that you have read"}
    sess = surf.load_session(kb.root, session)
    sources.begin_query()
    sources_, whole = [], ""
    for h in handles:
        item = sess["handles"].get(h)
        if item is None or item.get("status") != "ok" or surf._read_key(item) not in sess["read_keys"]:
            return {"error": f"{h} has not been read with [status: ok] in this session; run `docmem read {h}` first"}
        res = await surf.read_target(kb, h, session=session, full=True, raw=True, max_bytes=10_000_000, no_learn=True)
        if res["status"] != "ok":
            return {"error": f"{h} no longer reads back ({res['status']})"}
        whole += "\n" + res["text"]
        label = surf.doc_label(item["uri"], item.get("path", ""))
        doc = await documents.document(kb, item["uri"])
        lines = numbered_lines(doc["passages"], rows=any(str(p["path"]).startswith("Rows of ") for p in doc["passages"]))
        sources_.append({"uri": item["uri"], "doc_sha256": item.get("doc_sha256", ""), "label": label,
                         "at": f"{label}:{_best_line(text, lines, res['text']) or item.get('line') or 1}"})
    if kind != "gap":
        missing = check_numbers(text, whole)
        if missing:
            return {"error": f"{missing!r} is not in the text of {', '.join(handles)}; quote the source's own numbers"}
    if not variants and sources_:  # a document limited to one variant speaks for that variant
        own = [set(Joined(_read(_dir(kb.root) / "joined.json", {})).variants(r["variants"], known=True))
               for s in sources_ for r in [_read(_doc_file(kb.root, s["uri"]), {"variants": []})]]
        variants = sorted(set.union(*own)) if all(own) else []
    with _lock(kb.root):
        same = _duplicate(kb.root, text, about, kind, target)
        if same:
            return {"error": f"already in the map: {same}"}
        rec = {"id": "A" + hashlib.sha256(f"{kind}|{about}|{target}|{text}".encode()).hexdigest()[:10], "kind": kind,
               "about": about, "text": text, "variants": list(variants), "sources": sources_, "target": target,
               "searched": list(searched), "ts": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        with (_dir(kb.root) / "added.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return {"added": rec["id"], "kind": kind, "about": about}


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9][a-z0-9.\-]*", text.lower()) if len(w) > 2}


def _best_line(claim: str, lines: dict[int, str], shown: str) -> int | None:
    """The line, among those the reader was shown, that shares most numbers and words with the claim."""
    mine, nums = _words(claim), _numbers(claim)
    best, at = 1, None
    for n, line in lines.items():
        if line.strip() in shown:
            score = len(mine & _words(line)) + 2 * len(nums & _numbers(line))
            if score > best:
                best, at = score, n
    return at


def known_ids(db) -> set[str]:
    return {f["id"] for c in cards(db).values() for f in c["facts"]} | {a["id"] for a in added(db)}


def _duplicate(db, text: str, about: str, kind: str, target: str) -> str:
    """An entry that already says this: for a fact, one on the same card with the same numbers and most of
    the same words."""
    mine = _words(text)
    if kind != "fact":
        for a in added(db):
            if a["kind"] == kind and (a.get("target") or "") == target and len(mine & _words(a["text"])) > 0.7 * len(mine):
                return a["text"]
        return ""
    name, c = find_card(cards(db), about)
    for f in (c or {"facts": []})["facts"]:
        theirs = _words(f"{f['attribute']} {f['value']}")
        if _numbers(text) == _numbers(f["value"]) and mine and theirs and len(mine & theirs) >= 0.7 * min(len(mine), len(theirs)):
            return f"{f['id']} {name} {f['attribute']}: {f['value']}"
    if c and mine:  # said piece by piece on the card
        card = render_card(db, name)
        nums = set().union(*(_numbers(ln) for ln in card.splitlines()))
        if _numbers(text) <= nums and len(mine & _words(card)) >= 0.85 * len(mine):
            return f"the card of {name} states all of this already"
    return ""


async def stale_ids(kb) -> set[str]:
    """Additions whose source document has changed or left the KB since."""
    adds = added(kb.root)
    uris = sorted({s["uri"] for a in adds for s in a["sources"]})
    now = {n["name"]: n.get("sha256") for n in (await store.nodes_of(kb, "DocFile", uris) if uris else [])}
    return {a["id"] for a in adds
            if any(s["uri"] not in now or (s["doc_sha256"] and now[s["uri"]] != s["doc_sha256"]) for s in a["sources"])}


# ---------------------------------------------------------------- showing


def find_card(cs: dict[str, dict], query: str) -> tuple[str, dict | None]:
    """The card a name means: exact, by any of its names, else the one whose name holds all its words."""
    k = _key(query)
    for name, c in cs.items():
        if k in {_key(name), *(_key(n) for n in c["names"])}:
            return name, c
    for name, c in cs.items():
        if _stem(query) == _key(name) and any(_stem(n) == _key(name) for n in c["names"]):
            return name, c
    words = set(k.split())
    fits = [(len(_key(n).split()), -len(c["facts"]), n) for n, c in cs.items()
            if words and any(words <= set(_key(x).split()) for x in [n, *c["names"]])]
    if fits:
        name = min(fits)[2]
        return name, cs[name]
    return query, None


def _variants(vs: dict[str, int]) -> str:
    return ", ".join(v + (f" ×{n}" if n else "") for v, n in sorted(vs.items()))


def _cut(items: list, n: int, more: str) -> list[str]:
    return items[:n] + ([f"- … {len(items) - n} more: {more}"] if len(items) > n else [])


LISTS = ("documents", "components", "interfaces", "conflicts", "gaps", "open")


def _having(lines: list[str], words: str) -> list[str]:
    """The lines with any of the words, those with the most of them first; plural and case do not matter."""
    want = {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in re.findall(r"[a-z0-9.\-]+", words.lower())}
    if not want:
        return lines
    n = {ln: sum(w in ln.lower() for w in want) for ln in lines}
    return sorted((ln for ln in lines if n[ln]), key=lambda ln: -n[ln])


def render(db, stale: set[str] = frozenset(), only: str = "", words: str = "", page: int = 1) -> str:
    """The overview, or with ``only`` one of `LISTS` in full (with ``words``: the entries that have them). Every section has a cap, so it stays a page however far the map grows; the rest is
    in the cards."""
    data = _read(_dir(db) / "joined.json", {})
    joined = Joined(data)
    recs, cs, adds = records(db), cards(db, joined), added(db)
    if not recs and not adds:
        return "No system map yet. `docmem map build` makes one (one model call per document); until then `docmem map add` starts one."
    facts = {f["id"]: f for c in cs.values() for f in c["facts"]}
    wrong = {a["target"] for a in adds if a["kind"] == "wrong"}
    out = ["# System map", data.get("system") or "", "", "## Variants"]
    out += [f"- **{v['name']}**: {v['summary']}" for v in data.get("variants", [])] or ["- none named"]
    out += ["", "## Documents (what each is the authority for)"]
    by_label = {r["label"]: r for r in recs}
    key = data.get("key_documents", [])
    out += [f"- `{d['document']}`: {by_label[d['document']]['role'] if d['document'] in by_label else ''}. **Use for: {d['for']}**" for d in key]
    rest = [r for r in recs if r["label"] not in {d["document"] for d in key} and r["role"] != "nearly empty"]
    full = {"documents": [f"- `{r['label']}`: {r['role']}" for r in sorted(recs, key=lambda r: -len(r["facts"]))]}
    out += _cut([f"- `{r['label']}`: {r['role']}" for r in sorted(rest, key=lambda r: -len(r["facts"])) if r["facts"]], 30,
                "`docmem map show --list documents`")
    bare = [f"`{r['label']}`" for r in rest if not r["facts"]]
    if bare:
        out.append(f"- no facts in: {', '.join(bare[:12])}" + (f" and {len(bare) - 12} more" if len(bare) > 12 else ""))
    out += ["", "## Components (`docmem map show \"<name>\"` gives the facts and sources)"]
    main = [cs[n] for n in dict.fromkeys(joined.name(n) for n in data.get("main", [])) if n in cs]
    others = sorted((c for c in cs.values() if c not in main and (c["kind"] not in ("system", "signal", "") or not recs)),
                    key=lambda c: (-len(c["docs"]), -len(c["facts"])))
    out += [f"- {c['name']}" + (f" [{_variants(c['variants'])}]" if c["variants"] else "")
            + (f", in {c['parent']}" if c["parent"] and c["parent"] != c["name"] else "")
            + f": {len(c['facts'])} facts" for c in main or others[:45]]
    if main and others:
        out.append(f"- also: {', '.join(c['name'] for c in others[:40])}"
                   + (f" and {len(others) - 40} more (`docmem map show --list components`)" if len(others) > 40 else ""))
    seen, links = set(), []
    for r in recs:
        for i in r["interfaces"]:
            k = (_key(i["name"] or i["medium"]), joined.name(i["from"]), joined.name(i["to"]))
            if k not in seen and i["from"] and i["to"]:  # one end only: in the card of that component
                seen.add(k)
                ends = " → ".join(x for x in (joined.name(i["from"]), joined.name(i["to"])) if x)
                links.append(f"- {i['name'] or i['medium']}: {ends}" + (f" ({i['details']})" if i["details"] else "")
                             + f" `{r['label']}:{i['line']}`")
    out += ["", "## Interfaces"] + (_cut(links, 25, "in the component cards, or `docmem map show --list interfaces --words \"<words>\"`") or ["- none stated"])
    out += ["", "## Sources that disagree"]
    conf = []
    for c in data.get("conflicts", []):
        src = [facts[i]["source"] for i in c["ids"] if i in facts and i not in wrong]
        if len(src) >= 2:
            conf.append(f"- **{c['about']}**: {c['what']} (`{'` vs `'.join(dict.fromkeys(src))}`)")
    conf += [f"- **{a['about']}**: {a['text']} (`{'` vs `'.join(s['at'] for s in a['sources'])}`)"
             for a in adds if a["kind"] == "conflict" and a["id"] not in stale | wrong]
    out += _cut(conf, 20, "in the component cards, or `docmem map show --list conflicts`") or ["- none found"]
    out += ["", "## Not covered (search before you rely on this)"]
    gaps = [f"- {g}" for g in data.get("not_covered", [])]
    gaps += [f"- {a['text']} (reader searched: {'; '.join(a['searched'][:4])}) {a['id']}"
             for a in adds if a["kind"] == "gap" and a["id"] not in wrong]
    out += _cut(gaps, 20, "`docmem map show --list gaps`") or ["- nothing recorded"]
    said_open = [f"- {o} (`{r['label']}`)" for r in recs for o in r["open"]]
    if said_open:
        out += ["", "## Open or broken, according to the documents"] + _cut(said_open, 15, "`docmem map show --list open --words \"<words>\"`")
    if only:
        full |= {"components": [f"- {c['name']}: {len(c['facts'])} facts" for c in cs.values()],
                 "interfaces": links, "conflicts": conf, "gaps": gaps, "open": said_open}
        some = _having(full[only], words)
        pages, size = [[]], 0
        for ln in some:
            if size + len(ln) > PAGE_CHARS and pages[-1]:
                pages.append([])
                size = 0
            pages[-1].append(ln)
            size += len(ln) + 1
        page = min(max(page, 1), len(pages))
        head = f"# {only}: {len(some)}" + (f" of {len(full[only])}, those with {words!r}" if words else "")
        more = f"Next: the same command with `--page {page + 1}`" + ("" if words else ", or `--words \"<words>\"` for fewer") + "."
        return "\n".join([head + (f" (page {page} of {len(pages)})" if len(pages) > 1 else ""), *pages[page - 1],
                          *([more] if page < len(pages) else [])])
    n = sum(a["id"] not in stale for a in adds)
    if not recs:
        out[1] = "Made only from what readers added; `docmem map build` reads all documents."
    left = [u for u, k in _read(_dir(db) / "triage.json", {}).get("documents", {}).items() if k != "read"]
    if left:
        out += ["", f"{len(left)} documents on other subjects are not in this map; `docmem find` searches them too."]
    out += ["", f"Built from {len(recs)} documents; {len(facts)} facts, {n} additions by readers"
            + (f", {len(stale)} stale" if stale else "") + "."]
    return "\n".join(out)


def render_card(db, query: str, stale: set[str] = frozenset(), words: str = "") -> str:
    """The card of the component a name means; with ``words`` only the facts and interfaces that have them."""
    data = _read(_dir(db) / "joined.json", {})
    cs = cards(db, Joined(data))
    name, c = find_card(cs, query)
    if c is None:
        asked = set(_key(query).split())
        near = [n for n in cs if asked & set(_key(n).split())][:8]
        return f"No component {query!r} in the map." + (f" Close: {', '.join(near)}." if near else "") + \
            " Use `docmem find`, and `docmem map add` for what you find."
    adds = added(db)
    wrong = {a["target"]: a for a in adds if a["kind"] == "wrong"}
    out = [f"# {name}"]
    if c["names"]:
        out.append(f"Also called: {', '.join(c['names'][:12])}")
    if c["variants"]:
        out.append(f"In variants: {_variants(c['variants'])}")
    if c["parent"] and c["parent"] != name:
        out.append(f"Part of: {c['parent']}")
    if all(f["id"].startswith("A") for f in c["facts"]):
        out.append("**Only what readers happened to add. Search for the rest, and for sources that disagree.**")
    parts = [n for n, x in cs.items() if x["parent"] == name and n != name]
    if parts:
        out.append(f"Has parts: {', '.join(parts[:20])}")
    own = set(_key(name).split())
    like = [f"{n} ({len(x['facts'])})" for n, x in cs.items() if n != name and n not in parts and x["facts"]
            and (own <= set(_key(n).split()) or set(_key(n).split()) <= own)]
    if like:
        out.append(f"See also the cards: {', '.join(like[:8])}")
    lines: list[str] = []
    groups: dict[tuple, list[dict]] = {}
    for f in sorted(c["facts"], key=lambda f: (f["attribute"].lower(), f["value"])):
        groups.setdefault((f["attribute"].lower(), f["value"], f["id"] in wrong, f["id"] in stale), []).append(f)
    for same in groups.values():  # one line for a value that several documents, variants or members share
        f = same[0]
        mark = ""
        if f["id"] in wrong:
            mark = f" **REPORTED WRONG: {wrong[f['id']]['text']}**"
        elif f["id"] in stale:
            mark = " **STALE: its document changed, read it again**"
        vs = list(dict.fromkeys(v for x in same for v in x["variants"]))
        who = sorted({re.sub(r"[_\s]+", " ", x["subject"]).capitalize() for x in same if x["subject"]})
        lines.append(f"- {f['id']} " + (f"{', '.join(who)}: " if who else "") + (f"{f['attribute']}: " if f["attribute"] else "") + f["value"]
                   + (f" [{', '.join(vs)}]" if vs else "") + " `" + "`, `".join(dict.fromkeys(x["source"] for x in same)) + "`" + mark)
    some = _having(lines, words)
    out += ["", "## Facts (ID, statement, [variant], source)" + (f": {len(some)} of {len(lines)}, those with {words!r}" if words else "")]
    if len(some) > LONG_CARD:
        out.append(f"{len(some)} facts. `docmem map show \"{name}\" --words \"mass thrust\"` gives only those with one of the words.")
    out += some
    if words:  # the mass of an assembly is often stated for its parts
        of_parts = [f"- {n}: " + (f"{f['attribute']}: " if f["attribute"] else "") + f["value"]
                    + (f" [{', '.join(f['variants'])}]" if f["variants"] else "") + f" `{f['source']}`"
                    for n in parts for f in cs[n]["facts"] if f["id"] not in stale | set(wrong)]
        of_parts = _having(of_parts, words)
        out += ["", "## The same words in the cards of its parts", *_cut(of_parts, 40, "in the cards of the parts")] if of_parts else []
    if c["interfaces"]:
        links = [
            f"- {i['name'] or i['medium']}: {i['from']} → {i['to']}" + (f", {i['medium']}" if i["name"] and i["medium"] else "")
            + (f" ({i['details']})" if i["details"] else "") + f" `{i['source']}`" for i in c["interfaces"]]
        links = _having(links, words)
        out += ["", "## Interfaces", *links] if links else []
    ids = {f["id"] for f in c["facts"]}
    conf = [f"- {x['what']} ({', '.join(x['ids'])})" for x in data.get("conflicts", []) if ids & set(x["ids"])]
    conf += [f"- {a['text']} (`{'` vs `'.join(s['at'] for s in a['sources'])}`)" for a in adds
             if a["kind"] == "conflict" and find_card(cs, a["about"])[0] == name
             and a["id"] not in stale and a["id"] not in wrong]
    if conf:
        out += ["", "## Sources that disagree"] + conf
    out += ["", f"Sources: {', '.join(f'`{d}`' for d in c['docs'])}. Check a fact with `docmem read <source>`, for example "
            f"`docmem read {c['facts'][0]['source'].split(', ')[0]}`." if c["facts"] else ""]
    return "\n".join(out)


def main(argv=None) -> None:
    from .surf import DEFAULT_SESSION, add_db_argument

    ap = argparse.ArgumentParser(prog="docmem map", description=__doc__.split("\n\n")[0],
                                 epilog="The model is DOCMEM_API_BASE/DOCMEM_MODEL, or the command in DOCMEM_LLM_CMD.")
    sub = ap.add_subparsers(dest="action", required=True)
    b = sub.add_parser("build", help="read new and changed documents and join them into the map")
    add_db_argument(b)
    b.add_argument("--workers", type=int, default=4, help="model calls at a time (default 4)")
    b.add_argument("--only", default="", help="only documents whose path or title contains this text")
    b.add_argument("--limit", type=int, default=0, help="read at most N documents now (the next build goes on)")
    b.add_argument("--about", default="", help="the system the map is about; documents on other subjects are not read "
                   f"(a collection of {TRIAGE_FROM} documents or more is sorted anyway, the subject inferred)")
    b.add_argument("--every", action="store_true", help="read every document, whatever its subject")
    b.add_argument("--force", action="store_true", help="read unchanged documents again and join from nothing")
    b.add_argument("--model")
    b.add_argument("--api-base")
    b.add_argument("--api-key")
    s = sub.add_parser("show", help="the overview, or the card of one component")
    add_db_argument(s)
    s.add_argument("component", nargs="*", help="component names; none = the overview")
    s.add_argument("--list", default="", choices=LISTS, help="one section of the overview in full")
    s.add_argument("--words", default="", help="only entries that have one of these words (with a component or --list)")
    s.add_argument("--page", type=int, default=1, help="page of a long --list")
    s.add_argument("--all", action="store_true", help="the same as --list components")
    d = sub.add_parser("add", help="add something you read that the map lacks")
    add_db_argument(d)
    d.add_argument("text", help="one short statement with the source's own numbers")
    d.add_argument("--about", default="", help="the component it is about")
    d.add_argument("--from", dest="handles", action="append", default=[], help="a handle you read (repeatable)")
    d.add_argument("--variant", action="append", default=[], help="variant it applies to (repeatable)")
    d.add_argument("--session", default=DEFAULT_SESSION)
    what = d.add_mutually_exclusive_group()
    what.add_argument("--conflict", action="store_true", help="two sources disagree (give both with --from)")
    what.add_argument("--gap", action="store_true", help="no document covers this (give three --searched)")
    what.add_argument("--wrong", default="", metavar="ID", help="this map entry is wrong according to --from")
    d.add_argument("--searched", action="append", default=[], help="a query that found nothing (repeatable)")
    a, rest = ap.parse_known_args(argv)
    if rest and (a.action != "show" or any(x.startswith("-") for x in rest)):
        ap.error(f"unrecognized arguments: {' '.join(rest)}")
    if rest:  # argparse closes the optional names at the first option: `show --db KB "inlet pump"`
        a.component += rest
    store.configure(a.db)
    kb = store.kb_()
    if a.action == "build":
        from . import llm, sources

        sources.enable_disk_cache(a.db)
        chat = llm.open_chat(a.api_base, a.api_key, a.model)
        print(json.dumps(asyncio.run(build(kb, chat, workers=a.workers, only=a.only, limit=a.limit, force=a.force,
                                           about=a.about, every=a.every))))
    elif a.action == "show":
        stale = asyncio.run(stale_ids(kb))
        if a.words and not (a.component or a.list or a.all):
            ap.error("--words needs a component or --list")
        if a.list or a.all:
            print(render(a.db, stale, a.list or "components", a.words, a.page))
        else:
            print("\n\n".join(render_card(a.db, c, stale, a.words) for c in a.component) or render(a.db, stale))
    else:
        from . import sources

        sources.enable_disk_cache(a.db)
        handles = [h for x in a.handles for h in re.split(r"[ ,]+", x) if h]
        kind = "conflict" if a.conflict else "gap" if a.gap else "wrong" if a.wrong else "fact"
        res = asyncio.run(add(kb, a.text, about=a.about, handles=handles, session=a.session, variants=a.variant,
                              kind=kind, target=a.wrong, searched=a.searched))
        if "error" in res:
            raise SystemExit(f"Not added: {res['error']}")
        print(f"Added to the map as {res['added']} ({res['kind']}" + (f", {res['about']})" if res["about"] else ")"))


if __name__ == "__main__":
    main()
