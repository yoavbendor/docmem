# Improvements eval: shared parts, variant plan, code review, variation (2026-12-06)

Haiku 5.5 (`claude-haiku-5-5`), loop v3, coverage on, prompt cache on, standard goal from `--product`,
40 steps max, each run on its own KB copy. 4 runs per arm and corpus, 36 runs in all, all EXIT 0.

| Arm | Code | Loop flags |
|---|---|---|
| **b** (before) | docmem main 55a69f1 + rsysdsl main d931039 | defaults |
| **a** (after) | docmem PR 14 + rsysdsl PR 38 | defaults: `--variant-plan on --code-review on --variation off` |
| **v** (variation) | same as a | `--variation on` |

Scoring: `harness/score_runs.py` (sourced = Source quotes found in the KB), `oresat_cards.py` (card count F1 vs
`cards.csv`), and `rsysdsl lint` from PR 38 for `repeated_sibling_part` and the readability metrics.
Per-run rows: [runs/summary_rows.json](runs/summary_rows.json). Runner: [runs/run_one.sh](runs/run_one.sh).

## Means (range) per arm

| Corpus | Arm | Sourced facts | Parts | Abstract | Redefines | Repeated shared parts | Lint warnings | Card F1 | Cost $ |
|---|---|---|---|---|---|---|---|---|---|
| U-boat | b | 44.0 (32–56) | 16.5 | 3.8 | 31.0 | 0 | 0 | | 0.13 |
| U-boat | a | **51.8** (38–72) | 17.5 | 3.5 | 38.3 | 0.25 | 0 | | 0.22 |
| U-boat | v | 36.3 (27–47) | 18.8 | 2.5 | 36.5 | 0 | 0 | | 0.23 |
| Apollo | b | 33.0 (26–38) | 21.3 | 3.8 | 8.3 | 0.25 | 0 | | 0.20 |
| Apollo | a | 33.5 (20–41) | 21.3 | 2.5 | **15.0** | 0 | 0 | | 0.21 |
| Apollo | v | 31.3 (24–35) | 21.0 | 3.3 | 18.5 | 0.25 | 0 | | 0.21 |
| OreSat | b | 16.3 (12–21) | 14.3 | 1.0 | 3.8 | 1.25 | 0.75 | 0.63 (0.43–0.75) | 0.07 |
| OreSat | a | 16.8 (12–23) | **24.3** | **3.3** | 5.5 | **0** | **0** | 0.66 (0.45–0.82) | 0.21 |
| OreSat | v | 20.5 (8–29) | 23.8 | 1.0 | 4.8 | 0.75 | 0 | 0.58 (0.46–0.70) | 0.21 |

## Findings

1. **Shared parts on the base (#1) work on the corpus they target.** OreSat baseline models repeated a shared
   card in every satellite in 3 of 4 runs (1.25 findings per run, 3 lint warnings in all); after: 0 in 4 runs.
   OreSat models now have 3.3 abstract defs instead of 1 and 70% more parts. Card F1 moved 0.63 -> 0.66, inside
   the run-to-run spread (0.43–0.82), so the card count itself did not clearly improve.
2. **Code review (replacement for #2) is acted on.** It returned findings in all 12 a-runs, and the model edited
   the model afterwards in 10 of 12. Redefinitions (reuse through the hierarchy) rose on U-boat 31 -> 38 and
   Apollo 8 -> 15.
3. **No loss of facts.** Sourced facts: U-boat 44 -> 52 (+18%), Apollo and OreSat flat. No duplicate or
   renamed attributes in any arm; 2 bad quotes in one OreSat a-run.
4. **Cost** rises from $0.07–0.20 to about $0.21 per run (more steps: plan, review, fixes).
5. **Variation (#10) does not pay off yet.** All 12 v-runs wrote a `#[sysml::variation]` enum, but sourced facts
   fell on U-boat (52 -> 36) and card F1 fell (0.66 -> 0.58), with deeper composition (5.3 vs 3.5 on OreSat).
   Keep `--variation off` (the default).
6. One Apollo a-run documented only 42% of its part defs (the `missing_doc` finding is info only, it does not
   gate the loop). Worth making it a warning if it recurs.

Not measured with runs: readers (#4) are covered by contract tests and a byte-identical default scan; the cargo
cache cut a model build from 47 s to 6 s.
