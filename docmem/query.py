"""Symbolic Datalog query engine with proof trees over docmem's system map and facts.

Compiles the system map (``map_claims``, ``map_joined``, ``map_documents``, ``map_added``)
and optional scoped modeling facts (``.sessions/<scope>.facts.json``) into a typed,
provenance-linked fact base, then evaluates read-only stratified Datalog queries with:

- Multi-hop joins, wildcards, string/numeric comparisons, and stratified negation (``\\+``)
- Built-in transitive rules (``part_of_trans``, ``connected_trans``, ``connected_medium_trans``)
- Variant-aware attribute resolution (``effective_attr``)
- Unit-aware deterministic contradiction detection (``attr_conflict``)
- Aggregations (``count``, ``sum``, ``min``, ``max``, and ``aggregate_all``)
- Derivation proof trees tracing every derived row back to its ``F...`` / ``A...`` / ``C...``
  fact IDs and source ``file:line`` provenance (with optional ``--verify`` read-back check)

Zero external runtime dependencies: pure Python over PyArrow/Lance map records.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import time
import unicodedata
from typing import Any


# ---------------------------------------------------------------- atom & unit normalization

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_NUM_UNIT_RE = re.compile(
    r"^\s*(?:~|≈|approx\.?|about|max\.?|min\.?|<=|>=|<|>)?\s*"
    r"(-?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][+-]?\d+)?)\s*"
    r"([A-Za-zµμ°%/²³][A-Za-z0-9µμ°%/²³._\-/*]*)\s*$"
)
_PURE_NUM_RE = re.compile(r"^\s*(-?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][+-]?\d+)?)\s*$")

# (dimension, multiplier_to_base_si)
_UNIT_TABLE: dict[str, tuple[str, float]] = {
    # mass -> kg
    "kg": ("mass", 1.0),
    "g": ("mass", 1e-3),
    "mg": ("mass", 1e-6),
    "lb": ("mass", 0.45359237),
    "lbs": ("mass", 0.45359237),
    "oz": ("mass", 0.028349523125),
    # length -> m
    "m": ("length", 1.0),
    "km": ("length", 1e3),
    "cm": ("length", 1e-2),
    "mm": ("length", 1e-3),
    "um": ("length", 1e-6),
    "µm": ("length", 1e-6),
    "μm": ("length", 1e-6),
    "in": ("length", 0.0254),
    "ft": ("length", 0.3048),
    # time -> s
    "s": ("time", 1.0),
    "sec": ("time", 1.0),
    "secs": ("time", 1.0),
    "ms": ("time", 1e-3),
    "us": ("time", 1e-6),
    "µs": ("time", 1e-6),
    "μs": ("time", 1e-6),
    "ns": ("time", 1e-9),
    "min": ("time", 60.0),
    "h": ("time", 3600.0),
    "hr": ("time", 3600.0),
    "hrs": ("time", 3600.0),
    # voltage -> V
    "v": ("voltage", 1.0),
    "vdc": ("voltage", 1.0),
    "vac": ("voltage", 1.0),
    "mv": ("voltage", 1e-3),
    "kv": ("voltage", 1e3),
    # current -> A
    "a": ("current", 1.0),
    "ma": ("current", 1e-3),
    "ua": ("current", 1e-6),
    "µa": ("current", 1e-6),
    "μa": ("current", 1e-6),
    "ka": ("current", 1e3),
    # power -> W
    "w": ("power", 1.0),
    "mw": ("power", 1e-3),
    "kw": ("power", 1e3),
    "mwatt": ("power", 1e-3),
    # frequency -> Hz
    "hz": ("frequency", 1.0),
    "khz": ("frequency", 1e3),
    "mhz": ("frequency", 1e6),
    "ghz": ("frequency", 1e9),
    # pressure -> Pa
    "pa": ("pressure", 1.0),
    "kpa": ("pressure", 1e3),
    "mpa": ("pressure", 1e6),
    "bar": ("pressure", 1e5),
    "mbar": ("pressure", 1e2),
    "psi": ("pressure", 6894.757293168),
    # flow -> l/min
    "l/min": ("flow", 1.0),
    "lpm": ("flow", 1.0),
    "ml/min": ("flow", 1e-3),
    "l/s": ("flow", 60.0),
    "l/h": ("flow", 1.0 / 60.0),
    # data rate -> bps
    "bps": ("bitrate", 1.0),
    "kbps": ("bitrate", 1e3),
    "mbps": ("bitrate", 1e6),
    "gbps": ("bitrate", 1e9),
    # capacity -> Ah
    "ah": ("charge", 1.0),
    "mah": ("charge", 1e-3),
    # resistance -> Ohm
    "ohm": ("resistance", 1.0),
    "ohms": ("resistance", 1.0),
    "kohm": ("resistance", 1e3),
    "mohm": ("resistance", 1e-3),
    # percent -> ratio
    "%": ("percent", 1.0),
    # temperature -> C (handled with offset for K/F if needed, simple C/K here)
    "c": ("temperature", 1.0),
    "°c": ("temperature", 1.0),
    "degc": ("temperature", 1.0),
}


def to_atom(text: str) -> str:
    """Convert any surface label into a canonical lower_snake_case Datalog atom."""
    if not text:
        return ""
    norm = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode("ascii")
    atom = _NON_ALNUM_RE.sub("_", norm.lower()).strip("_")
    if not atom:
        return ""
    if atom[0].isdigit():
        atom = "v_" + atom
    return atom


def parse_quantity(raw: str) -> tuple[float | None, str, float | None, str]:
    """Parse ``raw`` value into ``(num, unit, si_value, dimension)``.

    Returns ``(None, "", None, "")`` if ``raw`` is not a single numeric quantity.
    """
    s = str(raw or "").strip()
    if not s:
        return None, "", None, ""
    m = _PURE_NUM_RE.match(s)
    if m:
        val = float(m.group(1).replace(",", ""))
        return val, "", val, "number"
    m = _NUM_UNIT_RE.match(s)
    if not m:
        return None, "", None, ""
    val = float(m.group(1).replace(",", ""))
    unit_raw = m.group(2).strip()
    unit_key = unit_raw.lower()
    if unit_key in _UNIT_TABLE:
        dim, mult = _UNIT_TABLE[unit_key]
        return val, unit_raw, val * mult, dim
    return val, unit_raw, val, f"unit:{unit_key}"


def _norm_value_text(raw: str) -> str:
    return re.sub(r"\s+", " ", str(raw or "").strip().lower())


def _values_conflict(v1: str, v2: str, rtol: float = 1e-6) -> bool:
    """Return True if two attribute values represent conflicting claims."""
    n1, _u1, si1, d1 = parse_quantity(v1)
    n2, _u2, si2, d2 = parse_quantity(v2)
    if n1 is not None and n2 is not None:
        if d1 == d2:
            assert si1 is not None and si2 is not None
            return not math.isclose(si1, si2, rel_tol=rtol, abs_tol=1e-9)
        # Different dimensions (e.g., 24 V vs 24 A) is a genuine conflict
        return True
    return _norm_value_text(v1) != _norm_value_text(v2)


# ---------------------------------------------------------------- proof representation


@dataclass(frozen=True)
class ProofNode:
    rule: str
    atom: tuple[Any, ...]
    fact_id: str | None = None
    children: tuple["ProofNode", ...] = ()

    def fact_ids(self) -> list[str]:
        seen: list[str] = []
        stack = [self]
        while stack:
            node = stack.pop()
            if node.fact_id and node.fact_id not in seen:
                seen.append(node.fact_id)
            stack.extend(reversed(node.children))
        return seen

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"rule": self.rule, "fact": _format_tuple(self.atom)}
        if self.fact_id:
            d["fact_id"] = self.fact_id
        if self.children:
            d["children"] = [c.to_dict() for c in self.children]
        return d


def _format_term(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else f"{v:g}"
    s = str(v)
    if re.fullmatch(r"[a-z][a-z0-9_]*", s):
        return s
    return json.dumps(s, ensure_ascii=False)


def _format_tuple(t: tuple[Any, ...]) -> str:
    pred, *args = t
    return f"{pred}({', '.join(_format_term(a) for a in args)})"


# ---------------------------------------------------------------- fact base & built-in rules


class FactBase:
    """In-memory relational fact base with proof tracking and built-in engineering rules."""

    def __init__(self) -> None:
        # predicate -> {args_tuple: ProofNode}
        self.tables: dict[str, dict[tuple[Any, ...], ProofNode]] = defaultdict(dict)
        # provenance index: fact_id -> {source, uri, line, doc, origin, text}
        self.provenance: dict[str, dict[str, Any]] = {}
        self._derived = False

    def add(self, pred: str, *args: Any, fact_id: str | None = None, proof: ProofNode | None = None) -> bool:
        """Insert a tuple into ``pred``. Returns True if newly added."""
        key = tuple(args)
        tbl = self.tables[pred]
        if key in tbl:
            return False
        tbl[key] = proof or ProofNode(rule="fact", atom=(pred, *key), fact_id=fact_id)
        return True

    def register_source(self, fact_id: str, *, source: str, uri: str = "", line: int = 0,
                        doc: str = "", origin: str = "build", text: str = "") -> None:
        self.provenance[fact_id] = {
            "id": fact_id,
            "source": source,
            "uri": uri,
            "line": line,
            "doc": doc,
            "origin": origin,
            **({"text": text} if text else {}),
        }
        self.add("source", fact_id, source, uri, line, fact_id=fact_id)

    def rows(self, pred: str) -> dict[tuple[Any, ...], ProofNode]:
        return self.tables.get(pred, {})

    def predicates(self) -> dict[str, int]:
        self.materialize()
        return {p: len(rows) for p, rows in sorted(self.tables.items()) if rows}

    def materialize(self) -> None:
        """Compute built-in stratified Datalog rules (fixpoint, guaranteed termination)."""
        if self._derived:
            return
        self._derived = True

        # 1. part_of(Child, Parent) from part(Id, Child, Kind, Parent, Count)
        for (fid, child, _kind, parent, _cnt), pnode in list(self.rows("part").items()):
            if parent and child != parent:
                self.add(
                    "part_of", child, parent,
                    proof=ProofNode("part_of", ("part_of", child, parent), children=(pnode,)),
                )

        # 2. part_of_trans(X, Y) — semi-naive transitive closure
        frontier: list[tuple[str, str, ProofNode]] = []
        for (c, p), pnode in list(self.rows("part_of").items()):
            pr = ProofNode("part_of_trans_base", ("part_of_trans", c, p), children=(pnode,))
            if self.add("part_of_trans", c, p, proof=pr):
                frontier.append((c, p, pr))
        while frontier:
            nxt: list[tuple[str, str, ProofNode]] = []
            for x, y, pxy in frontier:
                for (y2, z), pyz in list(self.rows("part_of").items()):
                    if y2 == y and x != z:
                        pr = ProofNode("part_of_trans_step", ("part_of_trans", x, z), children=(pxy, pyz))
                        if self.add("part_of_trans", x, z, proof=pr):
                            nxt.append((x, z, pr))
            frontier = nxt

        # 3. connected(A, B, Medium) & connected_undir(A, B, Medium)
        for (fid, _name, src, dst, med, _det), pnode in list(self.rows("conn").items()):
            if src and dst:
                p_dir = ProofNode("connected", ("connected", src, dst, med), children=(pnode,))
                self.add("connected", src, dst, med, proof=p_dir)
                self.add(
                    "connected_undir", src, dst, med,
                    proof=ProofNode("connected_undir", ("connected_undir", src, dst, med), children=(p_dir,)),
                )
                self.add(
                    "connected_undir", dst, src, med,
                    proof=ProofNode("connected_undir_sym", ("connected_undir", dst, src, med), children=(p_dir,)),
                )

        # 4. connected_trans(A, B) & connected_medium_trans(A, B, Medium)
        c_front: list[tuple[str, str, ProofNode]] = []
        for (a, b, _m), pnode in list(self.rows("connected").items()):
            if a != b:
                pr = ProofNode("connected_trans_base", ("connected_trans", a, b), children=(pnode,))
                if self.add("connected_trans", a, b, proof=pr):
                    c_front.append((a, b, pr))
        while c_front:
            nxt = []
            for a, b, pab in c_front:
                for (b2, c, _m), pbc in list(self.rows("connected").items()):
                    if b2 == b and a != c:
                        pr = ProofNode("connected_trans_step", ("connected_trans", a, c), children=(pab, pbc))
                        if self.add("connected_trans", a, c, proof=pr):
                            nxt.append((a, c, pr))
            c_front = nxt

        cm_front: list[tuple[str, str, str, ProofNode]] = []
        for (a, b, m), pnode in list(self.rows("connected").items()):
            if a != b and m:
                pr = ProofNode("connected_medium_trans_base", ("connected_medium_trans", a, b, m), children=(pnode,))
                if self.add("connected_medium_trans", a, b, m, proof=pr):
                    cm_front.append((a, b, m, pr))
        while cm_front:
            nxt_m: list[tuple[str, str, str, ProofNode]] = []
            for a, b, m, pab in cm_front:
                for (b2, c, m2), pbc in list(self.rows("connected").items()):
                    if b2 == b and m2 == m and a != c:
                        pr = ProofNode(
                            "connected_medium_trans_step",
                            ("connected_medium_trans", a, c, m),
                            children=(pab, pbc),
                        )
                        if self.add("connected_medium_trans", a, c, m, proof=pr):
                            nxt_m.append((a, c, m, pr))
            cm_front = nxt_m

        # 5. effective_attr(Id, Part, Attr, RawValue, Variant)
        # Collect all known variants and per-fact variants
        wrong_ids = {tid for (tid, _cid, _txt) in self.rows("reported_wrong")}
        all_variants: set[str] = {v for (_fid, _p, v, _c) in self.rows("part_variant") if v and v != "common"}
        fact_variants: dict[str, list[tuple[str, ProofNode]]] = defaultdict(list)
        for (fid, key, val), pnode in self.rows("qual").items():
            if key == "variant":
                fact_variants[fid].append((str(val), pnode))
                if val and val != "common":
                    all_variants.add(str(val))
        if not all_variants:
            all_variants.add("common")

        # Specific overrides: (part, attr, variant) -> [(fid, raw, attr_pnode, var_pnode)]
        specific: dict[tuple[str, str, str], list[tuple[str, str, ProofNode, ProofNode]]] = defaultdict(list)
        common_attrs: list[tuple[str, str, str, str, ProofNode, ProofNode]] = []
        for (fid, part, attr_name, raw_val, _num, _unit), apnode in self.rows("attr").items():
            if fid in wrong_ids:
                continue
            vs = fact_variants.get(fid, [])
            if not vs:
                common_attrs.append((fid, part, attr_name, raw_val, apnode, apnode))
                continue
            for v, vpnode in vs:
                if v == "common":
                    common_attrs.append((fid, part, attr_name, raw_val, apnode, vpnode))
                else:
                    specific[(part, attr_name, v)].append((fid, raw_val, apnode, vpnode))
                    self.add(
                        "effective_attr", fid, part, attr_name, raw_val, v,
                        proof=ProofNode(
                            "effective_attr_specific",
                            ("effective_attr", fid, part, attr_name, raw_val, v),
                            children=(apnode, vpnode),
                        ),
                    )
        for fid, part, attr_name, raw_val, apnode, vpnode in common_attrs:
            for v in sorted(all_variants):
                if (part, attr_name, v) not in specific:
                    children = (apnode, vpnode) if vpnode is not apnode else (apnode,)
                    self.add(
                        "effective_attr", fid, part, attr_name, raw_val, v,
                        proof=ProofNode(
                            "effective_attr_inherited",
                            ("effective_attr", fid, part, attr_name, raw_val, v),
                            children=children,
                        ),
                    )

        # 6. attr_conflict(Part, Attr, Variant, Id1, Val1, Id2, Val2) — deterministic unit-aware conflict check
        by_pav: dict[tuple[str, str, str], list[tuple[str, str, ProofNode]]] = defaultdict(list)
        for (fid, part, attr_name, raw_val, v), pnode in self.rows("effective_attr").items():
            if attr_name:
                by_pav[(part, attr_name, v)].append((fid, raw_val, pnode))
        for (part, attr_name, v), items in by_pav.items():
            items.sort(key=lambda x: x[0])
            for i in range(len(items)):
                id1, val1, p1 = items[i]
                for j in range(i + 1, len(items)):
                    id2, val2, p2 = items[j]
                    if id1 == id2:
                        continue
                    if _values_conflict(val1, val2):
                        self.add(
                            "attr_conflict", part, attr_name, v, id1, val1, id2, val2,
                            proof=ProofNode(
                                "attr_conflict",
                                ("attr_conflict", part, attr_name, v, id1, val1, id2, val2),
                                children=(p1, p2),
                            ),
                        )

        # 7. unconnected_part(Part)
        connected_parts: set[str] = set()
        for (_fid, _name, src, dst, _med, _det) in self.rows("conn"):
            if src:
                connected_parts.add(src)
            if dst:
                connected_parts.add(dst)
        for (fid, name, _kind, _parent, _cnt), pnode in list(self.rows("part").items()):
            if name and name not in connected_parts:
                self.add(
                    "unconnected_part", name,
                    proof=ProofNode("unconnected_part", ("unconnected_part", name), children=(pnode,)),
                )

        # 8. variant_only(Part, Variant)
        part_vars: dict[str, set[str]] = defaultdict(set)
        for (_fid, name, v, _cnt) in self.rows("part_variant"):
            part_vars[name].add(v)
        for (fid, name, v, _cnt), pnode in list(self.rows("part_variant").items()):
            if v != "common" and "common" not in part_vars[name] and len(part_vars[name]) < len(all_variants):
                self.add(
                    "variant_only", name, v,
                    proof=ProofNode("variant_only", ("variant_only", name, v), children=(pnode,)),
                )


# ---------------------------------------------------------------- compilation from docmem stores


class _AliasResolver:
    """Lightweight alias resolver matching sysmap.Joined without requiring sysmap import."""

    def __init__(self, joined: dict[str, Any] | None) -> None:
        self.data = joined or {}
        self.comp_map: dict[str, str] = {}
        self.var_map: dict[str, str] = {}
        self.parents: dict[str, str] = {}
        for c in self.data.get("components", []):
            cname = str(c.get("name") or "").strip()
            if not cname:
                continue
            self.comp_map[cname.lower()] = cname
            self.comp_map[to_atom(cname)] = cname
            for a in c.get("aliases") or []:
                s = str(a).strip()
                if s:
                    self.comp_map[s.lower()] = cname
                    self.comp_map[to_atom(s)] = cname
            if c.get("parent"):
                self.parents[to_atom(cname)] = str(c["parent"]).strip()
        for v in self.data.get("variants", []):
            vname = str(v.get("name") or "").strip()
            if not vname:
                continue
            self.var_map[vname.lower()] = vname
            self.var_map[to_atom(vname)] = vname
            for a in v.get("aliases") or []:
                s = str(a).strip()
                if s:
                    self.var_map[s.lower()] = vname
                    self.var_map[to_atom(s)] = vname

    def comp(self, raw: str) -> str:
        s = str(raw or "").strip()
        if not s:
            return ""
        return self.comp_map.get(s.lower()) or self.comp_map.get(to_atom(s)) or s

    def variant(self, raw: str) -> str:
        s = str(raw or "").strip()
        if not s:
            return ""
        return self.var_map.get(s.lower()) or self.var_map.get(to_atom(s)) or s


def _stable_id(prefix: str, *parts: Any) -> str:
    key = "|".join(str(p) for p in parts)
    return prefix + hashlib.sha256(key.encode("utf-8")).hexdigest()[:10]


def compile_facts(
    records: list[dict[str, Any]],
    joined: dict[str, Any] | None = None,
    added: list[dict[str, Any]] | None = None,
    scope_facts: list[dict[str, Any]] | None = None,
) -> FactBase:
    """Compile docmem map records, joined aliases, reader additions, and optional scope facts into a FactBase."""
    fb = FactBase()
    resolver = _AliasResolver(joined)

    # Register joined aliases
    for c in (joined or {}).get("components", []):
        cname = str(c.get("name") or "").strip()
        catom = to_atom(cname)
        if not catom:
            continue
        fb.add("label", catom, cname)
        for a in c.get("aliases") or []:
            aatom = to_atom(str(a))
            if aatom and aatom != catom:
                fb.add("alias", catom, aatom)
    for v in (joined or {}).get("variants", []):
        vname = str(v.get("name") or "").strip()
        vatom = to_atom(vname)
        if vatom:
            fb.add("label", vatom, vname)
            for a in v.get("aliases") or []:
                aatom = to_atom(str(a))
                if aatom and aatom != vatom:
                    fb.add("alias", vatom, aatom)

    for rec in records:
        uri = str(rec.get("uri") or "")
        doc_label = str(rec.get("label") or uri)
        doc_id = _stable_id("D", uri)
        role = str(rec.get("role") or "")
        fb.add("doc", doc_id, doc_label, uri, role, fact_id=doc_id)
        for topic in rec.get("authority_for") or []:
            tatom = to_atom(str(topic))
            if tatom:
                fb.add("authority_for", doc_id, tatom, fact_id=doc_id)
        doc_variants = [to_atom(resolver.variant(v)) for v in (rec.get("variants") or []) if to_atom(resolver.variant(v))]

        # Components
        for x in rec.get("components") or []:
            raw_name = str(x.get("name") or "").strip()
            canon = resolver.comp(raw_name)
            catom = to_atom(canon)
            if not catom:
                continue
            line = int(x.get("line") or 0)
            cnt = int(x.get("count") or 1)
            kind = to_atom(str(x.get("kind") or "component")) or "component"
            raw_parent = resolver.parents.get(catom) or str(x.get("parent") or "")
            patom = to_atom(resolver.comp(raw_parent)) if raw_parent else ""
            vs = [to_atom(resolver.variant(v)) for v in (x.get("variants") or []) if to_atom(resolver.variant(v))] or doc_variants or ["common"]
            cid = _stable_id("C", uri, line, catom, patom, ",".join(vs))
            src_str = f"{doc_label}:{line}" if line else doc_label
            fb.register_source(cid, source=src_str, uri=uri, line=line, doc=doc_label, origin="build")
            fb.add("label", catom, canon)
            if to_atom(raw_name) and to_atom(raw_name) != catom:
                fb.add("alias", catom, to_atom(raw_name))
            fb.add("part", cid, catom, kind, patom, cnt, fact_id=cid)
            fb.add("qual", cid, "doc", doc_label, fact_id=cid)
            fb.add("qual", cid, "origin", "build", fact_id=cid)
            for v in vs:
                fb.add("part_variant", cid, catom, v, cnt, fact_id=cid)
                fb.add("qual", cid, "variant", v, fact_id=cid)

        # Facts (attributes)
        for f in rec.get("facts") or []:
            raw_about = str(f.get("about") or "").strip()
            canon = resolver.comp(raw_about)
            catom = to_atom(canon)
            if not catom:
                continue
            raw_attr = str(f.get("attribute") or "").strip()
            aatom = to_atom(raw_attr)
            raw_val = str(f.get("value") or "").strip()
            line = int(f.get("line") or 0)
            vs_canon = [resolver.variant(v) for v in (f.get("variants") or []) if resolver.variant(v)]
            if not vs_canon:
                vs_canon = [resolver.variant(v) for v in (rec.get("variants") or []) if resolver.variant(v)]
            vs_atoms = [to_atom(v) for v in vs_canon if to_atom(v)] or ["common"]
            # Match sysmap._fact_id key format so IDs align with `docmem map show`
            fid = _stable_id("F", uri, line, ",".join(vs_canon), raw_about, raw_attr, raw_val)
            src_str = f"{doc_label}:{line}" if line else doc_label
            fb.register_source(fid, source=src_str, uri=uri, line=line, doc=doc_label, origin="build")
            fb.add("label", catom, canon)
            num, unit, si_val, dim = parse_quantity(raw_val)
            num_out: Any = num if num is not None else ""
            fb.add("attr", fid, catom, aatom, raw_val, num_out, unit, fact_id=fid)
            if si_val is not None and dim:
                fb.add("attr_si", fid, catom, aatom, si_val, dim, fact_id=fid)
            fb.add("qual", fid, "doc", doc_label, fact_id=fid)
            fb.add("qual", fid, "origin", "build", fact_id=fid)
            for topic in rec.get("authority_for") or []:
                tatom = to_atom(str(topic))
                if tatom:
                    fb.add("qual", fid, "authority", tatom, fact_id=fid)
            for v in vs_atoms:
                fb.add("qual", fid, "variant", v, fact_id=fid)

        # Interfaces (connections)
        for i in rec.get("interfaces") or []:
            src_atom = to_atom(resolver.comp(str(i.get("from") or "")))
            dst_atom = to_atom(resolver.comp(str(i.get("to") or "")))
            if not src_atom and not dst_atom:
                continue
            iname = to_atom(str(i.get("name") or ""))
            med = to_atom(str(i.get("medium") or ""))
            details = str(i.get("details") or "").strip()
            line = int(i.get("line") or 0)
            iid = _stable_id("I", uri, line, iname, src_atom, dst_atom, med)
            src_str = f"{doc_label}:{line}" if line else doc_label
            fb.register_source(iid, source=src_str, uri=uri, line=line, doc=doc_label, origin="build")
            fb.add("conn", iid, iname, src_atom, dst_atom, med, details, fact_id=iid)
            fb.add("qual", iid, "doc", doc_label, fact_id=iid)
            fb.add("qual", iid, "origin", "build", fact_id=iid)
            for v in (doc_variants or ["common"]):
                fb.add("qual", iid, "variant", v, fact_id=iid)

    # Reader additions (`map_added`)
    for a in added or []:
        aid = str(a.get("id") or _stable_id("A", a.get("ts"), a.get("text")))
        kind = str(a.get("kind") or "fact")
        about = to_atom(resolver.comp(str(a.get("about") or "")))
        text = str(a.get("text") or "").strip()
        srcs = a.get("sources") or []
        first_src = srcs[0] if srcs else {}
        src_str = ", ".join(s.get("at", "") for s in srcs if s.get("at")) or first_src.get("label", "")
        fb.register_source(
            aid, source=src_str, uri=str(first_src.get("uri") or ""),
            line=0, doc=str(first_src.get("label") or ""), origin="reader", text=text,
        )
        if kind == "wrong" and a.get("target"):
            fb.add("reported_wrong", str(a["target"]), aid, text, fact_id=aid)
        elif kind == "gap":
            fb.add("known_gap", aid, about, text, fact_id=aid)
        elif kind == "conflict":
            fb.add("known_conflict", about, aid, "", text, fact_id=aid)
        elif kind == "fact" and about:
            # Parse "attr: value" if present
            if ":" in text:
                raw_attr, raw_val = [p.strip() for p in text.split(":", 1)]
                aatom = to_atom(raw_attr)
            else:
                aatom, raw_val = "", text
            num, unit, si_val, dim = parse_quantity(raw_val)
            fb.add("attr", aid, about, aatom, raw_val, num if num is not None else "", unit, fact_id=aid)
            if si_val is not None and dim:
                fb.add("attr_si", aid, about, aatom, si_val, dim, fact_id=aid)
            fb.add("qual", aid, "origin", "reader", fact_id=aid)
            vs = [to_atom(resolver.variant(v)) for v in (a.get("variants") or []) if to_atom(resolver.variant(v))] or ["common"]
            for v in vs:
                fb.add("qual", aid, "variant", v, fact_id=aid)

    # Joined known conflicts & gaps
    for idx, cf in enumerate((joined or {}).get("conflicts") or []):
        about = to_atom(resolver.comp(str(cf.get("about") or "")))
        ids = list(cf.get("ids") or [])
        id1 = str(ids[0]) if len(ids) > 0 else ""
        id2 = str(ids[1]) if len(ids) > 1 else ""
        fb.add("known_conflict", about, id1, id2, str(cf.get("what") or ""))
    for idx, g in enumerate((joined or {}).get("not_covered") or []):
        gid = f"G{idx + 1}"
        fb.add("known_gap", gid, "", str(g))

    # Optional scoped modeling facts (`.sessions/<scope>.facts.json`)
    for sf in scope_facts or []:
        sid = str(sf.get("id") or _stable_id("S", sf.get("uri"), sf.get("line"), sf.get("claim")))
        kind = str(sf.get("kind") or "")
        subj = to_atom(resolver.comp(str(sf.get("subject") or "")))
        fields = sf.get("fields") or {}
        scope_tag = to_atom(resolver.variant(str(sf.get("scope_tag") or "common"))) or "common"
        uri = str(sf.get("uri") or "")
        line = int(sf.get("line") or 0)
        doc_label = str(sf.get("doc") or uri.rsplit("/", 1)[-1])
        src_str = f"{doc_label}:{line}" if line else doc_label
        fb.register_source(sid, source=src_str, uri=uri, line=line, doc=doc_label, origin="scope_fact")
        fb.add("qual", sid, "variant", scope_tag, fact_id=sid)
        fb.add("qual", sid, "origin", "scope_fact", fact_id=sid)
        if kind == "part" and subj:
            patom = to_atom(resolver.comp(str(fields.get("parent") or "")))
            cnt = int(fields.get("count") or 1)
            fb.add("part", sid, subj, "part", patom, cnt, fact_id=sid)
            fb.add("part_variant", sid, subj, scope_tag, cnt, fact_id=sid)
        elif kind == "attribute" and subj:
            aatom = to_atom(str(fields.get("name") or ""))
            val = str(fields.get("value") or "")
            unit_s = str(fields.get("unit") or "")
            raw_val = f"{val} {unit_s}".strip() if unit_s and unit_s not in val else val
            num, unit, si_val, dim = parse_quantity(raw_val)
            fb.add("attr", sid, subj, aatom, raw_val, num if num is not None else "", unit, fact_id=sid)
            if si_val is not None and dim:
                fb.add("attr_si", sid, subj, aatom, si_val, dim, fact_id=sid)
        elif kind == "connection":
            src_a = to_atom(resolver.comp(str(fields.get("from") or subj)))
            dst_a = to_atom(resolver.comp(str(fields.get("to") or "")))
            med = to_atom(str(fields.get("interface") or ""))
            fb.add("conn", sid, med, src_a, dst_a, med, str(sf.get("claim") or ""), fact_id=sid)
        elif kind == "requirement":
            req_id = str(fields.get("id") or sid)
            constraint = str(fields.get("constraint") or sf.get("claim") or "")
            fb.add("req", sid, req_id, subj, constraint, fact_id=sid)
        elif kind == "state" and subj:
            ev = to_atom(str(fields.get("on_event") or ""))
            to_st = to_atom(str(fields.get("to_state") or ""))
            fb.add("state_trans", sid, subj, ev, to_st, fact_id=sid)

    fb.materialize()
    return fb


def load_kb(db: Path, scope: str | None = None) -> FactBase:
    """Load the system map (and optional scope facts) from a docmem DB into a FactBase."""
    from . import mapstore

    recs = mapstore.records(db)
    j = mapstore.joined(db)
    adds = mapstore.added(db)
    sfacts: list[dict[str, Any]] | None = None
    if scope:
        from . import facts as facts_mod

        fp = facts_mod.facts_path(db, scope)
        if not fp.exists():
            raise SystemExit(f"docmem query: scope facts file not found: {fp}")
        data = json.loads(fp.read_text(encoding="utf-8"))
        sfacts = data.get("facts") or []
    return compile_facts(recs, j, adds, sfacts)


# ---------------------------------------------------------------- Datalog query parser

class QueryError(ValueError):
    """Raised on syntax or evaluation errors in a Datalog query."""


_TOKEN_RE = re.compile(
    r"""
    \s*(?:
        (?P<COMMENT>%[^\n]*)
      | (?P<STRING>"(?:\\.|[^"\\])*")
      | (?P<NUMBER>-?\d+(?:\.\d+)?)
      | (?P<OP>:-|\\[\+=]|=<|>=|!=|==|<|>|=)
      | (?P<PUNCT>[(),.])
      | (?P<IDENT>[A-Za-z_][A-Za-z0-9_]*)
    )
    """,
    re.VERBOSE,
)


@dataclass(frozen=True)
class Var:
    name: str  # "_" for wildcard


@dataclass(frozen=True)
class AtomTerm:
    pred: str
    args: tuple[Any, ...]


@dataclass(frozen=True)
class NotGoal:
    inner: tuple[Any, ...]


@dataclass(frozen=True)
class CmpGoal:
    op: str
    left: Any
    right: Any


@dataclass(frozen=True)
class AggGoal:
    kind: str  # count, sum, min, max
    target: Var
    body: tuple[Any, ...]
    out: Any  # Var or literal


@dataclass(frozen=True)
class ParsedQuery:
    head_vars: tuple[str, ...] | None  # None -> show all named non-_ vars
    goals: tuple[Any, ...]


def _tokenize(text: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    pos = 0
    n = len(text)
    while pos < n:
        if text[pos].isspace():
            pos += 1
            continue
        m = _TOKEN_RE.match(text, pos)
        if not m:
            raise QueryError(f"Unexpected character at position {pos}: {text[pos:pos + 16]!r}")
        pos = m.end()
        kind = m.lastgroup
        assert kind is not None
        if kind == "COMMENT":
            continue
        tokens.append((kind, m.group(kind)))
    return tokens


class _Parser:
    def __init__(self, tokens: list[tuple[str, str]]) -> None:
        self.tokens = tokens
        self.i = 0

    def peek(self, offset: int = 0) -> tuple[str, str] | None:
        idx = self.i + offset
        return self.tokens[idx] if idx < len(self.tokens) else None

    def pop(self) -> tuple[str, str]:
        if self.i >= len(self.tokens):
            raise QueryError("Unexpected end of query")
        tok = self.tokens[self.i]
        self.i += 1
        return tok

    def expect(self, kind: str, val: str | None = None) -> str:
        tok = self.pop()
        if tok[0] != kind or (val is not None and tok[1] != val):
            want = f"{val!r}" if val is not None else kind
            raise QueryError(f"Expected {want}, got {tok[1]!r}")
        return tok[1]

    def parse_query(self) -> ParsedQuery:
        if not self.tokens:
            raise QueryError("Query is empty")
        # Check for optional `head(X, Y) :- body.`
        head_vars: tuple[str, ...] | None = None
        if self._has_neck():
            head = self.parse_atom()
            self.expect("OP", ":-")
            hvars = []
            for a in head.args:
                if not isinstance(a, Var) or a.name == "_":
                    raise QueryError("Clause head arguments must be named variables (e.g. answer(X, Y))")
                if a.name not in hvars:
                    hvars.append(a.name)
            head_vars = tuple(hvars)
        goals = self.parse_goal_list(stop_at=None)
        if self.peek() == ("PUNCT", "."):
            self.pop()
        if self.peek() is not None:
            raise QueryError(f"Unexpected trailing token: {self.peek()[1]!r}")
        return ParsedQuery(head_vars=head_vars, goals=tuple(goals))

    def _has_neck(self) -> bool:
        depth = 0
        for idx in range(self.i, len(self.tokens)):
            k, v = self.tokens[idx]
            if k == "PUNCT" and v == "(":
                depth += 1
            elif k == "PUNCT" and v == ")":
                depth -= 1
            elif depth == 0 and k == "OP" and v == ":-":
                return True
        return False

    def parse_goal_list(self, stop_at: str | None) -> list[Any]:
        goals: list[Any] = []
        while True:
            goals.append(self.parse_goal())
            nxt = self.peek()
            if nxt == ("PUNCT", ","):
                self.pop()
                continue
            if stop_at is None and (nxt is None or nxt == ("PUNCT", ".")):
                break
            if stop_at is not None and nxt == ("PUNCT", stop_at):
                break
            raise QueryError(f"Expected ',' or {stop_at or '.'}, got {nxt[1] if nxt else 'EOF'!r}")
        return goals

    def parse_goal(self) -> Any:
        tok = self.peek()
        if tok is None:
            raise QueryError("Expected a goal")
        # Negation: \+ Goal or \+ (G1, G2) or not(G1, G2)
        if tok == ("OP", r"\+"):
            self.pop()
            if self.peek() == ("PUNCT", "("):
                self.pop()
                inner = self.parse_goal_list(stop_at=")")
                self.expect("PUNCT", ")")
                return NotGoal(tuple(inner))
            return NotGoal((self.parse_goal(),))
        if tok[0] == "IDENT" and tok[1] == "not" and self.peek(1) == ("PUNCT", "("):
            self.pop()
            self.pop()
            inner = self.parse_goal_list(stop_at=")")
            self.expect("PUNCT", ")")
            return NotGoal(tuple(inner))

        # Aggregates: count(V, Goal, N), sum(V, Goal, N), min(...), max(...), aggregate_all(count, V, Goal, N)
        if tok[0] == "IDENT" and tok[1] in ("count", "sum", "min", "max", "aggregate_all") and self.peek(1) == ("PUNCT", "("):
            return self.parse_agg()

        # Parenthesized goal? (Not needed unless grouping)
        # Comparison: Term OP Term
        if self.peek(1) and self.peek(1)[0] == "OP" and self.peek(1)[1] != ":-":
            left = self.parse_term()
            op = self.expect("OP")
            right = self.parse_term()
            return CmpGoal(op, left, right)

        return self.parse_atom()

    def parse_agg(self) -> AggGoal:
        fn = self.expect("IDENT")
        self.expect("PUNCT", "(")
        if fn == "aggregate_all":
            kind = self.expect("IDENT")
            if kind not in ("count", "sum", "min", "max"):
                raise QueryError(f"Unsupported aggregate_all kind: {kind!r}")
            self.expect("PUNCT", ",")
        else:
            kind = fn
        target = self.parse_term()
        if not isinstance(target, Var) or target.name == "_":
            raise QueryError(f"{fn} target must be a named variable")
        self.expect("PUNCT", ",")
        if self.peek() == ("PUNCT", "("):
            self.pop()
            body = tuple(self.parse_goal_list(stop_at=")"))
            self.expect("PUNCT", ")")
        else:
            body = (self.parse_goal(),)
        self.expect("PUNCT", ",")
        out = self.parse_term()
        self.expect("PUNCT", ")")
        return AggGoal(kind=kind, target=target, body=body, out=out)

    def parse_atom(self) -> AtomTerm:
        pred = self.expect("IDENT")
        if pred[0].isupper() or pred == "_":
            raise QueryError(f"Predicate name must be lowercase, got {pred!r}")
        self.expect("PUNCT", "(")
        args: list[Any] = []
        if self.peek() != ("PUNCT", ")"):
            while True:
                args.append(self.parse_term())
                if self.peek() == ("PUNCT", ","):
                    self.pop()
                    continue
                break
        self.expect("PUNCT", ")")
        return AtomTerm(pred, tuple(args))

    def parse_term(self) -> Any:
        kind, val = self.pop()
        if kind == "STRING":
            return json.loads(val)
        if kind == "NUMBER":
            return float(val) if "." in val else int(val)
        if kind == "IDENT":
            if val == "_" or val[0].isupper():
                return Var(val)
            return val
        raise QueryError(f"Expected term, got {val!r}")


def parse_query(text: str) -> ParsedQuery:
    return _Parser(_tokenize(text)).parse_query()


# ---------------------------------------------------------------- evaluator


def _resolve(term: Any, env: dict[str, Any]) -> Any:
    if isinstance(term, Var):
        if term.name == "_":
            return term
        return env.get(term.name, term)
    return term


def _unify_value(term: Any, val: Any, env: dict[str, Any]) -> dict[str, Any] | None:
    if isinstance(term, Var):
        if term.name == "_":
            return env
        if term.name in env:
            return env if _eq_val(env[term.name], val) else None
        nxt = dict(env)
        nxt[term.name] = val
        return nxt
    return env if _eq_val(term, val) else None


def _eq_val(a: Any, b: Any) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-12)
    return a == b


def _eval_cmp(op: str, left: Any, right: Any, env: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
    lv, rv = _resolve(left, env), _resolve(right, env)
    if op == "=":
        if isinstance(lv, Var) and not isinstance(rv, Var):
            res = _unify_value(lv, rv, env)
            return (res is not None), (res or env)
        if isinstance(rv, Var) and not isinstance(lv, Var):
            res = _unify_value(rv, lv, env)
            return (res is not None), (res or env)
        if isinstance(lv, Var) or isinstance(rv, Var):
            raise QueryError("Unbound variable in '=' comparison; place a binding goal first")
        return _eq_val(lv, rv), env
    if isinstance(lv, Var) or isinstance(rv, Var):
        raise QueryError(f"Unbound variable in '{op}' comparison; place a binding goal first")
    if op == "==":
        return _eq_val(lv, rv), env
    if op in ("!=", r"\="):
        return (not _eq_val(lv, rv)), env
    if op in ("<", ">", "=<", ">="):
        try:
            lf, rf = float(lv), float(rv)
        except (TypeError, ValueError) as exc:
            raise QueryError(f"Numeric comparison '{op}' requires numbers, got {lv!r} and {rv!r}") from exc
        if op == "<":
            return lf < rf, env
        if op == ">":
            return lf > rf, env
        if op == "=<":
            return lf <= rf, env
        return lf >= rf, env
    raise QueryError(f"Unsupported operator: {op!r}")


def _collect_vars(goals: tuple[Any, ...]) -> list[str]:
    out: list[str] = []

    def visit(x: Any) -> None:
        if isinstance(x, Var):
            if x.name != "_" and x.name not in out:
                out.append(x.name)
        elif isinstance(x, AtomTerm):
            for a in x.args:
                visit(a)
        elif isinstance(x, CmpGoal):
            visit(x.left)
            visit(x.right)
        elif isinstance(x, AggGoal):
            visit(x.out)
        elif isinstance(x, NotGoal):
            pass  # variables only in negation are not projected

    for g in goals:
        visit(g)
    return out


def run_query(
    fb: FactBase,
    query_text: str,
    *,
    limit: int = 100,
    timeout_s: float = 5.0,
    include_proof: bool = False,
) -> dict[str, Any]:
    """Evaluate a Datalog query against ``fb`` and return structured results with provenance."""
    t0 = time.perf_counter()
    fb.materialize()
    parsed = parse_query(query_text)
    proj_vars = list(parsed.head_vars) if parsed.head_vars is not None else _collect_vars(parsed.goals)
    deadline = time.monotonic() + max(0.05, timeout_s)

    def eval_goals(
        goals: tuple[Any, ...],
        env: dict[str, Any],
        proofs: tuple[ProofNode, ...],
    ) -> list[tuple[dict[str, Any], tuple[ProofNode, ...]]]:
        if time.monotonic() > deadline:
            raise QueryError(f"Query timed out after {timeout_s:.1f}s")
        if not goals:
            return [(env, proofs)]
        g, rest = goals[0], goals[1:]

        if isinstance(g, AtomTerm):
            rows = fb.rows(g.pred)
            out: list[tuple[dict[str, Any], tuple[ProofNode, ...]]] = []
            for tup, pnode in rows.items():
                if len(tup) != len(g.args):
                    continue
                cur = env
                for arg, val in zip(g.args, tup):
                    cur = _unify_value(arg, val, cur)
                    if cur is None:
                        break
                if cur is not None:
                    out.extend(eval_goals(rest, cur, proofs + (pnode,)))
                    if len(out) >= limit * 4 and not rest:
                        break
            return out

        if isinstance(g, CmpGoal):
            ok, nxt = _eval_cmp(g.op, g.left, g.right, env)
            return eval_goals(rest, nxt, proofs) if ok else []

        if isinstance(g, NotGoal):
            if eval_goals(g.inner, env, ()):
                return []
            return eval_goals(rest, env, proofs)

        if isinstance(g, AggGoal):
            sub_res = eval_goals(g.body, env, ())
            vals: list[Any] = []
            sub_proofs: list[ProofNode] = []
            seen_keys: set[Any] = set()
            for senv, sproofs in sub_res:
                if g.target.name not in senv:
                    continue
                v = senv[g.target.name]
                if g.kind == "count":
                    if v not in seen_keys:
                        seen_keys.add(v)
                        vals.append(v)
                        sub_proofs.extend(sproofs)
                else:
                    vals.append(v)
                    sub_proofs.extend(sproofs)
            if g.kind == "count":
                agg_val: Any = len(vals)
            elif not vals:
                return []
            else:
                try:
                    nums = [float(v) for v in vals]
                except (TypeError, ValueError) as exc:
                    raise QueryError(f"{g.kind} requires numeric values, got {vals[:3]!r}") from exc
                if g.kind == "sum":
                    agg_val = sum(nums)
                elif g.kind == "min":
                    agg_val = min(nums)
                else:
                    agg_val = max(nums)
                if isinstance(agg_val, float) and agg_val.is_integer():
                    agg_val = int(agg_val)
            nxt = _unify_value(g.out, agg_val, env)
            if nxt is None:
                return []
            agg_pnode = ProofNode(
                rule=f"agg:{g.kind}",
                atom=(g.kind, g.target.name, agg_val),
                children=tuple(sub_proofs[:20]),
            )
            return eval_goals(rest, nxt, proofs + (agg_pnode,))

        raise QueryError(f"Unsupported goal: {g!r}")

    raw_results = eval_goals(parsed.goals, {}, ())
    # Deduplicate by projected bindings while keeping first proof
    seen_rows: set[tuple[Any, ...]] = set()
    rows_out: list[dict[str, Any]] = []
    truncated = False
    for env, proofs in raw_results:
        key = tuple(env.get(v) for v in proj_vars)
        if key in seen_rows:
            continue
        if len(rows_out) >= limit:
            truncated = True
            break
        seen_rows.add(key)
        fids: list[str] = []
        for p in proofs:
            for fid in p.fact_ids():
                if fid not in fids:
                    fids.append(fid)
        srcs = [fb.provenance[fid] for fid in fids if fid in fb.provenance]
        entry: dict[str, Any] = {
            "bindings": {v: env.get(v) for v in proj_vars},
            "fact_ids": fids,
            "sources": srcs,
        }
        if include_proof:
            entry["proof"] = [p.to_dict() for p in proofs]
        rows_out.append(entry)

    return {
        "status": "ok",
        "query": query_text.strip(),
        "vars": proj_vars,
        "count": len(rows_out),
        "truncated": truncated,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "rows": rows_out,
    }


def verify_result_sources(result: dict[str, Any]) -> dict[str, Any]:
    """Read-back verify every cited source URI/line in a query result against live files."""
    from urllib.parse import unquote, urlparse

    cache: dict[str, tuple[str, list[str]]] = {}
    for row in result.get("rows") or []:
        for src in row.get("sources") or []:
            uri = str(src.get("uri") or "")
            line = int(src.get("line") or 0)
            if not uri:
                src["status"] = "unverified"
                continue
            if uri not in cache:
                try:
                    if uri.startswith("file://"):
                        path = Path(unquote(urlparse(uri).path))
                        raw = path.read_text(encoding="utf-8", errors="replace")
                    else:
                        from . import sources

                        raw_bytes = sources.read_bytes(uri)
                        raw = raw_bytes.decode("utf-8", errors="replace")
                    cache[uri] = ("ok", raw.splitlines())
                except Exception as exc:
                    cache[uri] = (f"missing:{exc}", [])
            st, lines = cache[uri]
            if st != "ok":
                src["status"] = "missing"
            elif line > 0 and line <= len(lines):
                src["status"] = "ok"
                src["excerpt"] = lines[line - 1].strip()
            elif line == 0:
                src["status"] = "ok"
            else:
                src["status"] = "changed"
    return result


# ---------------------------------------------------------------- formalism & formatting

FORMALISM = """# docmem query — Symbolic Datalog over the System Map

Every fact is compiled from the KB's system map (`map_claims`, `map_joined`, `map_added`) and
optional `--scope` modeling facts, with its provenance ID (`F...`, `C...`, `I...`, `A...`, `S...`)
linking back to `file:line`.

## Base predicates (EDB)
- `part(Id, Name, Kind, Parent, Count)`            — component and its immediate parent (`""` if root)
- `part_variant(Id, Name, Variant, Count)`         — component presence and count in a variant (`common` if unscoped)
- `attr(Id, Part, Attr, RawValue, NumValue, Unit)` — attribute on a component (`NumValue`/`Unit` are `""` if non-numeric)
- `attr_si(Id, Part, Attr, SiValue, Dimension)`    — SI-normalized value for unit-aware comparisons/aggregations
- `conn(Id, Name, From, To, Medium, Details)`      — directed interface/connection between components
- `qual(Id, Key, Value)`                           — metadata qualifiers (`variant`, `doc`, `origin`, `authority`)
- `source(Id, SourceStr, Uri, Line)`               — provenance pointer for any fact ID
- `label(Atom, SurfaceName)` / `alias(Atom, Raw)`  — canonical atom <-> surface name and joined aliases
- `reported_wrong(TargetId, CorrectionId, Text)`   — reader-reported corrections (`map add --wrong`)
- `known_conflict(About, Id1, Id2, Text)`          — joined/reader conflicts
- `known_gap(GapId, About, Text)`                  — uncovered subjects
- `doc(DocId, Label, Uri, Role)` / `authority_for(DocId, Topic)`
- With `--scope`: `req(Id, ReqId, Subject, Constraint)`, `state_trans(Id, Part, Event, ToState)`

## Built-in derived rules (IDB, tabled / cycle-safe)
- `part_of(Child, Parent)`                         — direct parent link
- `part_of_trans(Descendant, Ancestor)`            — transitive hierarchy
- `connected(From, To, Medium)` / `connected_undir(A, B, Medium)`
- `connected_trans(A, B)`                          — transitive directed reachability
- `connected_medium_trans(A, B, Medium)`           — transitive reachability over one medium (e.g. `can`, `24v`)
- `effective_attr(Id, Part, Attr, RawValue, Variant)` — variant override with `common` inheritance (excludes `reported_wrong`)
- `attr_conflict(Part, Attr, Variant, Id1, Val1, Id2, Val2)` — unit-aware deterministic contradiction check
- `unconnected_part(Part)`                         — parts with no incoming or outgoing `conn`
- `variant_only(Part, Variant)`                    — parts restricted to a subset of variants

## Query syntax
- Conjunction: `part_of_trans(P, feed_system), effective_attr(Id, P, rated_voltage, V, rig_b).`
- Projection clause: `answer(P, V) :- part_of_trans(P, feed_system), attr(_, P, rated_voltage, V, _, _).`
- Negation: `part(_, P, _, _, _), \\+ connected(P, _, _).`
- Comparisons: `attr_si(_, P, mass, M, mass), M > 2.0.`  (`=`, `==`, `!=`, `\\=`, `<`, `>`, `=<`, `>=`)
- Aggregations: `count(P, part_of_trans(P, feed_system), N).`  (`count`, `sum`, `min`, `max`, `aggregate_all`)
- Note: An empty result means no compiled map fact matched — not that the corpus says "false".
  Use `docmem find` / `docmem read` to verify prose details or gaps.
"""


def _format_table(result: dict[str, Any], show_proof: bool = False) -> str:
    rows = result["rows"]
    vars_ = result["vars"]
    if not rows:
        return f"(0 results, {result['elapsed_ms']} ms)"
    lines: list[str] = []
    for r in rows:
        b = r["bindings"]
        vals = ", ".join(f"{v}={_format_term(b[v])}" for v in vars_) if vars_ else "true"
        src_parts = []
        for s in r["sources"]:
            st = f" [{s['status']}]" if "status" in s else ""
            src_parts.append(f"{s['id']}@{s['source']}{st}")
        src_s = f"  [{', '.join(src_parts)}]" if src_parts else ""
        lines.append(f"- {vals}{src_s}")
        if show_proof and r.get("proof"):
            for p in r["proof"]:
                lines.append(f"    proof: {json.dumps(p, ensure_ascii=False)}")
    tail = f" ({result['count']} result{'s' if result['count'] != 1 else ''}"
    if result.get("truncated"):
        tail += ", truncated"
    tail += f", {result['elapsed_ms']} ms)"
    lines.append(tail)
    return "\n".join(lines)


def dump_facts(fb: FactBase, limit: int | None = None) -> str:
    fb.materialize()
    lines: list[str] = []
    for pred in sorted(fb.tables):
        for tup in sorted(fb.tables[pred], key=lambda t: tuple(str(x) for x in t)):
            lines.append(_format_tuple((pred, *tup)) + ".")
            if limit and len(lines) >= limit:
                return "\n".join(lines)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="docmem query",
        description="Run symbolic Datalog queries with proof trees over docmem's system map.",
    )
    parser.add_argument("query", nargs="?", help="Datalog query string (e.g. 'part_of_trans(X, feed_system).')")
    parser.add_argument("--db", type=Path, help="Path to the docmem KB")
    parser.add_argument("--scope", help="Also include verified modeling facts from this saved scope")
    parser.add_argument("--formalism", action="store_true", help="Print predicates, built-in rules, and query examples")
    parser.add_argument("--facts", action="store_true", help="Dump compiled Datalog facts from the KB")
    parser.add_argument("--conflicts", action="store_true", help="Run deterministic unit-aware conflict detection")
    parser.add_argument("--proof", action="store_true", help="Include derivation proof trees in output")
    parser.add_argument("--verify", action="store_true", help="Verify cited source lines against live files")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    parser.add_argument("--limit", type=int, default=100, help="Maximum distinct result rows (default: 100)")
    parser.add_argument("--timeout", type=float, default=5.0, help="Query timeout in seconds (default: 5.0)")
    args = parser.parse_args(argv)

    if args.formalism:
        if args.as_json:
            print(json.dumps({"formalism": FORMALISM}, ensure_ascii=False, indent=2))
        else:
            print(FORMALISM.rstrip())
        return

    import os

    db = args.db or (Path(os.environ["DOCMEM_DB"]) if os.environ.get("DOCMEM_DB") else None)
    if db is None:
        parser.error("--db is required (or set DOCMEM_DB)")

    fb = load_kb(db, scope=args.scope)

    if args.facts:
        print(dump_facts(fb, limit=args.limit if args.limit != 100 else None))
        return

    q = args.query
    if args.conflicts:
        q = "attr_conflict(Part, Attr, Variant, Id1, Val1, Id2, Val2)."
    if not q:
        parser.error("provide a Datalog query, --conflicts, --facts, or --formalism")

    try:
        res = run_query(fb, q, limit=args.limit, timeout_s=args.timeout, include_proof=args.proof or args.as_json)
    except QueryError as exc:
        if args.as_json:
            print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False, indent=2))
            sys.exit(1)
        raise SystemExit(f"docmem query: {exc}") from None

    if args.verify:
        verify_result_sources(res)

    if args.as_json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(_format_table(res, show_proof=args.proof))
