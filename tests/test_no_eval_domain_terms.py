"""Guard: the general pipeline must not carry eval-domain content.

The eval corpora (Type VII U-boats, Apollo 11/13, OreSat, BIRDS) test whether docmem + rsysdsl
generalize. Their names, facts or architecture in what the modeling agent reads (MINI_SKILL, the loop's
prompt) or in library code would make the evals measure recall of our own examples. Examples in these
paths use an invented product line instead.

Not scanned: docs/ (eval runs, scorers, ground truth), examples/, tests/, tools/ other than the
modeling loop (benchmarks), README.md.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TERMS = re.compile(
    r"apollo|u-?boat|type ?vii|u-?47\b|u-?96\b|saturn v|oresat|birds-|birds open|torpedo|snorkel|cubesat",
    re.IGNORECASE)
PATHS = ["MINI_SKILL.md", "AGENTS.md", "builder", "docmem", "tools/modeling_agent_loop.py",
         "tools/modeling_agent_loop.sh"]


def _files():
    for rel in PATHS:
        p = ROOT / rel
        if p.is_dir():
            yield from (f for f in sorted(p.rglob("*")) if f.suffix in {".py", ".md", ".sh", ".json", ".txt"})
        elif p.exists():
            yield p


def test_pipeline_has_no_eval_domain_terms():
    files = list(_files())
    assert len(files) > 30, len(files)
    hits = []
    for f in files:
        for n, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            m = TERMS.search(line)
            if m:
                hits.append(f"{f.relative_to(ROOT)}:{n}: `{m.group(0)}`: {line.strip()[:120]}")
    assert not hits, "eval-domain terms in pipeline files (use a neutral example):\n" + "\n".join(hits)


def test_standard_goal_terms_are_only_the_product():
    sys.path.insert(0, str(ROOT / "tools"))
    import modeling_agent_loop as loop

    goal = loop.GOAL_TEMPLATE.format(product="the P-series pumps (P20, P40)")
    assert loop._goal_terms(goal) == ["p-series", "p20", "p40", "pumps"]


def test_unit_pattern_is_domain_neutral():
    sys.path.insert(0, str(ROOT / "tools"))
    import modeling_agent_loop as loop

    text = "436.5 mhz downlink, 2400 mah pack, 12 v bus, 6 kn, 19 kg, 600 kpa, 3 of the cards, 2 in a row"
    assert loop._UNIT_NUM.findall(text) == ["436.5 mhz", "2400 mah", "12 v", "6 kn", "19 kg", "600 kpa"]
