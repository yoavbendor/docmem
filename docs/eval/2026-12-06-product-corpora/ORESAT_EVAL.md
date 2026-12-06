# OreSat as the third eval domain: first runs (2026-12-06)

**Task.** Model the OreSat product line: one modular card bus and three satellites built from it (OreSat0 1U,
OreSat0.5 2U, OreSat1 2U), each card defined once and reused, card counts as multiplicity. The full goal text is
in `oresat_runs/run_h55g1_oresat.sh`.

**Corpus.** 6 oresat.org pages (snapshotted with markitdown) + `oresat-configs` (YAML object dictionaries,
`cards.csv` per mission). Scope `oresat` = the 6 pages + 3 `cards.csv`; YAML/RST are in the KB but outside the
scope. Scope `oresat_prose` = the pages only. Build: `oresat_runs/build_kb.sh`.

**Loop.** `modeling_agent_loop.py` on main (v3, `--coverage on --cache on`), API Haiku 5.5, `--max-steps 40`,
3 runs in parallel.

**New scorer.** `harness/oresat_cards.py <model.sysml> <oresat_configs>`: finds each mission's satellite
part def, counts the card usages it owns or inherits (redefinitions replace, nested parts multiply, a card's
sub-cards such as the CFC sensor under the CFC processor count), and compares with that mission's `cards.csv`.
Checked on a hand-written model first.

## Results

| run | scope | check | cost | input tokens | steps | parts (abstract) | redefines | valued attrs | TBDs | reqs | quotes checked / not in KB | card-count F1 | exact kinds (0 / 0.5 / 1) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| G1 | oresat | PASS | $0.347 | 2.30M | 20 | 19 (0) | 0 | 16 | 5 | 3 | 20 / 0 | **1.00** | 7/7, 11/11, 10/10 |
| G2 | oresat | PASS | $0.327 | 2.19M | 20 | 21 (1) | 6 | 14 | 7 | 3 | 19 / 0 | **1.00** | 7/7, 11/11, 10/10 |
| G3 | oresat | PASS | $0.399 | 3.98M | 31 | 21 (1) | 6 | 14 | 6 | 2 | 16 / 0 | **1.00** | 7/7, 11/11, 10/10 |
| P1 | oresat_prose | PASS | $0.138 | 1.83M | 22 | 23 (1) | 6 | 13 | 9 | 1 | 20 / 0 | 0.81 | 7/7, 6/11, 4/10 |
| P2 | oresat_prose | PASS | $0.145 | 1.34M | 16 | 22 (1) | 6 | 15 | 6 | 2 | 19 / 0 | 0.80 | 7/7, 4/11, 4/10 |

Scores from `haiku-gemma/harness/score_runs.py` (fixed here for v3's one-file-per-package crates) and
`oresat_cards.py`. Models, sources, consoles and transcripts are in `oresat_runs/`.

## What it shows
- **Card composition is solved when `cards.csv` is in scope.** All three runs got every card kind and count right
  for every mission (4 vs 6 solar modules, 4 reaction wheels only on 0.5 and 1, the diode-test card only on 0.5,
  the CFC sensor nested in the CFC processor). The structure work (shared card defs, a satellite base, product
  line context, CAN interfaces) carried over from U-boat/Apollo without changes.
- **Without `cards.csv` (prose pages only) the task discriminates.** OreSat0 is still exact (its page lists every
  card), but for 0.5 and 1 both runs drop cards the pages do not list per satellite (GPS, star tracker, DxWiFi,
  diode test, reaction wheels on OreSat1) and both put **8** solar modules on the 2U satellites, inferred from
  "each 1U face can have a single solar module" (actual: 6). Part of this gap is the sources, not the model: the
  0.5 and 1 pages never give a full card list. The inference is the model's error: it states a derived count as a
  fact, with a quote of the rule instead of a TBD. That is a useful rubric item for all domains.
- **Per-variant attribute differences are missed.** `cards.csv` says OreSat1 moved battery/solar/ADCS cards
  from STM32 to MCX-N; only G1 mentions MCX-N, once, and no run models the processor per mission. Card version
  differences (solar module v5.3 etc.) are also mostly absent. This is the next thing the eval should score.
- **Fewer sourced values than U-boat/Apollo** (14-16 valued attributes, 16-20 quotes vs 23-52), because the
  scope is small (about 4k words of prose). All quotes were found in the KB.
- **Requirements are thin** (2-3), as the sources state few: CubeSat spec compliance, one solar module per face.
- **Cost**: $0.33-0.40 with `cards.csv`, $0.14 prose-only, no failed checks. The G runs spend 6-13k thinking
  tokens per step reconciling three CSVs with the pages.

## Fixed during the runs
- `scan-structured` CSV heading is now `Rows of <parent>/<file>`: with plain `Rows` all three missions'
  `cards.csv` shared one section path, so model provenance read "Source: Rows (line 21)" with no mission.
  The KB used for these runs predates the fix; rebuild with `build_kb.sh`.
- `harness/score_runs.py` read only `src/lib.rs`, which in loop v3 holds just `mod` lines, so it scored 0 parts;
  it now concatenates `src/*.rs`. It also printed `}` for the verify column; it now parses the JSON.

## Next
- Score per-mission attributes (processor per card, orbit, form factor) from `cards.csv` and the pages.
- Add the YAML object dictionaries to a second scope for an interface/telemetry modeling task.
- Variant tags in `next-fact` (all OreSat facts come out `common`).
