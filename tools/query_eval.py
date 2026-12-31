"""Does ``docmem query`` help the librarian? The same questions with and without it as a fourth lookup.

    python3 tools/query_eval.py corpus OUT                      # writes OUT/corpus, an invented water treatment rig
    python3 tools/query_eval.py presets KB                      # the presets against the known answers, no model
    python3 tools/query_eval.py run KB OUT --runs 3             # asks the librarian; needs ANTHROPIC_API_KEY and a map (docmem map build)

The rig has two variants, nested assemblies, connections spread over documents and three planted contradictions. Every
answer is known, so an answer is graded by patterns, not by a model. ``run`` copies the KB for every question.
"""

from __future__ import annotations

import argparse
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

# item, assembly, quantity in A, quantity in B, unit mass, unit power, supplier
PARTS = [
    ("Pump Module", "Rig", 1, 1, "", "", "in-house"),
    ("Feed Pump", "Pump Module", 1, 2, "18.5 kg", "1.5 kW", "Norrvik"),
    ("Pump Bracket", "Pump Module", 4, 6, "750 g", "", "in-house"),
    ("Flow Meter", "Pump Module", 1, 1, "2.4 kg", "6 W", "Halden"),
    ("Filter Skid", "Rig", 1, 1, "", "", "in-house"),
    ("Prefilter", "Filter Skid", 1, 1, "9 kg", "", "Aquila"),
    ("Membrane Cartridge", "Filter Skid", 3, 4, "5.2 kg", "", "Aquila"),
    ("UV Reactor", "Filter Skid", 0, 1, "11 kg", "120 W", "Lumen"),
    ("Valve Bank", "Rig", 2, 2, "", "", "in-house"),
    ("Solenoid Valve", "Valve Bank", 4, 5, "600 g", "8 W", "Festa"),
    ("Manifold", "Valve Bank", 1, 1, "3.1 kg", "", "in-house"),
    ("Control Cabinet", "Rig", 1, 1, "", "", "in-house"),
    ("Main Controller", "Control Cabinet", 1, 1, "1.9 kg", "24 W", "Bexel"),
    ("DC Bus Board", "Control Cabinet", 1, 1, "850 g", "5 W", "Bexel"),
    ("Dosing Pump", "Rig", 1, 0, "3.3 kg", "40 W", "Norrvik"),
    ("Chlorine Generator", "Rig", 0, 1, "14 kg", "300 W", "Lumen"),
]
# from, to, medium, variants, document
LINKS = [
    ("Power Inlet", "Power Unit", "400 VAC", "AB", "power.md"), ("Power Unit", "DC Bus Board", "48 VDC", "AB", "power.md"),
    ("DC Bus Board", "Main Controller", "24 VDC", "AB", "power.md"), ("DC Bus Board", "Valve Bank", "24 VDC", "AB", "power.md"),
    ("Main Controller", "Motor Drive", "CAN", "AB", "network.md"), ("Motor Drive", "Feed Pump", "PWM", "AB", "network.md"),
    ("Main Controller", "Dosing Pump", "RS-485", "A", "WTR-A/wiring.md"), ("Main Controller", "UV Reactor", "Modbus", "B", "WTR-B/wiring.md"),
    ("UV Reactor", "Chlorine Generator", "interlock line", "B", "WTR-B/wiring.md"),
]


def _csv(v: int) -> str:
    rows = ["Item,Assembly,Quantity per assembly,Unit mass,Unit power,Supplier"]
    return "\n".join(rows + [",".join((p[0], p[1], str(p[2 + v]), p[4], p[5], p[6])) for p in PARTS if p[2 + v]]) + "\n"


def _links(doc: str) -> str:
    return "\n".join(f"- The {a} connects to the {b} over {m}." for a, b, m, _v, d in LINKS if d == doc)


def corpus(out: Path) -> None:
    docs = {
        "overview.md": "# WTR water treatment rig\n\nThe rig treats well water in the field. It is built in two variants, WTR-A and WTR-B.\n"
        "WTR-A doses hypochlorite with a dosing pump. WTR-B makes chlorine on site and adds a UV reactor.\n\n## Structure\n\n"
        "The rig consists of the pump module, the filter skid, two valve banks and the control cabinet. The parts list of each variant is the "
        "complete list of its parts: `WTR-A/parts.csv` and `WTR-B/parts.csv`.\n",
        "WTR-A/parts.csv": _csv(0), "WTR-B/parts.csv": _csv(1),
        "power.md": "# Power distribution\n\nThis holds for both variants.\n\n" + _links("power.md") + "\n\nThe power unit is rated 6 kW and is protected by a 16 A breaker.\n",
        "network.md": "# Control network\n\nThis holds for both variants. The CAN bus runs at 500 kbit/s.\n\n" + _links("network.md") + "\n",
        "WTR-A/wiring.md": "# WTR-A wiring\n\nOnly for WTR-A.\n\n" + _links("WTR-A/wiring.md") + "\n",
        "WTR-B/wiring.md": "# WTR-B wiring\n\nOnly for WTR-B.\n\n" + _links("WTR-B/wiring.md") + "\n",
        "datasheets/feed-pump.md": "# Feed pump NV-20\n\nRated flow: 120 l/min. Maximum head: 38 m.\n\nMass of the feed pump: 21 kg.\n\nThe shaft seal is a carbon ring; "
        "replace it every 4000 h.\n",
        "datasheets/main-controller.md": "# Main controller BX-7\n\nProcessor: dual-core, 200 MHz. Memory: 512 KB. Supply: 24 VDC.\n\nPower draw of the main controller: "
        "31 W.\n\nFirmware 3.2 adds the leak alarm. States: idle, priming, running, fault.\n",
        "datasheets/prefilter.md": "# Prefilter AQ-5\n\nMesh: 50 um. The housing is stainless steel.\n\nThe relief port opens at 8 bar.\n\nMass of the prefilter: 9000 g.\n",
        "maintenance.md": "# Maintenance manual\n\nClean the prefilter every 200 h. The prefilter relief port opens at 6.5 bar. Replace the membrane cartridges every "
        "2000 h.\n\nBefore service, put the main controller in the idle state and close the valve banks.\n",
        "reports/field-test.md": "# Field test, WTR-B\n\nWTR-B ran for 72 h. Mean flow was 212 l/min with both feed pumps. The UV reactor failed once, after 41 h: a lamp "
        "contact had come loose. The mass of the power unit was not recorded.\n",
    }
    for name, text in docs.items():
        f = out / "corpus" / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    print(f"{len(docs)} documents in {out / 'corpus'}")


# question, kind, checks: every pattern is one fact of the answer (None as the last: must not be found)
N = r"(?<![\d.])"
QUESTIONS = [
    ("What is the total mass of the parts of the filter skid in WTR-A, all quantities counted?", "total", [N + r"24\.6"]),
    ("What is the total mass of the parts of both valve banks together in WTR-B, all quantities counted?", "total", [N + r"12\.2"]),
    ("How much power do all parts of the valve banks and the control cabinet of WTR-A take together, by the parts list?", "total", [N + "93"]),
    ("How many solenoid valves are in the whole rig, in WTR-A and in WTR-B?", "total", [N + r"8\b", N + r"10\b"]),
    ("Which parts and quantities differ between WTR-A and WTR-B?", "variants",
     [r"(?i)feed pump", r"(?i)bracket", r"(?i)membrane", r"(?i)uv reactor", r"(?i)solenoid", r"(?i)dosing pump", r"(?i)chlorine generator"]),
    ("In WTR-B, over which chain of connections does the power unit reach the chlorine generator? Name every step and medium.", "path",
     [r"(?i)bus board", r"(?i)main controller", r"(?i)uv reactor", r"48\s*V", r"24\s*V", r"(?i)modbus", r"(?i)interlock"]),
    ("Which components of WTR-A stop getting power or commands, directly or further down, when the DC bus board fails?", "path",
     [r"(?i)main controller", r"(?i)valve bank", r"(?i)motor drive", r"(?i)feed pump", r"(?i)dosing pump"]),
    ("Which values do the documents state differently for the same thing? Give both values.", "conflicts",
     [r"18\.5", N + r"21\s*kg", N + r"24\s*W", N + r"31\s*W", N + r"8\s*bar", r"6\.5\s*bar"]),
    ("Everything about the main controller.", "ordinary",
     [r"(?i)bexel", r"200\s*MHz", r"512\s*KB", r"(?i)priming", r"(?i)3\.2", r"(?i)CAN", r"(?i)24\s*V", r"31\s*W", r"24\s*W"]),
    ("What maintenance do the prefilter, the membrane cartridges and the feed pump need, and how often?", "ordinary", [r"200\s*h", r"2,?000\s*h", r"4,?000\s*h"]),
    ("What went wrong in the field test and after how long?", "ordinary", [r"(?i)uv", r"41\s*h", r"(?i)lamp"]),
    ("What is the mass of the power unit?", "ordinary", [r"(?i)not (?:been )?(?:recorded|stated|documented|given|known|covered)|no (?:\w+ )*mass|gap|missing"]),
]

TOOL = {"name": "query", "description": "Exact calculations over the system map. `op`: 'diff' (what differs between two `variants`), 'tree' (all "
        "parts under `part` with counts), 'paths' (chains of connections from `part`, optional `to`), 'rollup' (total of `attribute`, mass or "
        "power, over the parts under `part`, times their counts), 'conflicts' (quantities that cannot both hold), 'schema' (the names it "
        "knows; `part` filters). `variant` limits paths and rollup to one variant.",
        "input_schema": {"type": "object", "properties": {
            "op": {"type": "string", "enum": ["diff", "tree", "paths", "rollup", "conflicts", "schema"]}, "part": {"type": "string"},
            "to": {"type": "string"}, "attribute": {"type": "string"}, "variant": {"type": "string"},
            "variants": {"type": "array", "items": {"type": "string"}}}, "required": ["op"], "additionalProperties": False}}
RULE = "\nUse `query` for totals, for what differs between variants, for chains of connections and for contradictions; check what it gives with `read`.\n"


def lookup(fb, op, part="", to="", attribute="", variant="", variants=()) -> str:
    from docmem import query as q

    if op == "schema":
        return q.format_schema(q.describe_schema(fb, part))
    if op == "conflicts":
        return q._format_table(q.run_query(fb, "attr_conflict(Part, Attr, Variant, Id1, Val1, Id2, Val2)."))
    if op == "diff":
        if len(variants) != 2:
            raise ValueError("diff needs `variants` with two names")
        return q.format_diff(q.diff_variants(fb, *variants))
    if not part:
        raise ValueError(f"{op} needs `part`")
    if op == "tree":
        return q.format_tree(q.trace_tree(fb, part))
    if op == "paths":
        return q.format_paths(q.trace_paths(fb, part, to, variant))
    return "\n".join(q.format_rollup(q.compute_rollup(fb, part, attribute or "mass", v)) for v in ([variant] if variant else fb.variant_names))


def one(db: Path, question: str, with_query: bool, model: str) -> dict:
    """Runs in a process of its own: the store and the tool list are global."""
    from docmem import librarian, query, sources, store

    if with_query:
        async def _query(self, **args):
            return lookup(query.load_kb(self.kb.root), **args)

        librarian.TOOLS.append(TOOL)
        librarian.Library._query = _query
        librarian.RULES += RULE
    store.configure(db)
    sources.enable_disk_cache(db)
    began = time.monotonic()
    res = asyncio.run(librarian.answer(store.kb_(), librarian.Claude(model), question))
    return {"answer": res["answer"], "calls": [c["tool"] + (f":{c['args'].get('op')}" if c["tool"] == "query" else "") for c in res["calls"]],
            "usage": res.get("usage"), "seconds": round(time.monotonic() - began, 1)}


def grade(answer: str, checks: list[str]) -> list[str]:
    """The checks the answer misses."""
    plain = re.sub(r"[*`_]", "", answer.replace("\u202f", " ").replace("\u00a0", " "))
    return [c for c in checks if not re.search(c, plain)]


def run(kb: Path, out: Path, runs: int, workers: int, model: str) -> None:
    out.mkdir(parents=True, exist_ok=True)

    def job(x):
        i, arm, r = x
        f = out / f"{arm}-{i:02}-{r}.json"
        if not f.exists():
            copy = out / f"kb-{arm}-{i}-{r}"
            shutil.copytree(kb, copy)
            p = subprocess.run([sys.executable, __file__, "one", str(copy), str(i), arm, "--model", model], capture_output=True, text=True, timeout=600)
            shutil.rmtree(copy)
            if p.returncode:
                print(arm, i, r, "failed:", p.stderr.strip()[-300:], flush=True)
                return
            f.write_text(p.stdout.strip().splitlines()[-1], encoding="utf-8")

    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(job, [(i, arm, r) for r in range(runs) for i in range(len(QUESTIONS)) for arm in ("plain", "query")]))
    table(out)


def table(out: Path) -> None:
    scores: dict = {}
    for f in sorted(out.glob("*-*-*.json")):
        arm, i, _r = f.stem.split("-")
        d, (_q, kind, checks) = json.loads(f.read_text(encoding="utf-8")), QUESTIONS[int(i)]
        lost = grade(d["answer"], checks)
        for k in (kind, "all"):
            scores.setdefault(k, {}).setdefault(arm, []).append((1 - len(lost) / len(checks), len(d["calls"]), d["seconds"]))
        if lost:
            print(f"{f.stem}: lacks {lost}")
    for kind, arms in scores.items():
        print(kind, {a: f"{sum(x[0] for x in xs) / len(xs):.0%} of the facts, {sum(x[1] for x in xs) / len(xs):.1f} calls, "
                        f"{sum(x[2] for x in xs) / len(xs):.0f} s, {len(xs)} answers" for a, xs in sorted(arms.items())})


def presets(kb: Path) -> None:
    from docmem import query

    fb = query.load_kb(kb)
    for args in ({"op": "schema"}, {"op": "tree", "part": "Rig"}, {"op": "rollup", "part": "Filter Skid"}, {"op": "rollup", "part": "Valve Bank"},
                 {"op": "rollup", "part": "Control Cabinet", "attribute": "power"}, {"op": "diff", "variants": ["WTR-A", "WTR-B"]},
                 {"op": "paths", "part": "Power Unit", "to": "Chlorine Generator"}, {"op": "paths", "part": "DC Bus Board"}, {"op": "conflicts"}):
        try:
            print(f"\n===== {args}\n{lookup(fb, **args)}")
        except ValueError as e:
            print(f"\n===== {args}\nERROR {e}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["corpus", "presets", "run", "one", "table"])
    ap.add_argument("path", type=Path)
    ap.add_argument("rest", nargs="*")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument("--model", default=os.environ.get("DOCMEM_MODEL", "claude-haiku-5-5"))
    a = ap.parse_args()
    if a.action == "corpus":
        corpus(a.path)
    elif a.action == "presets":
        presets(a.path)
    elif a.action == "table":
        table(a.path)
    elif a.action == "one":
        print(json.dumps(one(a.path, QUESTIONS[int(a.rest[0])][0], a.rest[1] == "query", a.model), ensure_ascii=False))
    else:
        run(a.path.resolve(), Path(a.rest[0]).resolve(), a.runs, a.workers, a.model)


if __name__ == "__main__":
    main()
