"""Symbolic Datalog query engine with proof trees over docmem's system map and facts.

Compiles the system map (``map_claims``, ``map_joined``, ``map_documents``, ``map_added``)
and optional scoped modeling facts (``.sessions/<scope>.facts.json``) into a typed,
provenance-linked fact base, then evaluates read-only stratified Datalog queries with:

- Uniform 3-arg ``fact(S, R, O)`` / 4-arg ``stmt(Id, S, R, O)`` triples for small models alongside full schemas
- Bound-column hash indexing and in-memory compilation caching for sub-millisecond joins
- Multi-hop joins, disjunction (``;``), substring search (``contains``), comparisons, and safe stratified negation (``\\+``)
- Built-in cycle-safe transitive rules (``part_of_trans``, ``connected_trans``, ``connected_medium_trans``)
- Guarded attribute canonicalization (``attr_alias``) and variant-aware inheritance (``effective_attr``)
- Case-sensitive SI unit + interval/bound/range parsing and deterministic contradiction detection (``attr_conflict``)
- Multiplicity- & deduplication-aware hierarchical rollups (``budget_rollup``)
- Structured zero-Datalog presets (``--schema``, ``--tree``, ``--paths``, ``--diff``, ``--rollup``, ``--conflicts``)
- Self-correcting ``fix:`` diagnostics on unknown predicates, wrong arities, unbound negation, and missing query atoms
- Cryptographic SHA-256 + line-level read-back verification (``--verify``)
"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
from dataclasses import dataclass
import difflib
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys
import time
import unicodedata
from typing import Any


# ---------------------------------------------------------------- atom, unit & interval normalization

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_PURE_NUM_RE = re.compile(r"^\s*([+-]?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][+-]?\d+)?)\s*$")
_NUM_STR = r"([+-]?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][+-]?\d+)?)"
_UNIT_STR = r"([A-Za-zµμ°%Ω²³][A-Za-z0-9µμ°%Ω²³._\-/*·]*)"

_RANGE_BETWEEN_RE = re.compile(
    rf"^\s*(?:between\s+)?{_NUM_STR}\s*{_UNIT_STR}?\s*(?:to|\.\.|–|—|and)\s*{_NUM_STR}\s*{_UNIT_STR}\s*$",
    re.IGNORECASE,
)
_RANGE_HYPHEN_RE = re.compile(
    rf"^\s*(\d+(?:,\d{3})*(?:\.\d+)?)\s*{_UNIT_STR}?\s*-\s*(\d+(?:,\d{3})*(?:\.\d+)?)\s*{_UNIT_STR}\s*$"
)
_TOL_PCT_RE = re.compile(
    rf"^\s*{_NUM_STR}\s*{_UNIT_STR}\s*(?:±|\+/-)\s*(\d+(?:\.\d+)?)\s*%\s*$"
)
_TOL_ABS_RE = re.compile(
    rf"^\s*{_NUM_STR}\s*{_UNIT_STR}?\s*(?:±|\+/-)\s*(\d+(?:,\d{3})*(?:\.\d+)?)\s*{_UNIT_STR}\s*$"
)
_QUAL_NUM_UNIT_RE = re.compile(
    rf"^\s*(?P<qual>~|≈|approx\.?|about|max\.?|maximum|at\s+most|no\s+more\s+than|up\s+to|below|under|<=|≤|<|"
    rf"min\.?|minimum|at\s+least|no\s+less\s+than|above|over|>=|≥|>)?\s*"
    rf"(?P<num>[+-]?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][+-]?\d+)?)\s*"
    rf"(?P<unit>[A-Za-zµμ°%Ω²³][A-Za-z0-9µμ°%Ω²³._\-/*·]*)?\s*$",
    re.IGNORECASE,
)

# Case-sensitive units MUST be checked before .lower() so 'MW' (1e6 W) != 'mW' (1e-3 W).
# Tuple format: (dimension, multiplier, add_offset_to_base)
_CASE_SENSITIVE_UNITS: dict[str, tuple[str, float, float]] = {
    # power -> W
    "TW": ("power", 1e12, 0.0),
    "GW": ("power", 1e9, 0.0),
    "MW": ("power", 1e6, 0.0),
    "kW": ("power", 1e3, 0.0),
    "W": ("power", 1.0, 0.0),
    "mW": ("power", 1e-3, 0.0),
    "uW": ("power", 1e-6, 0.0),
    "µW": ("power", 1e-6, 0.0),
    "μW": ("power", 1e-6, 0.0),
    # voltage -> V
    "MV": ("voltage", 1e6, 0.0),
    "kV": ("voltage", 1e3, 0.0),
    "V": ("voltage", 1.0, 0.0),
    "VDC": ("voltage", 1.0, 0.0),
    "VAC": ("voltage", 1.0, 0.0),
    "mV": ("voltage", 1e-3, 0.0),
    "uV": ("voltage", 1e-6, 0.0),
    "µV": ("voltage", 1e-6, 0.0),
    "μV": ("voltage", 1e-6, 0.0),
    # current -> A
    "MA": ("current", 1e6, 0.0),
    "kA": ("current", 1e3, 0.0),
    "A": ("current", 1.0, 0.0),
    "mA": ("current", 1e-3, 0.0),
    "uA": ("current", 1e-6, 0.0),
    "µA": ("current", 1e-6, 0.0),
    "μA": ("current", 1e-6, 0.0),
    # frequency -> Hz
    "THz": ("frequency", 1e12, 0.0),
    "GHz": ("frequency", 1e9, 0.0),
    "MHz": ("frequency", 1e6, 0.0),
    "kHz": ("frequency", 1e3, 0.0),
    "Hz": ("frequency", 1.0, 0.0),
    "mHz": ("frequency", 1e-3, 0.0),
    # pressure -> Pa
    "GPa": ("pressure", 1e9, 0.0),
    "MPa": ("pressure", 1e6, 0.0),
    "kPa": ("pressure", 1e3, 0.0),
    "hPa": ("pressure", 1e2, 0.0),
    "Pa": ("pressure", 1.0, 0.0),
    "mPa": ("pressure", 1e-3, 0.0),
    # resistance -> Ohm
    "GOhm": ("resistance", 1e9, 0.0),
    "MOhm": ("resistance", 1e6, 0.0),
    "MΩ": ("resistance", 1e6, 0.0),
    "kOhm": ("resistance", 1e3, 0.0),
    "kΩ": ("resistance", 1e3, 0.0),
    "Ohm": ("resistance", 1.0, 0.0),
    "Ω": ("resistance", 1.0, 0.0),
    "mOhm": ("resistance", 1e-3, 0.0),
    "mΩ": ("resistance", 1e-3, 0.0),
    # force -> N
    "MN": ("force", 1e6, 0.0),
    "kN": ("force", 1e3, 0.0),
    "N": ("force", 1.0, 0.0),
    "mN": ("force", 1e-3, 0.0),
    # energy -> J
    "GJ": ("energy", 1e9, 0.0),
    "MJ": ("energy", 1e6, 0.0),
    "kJ": ("energy", 1e3, 0.0),
    "J": ("energy", 1.0, 0.0),
    "mJ": ("energy", 1e-3, 0.0),
    "MWh": ("energy", 3.6e9, 0.0),
    "kWh": ("energy", 3.6e6, 0.0),
    "Wh": ("energy", 3600.0, 0.0),
    "mWh": ("energy", 3.6, 0.0),
    # data size -> B (bytes) vs bitrate -> bps
    "TB": ("bytes", 1e12, 0.0),
    "GB": ("bytes", 1e9, 0.0),
    "MB": ("bytes", 1e6, 0.0),
    "KB": ("bytes", 1e3, 0.0),
    "kB": ("bytes", 1e3, 0.0),
    "GiB": ("bytes", 1073741824.0, 0.0),
    "MiB": ("bytes", 1048576.0, 0.0),
    "KiB": ("bytes", 1024.0, 0.0),
    "B": ("bytes", 1.0, 0.0),
    "Gbps": ("bitrate", 1e9, 0.0),
    "Mbps": ("bitrate", 1e6, 0.0),
    "kbps": ("bitrate", 1e3, 0.0),
    "Kbps": ("bitrate", 1e3, 0.0),
    "bps": ("bitrate", 1.0, 0.0),
    # temperature -> K
    "K": ("temperature", 1.0, 0.0),
    "°C": ("temperature", 1.0, 273.15),
    "degC": ("temperature", 1.0, 273.15),
    "°F": ("temperature", 5.0 / 9.0, 273.15 - 32.0 * 5.0 / 9.0),
    "degF": ("temperature", 5.0 / 9.0, 273.15 - 32.0 * 5.0 / 9.0),
}

# Unambiguous case-insensitive units (where case never flips milli vs Mega)
_CASE_INSENSITIVE_UNITS: dict[str, tuple[str, float, float]] = {
    # mass -> kg
    "t": ("mass", 1e3, 0.0),
    "kg": ("mass", 1.0, 0.0),
    "g": ("mass", 1e-3, 0.0),
    "mg": ("mass", 1e-6, 0.0),
    "ug": ("mass", 1e-9, 0.0),
    "µg": ("mass", 1e-9, 0.0),
    "lb": ("mass", 0.45359237, 0.0),
    "lbs": ("mass", 0.45359237, 0.0),
    "oz": ("mass", 0.028349523125, 0.0),
    # length -> m
    "km": ("length", 1e3, 0.0),
    "m": ("length", 1.0, 0.0),
    "cm": ("length", 1e-2, 0.0),
    "mm": ("length", 1e-3, 0.0),
    "um": ("length", 1e-6, 0.0),
    "µm": ("length", 1e-6, 0.0),
    "μm": ("length", 1e-6, 0.0),
    "nm": ("length", 1e-9, 0.0),
    "in": ("length", 0.0254, 0.0),
    "inch": ("length", 0.0254, 0.0),
    "inches": ("length", 0.0254, 0.0),
    "ft": ("length", 0.3048, 0.0),
    "nmi": ("length", 1852.0, 0.0),
    # time -> s
    "s": ("time", 1.0, 0.0),
    "sec": ("time", 1.0, 0.0),
    "secs": ("time", 1.0, 0.0),
    "second": ("time", 1.0, 0.0),
    "seconds": ("time", 1.0, 0.0),
    "ms": ("time", 1e-3, 0.0),
    "msec": ("time", 1e-3, 0.0),
    "us": ("time", 1e-6, 0.0),
    "µs": ("time", 1e-6, 0.0),
    "μs": ("time", 1e-6, 0.0),
    "ns": ("time", 1e-9, 0.0),
    "min": ("time", 60.0, 0.0),
    "mins": ("time", 60.0, 0.0),
    "minute": ("time", 60.0, 0.0),
    "minutes": ("time", 60.0, 0.0),
    "h": ("time", 3600.0, 0.0),
    "hr": ("time", 3600.0, 0.0),
    "hrs": ("time", 3600.0, 0.0),
    "hour": ("time", 3600.0, 0.0),
    "hours": ("time", 3600.0, 0.0),
    # power / elec lowercase fallbacks for non-ambiguous prefixes
    "kw": ("power", 1e3, 0.0),
    "gw": ("power", 1e9, 0.0),
    "kv": ("voltage", 1e3, 0.0),
    "vdc": ("voltage", 1.0, 0.0),
    "vac": ("voltage", 1.0, 0.0),
    "ka": ("current", 1e3, 0.0),
    "khz": ("frequency", 1e3, 0.0),
    "ghz": ("frequency", 1e9, 0.0),
    "hz": ("frequency", 1.0, 0.0),
    "kpa": ("pressure", 1e3, 0.0),
    "gpa": ("pressure", 1e9, 0.0),
    "bar": ("pressure", 1e5, 0.0),
    "mbar": ("pressure", 1e2, 0.0),
    "psi": ("pressure", 6894.757293168, 0.0),
    "ohm": ("resistance", 1.0, 0.0),
    "ohms": ("resistance", 1.0, 0.0),
    "kohm": ("resistance", 1e3, 0.0),
    # force / torque / energy
    "kn": ("force", 1e3, 0.0),
    "lbf": ("force", 4.4482216152605, 0.0),
    "kj": ("energy", 1e3, 0.0),
    "kwh": ("energy", 3.6e6, 0.0),
    "wh": ("energy", 3600.0, 0.0),
    # flow -> l/min
    "l/min": ("flow", 1.0, 0.0),
    "lpm": ("flow", 1.0, 0.0),
    "ml/min": ("flow", 1e-3, 0.0),
    "l/s": ("flow", 60.0, 0.0),
    "l/h": ("flow", 1.0 / 60.0, 0.0),
    # bitrate
    "kbps": ("bitrate", 1e3, 0.0),
    "gbps": ("bitrate", 1e9, 0.0),
    "bps": ("bitrate", 1.0, 0.0),
    # charge
    "ah": ("charge", 1.0, 0.0),
    "mah": ("charge", 1e-3, 0.0),
    # percent & temperature unambiguous
    "%": ("percent", 1.0, 0.0),
    "°c": ("temperature", 1.0, 273.15),
    "degc": ("temperature", 1.0, 273.15),
    "°f": ("temperature", 5.0 / 9.0, 273.15 - 32.0 * 5.0 / 9.0),
    "degf": ("temperature", 5.0 / 9.0, 273.15 - 32.0 * 5.0 / 9.0),
    # currency
    "usd": ("currency_usd", 1.0, 0.0),
    "eur": ("currency_eur", 1.0, 0.0),
}


def _resolve_unit(unit_raw: str) -> tuple[str, float, float]:
    """Return ``(dimension, multiplier, offset)`` with case-sensitive SI prefix safety."""
    u = unit_raw.strip()
    if not u:
        return ("number", 1.0, 0.0)
    if u in _CASE_SENSITIVE_UNITS:
        return _CASE_SENSITIVE_UNITS[u]
    ul = u.lower()
    if ul in _CASE_INSENSITIVE_UNITS:
        return _CASE_INSENSITIVE_UNITS[ul]
    # Preserve exact case in unknown unit tag if uppercase M/G/T starts it
    tag = u if u[0] in ("M", "G", "T") else ul
    return (f"unit:{tag}", 1.0, 0.0)


def _to_si(val: float, unit_raw: str) -> tuple[float, str]:
    dim, mult, offset = _resolve_unit(unit_raw)
    return val * mult + offset, dim


@dataclass(frozen=True)
class ValueSpec:
    num: float | None
    unit: str
    si_val: float | None
    dim: str
    low_si: float | None
    high_si: float | None
    qualifier: str  # "exact", "approx", "max", "min", "range", "tolerance", "text"


def _classify_qualifier(q: str) -> str:
    ql = re.sub(r"\s+", " ", q.strip().lower()).rstrip(".")
    if not ql:
        return "exact"
    if ql in ("~", "≈", "approx", "about"):
        return "approx"
    if ql in ("max", "maximum", "at most", "no more than", "up to", "below", "under", "<=", "≤", "<"):
        return "max"
    if ql in ("min", "minimum", "at least", "no less than", "above", "over", ">=", "≥", ">"):
        return "min"
    return "exact"


def parse_value_spec(raw: str) -> ValueSpec:
    """Parse an engineering value string into an interval-aware ``ValueSpec``."""
    s = str(raw or "").strip()
    if not s:
        return ValueSpec(None, "", None, "", None, None, "text")

    m = _PURE_NUM_RE.match(s)
    if m:
        val = float(m.group(1).replace(",", ""))
        return ValueSpec(val, "", val, "number", val, val, "exact")

    # Percentage tolerance: "24 V ± 10%"
    m = _TOL_PCT_RE.match(s)
    if m:
        val = float(m.group(1).replace(",", ""))
        unit = m.group(2).strip()
        pct = float(m.group(3)) / 100.0
        si, dim = _to_si(val, unit)
        span = abs(val * _resolve_unit(unit)[1]) * pct
        return ValueSpec(val, unit, si, dim, si - span, si + span, "tolerance")

    # Absolute tolerance: "24 ± 2 V" or "24 V ± 2 V"
    m = _TOL_ABS_RE.match(s)
    if m:
        val = float(m.group(1).replace(",", ""))
        u1 = (m.group(2) or m.group(4)).strip()
        tol = float(m.group(3).replace(",", ""))
        u2 = m.group(4).strip()
        si, dim = _to_si(val, u1)
        tol_delta = abs(tol * _resolve_unit(u2)[1])
        return ValueSpec(val, u1, si, dim, si - tol_delta, si + tol_delta, "tolerance")

    # Explicit range: "-20 °C to 50 °C", "10% to 60%", "4-20 mA"
    m = _RANGE_BETWEEN_RE.match(s) or _RANGE_HYPHEN_RE.match(s)
    if m:
        v1 = float(m.group(1).replace(",", ""))
        u2 = m.group(4).strip()
        u1 = (m.group(2) or u2).strip()
        v2 = float(m.group(3).replace(",", ""))
        si1, d1 = _to_si(v1, u1)
        si2, d2 = _to_si(v2, u2)
        if d1 == d2:
            lo, hi = (si1, si2) if si1 <= si2 else (si2, si1)
            mid = 0.5 * (lo + hi)
            return ValueSpec(None, u2, mid, d1, lo, hi, "range")

    # Single qualified or exact quantity: "45 W", "max 50 W", ">= 120 L/min", "~3.1 kg"
    m = _QUAL_NUM_UNIT_RE.match(s)
    if m and (m.group("unit") or m.group("qual")):
        val = float(m.group("num").replace(",", ""))
        unit = (m.group("unit") or "").strip()
        qual = _classify_qualifier(m.group("qual") or "")
        si, dim = _to_si(val, unit)
        if qual == "max":
            return ValueSpec(val, unit, si, dim, -math.inf, si, "max")
        if qual == "min":
            return ValueSpec(val, unit, si, dim, si, math.inf, "min")
        if qual == "approx":
            delta = max(abs(val * _resolve_unit(unit)[1]) * 0.05, 1e-9)
            return ValueSpec(val, unit, si, dim, si - delta, si + delta, "approx")
        return ValueSpec(val, unit, si, dim, si, si, "exact")

    return ValueSpec(None, "", None, "", None, None, "text")


def parse_quantity(raw: str) -> tuple[float | None, str, float | None, str]:
    """Parse ``raw`` value into ``(num, unit, si_value, dimension)``.

    Returns ``(None, "", None, "")`` if ``raw`` is not a single numeric quantity.
    """
    spec = parse_value_spec(raw)
    if spec.num is None or spec.si_val is None:
        return None, "", None, ""
    return spec.num, spec.unit, spec.si_val, spec.dim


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


def _norm_value_text(raw: str) -> str:
    return re.sub(r"\s+", " ", str(raw or "").strip().lower())


def _values_conflict(v1: str, v2: str, rtol: float = 1e-6) -> bool:
    """Return True if two attribute values represent conflicting engineering claims.

    Interval-aware:
    - ``45 W`` (exact) vs ``max 50 W`` (upper bound) -> False (consistent!)
    - ``52 W`` (exact) vs ``max 50 W`` (upper bound) -> True  (violates bound!)
    - ``1000 g`` vs ``1 kg``                         -> False (SI equal!)
    - ``2.5 MW`` vs ``2.5 mW``                       -> True  (1e9x apart!)
    - ``25 °C`` vs ``298.15 K``                      -> False (Kelvin equal!)
    - ``0 to 10 bar`` vs ``0 to 16 bar``             -> True  (different stated ranges!)
    """
    s1 = parse_value_spec(v1)
    s2 = parse_value_spec(v2)
    if s1.dim and s2.dim:
        if s1.dim != s2.dim:
            return True
        assert s1.low_si is not None and s1.high_si is not None
        assert s2.low_si is not None and s2.high_si is not None
        if s1.qualifier == "exact" and s2.qualifier == "exact":
            return not math.isclose(s1.low_si, s2.low_si, rel_tol=rtol, abs_tol=1e-9)
        if s1.qualifier == "range" and s2.qualifier == "range":
            return not (
                math.isclose(s1.low_si, s2.low_si, rel_tol=rtol, abs_tol=1e-9)
                and math.isclose(s1.high_si, s2.high_si, rel_tol=rtol, abs_tol=1e-9)
            )
        if s1.qualifier == s2.qualifier and s1.qualifier in ("max", "min"):
            bound1 = s1.high_si if s1.qualifier == "max" else s1.low_si
            bound2 = s2.high_si if s2.qualifier == "max" else s2.low_si
            return not math.isclose(bound1, bound2, rel_tol=rtol, abs_tol=1e-9)
        # Mixed bound/point/range/tolerance/approx: conflict iff feasible intervals are disjoint
        lo = max(s1.low_si, s2.low_si)
        hi = min(s1.high_si, s2.high_si)
        scale = max(
            abs(x) for x in (s1.low_si, s1.high_si, s2.low_si, s2.high_si, 1.0) if math.isfinite(x)
        )
        return lo > hi + max(rtol * scale, 1e-9)
    # Only one parsed as numeric while the other is non-numeric text -> conflict if normalized strings differ
    return _norm_value_text(v1) != _norm_value_text(v2)


# ---------------------------------------------------------------- guarded attribute canonicalization

# Safe deterministic attribute synonyms + unit-suffix stripping.
# Never merges across polarity (min/max, inlet/outlet, dry/wet, peak/nominal/idle).
_ATTR_SYNONYMS: dict[str, tuple[str, str | None]] = {
    "weight": ("mass", "mass"),
    "total_mass": ("mass", "mass"),
    "mass_kg": ("mass", "mass"),
    "mass_g": ("mass", "mass"),
    "mass_lb": ("mass", "mass"),
    "power_w": ("power", "power"),
    "power_kw": ("power", "power"),
    "power_draw": ("power", "power"),
    "power_consumption": ("power", "power"),
    "supply_voltage": ("supply_voltage", "voltage"),
    "input_voltage": ("supply_voltage", "voltage"),
    "operating_voltage": ("supply_voltage", "voltage"),
    "rated_voltage": ("rated_voltage", "voltage"),
    "nominal_voltage": ("rated_voltage", "voltage"),
    "voltage_v": ("voltage", "voltage"),
    "current_a": ("current", "current"),
    "current_ma": ("current", "current"),
    "supply_current": ("supply_current", "current"),
    "input_current": ("supply_current", "current"),
    "flow": ("flow_rate", "flow"),
    "flow_lpm": ("flow_rate", "flow"),
    "volumetric_flow": ("flow_rate", "flow"),
    "volumetric_flow_rate": ("flow_rate", "flow"),
    "bus_rate": ("data_rate", "bitrate"),
    "bitrate": ("data_rate", "bitrate"),
    "baud_rate": ("data_rate", "bitrate"),
    "part_no": ("part_number", None),
    "pn": ("part_number", None),
}

_UNIT_SUFFIX_DIMS: tuple[tuple[str, str], ...] = (
    ("_kg", "mass"),
    ("_g", "mass"),
    ("_lb", "mass"),
    ("_kw", "power"),
    ("_mw", "power"),
    ("_w", "power"),
    ("_vdc", "voltage"),
    ("_mv", "voltage"),
    ("_v", "voltage"),
    ("_ma", "current"),
    ("_a", "current"),
    ("_khz", "frequency"),
    ("_mhz", "frequency"),
    ("_hz", "frequency"),
    ("_kpa", "pressure"),
    ("_mpa", "pressure"),
    ("_bar", "pressure"),
    ("_psi", "pressure"),
    ("_lpm", "flow"),
    ("_kbps", "bitrate"),
    ("_mbps", "bitrate"),
    ("_ms", "time"),
    ("_sec", "time"),
    ("_mm", "length"),
    ("_cm", "length"),
    ("_degc", "temperature"),
)


def canonicalize_attr(raw_attr_atom: str, val_dim: str = "") -> str:
    """Map an attribute atom to its canonical name, refusing merges if unit dimensions clash."""
    if not raw_attr_atom:
        return ""
    if raw_attr_atom in _ATTR_SYNONYMS:
        target, expected_dim = _ATTR_SYNONYMS[raw_attr_atom]
        if expected_dim and val_dim and not val_dim.startswith("unit:") and val_dim != "number" and val_dim != expected_dim:
            return raw_attr_atom  # Guard: refuse merge when value's physical dimension disagrees!
        return target
    for suffix, expected_dim in _UNIT_SUFFIX_DIMS:
        if raw_attr_atom.endswith(suffix) and len(raw_attr_atom) > len(suffix):
            if not val_dim or val_dim == expected_dim or val_dim == "number":
                stem = raw_attr_atom[: -len(suffix)]
                return _ATTR_SYNONYMS.get(stem, (stem, None))[0]
    return raw_attr_atom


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
        if math.isinf(v):
            return '"inf"' if v > 0 else '"-inf"'
        return str(int(v)) if v.is_integer() else f"{v:g}"
    s = str(v)
    if re.fullmatch(r"[a-z][a-z0-9_]*", s):
        return s
    return json.dumps(s, ensure_ascii=False)


def _format_tuple(t: tuple[Any, ...]) -> str:
    pred, *args = t
    return f"{pred}({', '.join(_format_term(a) for a in args)})"


# ---------------------------------------------------------------- predicate registry (for validation & hints)

PREDICATE_SIGNATURES: dict[str, tuple[int, str]] = {
    # Small-model uniform triple/quad views
    "fact": (3, "fact(Subject, Relation, Object)"),
    "stmt": (4, "stmt(Id, Subject, Relation, Object)"),
    # Base EDB predicates
    "part": (5, "part(Id, Name, Kind, Parent, Count)"),
    "part_variant": (4, "part_variant(Id, Name, Variant, Count)"),
    "attr": (6, "attr(Id, Part, Attr, RawValue, NumValue, Unit)"),
    "attr_si": (5, "attr_si(Id, Part, Attr, SiValue, Dimension)"),
    "attr_range": (7, "attr_range(Id, Part, Attr, LowSi, HighSi, Dimension, Qualifier)"),
    "attr_alias": (2, "attr_alias(RawAttr, CanonicalAttr)"),
    "conn": (6, "conn(Id, Name, From, To, Medium, Details)"),
    "qual": (3, "qual(Id, Key, Value)"),
    "source": (4, "source(Id, SourceStr, Uri, Line)"),
    "label": (2, "label(Atom, SurfaceName)"),
    "alias": (2, "alias(CanonicalAtom, AliasAtom)"),
    "reported_wrong": (3, "reported_wrong(TargetId, CorrectionId, Text)"),
    "known_conflict": (4, "known_conflict(About, Id1, Id2, Text)"),
    "known_gap": (3, "known_gap(GapId, About, Text)"),
    "doc": (4, "doc(DocId, Label, Uri, Role)"),
    "authority_for": (2, "authority_for(DocId, Topic)"),
    "req": (4, "req(Id, ReqId, Subject, Constraint)"),
    "state_trans": (4, "state_trans(Id, Part, Event, ToState)"),
    # Derived IDB predicates
    "part_of": (2, "part_of(Child, Parent)"),
    "part_of_trans": (2, "part_of_trans(Descendant, Ancestor)"),
    "connected": (3, "connected(From, To, Medium)"),
    "connected_undir": (3, "connected_undir(A, B, Medium)"),
    "connected_trans": (2, "connected_trans(From, To)"),
    "connected_medium_trans": (3, "connected_medium_trans(From, To, Medium)"),
    "effective_attr": (5, "effective_attr(Id, Part, Attr, RawValue, Variant)"),
    "attr_conflict": (7, "attr_conflict(Part, Attr, Variant, Id1, Val1, Id2, Val2)"),
    "budget_rollup": (6, "budget_rollup(RootPart, Attr, Variant, TotalSi, Dimension, Status)"),
    "unconnected_part": (1, "unconnected_part(Part)"),
    "variant_only": (2, "variant_only(Part, Variant)"),
    # Built-in string filter
    "contains": (2, "contains(Text, Substring)"),
}


# ---------------------------------------------------------------- fact base & built-in rules


class FactBase:
    """In-memory relational fact base with hash indexes, proof tracking, and built-in engineering rules."""

    def __init__(self) -> None:
        self.tables: dict[str, dict[tuple[Any, ...], ProofNode]] = defaultdict(dict)
        # (pred, col_idx) -> {val: [(tuple, ProofNode), ...]}
        self._indexes: dict[tuple[str, int], dict[Any, list[tuple[tuple[Any, ...], ProofNode]]]] = {}
        self.provenance: dict[str, dict[str, Any]] = {}
        self._derived = False

    def add(self, pred: str, *args: Any, fact_id: str | None = None, proof: ProofNode | None = None) -> bool:
        """Insert a tuple into ``pred``. Returns True if newly added."""
        key = tuple(args)
        tbl = self.tables[pred]
        if key in tbl:
            return False
        pnode = proof or ProofNode(rule="fact", atom=(pred, *key), fact_id=fact_id)
        tbl[key] = pnode
        # Keep any already-built column indexes in sync
        for col_idx, val in enumerate(key):
            idx = self._indexes.get((pred, col_idx))
            if idx is not None:
                idx.setdefault(val, []).append((key, pnode))
        return True

    def register_source(
        self,
        fact_id: str,
        *,
        source: str,
        uri: str = "",
        line: int = 0,
        doc: str = "",
        origin: str = "build",
        text: str = "",
        doc_sha256: str = "",
    ) -> None:
        self.provenance[fact_id] = {
            "id": fact_id,
            "source": source,
            "uri": uri,
            "line": line,
            "doc": doc,
            "origin": origin,
            **({"doc_sha256": doc_sha256} if doc_sha256 else {}),
            **({"text": text} if text else {}),
        }
        self.add("source", fact_id, source, uri, line, fact_id=fact_id)

    def rows(self, pred: str) -> dict[tuple[Any, ...], ProofNode]:
        return self.tables.get(pred, {})

    def lookup(self, pred: str, bound_cols: list[tuple[int, Any]]) -> list[tuple[tuple[Any, ...], ProofNode]]:
        """O(1) hash-indexed lookup using the most selective bound column."""
        tbl = self.tables.get(pred)
        if not tbl:
            return []
        if not bound_cols:
            return list(tbl.items())
        best: list[tuple[tuple[Any, ...], ProofNode]] | None = None
        for col_idx, val in bound_cols:
            key = (pred, col_idx)
            idx = self._indexes.get(key)
            if idx is None:
                idx = defaultdict(list)
                for tup, pnode in tbl.items():
                    if col_idx < len(tup):
                        idx[tup[col_idx]].append((tup, pnode))
                self._indexes[key] = idx
            bucket = idx.get(val, [])
            if not bucket:
                return []
            if best is None or len(bucket) < len(best):
                best = bucket
        return best if best is not None else list(tbl.items())

    def predicates(self) -> dict[str, int]:
        self.materialize()
        return {p: len(rows) for p, rows in sorted(self.tables.items()) if rows}

    def vocabulary(self) -> dict[str, list[str]]:
        """Return sorted inventories of canonical parts, variants, attributes, and mediums in this KB."""
        self.materialize()
        parts = sorted({p for (_id, p, _k, _par, _c) in self.rows("part") if p}
                       | {p for (_id, p, _a, _rv, _nv, _u) in self.rows("attr") if p}
                       | {a for (_id, _n, a, _b, _m, _d) in self.rows("conn") if a}
                       | {b for (_id, _n, _a, b, _m, _d) in self.rows("conn") if b})
        variants = sorted({v for (_id, _p, v, _c) in self.rows("part_variant") if v}
                          | {str(v) for (_id, k, v) in self.rows("qual") if k == "variant" and v})
        attrs = sorted({a for (_id, _p, a, _rv, _nv, _u) in self.rows("attr") if a})
        mediums = sorted({m for (_id, _n, _a, _b, m, _d) in self.rows("conn") if m})
        return {"parts": parts, "variants": variants, "attributes": attrs, "mediums": mediums}

    def materialize(self) -> None:
        """Compute built-in stratified Datalog rules (fixpoint, guaranteed termination)."""
        if self._derived:
            return
        self._derived = True

        wrong_ids = {tid for (tid, _cid, _txt) in self.rows("reported_wrong")}

        # 1. part_of(Child, Parent) from part(Id, Child, Kind, Parent, Count)
        adj_part: dict[str, list[tuple[str, ProofNode]]] = defaultdict(list)
        for (fid, child, kind, parent, _cnt), pnode in list(self.rows("part").items()):
            if fid in wrong_ids:
                continue
            if kind:
                self.add("stmt", fid, child, "instance_of", kind, proof=ProofNode("stmt_part_kind", ("stmt", fid, child, "instance_of", kind), children=(pnode,)))
                self.add("fact", child, "instance_of", kind, proof=ProofNode("fact_part_kind", ("fact", child, "instance_of", kind), children=(pnode,)))
            if parent and child != parent:
                po = ProofNode("part_of", ("part_of", child, parent), children=(pnode,))
                if self.add("part_of", child, parent, proof=po):
                    adj_part[child].append((parent, po))
                self.add("stmt", fid, child, "part_of", parent, proof=ProofNode("stmt_part_of", ("stmt", fid, child, "part_of", parent), children=(pnode,)))
                self.add("fact", child, "part_of", parent, proof=ProofNode("fact_part_of", ("fact", child, "part_of", parent), children=(pnode,)))

        # 2. part_of_trans(X, Y) — indexed semi-naive transitive closure
        frontier: list[tuple[str, str, ProofNode]] = []
        for (c, p), pnode in list(self.rows("part_of").items()):
            pr = ProofNode("part_of_trans_base", ("part_of_trans", c, p), children=(pnode,))
            if self.add("part_of_trans", c, p, proof=pr):
                frontier.append((c, p, pr))
        while frontier:
            nxt: list[tuple[str, str, ProofNode]] = []
            for x, y, pxy in frontier:
                for z, pyz in adj_part.get(y, ()):
                    if x != z:
                        pr = ProofNode("part_of_trans_step", ("part_of_trans", x, z), children=(pxy, pyz))
                        if self.add("part_of_trans", x, z, proof=pr):
                            nxt.append((x, z, pr))
            frontier = nxt
        for (x, z), pnode in list(self.rows("part_of_trans").items()):
            self.add("fact", x, "part_of_trans", z, proof=ProofNode("fact_part_of_trans", ("fact", x, "part_of_trans", z), children=(pnode,)))

        # 3. connected(A, B, Medium) & connected_undir(A, B, Medium)
        adj_conn: dict[str, list[tuple[str, str, ProofNode]]] = defaultdict(list)
        for (fid, _name, src, dst, med, _det), pnode in list(self.rows("conn").items()):
            if fid in wrong_ids:
                continue
            if src and dst:
                p_dir = ProofNode("connected", ("connected", src, dst, med), children=(pnode,))
                if self.add("connected", src, dst, med, proof=p_dir):
                    adj_conn[src].append((dst, med, p_dir))
                self.add(
                    "connected_undir", src, dst, med,
                    proof=ProofNode("connected_undir", ("connected_undir", src, dst, med), children=(p_dir,)),
                )
                self.add(
                    "connected_undir", dst, src, med,
                    proof=ProofNode("connected_undir_sym", ("connected_undir", dst, src, med), children=(p_dir,)),
                )
                self.add("stmt", fid, src, "connected_to", dst, proof=ProofNode("stmt_conn", ("stmt", fid, src, "connected_to", dst), children=(pnode,)))
                self.add("fact", src, "connected_to", dst, proof=ProofNode("fact_conn", ("fact", src, "connected_to", dst), children=(pnode,)))
                if med:
                    self.add("stmt", fid, src, med, dst, proof=ProofNode("stmt_conn_med", ("stmt", fid, src, med, dst), children=(pnode,)))
                    self.add("fact", src, med, dst, proof=ProofNode("fact_conn_med", ("fact", src, med, dst), children=(pnode,)))

        # 4. connected_trans(A, B) & connected_medium_trans(A, B, Medium)
        c_front: list[tuple[str, str, ProofNode]] = []
        for (a, b, _m), pnode in list(self.rows("connected").items()):
            if a != b:
                pr = ProofNode("connected_trans_base", ("connected_trans", a, b), children=(pnode,))
                if self.add("connected_trans", a, b, proof=pr):
                    c_front.append((a, b, pr))
        while c_front:
            nxt_c: list[tuple[str, str, ProofNode]] = []
            for a, b, pab in c_front:
                for c, _m, pbc in adj_conn.get(b, ()):
                    if a != c:
                        pr = ProofNode("connected_trans_step", ("connected_trans", a, c), children=(pab, pbc))
                        if self.add("connected_trans", a, c, proof=pr):
                            nxt_c.append((a, c, pr))
            c_front = nxt_c
        for (a, c), pnode in list(self.rows("connected_trans").items()):
            self.add("fact", a, "connected_trans", c, proof=ProofNode("fact_conn_trans", ("fact", a, "connected_trans", c), children=(pnode,)))

        cm_front: list[tuple[str, str, str, ProofNode]] = []
        for (a, b, m), pnode in list(self.rows("connected").items()):
            if a != b and m:
                pr = ProofNode("connected_medium_trans_base", ("connected_medium_trans", a, b, m), children=(pnode,))
                if self.add("connected_medium_trans", a, b, m, proof=pr):
                    cm_front.append((a, b, m, pr))
        while cm_front:
            nxt_m: list[tuple[str, str, str, ProofNode]] = []
            for a, b, m, pab in cm_front:
                for c, m2, pbc in adj_conn.get(b, ()):
                    if m2 == m and a != c:
                        pr = ProofNode(
                            "connected_medium_trans_step",
                            ("connected_medium_trans", a, c, m),
                            children=(pab, pbc),
                        )
                        if self.add("connected_medium_trans", a, c, m, proof=pr):
                            nxt_m.append((a, c, m, pr))
            cm_front = nxt_m

        # Project attributes and requirements into uniform 3-arg fact(S, R, O) / 4-arg stmt(Id, S, R, O)
        raw_attr_of: dict[str, str] = {}
        member_of: dict[str, str] = {}
        for (fid, k, v) in self.rows("qual"):
            if k == "attr_as_written":
                raw_attr_of[fid] = str(v)
            elif k == "member":
                member_of[fid] = str(v)
        for (fid, part, attr_name, raw_val, _num, _unit), apnode in list(self.rows("attr").items()):
            if fid in wrong_ids or not attr_name:
                continue
            self.add("stmt", fid, part, attr_name, raw_val, proof=ProofNode("stmt_attr", ("stmt", fid, part, attr_name, raw_val), children=(apnode,)))
            self.add("fact", part, attr_name, raw_val, proof=ProofNode("fact_attr", ("fact", part, attr_name, raw_val), children=(apnode,)))
            orig = raw_attr_of.get(fid)
            if orig and orig != attr_name:
                self.add("stmt", fid, part, orig, raw_val, proof=ProofNode("stmt_attr_alias", ("stmt", fid, part, orig, raw_val), children=(apnode,)))
                self.add("fact", part, orig, raw_val, proof=ProofNode("fact_attr_alias", ("fact", part, orig, raw_val), children=(apnode,)))
        for (fid, req_id, subj, _c), rpnode in list(self.rows("req").items()):
            if subj and req_id:
                self.add("stmt", fid, subj, "has_requirement", req_id, proof=ProofNode("stmt_req", ("stmt", fid, subj, "has_requirement", req_id), children=(rpnode,)))
                self.add("fact", subj, "has_requirement", req_id, proof=ProofNode("fact_req", ("fact", subj, "has_requirement", req_id), children=(rpnode,)))

        # 5. effective_attr(Id, Part, Attr, RawValue, Variant)
        all_variants: set[str] = {v for (_fid, _p, v, _c) in self.rows("part_variant") if v and v != "common"}
        fact_variants: dict[str, list[tuple[str, ProofNode]]] = defaultdict(list)
        for (fid, key, val), pnode in self.rows("qual").items():
            if key == "variant":
                fact_variants[fid].append((str(val), pnode))
                if val and val != "common":
                    all_variants.add(str(val))
        if not all_variants:
            all_variants.add("common")

        # Key overrides by (part, member, attr, variant) so numbered series members don't shadow/conflict each other
        specific: dict[tuple[str, str, str, str], list[tuple[str, str, ProofNode, ProofNode]]] = defaultdict(list)
        common_attrs: list[tuple[str, str, str, str, str, ProofNode, ProofNode]] = []
        for (fid, part, attr_name, raw_val, _num, _unit), apnode in self.rows("attr").items():
            if fid in wrong_ids:
                continue
            mem = member_of.get(fid, "")
            vs = fact_variants.get(fid, [])
            if not vs:
                common_attrs.append((fid, part, mem, attr_name, raw_val, apnode, apnode))
                continue
            for v, vpnode in vs:
                if v == "common":
                    common_attrs.append((fid, part, mem, attr_name, raw_val, apnode, vpnode))
                else:
                    specific[(part, mem, attr_name, v)].append((fid, raw_val, apnode, vpnode))
                    self.add(
                        "effective_attr", fid, part, attr_name, raw_val, v,
                        proof=ProofNode(
                            "effective_attr_specific",
                            ("effective_attr", fid, part, attr_name, raw_val, v),
                            children=(apnode, vpnode),
                        ),
                    )
        for fid, part, mem, attr_name, raw_val, apnode, vpnode in common_attrs:
            for v in sorted(all_variants):
                if (part, mem, attr_name, v) not in specific:
                    children = (apnode, vpnode) if vpnode is not apnode else (apnode,)
                    self.add(
                        "effective_attr", fid, part, attr_name, raw_val, v,
                        proof=ProofNode(
                            "effective_attr_inherited",
                            ("effective_attr", fid, part, attr_name, raw_val, v),
                            children=children,
                        ),
                    )

        # 6. attr_conflict(Part, Attr, Variant, Id1, Val1, Id2, Val2) — interval-, unit-, & series-member-aware
        by_pmav: dict[tuple[str, str, str, str], list[tuple[str, str, ProofNode]]] = defaultdict(list)
        for (fid, part, attr_name, raw_val, v), pnode in self.rows("effective_attr").items():
            if attr_name:
                mem = member_of.get(fid, "")
                by_pmav[(part, mem, attr_name, v)].append((fid, raw_val, pnode))
        conflict_keys: set[tuple[str, str, str]] = set()
        for (part, _mem, attr_name, v), items in by_pmav.items():
            items.sort(key=lambda x: x[0])
            for i in range(len(items)):
                id1, val1, p1 = items[i]
                for j in range(i + 1, len(items)):
                    id2, val2, p2 = items[j]
                    if id1 == id2:
                        continue
                    if _values_conflict(val1, val2):
                        conflict_keys.add((part, attr_name, v))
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
        for (fid, _name, src, dst, _med, _det) in self.rows("conn"):
            if fid in wrong_ids:
                continue
            if src:
                connected_parts.add(src)
            if dst:
                connected_parts.add(dst)
        for (fid, name, _kind, _parent, _cnt), pnode in list(self.rows("part").items()):
            if fid not in wrong_ids and name and name not in connected_parts:
                self.add(
                    "unconnected_part", name,
                    proof=ProofNode("unconnected_part", ("unconnected_part", name), children=(pnode,)),
                )

        # 8. variant_only(Part, Variant)
        part_vars: dict[str, set[str]] = defaultdict(set)
        for (fid, name, v, _cnt) in self.rows("part_variant"):
            if fid not in wrong_ids:
                part_vars[name].add(v)
        for (fid, name, v, _cnt), pnode in list(self.rows("part_variant").items()):
            if fid in wrong_ids:
                continue
            if v != "common" and "common" not in part_vars[name] and len(part_vars[name]) < len(all_variants):
                self.add(
                    "variant_only", name, v,
                    proof=ProofNode("variant_only", ("variant_only", name, v), children=(pnode,)),
                )

        # 9. budget_rollup(Root, Attr, Variant, TotalSi, Dimension, Status)
        # Materialize for parents that have subparts and numeric SI attributes on descendants
        roots = sorted({parent for (_c, parent) in self.rows("part_of")})
        numeric_attrs = sorted({
            attr_name
            for (fid, _p, attr_name, _si, dim) in self.rows("attr_si")
            if fid not in wrong_ids and attr_name and not dim.startswith("unit:")
        })
        for root in roots:
            for attr_name in numeric_attrs:
                for v in sorted(all_variants):
                    rep = compute_rollup(self, root, attr_name, v)
                    if rep["contributors"]:
                        self.add(
                            "budget_rollup",
                            root,
                            attr_name,
                            v,
                            rep["total_si"],
                            rep["dimension"],
                            rep["status"],
                            proof=ProofNode(
                                "budget_rollup",
                                ("budget_rollup", root, attr_name, v, rep["total_si"], rep["dimension"], rep["status"]),
                                children=tuple(rep["_proofs"][:20]),
                            ),
                        )


# ---------------------------------------------------------------- compilation from docmem stores


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(name or "").lower()).strip()


def _stem(name: str) -> str:
    k = _key(name)
    return re.sub(r"\s+\d+$", "", k) or k


class _AliasResolver:
    """Exact mirror of ``sysmap.Joined`` so ``F...`` IDs, series stemming, and variant filtering match 1:1."""

    def __init__(self, joined: dict[str, Any] | None) -> None:
        self.data = joined or {}
        self.canon: dict[str, str] = {}
        self.parents: dict[str, str] = {}
        for c in self.data.get("components", []):
            cname = str(c.get("name") or "").strip()
            if not cname:
                continue
            for n in [cname, *(c.get("aliases") or [])]:
                s = str(n).strip()
                if s:
                    self.canon.setdefault(_key(s), cname)
            if c.get("parent"):
                self.parents[to_atom(cname)] = str(c["parent"]).strip()
        self.series = {
            _stem(n): c["name"]
            for c in self.data.get("components", [])
            for n in (c.get("aliases") or [])
            if c.get("name") and _stem(n) != _key(n) and _stem(n) == _key(c["name"])
        }
        self.variant_map: dict[str, str] = {}
        for v in self.data.get("variants", []):
            vname = str(v.get("name") or "").strip()
            if not vname:
                continue
            for n in [vname, *(v.get("aliases") or [])]:
                k = re.sub(r"[^a-z0-9]+", "", str(n).lower())
                if k:
                    self.variant_map.setdefault(k, vname)

    def comp(self, raw: str) -> str:
        s = str(raw or "").strip()
        if not s:
            return ""
        return self.canon.get(_key(s)) or self.series.get(_stem(s)) or s

    def variants(self, raw_list: list[str], known: bool = False) -> list[str]:
        out: list[str] = []
        for v in raw_list or []:
            s = str(v or "").strip()
            if not s:
                continue
            best = self.variant_map.get(re.sub(r"[^a-z0-9]+", "", s.lower()))
            chosen = best or ("" if known and self.variant_map else s)
            if chosen and chosen not in out:
                out.append(chosen)
        return out


def _stable_id(prefix: str, *parts: Any) -> str:
    key = "|".join(str(p) for p in parts)
    return prefix + hashlib.sha256(key.encode("utf-8")).hexdigest()[:10]


def _record_attr(fb: FactBase, fid: str, catom: str, raw_attr_atom: str, raw_val: str) -> None:
    spec = parse_value_spec(raw_val)
    aatom = canonicalize_attr(raw_attr_atom, spec.dim)
    if raw_attr_atom and aatom != raw_attr_atom:
        fb.add("attr_alias", raw_attr_atom, aatom, fact_id=fid)
        fb.add("qual", fid, "attr_as_written", raw_attr_atom, fact_id=fid)
    num_out: Any = spec.num if spec.num is not None else ""
    fb.add("attr", fid, catom, aatom, raw_val, num_out, spec.unit, fact_id=fid)
    if spec.si_val is not None and spec.dim:
        fb.add("attr_si", fid, catom, aatom, spec.si_val, spec.dim, fact_id=fid)
    if spec.low_si is not None and spec.high_si is not None and spec.dim:
        fb.add("attr_range", fid, catom, aatom, spec.low_si, spec.high_si, spec.dim, spec.qualifier, fact_id=fid)
    if spec.qualifier != "text":
        fb.add("qual", fid, "qualifier", spec.qualifier, fact_id=fid)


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
        doc_sha256 = str(rec.get("sha256") or "")
        doc_id = _stable_id("D", uri)
        role = str(rec.get("role") or "")
        fb.add("doc", doc_id, doc_label, uri, role, fact_id=doc_id)
        for topic in rec.get("authority_for") or []:
            tatom = to_atom(str(topic))
            if tatom:
                fb.add("authority_for", doc_id, tatom, fact_id=doc_id)
        doc_variants_canon = resolver.variants(rec.get("variants") or [], known=True)
        doc_variants = [to_atom(v) for v in doc_variants_canon if to_atom(v)]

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
            x_vs = resolver.variants(x.get("variants") or [], known=True)
            vs = [to_atom(v) for v in (x_vs or doc_variants_canon) if to_atom(v)] or ["common"]
            cid = _stable_id("C", uri, line, catom, patom, ",".join(vs))
            src_str = f"{doc_label}:{line}" if line else doc_label
            fb.register_source(cid, source=src_str, uri=uri, line=line, doc=doc_label, origin="build", doc_sha256=doc_sha256)
            fb.add("label", catom, canon)
            if to_atom(raw_name) and to_atom(raw_name) != catom:
                fb.add("alias", catom, to_atom(raw_name))
            fb.add("part", cid, catom, kind, patom, cnt, fact_id=cid)
            fb.add("qual", cid, "doc", doc_label, fact_id=cid)
            fb.add("qual", cid, "origin", "build", fact_id=cid)
            for v in vs:
                fb.add("part_variant", cid, catom, v, cnt, fact_id=cid)
                fb.add("qual", cid, "variant", v, fact_id=cid)

        # Detect numbered series members in this document (matching sysmap.cards)
        members: dict[str, set[str]] = defaultdict(set)
        for f in rec.get("facts") or []:
            about_s = str(f.get("about") or "").strip()
            if about_s:
                members[_stem(about_s)].add(_key(about_s))

        # Facts (attributes)
        for f in rec.get("facts") or []:
            raw_about = str(f.get("about") or "").strip()
            canon = resolver.comp(raw_about)
            catom = to_atom(canon)
            if not catom:
                continue
            raw_attr = str(f.get("attribute") or "").strip()
            raw_aatom = to_atom(raw_attr)
            raw_val = str(f.get("value") or "").strip()
            line = int(f.get("line") or 0)
            vs_canon = resolver.variants(f.get("variants") or []) or doc_variants_canon
            vs_atoms = [to_atom(v) for v in vs_canon if to_atom(v)] or ["common"]
            # Exact match with sysmap._fact_id
            fid = _stable_id("F", uri, line, ",".join(vs_canon), raw_about, raw_attr, raw_val)
            src_str = f"{doc_label}:{line}" if line else doc_label
            fb.register_source(fid, source=src_str, uri=uri, line=line, doc=doc_label, origin="build", doc_sha256=doc_sha256)
            fb.add("label", catom, canon)
            if to_atom(raw_about) and to_atom(raw_about) != catom:
                fb.add("alias", catom, to_atom(raw_about))
            if len(members[_stem(raw_about)]) > 1 and re.search(r"\d$", raw_about):
                fb.add("qual", fid, "member", to_atom(raw_about), fact_id=fid)
            _record_attr(fb, fid, catom, raw_aatom, raw_val)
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
            raw_from = str(i.get("from") or "").strip()
            raw_to = str(i.get("to") or "").strip()
            canon_from = resolver.comp(raw_from)
            canon_to = resolver.comp(raw_to)
            src_atom = to_atom(canon_from)
            dst_atom = to_atom(canon_to)
            if not src_atom and not dst_atom:
                continue
            if src_atom:
                fb.add("label", src_atom, canon_from)
                if to_atom(raw_from) != src_atom:
                    fb.add("alias", src_atom, to_atom(raw_from))
            if dst_atom:
                fb.add("label", dst_atom, canon_to)
                if to_atom(raw_to) != dst_atom:
                    fb.add("alias", dst_atom, to_atom(raw_to))
            iname = to_atom(str(i.get("name") or ""))
            med = to_atom(str(i.get("medium") or ""))
            details = str(i.get("details") or "").strip()
            line = int(i.get("line") or 0)
            iid = _stable_id("I", uri, line, iname, src_atom, dst_atom, med)
            src_str = f"{doc_label}:{line}" if line else doc_label
            fb.register_source(iid, source=src_str, uri=uri, line=line, doc=doc_label, origin="build", doc_sha256=doc_sha256)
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
        at_line = 0
        if first_src.get("at") and ":" in str(first_src["at"]):
            tail = str(first_src["at"]).rsplit(":", 1)[1]
            if tail.isdigit():
                at_line = int(tail)
        fb.register_source(
            aid,
            source=src_str,
            uri=str(first_src.get("uri") or ""),
            line=at_line,
            doc=str(first_src.get("label") or ""),
            origin="reader",
            text=text,
            doc_sha256=str(first_src.get("doc_sha256") or ""),
        )
        if kind == "wrong" and a.get("target"):
            fb.add("reported_wrong", str(a["target"]), aid, text, fact_id=aid)
        elif kind == "gap":
            fb.add("known_gap", aid, about, text, fact_id=aid)
        elif kind == "conflict":
            fb.add("known_conflict", about, aid, "", text, fact_id=aid)
        elif kind == "fact" and about:
            if ":" in text:
                raw_attr, raw_val = [p.strip() for p in text.split(":", 1)]
                raw_aatom = to_atom(raw_attr)
            else:
                raw_aatom, raw_val = "", text
            _record_attr(fb, aid, about, raw_aatom, raw_val)
            fb.add("qual", aid, "origin", "reader", fact_id=aid)
            vs = [to_atom(v) for v in resolver.variants(a.get("variants") or []) if to_atom(v)] or ["common"]
            for v in vs:
                fb.add("qual", aid, "variant", v, fact_id=aid)

    # Joined known conflicts & gaps
    for cf in (joined or {}).get("conflicts") or []:
        about = to_atom(resolver.comp(str(cf.get("about") or "")))
        ids = list(cf.get("ids") or [])
        id1 = str(ids[0]) if len(ids) > 0 else ""
        id2 = str(ids[1]) if len(ids) > 1 else ""
        fb.add("known_conflict", about, id1, id2, str(cf.get("what") or ""))
    for idx, g in enumerate((joined or {}).get("not_covered") or []):
        fb.add("known_gap", f"G{idx + 1}", "", str(g))

    # Optional scoped modeling facts (`.sessions/<scope>.facts.json`)
    for sf in scope_facts or []:
        sid = str(sf.get("id") or _stable_id("S", sf.get("uri"), sf.get("line"), sf.get("claim")))
        kind = str(sf.get("kind") or "")
        subj = to_atom(resolver.comp(str(sf.get("subject") or "")))
        fields = sf.get("fields") or {}
        raw_scope_tag = str(sf.get("scope_tag") or "common")
        resolved_vs = resolver.variants([raw_scope_tag]) if raw_scope_tag != "common" else []
        scope_tag = to_atom(resolved_vs[0] if resolved_vs else raw_scope_tag) or "common"
        uri = str(sf.get("uri") or "")
        line = int(sf.get("line") or 0)
        doc_label = str(sf.get("doc") or uri.rsplit("/", 1)[-1])
        src_str = f"{doc_label}:{line}" if line else doc_label
        fb.register_source(
            sid, source=src_str, uri=uri, line=line, doc=doc_label,
            origin="scope_fact", doc_sha256=str(sf.get("doc_sha256") or ""),
        )
        fb.add("qual", sid, "variant", scope_tag, fact_id=sid)
        fb.add("qual", sid, "origin", "scope_fact", fact_id=sid)
        if kind == "part" and subj:
            patom = to_atom(resolver.comp(str(fields.get("parent") or "")))
            cnt = int(fields.get("count") or 1)
            fb.add("part", sid, subj, "part", patom, cnt, fact_id=sid)
            fb.add("part_variant", sid, subj, scope_tag, cnt, fact_id=sid)
        elif kind == "attribute" and subj:
            raw_aatom = to_atom(str(fields.get("name") or ""))
            val = str(fields.get("value") or "")
            unit_s = str(fields.get("unit") or "")
            raw_val = f"{val} {unit_s}".strip() if unit_s and unit_s not in val else val
            _record_attr(fb, sid, subj, raw_aatom, raw_val)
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


_FB_CACHE: dict[tuple[str, str, int, str, float], FactBase] = {}


def load_kb(db: Path, scope: str | None = None) -> FactBase:
    """Load and cache the compiled FactBase for ``db`` (invalidated automatically when map or scope changes)."""
    from . import mapstore

    root = str(Path(db).resolve())
    st = mapstore.state(db)
    adds = mapstore.added(db)
    scope_key = scope or ""
    scope_mtime = 0.0
    fp: Path | None = None
    if scope:
        from . import facts as facts_mod

        fp = facts_mod.facts_path(db, scope)
        if not fp.exists():
            raise SystemExit(f"docmem query: scope facts file not found: {fp}")
        scope_mtime = fp.stat().st_mtime

    cache_key = (root, st, len(adds), scope_key, scope_mtime)
    cached = _FB_CACHE.get(cache_key)
    if cached is not None:
        return cached

    recs = mapstore.records(db)
    j = mapstore.joined(db)
    sfacts = (json.loads(fp.read_text(encoding="utf-8")).get("facts") or []) if fp is not None else None
    fb = compile_facts(recs, j, adds, sfacts)
    if len(_FB_CACHE) >= 16:
        _FB_CACHE.clear()
    _FB_CACHE[cache_key] = fb
    return fb


# ---------------------------------------------------------------- high-level symbolic operators (for small models & presets)


def _resolve_entity_atom(fb: FactBase, raw: str) -> str:
    """Resolve a surface name, alias, or atom to its canonical KB atom if one exists."""
    atom = to_atom(raw)
    if not atom:
        return ""
    for (canon, alias_atom) in fb.rows("alias"):
        if alias_atom == atom:
            return str(canon)
    return atom


def compute_rollup(fb: FactBase, root_raw: str, attr_raw: str, variant_raw: str = "common") -> dict[str, Any]:
    """Multiplicity- & deduplication-aware SI rollup of ``attr`` across descendants of ``root`` in ``variant``."""
    root = _resolve_entity_atom(fb, root_raw)
    attr = canonicalize_attr(to_atom(attr_raw))
    variant = _resolve_entity_atom(fb, variant_raw) or "common"

    wrong_ids = {tid for (tid, _cid, _txt) in fb.rows("reported_wrong")}
    # Direct parent -> children + variant-specific counts
    children_of: dict[str, set[str]] = defaultdict(set)
    for (c, p) in fb.rows("part_of"):
        children_of[p].add(c)

    part_counts: dict[str, int] = {}
    present_in_var: set[str] = set()
    has_any_variants = False
    for (fid, p, v, cnt) in fb.rows("part_variant"):
        if fid in wrong_ids:
            continue
        if v != "common":
            has_any_variants = True
        if v == variant:
            present_in_var.add(p)
            part_counts[p] = max(part_counts.get(p, 0), int(cnt or 1))
        elif v == "common" and p not in part_counts:
            present_in_var.add(p)
            part_counts[p] = int(cnt or 1)

    # Effective SI values per part in this variant, deduplicating equal SI values across documents
    si_by_id: dict[str, tuple[float, str]] = {
        fid: (float(si), str(dim)) for (fid, _p, _a, si, dim) in fb.rows("attr_si") if fid not in wrong_ids
    }
    part_vals: dict[str, list[tuple[str, float, str, ProofNode]]] = defaultdict(list)
    for (fid, p, a, _raw, v), pnode in fb.rows("effective_attr").items():
        if a == attr and (v == variant or (v == "common" and not has_any_variants)) and fid in si_by_id:
            si_v, dim_v = si_by_id[fid]
            part_vals[p].append((fid, si_v, dim_v, pnode))

    contributors: list[dict[str, Any]] = []
    missing: list[str] = []
    conflicts: list[str] = []
    proofs: list[ProofNode] = []
    dims: set[str] = set()
    total_si = 0.0
    visited: set[str] = {root}

    def walk(node: str, mult: int) -> None:
        kids = sorted(c for c in children_of.get(node, ()) if c not in visited and (not present_in_var or c in present_in_var))
        for c in kids:
            visited.add(c)
            c_mult = mult * max(1, part_counts.get(c, 1))
            vals = part_vals.get(c, [])
            sub_kids = [k for k in children_of.get(c, ()) if k not in visited and (not present_in_var or k in present_in_var)]
            if vals:
                # Deduplicate SI-identical claims from multiple documents; flag genuine conflicts
                distinct_si: list[tuple[str, float, str, ProofNode]] = []
                for item in vals:
                    if not any(d == item[2] and math.isclose(s, item[1], rel_tol=1e-6, abs_tol=1e-9) for (_, s, d, _) in distinct_si):
                        distinct_si.append(item)
                if len(distinct_si) > 1:
                    conflicts.append(c)
                fid, si_v, dim_v, pnode = distinct_si[0]
                dims.add(dim_v)
                sub_tot = c_mult * si_v
                total_si_Add(sub_tot)
                proofs.append(pnode)
                src = fb.provenance.get(fid, {}).get("source", "")
                contributors.append({
                    "part": c, "count": c_mult, "unit_si": si_v, "subtotal_si": sub_tot,
                    "dimension": dim_v, "fact_id": fid, "source": src,
                })
            elif sub_kids:
                walk(c, c_mult)
            else:
                missing.append(c)

    def total_si_Add(delta: float) -> None:
        nonlocal total_si
        total_si += delta

    walk(root, 1)
    if len(dims) > 1 or conflicts:
        status = "conflict"
    elif missing or not contributors:
        status = "incomplete"
    else:
        status = "complete"
    dim_out = sorted(dims)[0] if len(dims) == 1 else ("mixed" if len(dims) > 1 else "")
    return {
        "root": root,
        "attribute": attr,
        "variant": variant,
        "total_si": round(total_si, 9),
        "dimension": dim_out,
        "status": status,
        "contributors": contributors,
        "missing_parts": missing,
        "conflicting_parts": conflicts,
        "_proofs": proofs,
    }


def diff_variants(fb: FactBase, var_a_raw: str, var_b_raw: str) -> dict[str, Any]:
    """Deterministically compare two variants: exclusive parts, multiplicity diffs, and SI-aware attribute diffs."""
    fb.materialize()
    va = _resolve_entity_atom(fb, var_a_raw)
    vb = _resolve_entity_atom(fb, var_b_raw)
    wrong_ids = {tid for (tid, _cid, _txt) in fb.rows("reported_wrong")}

    parts_a: dict[str, tuple[int, str]] = {}
    parts_b: dict[str, tuple[int, str]] = {}
    parts_common: set[str] = set()
    for (fid, p, v, cnt) in fb.rows("part_variant"):
        if fid in wrong_ids:
            continue
        src = fb.provenance.get(fid, {}).get("source", "")
        if v == va:
            if p not in parts_a or cnt > parts_a[p][0]:
                parts_a[p] = (int(cnt), src)
        elif v == vb:
            if p not in parts_b or cnt > parts_b[p][0]:
                parts_b[p] = (int(cnt), src)
        elif v == "common":
            parts_common.add(p)

    only_a = [
        {"part": p, "count": parts_a[p][0], "source": parts_a[p][1]}
        for p in sorted(parts_a) if p not in parts_b and p not in parts_common
    ]
    only_b = [
        {"part": p, "count": parts_b[p][0], "source": parts_b[p][1]}
        for p in sorted(parts_b) if p not in parts_a and p not in parts_common
    ]
    count_diffs = [
        {"part": p, "count_a": parts_a[p][0], "count_b": parts_b[p][0],
         "sources": [s for s in (parts_a[p][1], parts_b[p][1]) if s]}
        for p in sorted(set(parts_a) & set(parts_b))
        if parts_a[p][0] != parts_b[p][0]
    ]

    attrs_a: dict[tuple[str, str], tuple[str, str]] = {}
    attrs_b: dict[tuple[str, str], tuple[str, str]] = {}
    for (fid, p, a, raw_val, v) in fb.rows("effective_attr"):
        if not a:
            continue
        src = fb.provenance.get(fid, {}).get("source", "")
        if v == va and (p, a) not in attrs_a:
            attrs_a[(p, a)] = (raw_val, src)
        elif v == vb and (p, a) not in attrs_b:
            attrs_b[(p, a)] = (raw_val, src)

    attr_diffs: list[dict[str, Any]] = []
    same_attrs = 0
    for key in sorted(set(attrs_a) | set(attrs_b)):
        p, a = key
        va_item = attrs_a.get(key)
        vb_item = attrs_b.get(key)
        if va_item and vb_item:
            if _values_conflict(va_item[0], vb_item[0]):
                attr_diffs.append({
                    "part": p, "attribute": a,
                    "val_a": va_item[0], "source_a": va_item[1],
                    "val_b": vb_item[0], "source_b": vb_item[1],
                })
            else:
                same_attrs += 1
    return {
        "variant_a": va,
        "variant_b": vb,
        "only_in_a": only_a,
        "only_in_b": only_b,
        "count_diffs": count_diffs,
        "attribute_diffs": attr_diffs,
        "shared_unchanged_attributes": same_attrs,
    }


def trace_tree(fb: FactBase, root_raw: str) -> dict[str, Any]:
    """Return hierarchical BOM subtree under ``root`` with variants, counts, and sources."""
    fb.materialize()
    root = _resolve_entity_atom(fb, root_raw)
    wrong_ids = {tid for (tid, _cid, _txt) in fb.rows("reported_wrong")}
    children: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen_edge: set[tuple[str, str, int]] = set()
    vars_of: dict[str, set[str]] = defaultdict(set)
    for (fid, p, v, _cnt) in fb.rows("part_variant"):
        if fid not in wrong_ids:
            vars_of[p].add(v)
    for (fid, child, kind, parent, cnt) in fb.rows("part"):
        if fid in wrong_ids or not parent:
            continue
        ek = (parent, child, int(cnt))
        if ek in seen_edge:
            continue
        seen_edge.add(ek)
        children[parent].append({
            "part": child,
            "kind": kind,
            "count": int(cnt),
            "variants": sorted(vars_of.get(child, ())),
            "fact_id": fid,
            "source": fb.provenance.get(fid, {}).get("source", ""),
        })

    nodes: list[dict[str, Any]] = []
    visited: set[str] = {root}

    def walk(curr: str, depth: int) -> None:
        for item in sorted(children.get(curr, ()), key=lambda x: x["part"]):
            c = item["part"]
            nodes.append({**item, "parent": curr, "depth": depth})
            if c not in visited:
                visited.add(c)
                walk(c, depth + 1)

    walk(root, 1)
    return {"root": root, "count": len(nodes), "nodes": nodes}


def trace_paths(fb: FactBase, start_raw: str, target_raw: str = "") -> dict[str, Any]:
    """Find shortest directed interface chains from ``start`` (to ``target`` or all reachable nodes) with sources."""
    fb.materialize()
    start = _resolve_entity_atom(fb, start_raw)
    target = _resolve_entity_atom(fb, target_raw) if target_raw else ""
    wrong_ids = {tid for (tid, _cid, _txt) in fb.rows("reported_wrong")}
    adj: dict[str, list[dict[str, str]]] = defaultdict(list)
    for (fid, name, src, dst, med, det) in fb.rows("conn"):
        if fid in wrong_ids or not src or not dst:
            continue
        adj[src].append({
            "from": src, "to": dst, "name": name, "medium": med, "details": det,
            "fact_id": fid, "source": fb.provenance.get(fid, {}).get("source", ""),
        })

    paths: list[dict[str, Any]] = []
    q_bfs: deque[tuple[str, list[dict[str, str]]]] = deque([(start, [])])
    best_depth: dict[str, int] = {start: 0}
    while q_bfs:
        curr, hops = q_bfs.popleft()
        for edge in adj.get(curr, ()):
            nxt = edge["to"]
            if any(h["from"] == nxt for h in hops) or nxt == start:
                continue
            new_hops = [*hops, edge]
            if nxt not in best_depth or len(new_hops) <= best_depth[nxt]:
                best_depth[nxt] = len(new_hops)
                if not target or nxt == target:
                    paths.append({
                        "from": start,
                        "to": nxt,
                        "hops": new_hops,
                        "sources": [h["source"] for h in new_hops if h["source"]],
                    })
                if nxt != target and len(new_hops) < 12:
                    q_bfs.append((nxt, new_hops))
    return {"from": start, "to": target or "*", "count": len(paths), "paths": paths}


def describe_schema(fb: FactBase, atom_filter: str = "") -> dict[str, Any]:
    """Return a compact, small-model-friendly schema & vocabulary inventory for this KB."""
    vocab = fb.vocabulary()
    preds = fb.predicates()
    filt = atom_filter.strip().lower()
    if filt:
        vocab = {k: [x for x in vs if filt in x] for k, vs in vocab.items()}
    return {"predicates": preds, "vocabulary": vocab}


# ---------------------------------------------------------------- Datalog query parser

class QueryError(ValueError):
    """Raised on syntax, schema, or evaluation errors in a Datalog query."""


_TOKEN_RE = re.compile(
    r"""
    \s*(?:
        (?P<COMMENT>%[^\n]*)
      | (?P<STRING>"(?:\\.|[^"\\])*")
      | (?P<NUMBER>[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)
      | (?P<OP>:-|\\[\+=]|=<|<=|>=|!=|==|<|>|=)
      | (?P<PUNCT>[(),.;])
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
class OrGoal:
    left: tuple[Any, ...]
    right: tuple[Any, ...]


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
        goals = self.parse_disjunction(stop_at=None)
        if self.peek() == ("PUNCT", "."):
            self.pop()
        if self.peek() is not None:
            raise QueryError(f"Unexpected trailing token: {self.peek()[1]!r}")
        return ParsedQuery(head_vars=head_vars, goals=goals)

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

    def parse_disjunction(self, stop_at: str | None) -> tuple[Any, ...]:
        left = tuple(self.parse_conjunction(stop_at=stop_at))
        if self.peek() == ("PUNCT", ";"):
            self.pop()
            right = self.parse_disjunction(stop_at=stop_at)
            return (OrGoal(left, right),)
        return left

    def parse_conjunction(self, stop_at: str | None) -> list[Any]:
        goals: list[Any] = []
        while True:
            goals.append(self.parse_goal())
            nxt = self.peek()
            if nxt == ("PUNCT", ","):
                self.pop()
                continue
            if nxt == ("PUNCT", ";"):
                break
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
        # Parenthesized group (e.g. (G1 ; G2))
        if tok == ("PUNCT", "("):
            self.pop()
            inner = self.parse_disjunction(stop_at=")")
            self.expect("PUNCT", ")")
            return inner[0] if len(inner) == 1 else OrGoal(inner, ())

        # Negation: \+ Goal or \+ (G1, G2) or not(G1, G2)
        if tok == ("OP", r"\+"):
            self.pop()
            if self.peek() == ("PUNCT", "("):
                self.pop()
                inner = self.parse_disjunction(stop_at=")")
                self.expect("PUNCT", ")")
                return NotGoal(inner)
            return NotGoal((self.parse_goal(),))
        if tok[0] == "IDENT" and tok[1] == "not" and self.peek(1) == ("PUNCT", "("):
            self.pop()
            self.pop()
            inner = self.parse_disjunction(stop_at=")")
            self.expect("PUNCT", ")")
            return NotGoal(inner)

        # Aggregates
        if tok[0] == "IDENT" and tok[1] in ("count", "sum", "min", "max", "aggregate_all") and self.peek(1) == ("PUNCT", "("):
            return self.parse_agg()

        # Comparison: Term OP Term (supports <= as synonym for =<, which small models often write!)
        if self.peek(1) and self.peek(1)[0] == "OP" and self.peek(1)[1] != ":-":
            left = self.parse_term()
            op = self.expect("OP")
            right = self.parse_term()
            return CmpGoal("=<" if op == "<=" else op, left, right)

        return self.parse_atom()

    def parse_agg(self) -> AggGoal:
        fn = self.expect("IDENT")
        self.expect("PUNCT", "(")
        if fn == "aggregate_all":
            kind = self.expect("IDENT")
            if kind not in ("count", "sum", "min", "max"):
                raise QueryError(f"Unsupported aggregate_all kind: {kind!r}; fix: use count, sum, min, or max")
            self.expect("PUNCT", ",")
        else:
            kind = fn
        target = self.parse_term()
        if not isinstance(target, Var) or target.name == "_":
            raise QueryError(f"{fn} target must be a named variable (e.g. {fn}(P, ..., N))")
        self.expect("PUNCT", ",")
        if self.peek() == ("PUNCT", "("):
            self.pop()
            body = self.parse_disjunction(stop_at=")")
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
            raise QueryError(
                f"Predicate name must be lowercase, got {pred!r}. "
                f"fix: variables start with uppercase (X), predicates start with lowercase (fact, part_of_trans)."
            )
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
            return float(val) if ("." in val or "e" in val.lower()) else int(val)
        if kind == "IDENT":
            if val == "_" or val[0].isupper():
                return Var(val)
            return val
        raise QueryError(f"Expected term, got {val!r}")


def parse_query(text: str) -> ParsedQuery:
    return _Parser(_tokenize(text)).parse_query()


# ---------------------------------------------------------------- static validation & fuzzy hints


def _validate_goals(fb: FactBase, goals: tuple[Any, ...]) -> None:
    """Validate predicate names and arities up-front with actionable `fix:` hints."""
    known = dict(PREDICATE_SIGNATURES)
    for p, rows in fb.tables.items():
        if p not in known and rows:
            sample = next(iter(rows))
            known[p] = (len(sample), f"{p}({', '.join(f'Arg{i + 1}' for i in range(len(sample)))})")

    def check(g: Any) -> None:
        if isinstance(g, AtomTerm):
            if g.pred not in known:
                close = difflib.get_close_matches(g.pred, sorted(known), n=3, cutoff=0.45)
                sug = ", ".join(known[c][1] for c in close) if close else "fact(Subject, Relation, Object)"
                raise QueryError(
                    f"Unknown predicate '{g.pred}/{len(g.args)}'. "
                    f"fix: closest predicates: {sug} (or use fact(Subject, {g.pred}, Value) to query an attribute/relation)."
                )
            arity, sig = known[g.pred]
            if len(g.args) != arity:
                extra = " For a simple 3-argument triple, use fact(Subject, Relation, Object)." if len(g.args) == 3 and g.pred != "fact" else ""
                raise QueryError(
                    f"Wrong arity for '{g.pred}': got {len(g.args)} argument(s), expected {arity}: {sig}.{extra}"
                )
        elif isinstance(g, NotGoal):
            for sub in g.inner:
                check(sub)
        elif isinstance(g, OrGoal):
            for sub in g.left:
                check(sub)
            for sub in g.right:
                check(sub)
        elif isinstance(g, AggGoal):
            for sub in g.body:
                check(sub)

    for goal in goals:
        check(goal)


def _vars_in_goals(goals: tuple[Any, ...]) -> set[str]:
    out: set[str] = set()

    def visit(x: Any) -> None:
        if isinstance(x, Var) and x.name != "_":
            out.add(x.name)
        elif isinstance(x, AtomTerm):
            for a in x.args:
                visit(a)
        elif isinstance(x, (CmpGoal,)):
            visit(x.left)
            visit(x.right)
        elif isinstance(x, NotGoal):
            for s in x.inner:
                visit(s)
        elif isinstance(x, OrGoal):
            for s in x.left:
                visit(s)
            for s in x.right:
                visit(s)
        elif isinstance(x, AggGoal):
            visit(x.out)
            for s in x.body:
                visit(s)

    for g in goals:
        visit(g)
    return out


def _empty_result_hints(fb: FactBase, goals: tuple[Any, ...]) -> list[str]:
    """When a valid query returns 0 rows, inspect constant atoms and suggest aliases or fuzzy matches."""
    vocab = fb.vocabulary()
    all_parts = set(vocab["parts"])
    all_attrs = set(vocab["attributes"])
    all_vars = set(vocab["variants"])
    all_meds = set(vocab["mediums"])
    alias_to_canon: dict[str, str] = {str(al): str(can) for (can, al) in fb.rows("alias")}
    attr_al_to_canon: dict[str, str] = {str(al): str(can) for (al, can) in fb.rows("attr_alias")}
    builtin_rels = {"part_of", "part_of_trans", "instance_of", "connected_to", "connected_trans", "has_requirement"}
    known_any = all_parts | all_attrs | all_vars | all_meds | builtin_rels | {"common", "mass", "power", "voltage", "current", "time", "length", "pressure", "frequency", "flow", "bitrate", "temperature"}

    atoms_seen: list[tuple[str, str]] = []  # (atom, role_hint)

    def collect(gs: tuple[Any, ...]) -> None:
        for g in gs:
            if isinstance(g, AtomTerm):
                for idx, a in enumerate(g.args):
                    if isinstance(a, str) and re.fullmatch(r"[a-z][a-z0-9_]*", a):
                        role = "any"
                        if g.pred in ("part_of", "part_of_trans", "connected_trans", "unconnected_part"):
                            role = "part"
                        elif g.pred == "fact" and idx == 0:
                            role = "part"
                        elif g.pred == "fact" and idx == 1:
                            role = "attr"
                        elif g.pred in ("attr", "attr_si", "attr_range", "effective_attr") and idx == 1:
                            role = "part"
                        elif g.pred in ("attr", "attr_si", "attr_range", "effective_attr") and idx == 2:
                            role = "attr"
                        elif g.pred == "effective_attr" and idx == 4:
                            role = "variant"
                        atoms_seen.append((a, role))
            elif isinstance(g, OrGoal):
                collect(g.left)
                collect(g.right)
            elif isinstance(g, AggGoal):
                collect(g.body)
            elif isinstance(g, NotGoal):
                collect(g.inner)

    collect(goals)
    hints: list[str] = []
    checked: set[str] = set()
    for atom, role in atoms_seen:
        if atom in checked:
            continue
        checked.add(atom)
        if atom in alias_to_canon and atom not in all_parts and atom not in all_vars:
            hints.append(f"'{atom}' is an alias for '{alias_to_canon[atom]}'; fix: replace '{atom}' with '{alias_to_canon[atom]}'.")
            continue
        if atom in attr_al_to_canon and atom not in all_attrs and role == "attr":
            hints.append(f"attribute '{atom}' was canonicalized to '{attr_al_to_canon[atom]}'.")
            continue
        pool = (
            vocab["parts"] if role == "part"
            else vocab["attributes"] if role == "attr"
            else vocab["variants"] if role == "variant"
            else sorted(known_any)
        )
        pool_set = set(pool)
        if pool and atom not in pool_set and (role != "any" or atom not in known_any):
            sub_matches = [p for p in pool if atom in p or p in atom][:4]
            fuzzy = difflib.get_close_matches(atom, pool, n=4, cutoff=0.45)
            cands = list(dict.fromkeys([*sub_matches, *fuzzy]))[:4]
            label = {"part": "part", "attr": "attribute", "variant": "variant"}.get(role, "atom")
            if cands:
                hints.append(f"no {label} '{atom}' in this KB; closest: {', '.join(cands)}.")
            elif pool:
                hints.append(f"no {label} '{atom}' in this KB; available {label}s: {', '.join(pool[:6])}.")
    return hints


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
        if math.isinf(float(a)) or math.isinf(float(b)):
            return float(a) == float(b)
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
            raise QueryError("Unbound variable in '=' comparison; fix: place a binding goal first")
        return _eq_val(lv, rv), env
    if isinstance(lv, Var) or isinstance(rv, Var):
        vname = lv.name if isinstance(lv, Var) else rv.name
        raise QueryError(f"Unbound variable '{vname}' in '{op}' comparison; fix: place a binding goal before '{op}'")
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
        elif isinstance(x, OrGoal):
            for s in x.left:
                visit(s)
            for s in x.right:
                visit(s)
        elif isinstance(x, NotGoal):
            pass  # variables only inside negation are not projected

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
    """Evaluate a Datalog query against ``fb`` and return structured results with provenance and hints."""
    t0 = time.perf_counter()
    fb.materialize()
    parsed = parse_query(query_text)
    _validate_goals(fb, parsed.goals)
    proj_vars = list(parsed.head_vars) if parsed.head_vars is not None else _collect_vars(parsed.goals)
    deadline = time.monotonic() + max(0.05, timeout_s)

    def eval_goals(
        goals: tuple[Any, ...],
        env: dict[str, Any],
        proofs: tuple[ProofNode, ...],
        outer_needed_vars: frozenset[str],
    ) -> list[tuple[dict[str, Any], tuple[ProofNode, ...]]]:
        if time.monotonic() > deadline:
            raise QueryError(f"Query timed out after {timeout_s:.1f}s")
        if not goals:
            return [(env, proofs)]
        g, rest = goals[0], goals[1:]
        needed_after = outer_needed_vars | frozenset(_vars_in_goals(rest))

        if isinstance(g, AtomTerm):
            if g.pred == "contains":
                hay = _resolve(g.args[0], env)
                needle = _resolve(g.args[1], env)
                if isinstance(hay, Var) or isinstance(needle, Var):
                    raise QueryError("contains(Text, Substring) requires both arguments to be bound first")
                if str(needle).lower() in str(hay).lower():
                    return eval_goals(rest, env, proofs, outer_needed_vars)
                return []

            # Canonicalize constant attribute synonyms (e.g. `weight` -> `mass`) on attribute predicates
            query_args = list(g.args)
            attr_arg_idx = (
                1 if g.pred == "fact"
                else 2 if g.pred in ("stmt", "attr", "attr_si", "attr_range", "effective_attr")
                else 1 if g.pred in ("attr_conflict", "budget_rollup")
                else -1
            )
            if attr_arg_idx >= 0 and attr_arg_idx < len(query_args):
                a_val = _resolve(query_args[attr_arg_idx], env)
                if isinstance(a_val, str):
                    canon_a = canonicalize_attr(a_val)
                    if canon_a != a_val and fb.lookup(g.pred, [(attr_arg_idx, canon_a)]):
                        query_args[attr_arg_idx] = canon_a

            # Build bound-column filter for O(1) hash-indexed lookup
            bound_cols: list[tuple[int, Any]] = []
            for idx, arg in enumerate(query_args):
                resolved = _resolve(arg, env)
                if not isinstance(resolved, Var) and isinstance(resolved, (str, int)):
                    bound_cols.append((idx, resolved))

            candidates = fb.lookup(g.pred, bound_cols)
            out: list[tuple[dict[str, Any], tuple[ProofNode, ...]]] = []
            for tup, pnode in candidates:
                if len(tup) != len(query_args):
                    continue
                cur: dict[str, Any] | None = env
                for arg, val in zip(query_args, tup):
                    assert cur is not None
                    cur = _unify_value(arg, val, cur)
                    if cur is None:
                        break
                if cur is not None:
                    out.extend(eval_goals(rest, cur, proofs + (pnode,), outer_needed_vars))
            return out

        if isinstance(g, CmpGoal):
            ok, nxt = _eval_cmp(g.op, g.left, g.right, env)
            return eval_goals(rest, nxt, proofs, outer_needed_vars) if ok else []

        if isinstance(g, NotGoal):
            # Guard against floundering negation: a variable unbound in `env` that is also used later/projected!
            neg_vars = _vars_in_goals(g.inner)
            floundering = sorted(v for v in neg_vars if v not in env and v in needed_after)
            if floundering:
                v0 = floundering[0]
                raise QueryError(
                    f"Unbound variable '{v0}' inside negation (\\+); "
                    f"fix: place a positive goal binding '{v0}' before \\+."
                )
            if eval_goals(g.inner, env, (), frozenset()):
                return []
            return eval_goals(rest, env, proofs, outer_needed_vars)

        if isinstance(g, OrGoal):
            left_res = eval_goals(g.left + rest, env, proofs, outer_needed_vars)
            right_res = eval_goals(g.right + rest, env, proofs, outer_needed_vars) if g.right else []
            return left_res + right_res

        if isinstance(g, AggGoal):
            sub_res = eval_goals(g.body, env, (), frozenset({g.target.name}))
            vals: list[Any] = []
            sub_proofs: list[ProofNode] = []
            seen_items: set[tuple[Any, ...]] = set()
            for senv, sproofs in sub_res:
                if g.target.name not in senv:
                    continue
                v = senv[g.target.name]
                if g.kind == "count":
                    if (v,) not in seen_items:
                        seen_items.add((v,))
                        vals.append(v)
                        sub_proofs.extend(sproofs)
                else:
                    # Deduplicate identical underlying fact_id proofs so multi-path joins don't double-sum one fact
                    fids_key = tuple(sorted({fid for sp in sproofs for fid in sp.fact_ids()})) or (len(vals),)
                    dedup_key = (v, fids_key)
                    if dedup_key not in seen_items:
                        seen_items.add(dedup_key)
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
            return eval_goals(rest, nxt, proofs + (agg_pnode,), outer_needed_vars)

        raise QueryError(f"Unsupported goal: {g!r}")

    raw_results = eval_goals(parsed.goals, {}, (), frozenset(proj_vars))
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
        srcs = [dict(fb.provenance[fid]) for fid in fids if fid in fb.provenance]
        entry: dict[str, Any] = {
            "bindings": {v: env.get(v) for v in proj_vars},
            "fact_ids": fids,
            "sources": srcs,
        }
        if include_proof:
            entry["proof"] = [p.to_dict() for p in proofs]
        rows_out.append(entry)

    hints = _empty_result_hints(fb, parsed.goals) if not rows_out else []
    res: dict[str, Any] = {
        "status": "ok",
        "query": query_text.strip(),
        "vars": proj_vars,
        "count": len(rows_out),
        "truncated": truncated,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "rows": rows_out,
    }
    if hints:
        res["hints"] = hints
    return res


def verify_result_sources(result: dict[str, Any]) -> dict[str, Any]:
    """Cryptographically & line-level verify every cited source URI in a query result against live files."""
    from urllib.parse import unquote, urlparse

    # uri -> (status, sha256_hex, lines)
    cache: dict[str, tuple[str, str, list[str]]] = {}
    for row in result.get("rows") or []:
        for src in row.get("sources") or []:
            uri = str(src.get("uri") or "")
            line = int(src.get("line") or 0)
            expected_sha = str(src.get("doc_sha256") or "")
            if not uri:
                src["status"] = "unverified"
                continue
            if uri not in cache:
                try:
                    if uri.startswith("file://"):
                        path = Path(unquote(urlparse(uri).path))
                        raw_bytes = path.read_bytes()
                    else:
                        from . import sources

                        raw_bytes = sources.read_bytes(uri)
                    digest = hashlib.sha256(raw_bytes).hexdigest()
                    raw = raw_bytes.decode("utf-8", errors="replace")
                    cache[uri] = ("ok", digest, raw.splitlines())
                except Exception as exc:
                    cache[uri] = (f"missing:{exc}", "", [])
            st, digest, lines = cache[uri]
            if st != "ok":
                src["status"] = "missing"
            elif expected_sha and digest != expected_sha:
                src["status"] = "changed"
            elif line > 0 and line <= len(lines):
                src["status"] = "ok"
                src["excerpt"] = lines[line - 1].strip()
            elif line == 0:
                src["status"] = "ok"
            else:
                src["status"] = "changed"
    return result


# ---------------------------------------------------------------- formalism & text rendering

FORMALISM = """# docmem query — Symbolic Datalog & Presets over the System Map

Every fact is compiled from the KB's system map (`map_claims`, `map_joined`, `map_added`) and
optional `--scope` modeling facts, with its provenance ID (`F...`, `C...`, `I...`, `A...`, `S...`)
linking back to `file:line`.

## Quick small-model triple view (3-arg `fact` & 4-arg `stmt`)
- `fact(Part, Attr, RawValue)` / `stmt(Id, Part, Attr, RawValue)` — component attributes (canonical + original names)
- `fact(Child, part_of, Parent)` / `fact(Descendant, part_of_trans, Ancestor)`
- `fact(Part, instance_of, Kind)`
- `fact(From, connected_to, To)` / `fact(From, Medium, To)` / `fact(From, connected_trans, To)`
- `fact(Part, has_requirement, ReqId)` (with `--scope`)

## Full base predicates (EDB)
- `part(Id, Name, Kind, Parent, Count)`                     — component and immediate parent (`""` if root)
- `part_variant(Id, Name, Variant, Count)`                  — component presence & multiplicity in a variant
- `attr(Id, Part, Attr, RawValue, NumValue, Unit)`          — attribute (`Attr` is canonicalized; `attr_alias` keeps raw)
- `attr_si(Id, Part, Attr, SiValue, Dimension)`             — case-safe SI value (`W`, `kg`, `Pa`, `K`, `V`, `A`, `Hz`, ...)
- `attr_range(Id, Part, Attr, LowSi, HighSi, Dim, Qual)`    — parsed bounds/ranges (`exact`, `max`, `min`, `range`, `tolerance`, `approx`)
- `attr_alias(RawAttr, CanonicalAttr)`                      — guarded attribute synonym mapping
- `conn(Id, Name, From, To, Medium, Details)`               — directed interface/connection
- `qual(Id, Key, Value)`                                    — qualifiers (`variant`, `doc`, `origin`, `authority`, `qualifier`, `member`)
- `source(Id, SourceStr, Uri, Line)`                        — provenance pointer
- `label(Atom, SurfaceName)` / `alias(CanonicalAtom, Raw)`  — canonical atom <-> surface name and aliases
- `reported_wrong(TargetId, CorrectionId, Text)`            — reader corrections (`map add --wrong`)
- `known_conflict(About, Id1, Id2, Text)` / `known_gap(GapId, About, Text)`
- `doc(DocId, Label, Uri, Role)` / `authority_for(DocId, Topic)`
- With `--scope`: `req(Id, ReqId, Subject, Constraint)`, `state_trans(Id, Part, Event, ToState)`

## Built-in derived rules (IDB, cycle-safe)
- `part_of(Child, Parent)` / `part_of_trans(Descendant, Ancestor)`
- `connected(From, To, Medium)` / `connected_undir(A, B, Medium)`
- `connected_trans(From, To)` / `connected_medium_trans(From, To, Medium)`
- `effective_attr(Id, Part, Attr, RawValue, Variant)`       — variant override with `common` inheritance
- `attr_conflict(Part, Attr, Variant, Id1, Val1, Id2, Val2)` — SI unit-, temperature-, & interval/bound-aware conflict check
- `budget_rollup(RootPart, Attr, Variant, TotalSi, Dim, Status)` — deduplicated, multiplicity-weighted SI subtree sum
- `unconnected_part(Part)` / `variant_only(Part, Variant)`
- `contains(Text, Substring)`                               — case-insensitive substring filter

## Zero-Datalog presets (CLI)
- `docmem query --db KB --schema [--atoms FILTER]`          — list canonical parts, variants, attributes, and counts
- `docmem query --db KB --tree PART`                        — hierarchical BOM subtree with counts & sources
- `docmem query --db KB --paths FROM [--to TO]`             — multi-hop signal/power chains with step-by-step sources
- `docmem query --db KB --diff VARIANT_A VARIANT_B`         — deterministic variant diff (parts, counts, SI-aware attributes)
- `docmem query --db KB --rollup ATTR --under PART [--variant V]` — multiplicity-aware SI rollup + missing/conflicting parts
- `docmem query --db KB --conflicts [--verify]`             — unit- & bound-aware contradiction check

## Query syntax
- Simple triple join: `fact(P, part_of_trans, coolant_skid), fact(P, power, V).`
- Disjunction & filter: `(fact(P, power, V) ; fact(P, motor_power, V)), contains(V, "kW").`
- Negation (bind variable first!): `part(_, P, _, _, _), \\+ connected(P, _, _).`
- Comparisons: `attr_si(_, P, power, W, power), W >= 1000.`  (`=`, `==`, `!=`, `\\=`, `<`, `>`, `<=`, `=<`, `>=`)
- Aggregations: `count(P, part_of_trans(P, coolant_skid), N).`
"""


def _format_table(result: dict[str, Any], show_proof: bool = False) -> str:
    rows = result["rows"]
    vars_ = result["vars"]
    if not rows:
        out = [f"(0 results, {result['elapsed_ms']} ms)"]
        for h in result.get("hints") or []:
            out.append(f"  hint: {h}")
        return "\n".join(out)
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


def format_schema(data: dict[str, Any]) -> str:
    v = data["vocabulary"]
    lines = ["# Schema & Vocabulary"]
    for k in ("variants", "parts", "attributes", "mediums"):
        items = v.get(k) or []
        shown = ", ".join(items[:60]) + (f" ... (+{len(items) - 60} more)" if len(items) > 60 else "")
        lines.append(f"- {k} ({len(items)}): {shown or 'none'}")
    preds = ", ".join(f"{p}={n}" for p, n in data["predicates"].items())
    lines.append(f"- predicates: {preds or 'empty'}")
    return "\n".join(lines)


def format_diff(d: dict[str, Any]) -> str:
    va, vb = d["variant_a"], d["variant_b"]
    lines = [f"# Variant comparison: {va} vs {vb}"]
    if d["only_in_a"]:
        lines.append(f"## Only in {va}")
        for x in d["only_in_a"]:
            lines.append(f"- {x['part']} (x{x['count']}) `{x['source']}`")
    if d["only_in_b"]:
        lines.append(f"## Only in {vb}")
        for x in d["only_in_b"]:
            lines.append(f"- {x['part']} (x{x['count']}) `{x['source']}`")
    if d["count_diffs"]:
        lines.append("## Multiplicity differences")
        for x in d["count_diffs"]:
            lines.append(f"- {x['part']}: {va} x{x['count_a']} vs {vb} x{x['count_b']} ({', '.join(f'`{s}`' for s in x['sources'])})")
    if d["attribute_diffs"]:
        lines.append("## Attribute differences")
        for x in d["attribute_diffs"]:
            lines.append(f"- {x['part']}.{x['attribute']}: {va}={x['val_a']} (`{x['source_a']}`) vs {vb}={x['val_b']} (`{x['source_b']}`)")
    if not (d["only_in_a"] or d["only_in_b"] or d["count_diffs"] or d["attribute_diffs"]):
        lines.append("No structural or attribute differences found in the compiled map.")
    lines.append(f"({d['shared_unchanged_attributes']} shared attribute(s) identical across both variants)")
    return "\n".join(lines)


def format_tree(t: dict[str, Any]) -> str:
    if not t["nodes"]:
        return f"No subparts recorded under '{t['root']}'."
    lines = [f"# Hierarchy under {t['root']} ({t['count']} part(s))"]
    for n in t["nodes"]:
        indent = "  " * (n["depth"] - 1)
        vs = f" [{', '.join(n['variants'])}]" if n["variants"] else ""
        cnt = f" x{n['count']}" if n["count"] != 1 else ""
        src = f" `{n['source']}`" if n["source"] else ""
        lines.append(f"{indent}- {n['part']}{cnt} ({n['kind']}){vs}{src}")
    return "\n".join(lines)


def format_paths(p: dict[str, Any]) -> str:
    if not p["paths"]:
        return f"No directed connection paths found from '{p['from']}' to '{p['to']}'."
    lines = [f"# Connection paths from {p['from']} ({p['count']} path(s))"]
    for path in p["paths"]:
        chain = [path["from"]]
        cites = []
        for h in path["hops"]:
            med = h["medium"] or h["name"] or "link"
            chain.append(f"--[{med}]--> {h['to']}")
            if h["source"]:
                cites.append(f"`{h['source']}`")
        lines.append(f"- {' '.join(chain)}  ({', '.join(dict.fromkeys(cites))})")
    return "\n".join(lines)


def format_rollup(r: dict[str, Any]) -> str:
    clean_r = {k: v for k, v in r.items() if not k.startswith("_")}
    lines = [
        f"# Rollup: {clean_r['attribute']} under {clean_r['root']} [{clean_r['variant']}]",
        f"Total (SI {clean_r['dimension'] or 'units'}): {clean_r['total_si']:g}  (status: {clean_r['status']})",
    ]
    for c in clean_r["contributors"]:
        lines.append(f"- {c['part']} x{c['count']}: {c['unit_si']:g} -> {c['subtotal_si']:g} `{c['source']}`")
    if clean_r["missing_parts"]:
        lines.append(f"Missing '{clean_r['attribute']}' on: {', '.join(clean_r['missing_parts'])}")
    if clean_r["conflicting_parts"]:
        lines.append(f"Conflicting '{clean_r['attribute']}' on: {', '.join(clean_r['conflicting_parts'])}")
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
        description="Run symbolic Datalog queries or structured engineering presets over docmem's system map.",
    )
    parser.add_argument("query", nargs="?", help="Datalog query string (e.g. 'fact(P, part_of_trans, coolant_skid).')")
    parser.add_argument("--db", type=Path, help="Path to the docmem KB")
    parser.add_argument("--scope", help="Also include verified modeling facts from this saved scope")
    parser.add_argument("--formalism", action="store_true", help="Print predicates, built-in rules, presets, and examples")
    parser.add_argument("--schema", action="store_true", help="List canonical parts, variants, attributes, and counts")
    parser.add_argument("--atoms", default="", help="Filter vocabulary shown by --schema")
    parser.add_argument("--facts", action="store_true", help="Dump compiled Datalog facts from the KB")
    parser.add_argument("--conflicts", action="store_true", help="Run unit- & bound-aware deterministic conflict detection")
    parser.add_argument("--tree", metavar="PART", help="Print transitive BOM hierarchy under PART")
    parser.add_argument("--paths", metavar="FROM", help="Trace multi-hop interface chains starting at FROM")
    parser.add_argument("--to", metavar="TO", default="", help="Target component for --paths")
    parser.add_argument("--diff", nargs=2, metavar=("VAR_A", "VAR_B"), help="Deterministically compare two variants")
    parser.add_argument("--rollup", metavar="ATTR", help="Roll up SI attribute ATTR across descendants of --under")
    parser.add_argument("--under", metavar="PART", default="", help="Root component for --rollup")
    parser.add_argument("--variant", default="common", help="Variant for --rollup (default: common)")
    parser.add_argument("--proof", action="store_true", help="Include derivation proof trees in output")
    parser.add_argument("--verify", action="store_true", help="Cryptographically verify cited sources against live files")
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

    db = args.db or (Path(os.environ["DOCMEM_DB"]) if os.environ.get("DOCMEM_DB") else None)
    if db is None:
        parser.error("--db is required (or set DOCMEM_DB)")

    fb = load_kb(db, scope=args.scope)

    if args.schema or args.atoms:
        sdata = describe_schema(fb, args.atoms)
        print(json.dumps(sdata, ensure_ascii=False, indent=2) if args.as_json else format_schema(sdata))
        return

    if args.facts:
        print(dump_facts(fb, limit=args.limit if args.limit != 100 else None))
        return

    if args.tree:
        tdata = trace_tree(fb, args.tree)
        print(json.dumps(tdata, ensure_ascii=False, indent=2) if args.as_json else format_tree(tdata))
        return

    if args.paths:
        pdata = trace_paths(fb, args.paths, args.to)
        print(json.dumps(pdata, ensure_ascii=False, indent=2) if args.as_json else format_paths(pdata))
        return

    if args.diff:
        ddata = diff_variants(fb, args.diff[0], args.diff[1])
        print(json.dumps(ddata, ensure_ascii=False, indent=2) if args.as_json else format_diff(ddata))
        return

    if args.rollup:
        if not args.under:
            parser.error("--rollup requires --under PART")
        rdata = {k: v for k, v in compute_rollup(fb, args.under, args.rollup, args.variant).items() if not k.startswith("_")}
        print(json.dumps(rdata, ensure_ascii=False, indent=2) if args.as_json else format_rollup(rdata))
        return

    q = args.query
    if args.conflicts:
        q = "attr_conflict(Part, Attr, Variant, Id1, Val1, Id2, Val2)."
    if not q:
        parser.error("provide a Datalog query or one of --schema, --conflicts, --tree, --paths, --diff, --rollup, --facts, --formalism")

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
