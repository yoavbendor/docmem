"""``docmem query``: exact questions to the system map, in Datalog or as presets, each answer with its sources.

The map's claims (`mapstore`), what readers added and, with ``--scope``, modeling facts become rows in memory; rules
derive the rest: what is part of what, what leads where, values per variant, quantities that cannot both hold, totals.
A chain of parts or connections holds in one variant as a whole. Only quantities are compared and only mass, power,
energy, data size and cost are added up: an answer that is not certain says what is missing.
"""

from __future__ import annotations

import argparse
import asyncio
from collections import Counter, defaultdict, deque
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
from typing import Any

from . import sysmap


class QueryError(ValueError):
    """What is wrong with a query or a preset, and how to put it right."""


# ---------------------------------------------------------------- atom, unit & interval normalization

_ATOM_RE = re.compile(r"[^\W\d_]\w*")


def _is_atom(text: str) -> bool:
    """Whether a name can stand in a query without quotes; a capital first letter makes a variable."""
    return bool(_ATOM_RE.fullmatch(text)) and not text[0].isupper()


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
    # torque -> N m (not nm, a length)
    "Nm": ("torque", 1.0, 0.0),
    "N·m": ("torque", 1.0, 0.0),
    "N*m": ("torque", 1.0, 0.0),
    "kNm": ("torque", 1e3, 0.0),
    "mNm": ("torque", 1e-3, 0.0),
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
    "mbps": ("bitrate", 1e6, 0.0),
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
    # Another case is another unit in a single letter (G, H, T, S against g, h, t, s), after a capital M (mega), and in NM.
    fold = u == ul or len(u) > 1 and u != "NM" and (u[0] != "M" or u in ("MM", "MIN", "MINS", "MINUTE", "MINUTES", "MBPS", "Min", "Mins"))
    if fold and ul in _CASE_INSENSITIVE_UNITS:
        return _CASE_INSENSITIVE_UNITS[ul]
    return (f"unit:{ul if fold else u}", 1.0, 0.0)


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
    """The name of a thing in queries: what the map takes for the same name (`sysmap._key`), in snake case."""
    atom = sysmap._key(str(text or "")).replace(" ", "_")
    return "v_" + atom if atom[:1].isdigit() else atom


# What documents and models write where a name is not known. Two parts of that "name" are not one part.
_NO_NAME = frozenset("""unknown unspecified undefined unnamed tbd tbc tba n_a t_b_d t_b_c none null not_stated not_specified
not_given not_named not_known not_available not_applicable not_defined to_be_defined to_be_determined to_be_confirmed""".split())


def _named(raw: Any) -> str:
    """A name, or nothing for a placeholder such as "not stated"."""
    s = str(raw or "").strip()
    return "" if to_atom(s) in _NO_NAME else s


def _count(raw: Any) -> int | None:
    """A whole number of parts, 0 included; None when ``raw`` gives none, such as "2 to 4"."""
    from . import facts

    s = str("" if raw is None or isinstance(raw, bool) else raw).strip().lower()
    n = facts._NUMBER_WORDS.get(s)
    return n if n is not None else int(float(s)) if re.fullmatch(r"\d+(\.0+)?", s) else None


def _norm_value_text(raw: str) -> str:
    return re.sub(r"\s+", " ", str(raw or "").strip().lower())


def _conflict(s1: ValueSpec, s2: ValueSpec, rtol: float = 1e-6) -> bool:
    """Whether two quantities of the same kind cannot both hold: 52 W against max 50 W does, 45 W does not.

    Only quantities of one dimension are compared. Text, or a number without the unit the other has, proves nothing:
    "CAN" and "Ethernet" can both be interfaces, "3.1 kg (dry)" adds to "3.1 kg"."""
    if not s1.dim or s1.dim != s2.dim:
        return False
    assert s1.low_si is not None and s1.high_si is not None
    assert s2.low_si is not None and s2.high_si is not None

    def same(a: float, b: float) -> bool:
        return math.isclose(a, b, rel_tol=rtol, abs_tol=1e-12)

    if s1.qualifier == s2.qualifier and s1.qualifier in ("exact", "range", "max", "min"):
        return not (same(s1.low_si, s2.low_si) and same(s1.high_si, s2.high_si))
    lo, hi = max(s1.low_si, s2.low_si), min(s1.high_si, s2.high_si)  # disjoint intervals
    return lo > hi and not same(lo, hi)


def _values_conflict(v1: str, v2: str) -> bool:
    return _conflict(parse_value_spec(v1), parse_value_spec(v2))


def _differ(s1: ValueSpec, raw1: str, s2: ValueSpec, raw2: str) -> bool:
    """Whether two statements say something else; unlike a conflict, other words count."""
    if s1.dim and s1.dim == s2.dim:
        return _conflict(s1, s2)
    return _norm_value_text(raw1) != _norm_value_text(raw2)


# ---------------------------------------------------------------- guarded attribute canonicalization

# Safe deterministic attribute synonyms + unit-suffix stripping.
# Never merges across polarity (min/max, inlet/outlet, dry/wet, peak/nominal/idle).
_ATTR_SYNONYMS: dict[str, tuple[str, str | None]] = {
    "weight": ("mass", "mass"),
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

# suffix -> (dimension, the unit it stands for)
_UNIT_SUFFIXES: dict[str, tuple[str, str]] = {
    "_kg": ("mass", "kg"), "_g": ("mass", "g"), "_lb": ("mass", "lb"),
    "_kw": ("power", "kW"), "_mw": ("power", ""), "_w": ("power", "W"),  # _mw: milli or mega
    "_vdc": ("voltage", "V"), "_mv": ("voltage", "mV"), "_v": ("voltage", "V"),
    "_ma": ("current", "mA"), "_a": ("current", "A"),
    "_khz": ("frequency", "kHz"), "_mhz": ("frequency", "MHz"), "_hz": ("frequency", "Hz"),
    "_kpa": ("pressure", "kPa"), "_mpa": ("pressure", "MPa"), "_bar": ("pressure", "bar"), "_psi": ("pressure", "psi"),
    "_lpm": ("flow", "lpm"), "_kbps": ("bitrate", "kbps"), "_mbps": ("bitrate", "Mbps"),
    "_ms": ("time", "ms"), "_sec": ("time", "s"), "_mm": ("length", "mm"), "_cm": ("length", "cm"),
    "_degc": ("temperature", "°C"),
}


def _unit_suffix(attr: str) -> tuple[str, str, str] | None:
    """(stem, dimension, unit) of a name such as ``mass_kg``; None without a unit at its end."""
    stem, _, last = attr.rpartition("_")
    found = _UNIT_SUFFIXES.get(f"_{last}") if stem else None
    return (stem, *found) if found else None


_ADDED_UP = {name for name, dim in _ATTR_SYNONYMS.values() if dim in ("mass", "power", "energy")} | {"cost", "price"}
# a column of a parts list: the value of one piece, which is what a part's own mass is
_PER_PIECE = re.compile(r"(?:unit|single|piece|individual)_(\w+)|(\w+)_(?:each|per_(?:unit|piece|item|part)|ea)")


def canonicalize_attr(raw_attr_atom: str, val_dim: str = "") -> str:
    """Map an attribute atom to its canonical name, refusing merges if unit dimensions clash."""
    if not raw_attr_atom:
        return ""
    if (val_dim in ADDITIVE or not val_dim) and (one := _PER_PIECE.fullmatch(raw_attr_atom)):
        attr = canonicalize_attr(one[1] or one[2], val_dim)
        if val_dim or attr in _ADDED_UP:  # without a value, as in a question, the name has to tell
            return attr
    if raw_attr_atom in _ATTR_SYNONYMS:
        target, expected_dim = _ATTR_SYNONYMS[raw_attr_atom]
        if expected_dim and val_dim and not val_dim.startswith("unit:") and val_dim != "number" and val_dim != expected_dim:
            return raw_attr_atom  # Guard: refuse merge when value's physical dimension disagrees!
        return target
    if found := _unit_suffix(raw_attr_atom):
        stem, dim, _unit = found
        # one letter is a unit only when the value says so: phase_a, port_a and class_g are names
        letter = raw_attr_atom[-2] == "_"
        if val_dim == dim or (not letter and val_dim in ("", "number")):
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
    if _is_atom(s):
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
        self.specs: dict[str, ValueSpec] = {}  # attribute fact -> its value as a quantity
        self.counted: set[str] = set()  # part facts whose document states the count
        self.variants_of: dict[str, set[str]] = defaultdict(set)
        self.variant_names: list[str] = []  # every variant of the whole system; ["common"] when there is none
        self._derived = False
        self._extra: set[str] = set()
        self._structures: dict[str, Structure] = {}
        self._values: dict[tuple[str, str], dict[str, list[tuple[str, ProofNode]]]] | None = None
        self._vocabulary: dict[str, list[str]] | None = None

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
        passages_sha256: list[str] | tuple[str, ...] = (),
    ) -> None:
        self.provenance[fact_id] = {
            "id": fact_id,
            "source": source,
            "uri": uri,
            "line": line,
            "doc": doc,
            "origin": origin,
            **({"doc_sha256": doc_sha256} if doc_sha256 else {}),
            **({"passages_sha256": list(passages_sha256)} if passages_sha256 else {}),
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
        if self._vocabulary is not None:
            return self._vocabulary
        parts = sorted({x for (_id, p, _k, par, _c) in self.rows("part") for x in (p, par) if x}
                       | {p for (_id, p, _a, _rv, _nv, _u) in self.rows("attr") if p}
                       | {a for (_id, _n, a, _b, _m, _d) in self.rows("conn") if a}
                       | {b for (_id, _n, _a, b, _m, _d) in self.rows("conn") if b})
        variants = sorted({v for (_id, _p, v, _c) in self.rows("part_variant") if v}
                          | {str(v) for (_id, k, v) in self.rows("qual") if k == "variant" and v})
        attrs = sorted({a for (_id, _p, a, _rv, _nv, _u) in self.rows("attr") if a})
        mediums = sorted({m for (_id, _n, _a, _b, m, _d) in self.rows("conn") if m})
        self._vocabulary = {"parts": parts, "variants": [v for v in variants if v != "common"], "attributes": attrs,
                            "mediums": mediums}
        return self._vocabulary

    def materialize(self) -> None:
        """Compute built-in stratified Datalog rules (fixpoint, guaranteed termination)."""
        if self._derived:
            return
        self._derived = True

        # What a reader reported wrong is in no answer; `reported_wrong` still names it
        if wrong_ids := {tid for (tid, _cid, _txt) in self.rows("reported_wrong")}:
            for pred in ("part", "part_variant", "attr", "attr_si", "attr_range", "conn"):
                self.tables[pred] = {k: v for k, v in self.rows(pred).items() if k[0] not in wrong_ids}
            self._indexes.clear()
        for (fid, key, val) in self.rows("qual"):
            if key == "variant":
                self.variants_of[fid].add(str(val))
        self.variant_names = sorted({v for vs in self.variants_of.values() for v in vs} - {"common", ""}) or ["common"]

        # 1. part_of(Child, Parent) from part(Id, Child, Kind, Parent, Count)
        part_edges: list[Edge] = []
        for (fid, child, kind, parent, _cnt), pnode in list(self.rows("part").items()):
            if kind:
                self.add("stmt", fid, child, "instance_of", kind, proof=ProofNode("stmt_part_kind", ("stmt", fid, child, "instance_of", kind), children=(pnode,)))
                self.add("fact", child, "instance_of", kind, proof=ProofNode("fact_part_kind", ("fact", child, "instance_of", kind), children=(pnode,)))
            if parent and child != parent:
                po = ProofNode("part_of", ("part_of", child, parent), children=(pnode,))
                self.add("part_of", child, parent, proof=po)
                part_edges.append((child, parent, self.variants_of[fid], po))
                self.add("stmt", fid, child, "part_of", parent, proof=ProofNode("stmt_part_of", ("stmt", fid, child, "part_of", parent), children=(pnode,)))
                self.add("fact", child, "part_of", parent, proof=ProofNode("fact_part_of", ("fact", child, "part_of", parent), children=(pnode,)))

        # 2. part_of_trans(X, Y), each step in the same variant
        for x, z, pnode in _reach("part_of_trans", part_edges, self.variant_names):
            self.add("part_of_trans", x, z, proof=pnode)
            self.add("fact", x, "part_of_trans", z, proof=ProofNode("fact_part_of_trans", ("fact", x, "part_of_trans", z), children=(pnode,)))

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
                self.add("stmt", fid, src, "connected_to", dst, proof=ProofNode("stmt_conn", ("stmt", fid, src, "connected_to", dst), children=(pnode,)))
                self.add("fact", src, "connected_to", dst, proof=ProofNode("fact_conn", ("fact", src, "connected_to", dst), children=(pnode,)))
                if med:
                    self.add("stmt", fid, src, med, dst, proof=ProofNode("stmt_conn_med", ("stmt", fid, src, med, dst), children=(pnode,)))
                    self.add("fact", src, med, dst, proof=ProofNode("fact_conn_med", ("fact", src, med, dst), children=(pnode,)))

        # Project attributes and requirements into uniform 3-arg fact(S, R, O) / 4-arg stmt(Id, S, R, O)
        raw_attr_of: dict[str, str] = {}
        member_of: dict[str, str] = {}
        for (fid, k, v) in self.rows("qual"):
            if k == "attr_as_written":
                raw_attr_of[fid] = str(v)
            elif k == "member":
                member_of[fid] = str(v)
        for (fid, part, attr_name, raw_val, _num, _unit), apnode in list(self.rows("attr").items()):
            if not attr_name:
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
        all_variants = self.variant_names
        fact_variants: dict[str, list[tuple[str, ProofNode]]] = defaultdict(list)
        for (fid, key, val), pnode in self.rows("qual").items():
            if key == "variant":
                fact_variants[fid].append((str(val), pnode))

        # Key overrides by (part, member, attr, variant) so numbered series members don't shadow/conflict each other
        specific: dict[tuple[str, str, str, str], list[tuple[str, str, ProofNode, ProofNode]]] = defaultdict(list)
        common_attrs: list[tuple[str, str, str, str, str, ProofNode, ProofNode]] = []
        for (fid, part, attr_name, raw_val, _num, _unit), apnode in self.rows("attr").items():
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
            for v in all_variants:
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
        for (part, _mem, attr_name, v), items in by_pmav.items():
            items.sort(key=lambda x: x[0])
            for i in range(len(items)):
                id1, val1, p1 = items[i]
                for j in range(i + 1, len(items)):
                    id2, val2, p2 = items[j]
                    if id1 == id2:
                        continue
                    if _conflict(self.specs[id1], self.specs[id2]):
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
        for (fid, name, v, _cnt) in self.rows("part_variant"):
            part_vars[name].add(v)
        for (fid, name, v, _cnt), pnode in list(self.rows("part_variant").items()):
            if v != "common" and "common" not in part_vars[name] and len(part_vars[name]) < len(all_variants):
                self.add(
                    "variant_only", name, v,
                    proof=ProofNode("variant_only", ("variant_only", name, v), children=(pnode,)),
                )

    def prepare(self, wanted: set[str]) -> None:
        """Compute the rules that grow with the square of the map, or with every total there is, only when asked for."""
        self.materialize()
        if "connected_trans" in wanted and "connected_trans" not in self._extra:
            self._extra.add("connected_trans")
            for a, c, pnode in _reach("connected_trans", self._connections(), self.variant_names):
                self.add("connected_trans", a, c, proof=pnode)
                self.add("fact", a, "connected_trans", c, proof=ProofNode("fact_conn_trans", ("fact", a, "connected_trans", c), children=(pnode,)))
        if "connected_medium_trans" in wanted and "connected_medium_trans" not in self._extra:
            self._extra.add("connected_medium_trans")
            for med in sorted({m for (_f, _n, _a, _b, m, _d) in self.rows("conn") if m}):
                for a, c, pnode in _reach("connected_medium_trans", self._connections(med), self.variant_names):
                    self.add("connected_medium_trans", a, c, med, proof=ProofNode(pnode.rule, (*pnode.atom, med), children=pnode.children))
        if "budget_rollup" in wanted and "budget_rollup" not in self._extra:
            self._extra.add("budget_rollup")
            attrs = sorted({a for (_f, _p, a, _si, dim) in self.rows("attr_si") if a and dim in ADDITIVE})
            for root in sorted({parent for (_c, parent) in self.rows("part_of")}):
                for attr in attrs:
                    for v in self.variant_names:
                        rep = _rollup(self, root, attr, v)
                        if rep["contributors"]:
                            row = (root, attr, v, rep["total_si"], rep["dimension"], rep["status"])
                            self.add("budget_rollup", *row, proof=ProofNode("budget_rollup", ("budget_rollup", *row), children=tuple(rep["_proofs"][:20])))

    def _connections(self, medium: str | None = None) -> list[Edge]:
        return [(a, b, self.variants_of[fid], ProofNode("connected", ("connected", a, b, med), children=(pnode,)))
                for (fid, _name, a, b, med, _det), pnode in self.rows("conn").items()
                if a and b and (medium is None or med == medium)]

    def structure(self, variant: str) -> Structure:
        """The parts of one variant with their counts, as the documents give them."""
        self.materialize()
        if variant not in self._structures:
            self._structures[variant] = _structure(self, variant)
        return self._structures[variant]

    def values(self, attr: str, variant: str) -> dict[str, list[tuple[str, ProofNode]]]:
        """part -> the facts that give ``attr`` in ``variant``."""
        self.materialize()
        if self._values is None:
            self._values = defaultdict(lambda: defaultdict(list))
            for (fid, p, a, _raw, v), pnode in self.rows("effective_attr").items():
                self._values[(a, v)][p].append((fid, pnode))
        return self._values.get((attr, variant), {})


# (from, to, the variants it holds in, proof)
Edge = tuple[str, str, set[str], ProofNode]


def _holds(variants: set[str], variant: str) -> bool:
    return not variants or "common" in variants or variant in variants


def _reach(rule: str, edges: list[Edge], variants: list[str]):
    """(x, z, proof) for each z that x leads to in one or more steps which all hold in one variant."""
    if all(_holds(vs, "") for _x, _y, vs, _p in edges):
        variants = variants[:1]
    seen: set[tuple[str, str]] = set()
    for v in variants:
        after: dict[str, dict[str, ProofNode]] = defaultdict(dict)
        for x, y, vs, pnode in edges:
            if x != y and _holds(vs, v):
                after[x].setdefault(y, pnode)
        for x in list(after):
            found = {y: ProofNode(f"{rule}_base", (rule, x, y), children=(p,)) for y, p in after[x].items()}
            queue = deque(found)
            while queue:
                y = queue.popleft()
                for z, p in after.get(y, {}).items():
                    if z != x and z not in found:
                        found[z] = ProofNode(f"{rule}_step", (rule, x, z), children=(found[y], p))
                        queue.append(z)
            for y, pnode in found.items():
                if (x, y) not in seen:
                    seen.add((x, y))
                    yield x, y, pnode


@dataclass
class Structure:
    children: dict[str, dict[str, int]]  # parent -> child -> how many of it in one parent
    facts: dict[tuple[str, str], str]  # (parent, child) -> the fact that gives it; parent "" for a part with none
    disputed: dict[tuple[str, str], list[int]]  # documents that state other counts
    skipped: list[tuple[str, str]]  # (parent, child) left out: the child is counted deeper under the same parent
    loose: dict[str, int]  # how many of a part, where no parent is named

    def count(self, part: str) -> int:
        """How many, in all the parents that name it; 0 when the variant has none."""
        return sum(kids[part] for kids in self.children.values() if part in kids) or self.loose.get(part, 0)


def _structure(fb: FactBase, variant: str) -> Structure:
    # (parent, child) -> only for this variant? -> document -> [(count, stated, fact)]
    found: dict[tuple[str, str], dict[bool, dict[str, list[tuple[int, bool, str]]]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(list)))
    for (fid, child, _kind, parent, cnt) in fb.rows("part"):
        vs = fb.variants_of[fid]
        if _holds(vs, variant) and child != parent:
            own = variant in vs and variant != "common"
            src = fb.provenance[fid]
            # a mined fact is a sentence that may repeat the map or another sentence of its document: it adds nothing up
            by = fid if src["origin"] == "scope_fact" else src["uri"]
            found[(parent, child)][own][by].append((int(cnt), fid in fb.counted, fid))
    parents: dict[str, set[str]] = defaultdict(set)
    children: dict[str, dict[str, int]] = defaultdict(dict)
    facts, disputed, loose = {}, {}, {}
    for (parent, child), kinds in found.items():
        docs = kinds.get(True) or kinds[False]
        # rows of one document add up (members of a series, a part listed twice), as on the map's cards; documents repeat
        # each other. A document that only mentions the part does not count it.
        totals = {u: sum(c for c, _, _ in rows) for u, rows in docs.items() if len(rows) > 1 or rows[0][1]} or {"": 1}
        best = max(totals.values())
        if len(set(totals.values())) > 1:
            disputed[(parent, child)] = sorted(set(totals.values()))
        facts[(parent, child)] = next(iter(docs.get(max(totals, key=totals.get)) or next(iter(docs.values()))))[2]
        if parent:
            children[parent][child] = best
            parents[child].add(parent)
        else:
            loose[child] = best
    # "pump in the rig" and "pump in the skid", where the skid is in the rig, is one pump
    skipped = []
    for child, ps in parents.items():
        above: set[str] = set()
        for p in ps if len(ps) > 1 else ():
            todo, seen = [p], {p, child}
            while todo:
                for up in parents.get(todo.pop(), ()):
                    if up not in seen:
                        seen.add(up)
                        todo.append(up)
            above |= seen - {p, child}
        skipped += [(p, child) for p in sorted(ps & above)] if ps - above else []
    for p, child in skipped:
        del children[p][child]
    return Structure(dict(children), facts, disputed, skipped, loose)


# ---------------------------------------------------------------- compilation from docmem stores


class _Names(sysmap.Joined):
    """The map's own joining of names, with what each joined component is part of."""

    def __init__(self, joined: dict[str, Any] | None) -> None:
        super().__init__(joined or {})
        self.parents = {to_atom(c["name"]): c["parent"] for c in self.data.get("components", []) if c.get("parent")}


def _stable_id(prefix: str, *parts: Any) -> str:
    key = "|".join(str(p) for p in parts)
    return prefix + hashlib.sha256(key.encode("utf-8")).hexdigest()[:10]


def _record_attr(fb: FactBase, fid: str, catom: str, raw_attr_atom: str, raw_val: str) -> None:
    spec = parse_value_spec(raw_val)
    if spec.dim == "number" and (found := _unit_suffix(raw_attr_atom)) and found[2]:
        if raw_attr_atom in _ATTR_SYNONYMS or raw_attr_atom[-2] != "_":  # mass_kg: 3.1
            spec = parse_value_spec(f"{raw_val} {found[2]}")
    fb.specs[fid] = spec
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
    resolver = _Names(joined)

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

    # a name that is a variant and no component: a part "in" it is a part of the system in that variant
    components = {to_atom(resolver.name(str(x.get("name") or ""))) for rec in records for x in rec.get("components") or []}
    components |= {to_atom(str(c.get("name") or "")) for c in (joined or {}).get("components", [])}
    variant_of = {to_atom(n): v for rec in records for x in [rec, *(rec.get("components") or [])]
                  for n in x.get("variants") or [] for v in resolver.variants([n], known=True)}
    variant_of |= {to_atom(n): resolver.variant[n] for n in resolver.variant}
    variant_of |= {to_atom(v): v for v in resolver.variant.values()}
    variant_of = {n: v for n, v in variant_of.items() if n not in components}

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
            raw_name = _named(x.get("name"))
            canon = resolver.name(raw_name)
            catom = to_atom(canon)
            if not catom:
                continue
            line = int(x.get("line") or 0)
            cnt = int(x.get("count") or 1)
            kind = to_atom(str(x.get("kind") or "component")) or "component"
            raw_parent = _named(resolver.parents.get(catom) or x.get("parent"))
            patom = to_atom(resolver.name(raw_parent)) if raw_parent else ""
            x_vs = resolver.variants(x.get("variants") or [], known=True)
            if patom in variant_of:
                x_vs, patom = x_vs or [variant_of[patom]], ""
            vs = [to_atom(v) for v in (x_vs or doc_variants_canon) if to_atom(v)] or ["common"]
            cid = _stable_id("C", uri, line, to_atom(raw_name), patom, ",".join(vs))
            src_str = f"{doc_label}:{line}" if line else doc_label
            fb.register_source(cid, source=src_str, uri=uri, line=line, doc=doc_label, origin="build", doc_sha256=doc_sha256)
            fb.add("label", catom, canon)
            if to_atom(raw_name) and to_atom(raw_name) != catom:
                fb.add("alias", catom, to_atom(raw_name))
            fb.add("part", cid, catom, kind, patom, cnt, fact_id=cid)
            if x.get("count"):
                fb.counted.add(cid)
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
                members[sysmap._stem(about_s)].add(sysmap._key(about_s))

        # Facts (attributes)
        for f in rec.get("facts") or []:
            raw_about = str(f.get("about") or "").strip()
            canon = resolver.name(raw_about)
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
            if len(members[sysmap._stem(raw_about)]) > 1 and re.search(r"\d$", raw_about):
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
            raw_from, raw_to = _named(i.get("from")), _named(i.get("to"))
            canon_from = resolver.name(raw_from)
            canon_to = resolver.name(raw_to)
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
        about = to_atom(resolver.name(str(a.get("about") or "")))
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
        about = to_atom(resolver.name(str(cf.get("about") or "")))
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
        subj = to_atom(resolver.name(_named(sf.get("subject"))))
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
            passages_sha256=sf.get("passages_sha256") or [],
        )
        fb.add("qual", sid, "variant", scope_tag, fact_id=sid)
        fb.add("qual", sid, "origin", "scope_fact", fact_id=sid)
        if kind == "part" and subj:
            patom = to_atom(resolver.name(_named(fields.get("parent"))))
            stated = _count(fields.get("count"))
            cnt = 1 if stated is None else stated
            fb.add("part", sid, subj, "part", patom, cnt, fact_id=sid)
            if stated is not None:
                fb.counted.add(sid)
            elif fields.get("count"):
                fb.add("qual", sid, "count_as_written", str(fields["count"]), fact_id=sid)
            fb.add("part_variant", sid, subj, scope_tag, cnt, fact_id=sid)
        elif kind == "attribute" and subj:
            raw_aatom = to_atom(str(fields.get("name") or ""))
            val = str(fields.get("value") or "")
            unit_s = str(fields.get("unit") or "")
            raw_val = f"{val} {unit_s}".strip() if unit_s and unit_s not in val else val
            _record_attr(fb, sid, subj, raw_aatom, raw_val)
        elif kind == "connection":
            src_a = to_atom(resolver.name(_named(fields.get("from")))) if fields.get("from") else subj
            dst_a = to_atom(resolver.name(_named(fields.get("to"))))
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
    """The map in ``db`` as a FactBase, without the additions whose document has changed since."""
    from . import facts, mapstore, store

    if not Path(db).is_dir():
        raise SystemExit(f"docmem query: no index at {db}")
    scoped = facts.saved_facts(db, scope) if scope else None
    recs, adds = mapstore.records(db), mapstore.added(db)
    if not recs and not adds and scoped is None:
        raise SystemExit(f"docmem query: {db} has no system map to ask; make one with: docmem map build --db {db}")
    if adds:
        store.configure(db)
        stale = asyncio.run(sysmap.stale_ids(store.kb_()))
        adds = [a for a in adds if a["id"] not in stale]
    return compile_facts(recs, mapstore.joined(db), adds, scoped)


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


def _known(fb: FactBase, raw: str, kind: str) -> str:
    """The atom of a part or variant this map has; an error that names the nearest when it has none."""
    atom, names = _resolve_entity_atom(fb, raw), fb.vocabulary()[kind]
    if atom in names:
        return atom
    near = [n for n in names if atom and atom in n][:4] or difflib.get_close_matches(atom, names, n=4, cutoff=0.45) or names[:6]
    raise QueryError(f"no {kind[:-1]} {raw!r} in this map; fix: use {' or '.join(near) if near else 'a map that has ' + kind}")


# What a whole has as much of as its parts together -> its SI unit. Voltages, temperatures, lengths and part numbers
# do not add up, and currents only at one voltage.
ADDITIVE = {"mass": "kg", "power": "W", "energy": "J", "bytes": "B", "currency_usd": "USD", "currency_eur": "EUR"}


def compute_rollup(fb: FactBase, root_raw: str, attr_raw: str, variant_raw: str = "") -> dict[str, Any]:
    """The total of ``attr`` over the parts under ``root`` in one variant, each times its count. A value that is a
    limit, or on which documents disagree, is named and not added."""
    root, attr = _known(fb, root_raw, "parts"), canonicalize_attr(to_atom(attr_raw))
    if variant_raw and variant_raw != "common":
        variant = _known(fb, variant_raw, "variants")
    elif len(fb.variant_names) == 1:
        variant = fb.variant_names[0]
    else:
        raise QueryError(f"this map has variants; fix: name one of {', '.join(fb.variant_names)}")
    dims = {fb.specs[fid].dim for (fid, _p, a, _r, _n, _u) in fb.rows("attr") if a == attr} - {"", "number"}
    if not dims:
        known = [a for a in fb.vocabulary()["attributes"] if attr and attr in a or a in attr]
        raise QueryError(f"no part has a value with a unit for {attr!r}" + (f"; fix: use {' or '.join(known[:4])}" if known and known != [attr] else ""))
    if not dims & set(ADDITIVE):
        raise QueryError(f"{attr!r} ({', '.join(sorted(dims))}) does not add up over parts; mass, power, energy, data size and cost do")
    return _rollup(fb, root, attr, variant)


def _rollup(fb: FactBase, root: str, attr: str, variant: str) -> dict[str, Any]:
    parts, values = fb.structure(variant), fb.values(attr, variant)
    # parents before children, so that a part under several parents has all its counts when its turn comes
    order: list[str] = []
    state = {root: 1}  # 1 while its children are visited, 2 when done
    looped: set[tuple[str, str]] = set()
    stack = [(root, iter(sorted(parts.children.get(root, ()))))]
    while stack:
        node, kids = stack[-1]
        kid = next(kids, None)
        if kid is None:
            state[node] = 2
            order.append(node)
            stack.pop()
        elif state.get(kid) == 1:
            looped.add((node, kid))
        elif kid not in state:
            state[kid] = 1
            stack.append((kid, iter(() if kid in values else sorted(parts.children.get(kid, ())))))
    count: dict[str, int] = defaultdict(int, {root: 1})
    contributors, unusable, proofs = [], [], []
    missing, conflicts, disputed = [], [], []
    for node in reversed(order):
        if node != root and node in values:
            _add_value(fb, node, count[node], values[node], contributors, unusable, conflicts, proofs)
            continue
        kids = [k for k in parts.children.get(node, ()) if (node, k) not in looped]
        if node != root and not kids and count[node]:
            missing.append(node)
        for kid in kids:
            count[kid] += count[node] * parts.children[node][kid]
            if (node, kid) in parts.disputed:
                disputed.append({"part": kid, "in": node, "counts": parts.disputed[(node, kid)]})
    dims = {c["dimension"] for c in contributors}
    if len(dims) > 1:
        conflicts.append(root)
    skipped = [f"{c} in {p}" for p, c in parts.skipped if p in state] + [f"{c} in {p}" for p, c in sorted(looped)]
    status = ("conflict" if conflicts or disputed else
              "incomplete" if missing or unusable or skipped or not contributors else "complete")
    total = round(sum(c["subtotal_si"] for c in contributors), 9) if len(dims) == 1 else None
    return {"root": root, "attribute": attr, "variant": variant, "total_si": total,
            "dimension": dims.pop() if len(dims) == 1 else "", "status": status,
            "contributors": sorted(contributors, key=lambda c: c["part"]), "missing_parts": sorted(missing),
            "conflicting_parts": sorted(conflicts), "not_added": unusable, "disputed_counts": disputed,
            "counted_elsewhere": skipped, "_proofs": proofs,
            "fact_ids": sorted({fid for edge, fid in parts.facts.items() if edge[0] in state and edge[1] in state})}


def _add_value(fb, part, count, facts, contributors, unusable, conflicts, proofs) -> None:
    exact = [(fid, p) for fid, p in facts if fb.specs[fid].dim in ADDITIVE and fb.specs[fid].qualifier in ("exact", "approx", "tolerance")]
    shown = " / ".join(dict.fromkeys(p.atom[4] for _fid, p in facts))
    if not exact:
        unusable.append({"part": part, "count": count, "value": shown, "why": "a limit, a range or no unit that adds up"})
    elif any(_conflict(fb.specs[a], fb.specs[b]) or fb.specs[a].dim != fb.specs[b].dim
             for i, (a, _) in enumerate(exact) for b, _ in exact[i + 1:]):
        conflicts.append(part)
        unusable.append({"part": part, "count": count, "value": shown, "why": "the values differ"})
    else:
        fid, pnode = next(((f, p) for f, p in exact if fb.specs[f].qualifier == "exact"), exact[0])
        spec = fb.specs[fid]
        contributors.append({"part": part, "count": count, "unit_si": spec.si_val, "subtotal_si": count * spec.si_val,
                             "dimension": spec.dim, "fact_id": fid, "source": fb.provenance[fid]["source"]})
        proofs.append(pnode)


def diff_variants(fb: FactBase, var_a_raw: str, var_b_raw: str) -> dict[str, Any]:
    """What the map says differently about two variants: parts, their counts, and values. A value that only one of
    them has is listed on its own: the documents may just not state the other."""
    va, vb = _known(fb, var_a_raw, "variants"), _known(fb, var_b_raw, "variants")
    parts: dict[str, dict[str, tuple[int, str]]] = {}
    held: dict[str, dict[str, str]] = {}  # part -> the fact that gives it
    for v in (va, vb):
        st = fb.structure(v)
        source = {child: fb.provenance[fid]["source"] for (_parent, child), fid in st.facts.items()}
        parts[v] = {p: (st.count(p), source[p]) for p in source}
        held[v] = {child: fid for (_parent, child), fid in st.facts.items()}
    a, b = parts[va], parts[vb]

    # (part, member of a series, attribute) -> [(raw, fact)]
    said: dict[str, dict[tuple[str, str, str], list[tuple[str, str]]]] = {va: defaultdict(list), vb: defaultdict(list)}
    member = {fid: str(x) for (fid, k, x) in fb.rows("qual") if k == "member"}
    for (fid, p, attr, raw, v) in fb.rows("effective_attr"):
        if attr and v in said:
            said[v][(member.get(fid) or p, p, attr)].append((raw, fid))

    def covered(xs, ys) -> bool:
        return all(any(not _differ(fb.specs[f], r, fb.specs[g], s) for s, g in ys) for r, f in xs)

    def told(xs) -> tuple[str, str]:
        return (" / ".join(dict.fromkeys(r for r, _ in xs)), ", ".join(dict.fromkeys(fb.provenance[f]["source"] for _, f in xs)))

    diffs, only, same = [], {va: [], vb: []}, 0
    for key in sorted(set(said[va]) | set(said[vb])):
        name, part, attr = key
        xs, ys = said[va].get(key), said[vb].get(key)
        if xs and ys:
            if covered(xs, ys) and covered(ys, xs):
                same += 1
            else:
                (val_a, src_a), (val_b, src_b) = told(xs), told(ys)
                diffs.append({"part": name, "attribute": attr, "val_a": val_a, "source_a": src_a, "val_b": val_b, "source_b": src_b,
                              "fact_ids": [f for _, f in xs + ys]})
        elif (part in a) == (part in b):  # else the whole part is listed
            val, src = told(xs or ys)
            only[va if xs else vb].append({"part": name, "attribute": attr, "value": val, "source": src,
                                                 "fact_ids": [f for _, f in xs or ys]})
    return {
        "variant_a": va,
        "variant_b": vb,
        "only_in_a": [{"part": p, "count": a[p][0], "source": a[p][1], "fact_id": held[va][p]} for p in sorted(set(a) - set(b))],
        "only_in_b": [{"part": p, "count": b[p][0], "source": b[p][1], "fact_id": held[vb][p]} for p in sorted(set(b) - set(a))],
        "count_diffs": [{"part": p, "count_a": a[p][0], "count_b": b[p][0], "sources": list(dict.fromkeys((a[p][1], b[p][1]))),
                         "fact_ids": [held[va][p], held[vb][p]]}
                        for p in sorted(set(a) & set(b)) if a[p][0] != b[p][0]],
        "attribute_diffs": diffs,
        "stated_only_for_a": only[va],
        "stated_only_for_b": only[vb],
        "shared_unchanged_attributes": same,
    }


MAX_NODES = 2000  # of a tree


def trace_tree(fb: FactBase, root_raw: str) -> dict[str, Any]:
    """The parts under ``root``, each with its count in its parent, the variants that has it, and its source."""
    root = _known(fb, root_raw, "parts")
    kinds = {fid: kind for (fid, _c, kind, _p, _n) in fb.rows("part")}
    nodes: list[dict[str, Any]] = []
    stack: list[tuple[str, str, int, dict | None, tuple[str, ...], frozenset[str]]] = [
        (root, "", 0, None, tuple(fb.variant_names), frozenset())]
    while stack and len(nodes) < MAX_NODES:
        node, parent, depth, item, variants, above = stack.pop()
        if item:
            nodes.append({"part": node, **item, "variants": list(variants), "parent": parent, "depth": depth})
        if node in above:
            continue
        kids: dict[tuple[str, int], tuple[dict, list[str]]] = {}
        for v in variants:
            st = fb.structure(v)
            for kid, n in st.children.get(node, {}).items():
                fid = st.facts[(node, kid)]
                kids.setdefault((kid, n), ({"kind": kinds[fid], "count": n, "fact_id": fid,
                                            "source": fb.provenance[fid]["source"]}, []))[1].append(v)
        for (kid, _n), (found, vs) in sorted(kids.items(), reverse=True):
            stack.append((kid, node, depth + 1, found, tuple(vs), above | {node}))
    return {"root": root, "count": len(nodes), "nodes": nodes, "truncated": bool(stack), "all_variants": fb.variant_names}


MAX_PATHS = 8  # to one target, of the same length


def trace_paths(fb: FactBase, start_raw: str, target_raw: str = "", variant_raw: str = "") -> dict[str, Any]:
    """The shortest chains of directed connections from ``start``, to ``target`` or to all it leads to. A chain holds in
    one variant as a whole; ``variants`` names them."""
    start = _known(fb, start_raw, "parts")
    target = _known(fb, target_raw, "parts") if target_raw else ""
    chosen = [_known(fb, variant_raw, "variants")] if variant_raw else fb.variant_names
    found: dict[tuple[str, ...], dict[str, Any]] = {}
    for v in chosen:
        after: dict[str, list[dict[str, str]]] = defaultdict(list)
        for (fid, name, src, dst, med, det) in fb.rows("conn"):
            if src and dst and _holds(fb.variants_of[fid], v):
                after[src].append({"from": src, "to": dst, "name": name, "medium": med, "details": det,
                                   "fact_id": fid, "source": fb.provenance[fid]["source"]})
        ways: dict[str, list[list[dict[str, str]]]] = {start: [[]]}
        queue = deque([start])
        while queue:
            node = queue.popleft()
            for hop in after.get(node, ()):
                to = hop["to"]
                if to not in ways:
                    ways[to] = []
                    queue.append(to)
                if len(ways[node][0]) + 1 == (len(ways[to][0]) if ways[to] else len(ways[node][0]) + 1):
                    ways[to] += [[*w, hop] for w in ways[node]][: MAX_PATHS - len(ways[to])]
        for to, chains in ways.items():
            for hops in chains if to != start and target in ("", to) else ():
                path = found.setdefault(tuple(h["fact_id"] for h in hops), {
                    "from": start, "to": to, "hops": hops, "sources": [h["source"] for h in hops if h["source"]], "variants": []})
                path["variants"].append(v)
    paths = sorted(found.values(), key=lambda p: (len(p["hops"]), p["to"]))
    return {"from": start, "to": target or "*", "count": len(paths), "paths": paths, "all_variants": chosen}


def describe_schema(fb: FactBase, atom_filter: str = "") -> dict[str, Any]:
    """Return a compact, small-model-friendly schema & vocabulary inventory for this KB."""
    vocab = fb.vocabulary()
    preds = fb.predicates()
    filt = atom_filter.strip().lower()
    if filt:
        vocab = {k: [x for x in vs if filt in x] for k, vs in vocab.items()}
    return {"predicates": preds, "vocabulary": vocab}


# ---------------------------------------------------------------- Datalog query parser

_TOKEN_RE = re.compile(
    r"""
    \s*(?:
        (?P<COMMENT>%[^\n]*)
      | (?P<STRING>"(?:\\.|[^"\\])*")
      | (?P<NUMBER>[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)
      | (?P<OP>:-|\\[\+=]|=<|<=|>=|!=|==|<|>|=)
      | (?P<PUNCT>[(),.;])
      | (?P<IDENT>[^\W\d]\w*)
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
    if text.strip() and "(" not in text:
        raise QueryError(f"{text.strip()!r} is not a Datalog query. To search the text: docmem find {json.dumps(text.strip(), ensure_ascii=False)}")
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
                    if isinstance(a, str) and _is_atom(a):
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


def _rounded(v: Any) -> Any:
    return float(f"{v:.9g}") if isinstance(v, (int, float)) and math.isfinite(v) else v


def _claim(atom: tuple[Any, ...]) -> tuple[Any, ...]:
    """What a row says, without its ID and, where a number is beside it, the wording."""
    pred, *cols = atom
    if PREDICATE_SIGNATURES.get(pred, (0, ""))[1].startswith(f"{pred}(Id,"):
        cols = cols[1:]
    if pred == "attr" and cols[3] != "":
        cols = [*cols[:2], *cols[3:]]
    return (pred, *map(_rounded, cols))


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


def _wanted(goals: tuple[Any, ...]) -> set[str]:
    """The predicates a query names, and the relations its triples ask for."""
    out: set[str] = set()
    for g in goals:
        if isinstance(g, AtomTerm):
            out.add(g.pred)
            if g.pred == "fact" and len(g.args) == 3:
                out.add("connected_trans" if isinstance(g.args[1], Var) else str(g.args[1]))
        elif isinstance(g, OrGoal):
            out |= _wanted(g.left) | _wanted(g.right)
        elif isinstance(g, NotGoal):
            out |= _wanted(g.inner)
        elif isinstance(g, AggGoal):
            out |= _wanted(g.body)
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
    fb.prepare(_wanted(parsed.goals))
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

            # A name in quotes, as people write it, stands for its atom ("Inlet pump" for inlet_pump)
            for idx, arg in enumerate(query_args):
                if isinstance(arg, str) and not _is_atom(arg) and not fb.lookup(g.pred, [(idx, arg)]):
                    query_args[idx] = _resolve_entity_atom(fb, arg) or arg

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
                    # The same claim in two documents, or reached in two ways, is one value
                    claims = tuple(sorted({str(_claim(sp.atom)) for sp in sproofs})) or (len(vals),)
                    dedup_key = (_rounded(v), claims)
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


def verify_result_sources(result: dict[str, Any], kb=None) -> dict[str, Any]:
    """Read every cited source again and give it a ``status`` (ok, changed, missing, unavailable, unverified) and, where it
    has one, the cited line. It says whether the source is still what was read, not whether it supports the claim. With
    ``kb`` all kinds of source are read the way they were indexed; a file that is not in the index is compared by its hash."""
    seen: dict[str, tuple[str, str, dict[int, str], dict[str, str] | None]] = {}  # uri -> status, SHA-256, lines, passages
    for row in result.get("rows") or []:
        for src in row.get("sources") or []:
            uri, line, expected = str(src.get("uri") or ""), int(src.get("line") or 0), str(src.get("doc_sha256") or "")
            if not uri:
                src["status"] = "unverified"
                continue
            if uri not in seen:
                seen[uri] = (_read_indexed(kb, uri) if kb is not None else None) or (*_read_file(uri), None)
            status, digest, lines, passages = seen[uri]
            if expected:
                if status == "ok" and digest and digest != expected:
                    status = "changed"  # since the map was made
            elif src.get("passages_sha256"):  # a mined fact: its own passages count, not the rest of the document
                if passages is not None:
                    found = [passages.get(sha, "changed") for sha in src["passages_sha256"]]
                    status = next((s for s in found if s != "ok"), "ok")
                elif status == "ok":
                    status = "unverified"
            src["status"] = status
            if status == "ok" and lines.get(line):
                src["excerpt"] = lines[line].strip()
    return result


def verify_report(fb: FactBase, report: Any, kb=None) -> dict[str, Any]:
    """Read the sources of a preset's report again. Each entry of the report with fact ids gets a ``status``: that of its
    worst source, so a path is only ``ok`` when every hop is. Returns the counts and the sources that are not ``ok``."""
    def ids_of(x: Any) -> list[str]:
        if isinstance(x, list):
            return [i for y in x for i in ids_of(y)]
        if not isinstance(x, dict):
            return []
        own = [x["fact_id"]] if x.get("fact_id") else []
        return [*own, *(x.get("fact_ids") or []), *(i for v in x.values() if isinstance(v, (list, dict)) for i in ids_of(v))]

    ids = list(dict.fromkeys(ids_of(report)))
    result = {"rows": [{"sources": [dict(fb.provenance[i]) for i in ids if i in fb.provenance]}]}
    checked = {s["id"]: s for s in verify_result_sources(result, kb)["rows"][0]["sources"]}

    def mark(x: Any) -> None:
        for y in x if isinstance(x, list) else x.values() if isinstance(x, dict) else ():
            mark(y)
        if isinstance(x, dict) and (mine := ids_of(x)):
            x["source_status"] = next((s for i in mine if (s := checked.get(i, {}).get("status", "unverified")) != "ok"), "ok")

    mark(report)
    counts = Counter(s["status"] for s in checked.values())
    return {"checked": len(checked), "ok": counts["ok"],
            "not_ok": [{k: s.get(k) for k in ("id", "source", "uri", "status")} for s in checked.values() if s["status"] != "ok"]}


def format_verified(v: dict[str, Any]) -> str:
    lines = [f"## Sources read again: {v['ok']} of {v['checked']} unchanged"]
    return "\n".join(lines + [f"- {s['status']}: {s['id']} `{s['source']}`" for s in v["not_ok"]])


def _read_indexed(kb, uri: str) -> tuple[str, str, dict[int, str], dict[str, str]] | None:
    from . import documents, sources, store

    async def read():
        return (await documents.document(kb, uri), await store.nodes_of(kb, "DocFile", [uri]),
                await store.nodes_of(kb, "DocPassage", [uri]))

    try:
        doc, files, nodes = asyncio.run(read())
    except ValueError:  # not in the index
        return None
    except (OSError, sources.SourceUnavailable):
        return "unavailable", "", {}, {}
    passages = doc["passages"]
    bad = next((p["status"] for p in passages if p["status"] != "ok"), None)
    lines = sysmap.numbered_lines([p for p in passages if p["status"] == "ok"], rows=sysmap._is_table(passages))
    status_at = {(p["offset"], p["length"]): p["status"] for p in passages}
    by_hash = {str(n.get("sha256") or ""): status_at.get((n.get("offset"), n.get("length")), "unavailable") for n in nodes}
    return bad or "ok", files[0].get("sha256") or "", lines, by_hash


def _read_file(uri: str) -> tuple[str, str, dict[int, str]]:
    from urllib.parse import unquote, urlsplit

    if not uri.startswith("file://"):
        return "unavailable", "", {}
    try:
        data = Path(unquote(urlsplit(uri).path)).read_bytes()
    except OSError:
        return "missing", "", {}
    try:
        lines = dict(enumerate(data.decode("utf-8").splitlines(), 1))
    except UnicodeDecodeError:
        lines = {}
    return "ok", hashlib.sha256(data).hexdigest(), lines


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
- `attr_conflict(Part, Attr, Variant, Id1, Val1, Id2, Val2)` — two quantities that cannot both hold (candidates: read both sources; text is not compared)
- `budget_rollup(RootPart, Attr, Variant, TotalSi, Dim, Status)` — total of mass, power, energy, data size or cost over the parts, times their counts
- `unconnected_part(Part)` / `variant_only(Part, Variant)`
- `contains(Text, Substring)`                               — case-insensitive substring filter

## Zero-Datalog presets (CLI)
- `docmem query --db KB --schema [--atoms FILTER]`          — list canonical parts, variants, attributes, and counts
- `docmem query --db KB --tree PART`                        — hierarchical BOM subtree with counts & sources
- `docmem query --db KB --paths FROM [--to TO]`             — shortest chains of connections, each within one variant, with sources
- `docmem query --db KB --diff VARIANT_A VARIANT_B`         — what differs, and what only one of them states
- `docmem query --db KB --rollup ATTR --under PART [--variant V]` — total over the parts, and what is not in it
- `docmem query --db KB --conflicts [--verify]`             — quantities that cannot both hold; with a fresh read of the sources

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
    for v, xs in ((va, d["stated_only_for_a"]), (vb, d["stated_only_for_b"])):
        if xs:
            lines.append(f"## Stated only for {v} (the other may just not be documented)")
            lines += [f"- {x['part']}.{x['attribute']}: {x['value']} (`{x['source']}`)" for x in xs]
    if len(lines) == 1:
        lines.append("The map says nothing different about them.")
    lines.append(f"({d['shared_unchanged_attributes']} shared attribute(s) identical across both variants)")
    return "\n".join(lines)


def _in_variants(found: list[str], every: list[str]) -> str:
    return f" [{', '.join(found)}]" if set(found) != set(every) else ""


def format_tree(t: dict[str, Any]) -> str:
    if not t["nodes"]:
        return f"The map names no parts of '{t['root']}'."
    lines = [f"# Parts of {t['root']}"]
    for n in t["nodes"]:
        count = f" x{n['count']}" if n["count"] != 1 else ""
        lines.append(f"{'  ' * (n['depth'] - 1)}- {n['part']}{count} ({n['kind']}){_in_variants(n['variants'], t['all_variants'])} `{n['source']}`")
    if t["truncated"]:
        lines.append(f"[cut after {t['count']} lines; ask for a part further down]")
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
        lines.append(f"- {' '.join(chain)}{_in_variants(path['variants'], p['all_variants'])}  ({', '.join(dict.fromkeys(cites))})")
    return "\n".join(lines)


def format_rollup(r: dict[str, Any]) -> str:
    unit = ADDITIVE.get(r["dimension"], "")
    total = "no total" if r["total_si"] is None else f"{r['total_si']:g} {unit}"
    lines = [f"# {r['attribute']} of the parts of {r['root']} [{r['variant']}]: {total} ({r['status']})"]
    lines += [f"- {c['part']} x{c['count']}: {c['unit_si']:g} -> {c['subtotal_si']:g} {unit} `{c['source']}`" for c in r["contributors"]]
    lines += [f"- not added: {x['part']} x{x['count']}: {x['value']} ({x['why']})" for x in r["not_added"]]
    lines += [f"- documents count {x['part']} in {x['in']} differently: {', '.join(map(str, x['counts']))}; the largest is used" for x in r["disputed_counts"]]
    if r["missing_parts"]:
        lines.append(f"- no {r['attribute']} stated: {', '.join(r['missing_parts'])}")
    if r["counted_elsewhere"]:
        lines.append(f"- counted once, further down: {', '.join(r['counted_elsewhere'])}")
    return "\n".join(lines)


def dump_facts(fb: FactBase, limit: int | None = None) -> str:
    fb.prepare({"connected_trans", "connected_medium_trans", "budget_rollup"})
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
    parser.add_argument("--scope", help="Add the facts that `docmem next-fact` mined from this saved scope, also those it has not given out yet, to the whole map")
    parser.add_argument("--formalism", action="store_true", help="Print predicates, built-in rules, presets, and examples")
    parser.add_argument("--schema", action="store_true", help="List canonical parts, variants, attributes, and counts")
    parser.add_argument("--atoms", default="", help="Filter vocabulary shown by --schema")
    parser.add_argument("--facts", action="store_true", help="Dump compiled Datalog facts from the KB")
    parser.add_argument("--conflicts", action="store_true", help="List quantities of one part that cannot both hold (candidates: read both sources)")
    parser.add_argument("--tree", metavar="PART", help="Print transitive BOM hierarchy under PART")
    parser.add_argument("--paths", metavar="FROM", help="Trace multi-hop interface chains starting at FROM")
    parser.add_argument("--to", metavar="TO", default="", help="Target component for --paths")
    parser.add_argument("--diff", nargs=2, metavar=("VAR_A", "VAR_B"), help="Deterministically compare two variants")
    parser.add_argument("--rollup", metavar="ATTR", help="Roll up SI attribute ATTR across descendants of --under")
    parser.add_argument("--under", metavar="PART", default="", help="Root component for --rollup")
    parser.add_argument("--variant", default="", help="Variant for --rollup and --paths (default: every one)")
    parser.add_argument("--proof", action="store_true", help="Include derivation proof trees in output")
    parser.add_argument("--verify", action="store_true", help="Read every cited source again and show whether it is unchanged (not whether it supports the claim)")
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
    try:
        _run(parser, args, fb, db)
    except QueryError as exc:
        if args.as_json:
            print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False, indent=2))
            sys.exit(1)
        raise SystemExit(f"docmem query: {exc}") from None


def _run(parser: argparse.ArgumentParser, args: argparse.Namespace, fb: FactBase, db: Path) -> None:
    def show(data: Any, text) -> None:
        print(json.dumps(data, ensure_ascii=False, indent=2) if args.as_json else text(data))

    def fresh_sources():
        from . import sources, store

        store.configure(db)
        sources.enable_disk_cache(db)
        return store.kb_()

    def present(report: Any, text) -> None:
        """Show a preset's report, with ``--verify`` after its sources were read again."""
        if not args.verify:
            show(report, text)
            return
        verified = verify_report(fb, report, fresh_sources())
        data = {**report, "verified": verified} if isinstance(report, dict) else {"reports": report, "verified": verified}
        show(data, lambda _: f"{text(report)}\n{format_verified(verified)}")

    if args.verify and (args.schema or args.atoms or args.facts):
        parser.error("--verify checks the sources of an answer; it does not go with --schema, --atoms or --facts")

    if args.schema or args.atoms:
        show(describe_schema(fb, args.atoms), format_schema)
        return

    if args.facts:
        print(dump_facts(fb, limit=args.limit if args.limit != 100 else None))
        return

    if args.tree:
        present(trace_tree(fb, args.tree), format_tree)
        return

    if args.paths:
        present(trace_paths(fb, args.paths, args.to, args.variant), format_paths)
        return

    if args.diff:
        present(diff_variants(fb, *args.diff), format_diff)
        return

    if args.rollup:
        if not args.under:
            parser.error("--rollup requires --under PART")
        reports = [{k: v for k, v in compute_rollup(fb, args.under, args.rollup, one).items() if k != "_proofs"}
                   for one in ([args.variant] if args.variant else fb.variant_names)]
        present(reports[0] if args.variant or len(reports) == 1 else reports,
                lambda _: "\n".join(map(format_rollup, reports)))
        return

    q = args.query
    if args.conflicts:
        q = "attr_conflict(Part, Attr, Variant, Id1, Val1, Id2, Val2)."
    if not q:
        parser.error("provide a Datalog query or one of --schema, --conflicts, --tree, --paths, --diff, --rollup, --facts, --formalism")

    res = run_query(fb, q, limit=args.limit, timeout_s=args.timeout, include_proof=args.proof or args.as_json)
    if args.verify:
        verify_result_sources(res, fresh_sources())
    show(res, lambda r: _format_table(r, show_proof=args.proof))
