"""Where the system map (``sysmap``) is kept: five Lance tables in ``<db>/store``, next to the index.

- ``map_documents``: a row per document read, with what the document is; ``record`` names the claims of that reading.
- ``map_claims``: a row per component, fact and interface that a document states: typed columns, a vector of its words,
  and ``content``, a blob.v2 link to the source as passages have (the claim's line in a text file, else the whole file).
- ``map_joined``: what joining them decided, a row per entry (``_ENTRIES``). One table, so that a new join replaces the
  old one in a single commit.
- ``map_triage``: which documents of a large collection are about its subject.
- ``map_added``: what readers added, with a vector.

Writers take turns (``lock``); readers take no lock. A document read again gets its new claims first, then its row is
switched to them in one commit, then the old claims go. So a write cut off anywhere leaves the old or the new record,
and claims that no row names, which ``clean`` removes.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import time
import uuid

from filelock import FileLock
import numpy as np
import pyarrow as pa

from .kb import MAP_TABLES as PREFIX

DOCUMENTS, CLAIMS, JOINED, TRIAGE, ADDED = (PREFIX + n for n in ("documents", "claims", "joined", "triage", "added"))

_S, _N, _L = pa.string(), pa.int64(), pa.list_(pa.string())
_DOCUMENT = pa.schema([("uri", _S), ("label", _S), ("sha256", _S), ("version", _S), ("read_at", _S), ("role", _S),
                       ("authority_for", _L), ("variants", _L), ("open", _L), ("rejected", _N), ("record", _S),
                       ("claims", _N)])
_CLAIM = pa.schema([("id", _S), ("uri", _S), ("record", _S), ("seq", _N), ("claim", _S), ("name", _S), ("kind", _S),
                    ("parent", _S), ("count", _N), ("attribute", _S), ("value", _S), ("from", _S), ("to", _S),
                    ("medium", _S), ("details", _S), ("variants", _L), ("line", _N)])
_JOIN = pa.schema([("entry", _S), ("name", _S), ("text", _S), ("names", _L), ("pack", _S)])
_CHOICE = pa.schema([("uri", _S), ("choice", _S), ("subject", _S)])
_ADDITION = pa.schema([("id", _S), ("kind", _S), ("about", _S), ("text", _S), ("variants", _L), ("target", _S),
                       ("searched", _L), ("ts", _S), *((f"source_{k}", _L) for k in ("uri", "doc_sha256", "label", "at"))])

# the lists of a document's record: list -> (value of "claim", its fields and the columns they are in)
_CLAIMS = {
    "components": ("component", {k: k for k in ("name", "kind", "parent", "variants", "line", "count")}),
    "facts": ("fact", {"about": "name", **{k: k for k in ("attribute", "value", "variants", "line")}}),
    "interfaces": ("interface", {k: k for k in ("name", "from", "to", "medium", "details", "line")}),
}
# the lists of what a join decided: list -> (value of "entry", its fields and the columns they are in)
_ENTRIES = {
    "variants": ("variant", {"name": "name", "aliases": "names", "summary": "text"}),
    "components": ("component", {"name": "name", "aliases": "names", "parent": "text"}),
    "key_documents": ("document", {"document": "name", "for": "text"}),
    "conflicts": ("conflict", {"about": "name", "ids": "names", "what": "text"}),
}
_PLAIN = {"main": "main", "not_covered": "gap"}  # lists of strings, in "name"
_KEEP_VERSIONS = 600  # seconds: a reader may still be reading the version before

_parsed: dict[str, tuple] = {}  # map -> (versions, records): a card and the overview each need all records


def lock(db) -> FileLock:
    """Held for a write. The same thread may take it again."""
    return FileLock(str(_store(db) / ".map.lock"), is_singleton=True)


def build_lock(db) -> FileLock:
    return FileLock(str(_store(db) / ".map_build.lock"))


def _store(db) -> Path:
    path = Path(db).resolve() / "store"
    path.mkdir(parents=True, exist_ok=True)
    return path


# ---------------------------------------------------------------- tables


def _open(db, name: str):
    import nanolance.lancedb as ldb

    store = Path(db).resolve() / "store"
    return ldb.connect(str(store)).open_table(name) if (store / f"{name}.lance").exists() else None


def _rows(table, columns: list[str] | None = None) -> list[dict]:
    if table is None:
        return []
    q = table.query().limit(None)
    return (q.select(columns) if columns else q).to_arrow().to_pylist()


def _write(db, name: str, data: pa.Table, mode: str) -> None:
    from nanolance import lance

    path = _store(db) / f"{name}.lance"
    lance.write_dataset(data, str(path), mode=mode if path.exists() else "create", data_storage_version="2.2",
                        allow_external_blob_outside_bases=True)


def _delete(table, where: str) -> None:
    if table is not None and table.count_rows(where):
        table.delete(where)


def _in(values) -> str:
    return "(" + ", ".join("'" + v.replace("'", "''") + "'" for v in values) + ")"


def _table(rows: list[dict], schema: pa.Schema, vectors=None, links=None) -> pa.Table:
    data = pa.Table.from_pylist(rows, schema=schema)
    if vectors is not None:
        matrix = np.stack(vectors).astype(np.float32, copy=False)
        data = data.append_column("vector", pa.FixedSizeListArray.from_arrays(pa.array(matrix.reshape(-1)), matrix.shape[1]))
    if links is not None:
        from nanolance import lance

        data = data.append_column(lance.blob_field("content"), lance.blob_array(
            [None if at is None else lance.Blob.from_uri(*at) for at in links]))
    return data


# ---------------------------------------------------------------- records of documents


def words(claim: str, x: dict) -> str:
    """What a claim says, as it is embedded and listed."""
    if claim == "fact":
        return f"{x['about']}: {x['attribute']}: {x['value']}" if x["attribute"] else f"{x['about']}: {x['value']}"
    if claim == "interface":
        ends = " → ".join(e for e in (x["from"], x["to"]) if e)
        more = ", ".join(e for e in (x["medium"] if x["name"] else "", x["details"]) if e)
        return f"{x['name'] or x['medium']}: {ends}" + (f" ({more})" if more else "")
    return f"{x['name']} ({x['kind']})" if x["kind"] else x["name"]


def put(db, rec: dict, embedder, links: dict[int, tuple] | None = None) -> None:
    """Store a document's record in place of the one it has. ``links``: line -> what the claims on it link to, 0 for
    the lines not named."""
    links, record, rows, texts = links or {}, uuid.uuid4().hex, [], []
    for part, (claim, fields) in _CLAIMS.items():
        for x in rec[part]:
            rows.append({**{column: x[field] for field, column in fields.items()}, "id": f"{record}:{len(rows)}",
                         "uri": rec["uri"], "record": record, "seq": len(rows), "claim": claim})
            texts.append(words(claim, x))
    vectors = embedder.embed(texts) if texts else []
    document = {**{k: v for k, v in rec.items() if k in _DOCUMENT.names}, "record": record, "claims": len(rows)}
    with lock(db):
        if rows:
            _write(db, CLAIMS, _table(rows, _CLAIM, vectors, [links.get(r["line"], links.get(0)) for r in rows]), "append")
        data, table, mine = _table([document], _DOCUMENT), _open(db, DOCUMENTS), f"uri IN {_in([rec['uri']])}"
        if table is None or not table.count_rows(mine):
            _write(db, DOCUMENTS, data, "append")
            return
        table.merge_insert("uri").when_matched_update_all().when_not_matched_insert_all().execute(data)
        _delete(_open(db, CLAIMS), f"{mine} AND record != '{record}'")


def remove(db, uris: list[str]) -> None:
    """Forget these documents: the claims first, or nothing would find them again."""
    if uris:
        with lock(db):
            for name in (CLAIMS, DOCUMENTS):
                _delete(_open(db, name), f"uri IN {_in(uris)}")


def clean(db) -> None:
    """Remove the claims that no document names: a write was cut off."""
    with lock(db):
        current = {d["record"] for d in documents(db)}
        table = _open(db, CLAIMS)
        if left := {r["record"] for r in _rows(table, ["record"])} - current:
            table.delete(f"record IN {_in(sorted(left))}")


def documents(db) -> list[dict]:
    """What each document is, without its claims."""
    return sorted(_rows(_open(db, DOCUMENTS)), key=lambda d: (d["label"], d["uri"]))


def records(db) -> list[dict]:
    """The records of all documents with their components, facts and interfaces, ordered by label. Each claim has its
    ``id`` in the table. They are shared between callers: not to be changed."""
    for wait in (0.02, 0.05, 0.1, 0.2, 0):
        tables = [_open(db, name) for name in (DOCUMENTS, CLAIMS)]
        if tables[0] is None:
            return []
        versions, key = tuple(t and t.version for t in tables), str(_store(db))
        if (held := _parsed.get(key)) and held[0] == versions:
            return held[1]
        claims: dict[str, list[dict]] = {}
        for r in _rows(tables[1], _CLAIM.names):
            claims.setdefault(r["record"], []).append(r)
        found = _rows(tables[0])
        whole = [d for d in found if len(claims.get(d["record"], ())) == d["claims"]]
        if len(whole) == len(found) or not wait:
            break
        time.sleep(wait)  # the two tables were read on both sides of a write
    out = []
    for d in sorted(whole, key=lambda d: (d["label"], d["uri"])):
        rec = {k: v for k, v in d.items() if k != "claims"}
        mine = sorted(claims.get(d["record"], ()), key=lambda r: r["seq"])
        for part, (claim, fields) in _CLAIMS.items():
            rec[part] = [{"id": r["id"], **{f: r[c] for f, c in fields.items()}} for r in mine if r["claim"] == claim]
        out.append(rec)
    if len(whole) == len(found):
        _parsed[key] = (versions, out)
    return out


def state(db) -> str:
    """Changes whenever a document is read, read again or removed."""
    return hashlib.sha256("".join(sorted(d["record"] for d in documents(db))).encode()).hexdigest()


# ---------------------------------------------------------------- what joining and sorting decided


def joined(db) -> dict:
    """What the last join decided ({} before the first): variants, components, system, main, key_documents, not_covered,
    conflicts, conflict_cache (block of cards -> its conflicts), built_at and the ``state`` it was made from."""
    rows = _rows(_open(db, JOINED))
    if not rows:
        return {}
    out: dict = {"conflict_cache": {r["pack"]: [] for r in rows if r["pack"]}}
    for part, (entry, fields) in _ENTRIES.items():
        out[part] = [{f: r[c] for f, c in fields.items()} for r in rows if r["entry"] == entry]
    for r, conflict in zip((r for r in rows if r["entry"] == "conflict"), out["conflicts"]):
        if r["pack"]:
            out["conflict_cache"][r["pack"]].append(conflict)
    for part, entry in _PLAIN.items():
        out[part] = [r["name"] for r in rows if r["entry"] == entry]
    for r in rows:
        if r["entry"] in ("system", "built_at", "state"):
            out[r["entry"]] = r["text"]
    return out


def set_joined(db, data: dict) -> None:
    rows = [{"entry": k, "text": data.get(k) or ""} for k in ("system", "built_at", "state")]
    pack_of = {id(c): pack for pack, found in data.get("conflict_cache", {}).items() for c in found}
    rows += [{"entry": "asked", "pack": pack} for pack in data.get("conflict_cache", {})]
    for part, (entry, fields) in _ENTRIES.items():
        rows += [{"entry": entry, "pack": pack_of.get(id(x)), **{c: x.get(f) or ([] if c == "names" else "")
                                                                for f, c in fields.items()}} for x in data.get(part, [])]
    for part, entry in _PLAIN.items():
        rows += [{"entry": entry, "name": x} for x in data.get(part, [])]
    with lock(db):
        _write(db, JOINED, _table(rows, _JOIN), "overwrite")


def triage(db) -> dict:
    """{"subject", "documents": {uri: read | background | off}}, or {}."""
    rows = _rows(_open(db, TRIAGE))
    return {"subject": rows[0]["subject"], "documents": {r["uri"]: r["choice"] for r in rows}} if rows else {}


def set_triage(db, subject: str, choices: dict[str, str]) -> None:
    rows = [{"uri": u, "choice": c, "subject": subject} for u, c in choices.items()]
    with lock(db):
        _write(db, TRIAGE, _table(rows, _CHOICE), "overwrite")


# ---------------------------------------------------------------- what readers added


def added(db) -> list[dict]:
    """The additions in the order they were made; ``sources`` is a list of {uri, doc_sha256, label, at}."""
    out = []
    for r in _rows(_open(db, ADDED), _ADDITION.names):
        parts = {k: r.pop(f"source_{k}") for k in ("uri", "doc_sha256", "label", "at")}
        out.append({**r, "sources": [dict(zip(parts, x)) for x in zip(*parts.values())]})
    return sorted(out, key=lambda a: a["ts"])


def add(db, rec: dict, embedder) -> None:
    row = {k: v for k, v in rec.items() if k != "sources"}
    for k in ("uri", "doc_sha256", "label", "at"):
        row[f"source_{k}"] = [s.get(k, "") for s in rec["sources"]]
    vectors = embedder.embed([f"{rec['about']}: {rec['text']}" if rec["about"] else rec["text"]])
    with lock(db):
        _write(db, ADDED, _table([row], _ADDITION, vectors), "append")


# ---------------------------------------------------------------- upkeep


def compact(db, older_than: float = _KEEP_VERSIONS) -> None:
    """Join the small files of many writes, and drop versions older than so many seconds."""
    import datetime

    with lock(db):
        for name in (DOCUMENTS, CLAIMS, JOINED, TRIAGE, ADDED):
            if (table := _open(db, name)) is not None:
                table.compact_files(materialize_deletions=True, materialize_deletions_threshold=0.0)
                table.cleanup_old_versions(datetime.timedelta(seconds=older_than))
