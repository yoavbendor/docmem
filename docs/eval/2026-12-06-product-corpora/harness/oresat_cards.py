"""Score an OreSat SysML model's per-satellite card composition against oresat-configs cards.csv.
Usage: oresat_cards.py <model.sysml> <oresat_configs dir>
For each mission (oresat0, oresat0_5, oresat1) find the satellite part def by name, count the card usages it
owns or inherits (redefinitions replace inherited usages; nested parts are counted through, times their
multiplicity), map each usage to a card kind by name/type keywords, and compare with the mission's cards.csv.
Prints one JSON object: per mission expected/found counts, exact matches, and an overall card-count F1."""
import csv, json, re, sys
from pathlib import Path

KINDS = [("cfc_sensor", r"cfc.?sensor|swir.?(sensor|cam)|cirrus.?flux.?(cam|sensor)"),
         ("cfc_processor", r"cfc.?proc|cfc(?!.?sensor)"), ("rw", r"reaction.?wheel|\brw\b|rw_?\d|wheel"),
         ("star_tracker", r"star.?tracker"), ("solar", r"solar"), ("battery", r"batt"), ("gps", r"gps"),
         ("adcs", r"adcs|\bacs\b|attitude"), ("dxwifi", r"dx.?wifi|wifi"), ("c3", r"\bc3\b|c3_|onboard.?computer|obc"),
         ("diode_test", r"diode")]
MISSIONS = {"oresat0": r"ore_?sat_?0(?![._]?5|\d)", "oresat0_5": r"ore_?sat_?0_?5|ore_?sat_?0point5|oresat05",
            "oresat1": r"ore_?sat_?1(?!\d)"}


def kind(text):
    t = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", text).lower()
    for k, rx in KINDS:
        if re.search(rx, t):
            return k
    return None


def defs_of(src):
    out = {}
    for m in re.finditer(r"\bpart\s+def\s+(\w+)\s*((?::>|specializes)\s*([\w:, ]+?))?\s*\{", src):
        depth, i = 1, m.end()
        while depth and i < len(src):
            depth += {"{": 1, "}": -1}.get(src[i], 0)
            i += 1
        body = src[m.end():i - 1]
        # only direct children: drop nested bodies
        flat, d = [], 0
        for ch in body:
            if ch == "{":
                d += 1
            if d == 0:
                flat.append(ch)
            if ch == "}":
                d -= 1
        supers = [s.strip().split("::")[-1] for s in (m.group(3) or "").split(",") if s.strip()]
        out[m.group(1)] = (supers, "".join(flat))
    return out


def usages(defs, name, seen=()):
    if name not in defs or name in seen:
        return {}
    supers, body = defs[name]
    u = {}
    for s in supers:
        u.update(usages(defs, s, seen + (name,)))
    # `part x : T[4]` and `part x[4] : T` (the layered emitter writes the multiplicity after the name)
    for m in re.finditer(r"\bpart\s+(?::>>\s*|redefines\s+)?(\w+)\s*(\[\s*([^\]]+)\])?\s*(?::>>\s*[\w:]+\s*)?"
                         r"(?::\s*([\w:]+))?\s*(\[\s*([^\]]+)\])?", body):
        n, typ, mult = m.group(1), (m.group(4) or "").split("::")[-1], m.group(3) or m.group(6)
        if n == "def":
            continue
        old = u.get(n)
        if not typ and old:
            typ = old[0]
        try:
            k = int(mult.split("..")[-1]) if mult and mult.split("..")[-1].strip().isdigit() else (1 if not mult else None)
        except ValueError:
            k = None
        u[n] = (typ, k if k is not None else (old[1] if old else 1))
    return u


def count(defs, name, mult=1, acc=None, depth=0, within=None):
    """Card kinds under ``name``. A card's own sub-parts are searched for other card kinds only (the CFC sensor
    is the CFC processor's child in cards.csv), so a solar module's cells are not counted as solar modules."""
    acc = {} if acc is None else acc
    for n, (typ, k) in usages(defs, name).items():
        kd = kind(n) or kind(typ)
        if kd and kd != within:
            acc[kd] = acc.get(kd, 0) + mult * k
        if typ in defs and depth < 6:
            count(defs, typ, mult * k, acc, depth + 1, kd or within)
    return acc


def main(model, cfg):
    src = Path(model).read_text()
    defs = defs_of(src)
    report, tp, fp, fn = {}, 0, 0, 0
    for mission, rx in MISSIONS.items():
        exp = {}
        for row in csv.DictReader(open(Path(cfg) / mission / "cards.csv")):
            k = kind(row["name"]) or row["name"]
            exp[k] = exp.get(k, 0) + 1
        sats = [d for d in defs if re.search(rx, re.sub(r"(?<=[a-z])(?=[A-Z0-9])", "_", d).lower().replace("__", "_"))
                and not kind(d)]
        sat = max(sats, key=lambda d: len(usages(defs, d)), default=None)
        got = count(defs, sat) if sat else {}
        for k in set(exp) | set(got):
            e, g = exp.get(k, 0), got.get(k, 0)
            tp += min(e, g); fp += max(0, g - e); fn += max(0, e - g)
        report[mission] = {"satellite_def": sat, "expected": exp, "found": got,
                           "exact": sum(1 for k in exp if got.get(k, 0) == exp[k]), "kinds": len(exp)}
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    report["card_count_f1"] = round(2 * p * r / (p + r), 3) if p + r else 0.0
    print(json.dumps(report))


if __name__ == "__main__":
    main(*sys.argv[1:3])
