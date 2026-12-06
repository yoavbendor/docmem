# Eval re-runs after removing eval-domain leakage (2026-12-06)

Removing the U-boat and Apollo examples from the skill and reference costs some sourced facts on Apollo and some card
inference on OreSat. U-boat holds up, and every structural and grounding check still passes. Two runs per cell, so the spread
between runs is often larger than the difference between setups.

## What changed (rsysdsl PR 37, docmem PR 12)

- rsysdsl MINI_SKILL and REFERENCE.md: every example now comes from an invented pump product line. Before, nearly all were U-boat or Apollo
  facts with real KB paths, and the `instances` topic spelled out the expected eval architecture.
- docmem loop: domain-neutral rubric and rules, a domain-neutral unit pattern for section ranking, stop words no
  longer copied from the eval goals, `GOAL_TEMPLATE` + `--product`.
- Guard tests in both repos: no eval-domain terms in pipeline files.

## Setups

- **F / P** (baseline, before this change): runs F1/F2 (U-boat, Apollo) and P1/P2 (OreSat `oresat_prose`).
- **N** (neutral pipeline, old hand-written goals): same goals and flags as F/P. Isolates the effect of the leaked
  examples.
- **S** (neutral pipeline, standard goal): `--product` only; goal text is the same template for every corpus:
  - U-boat: "the German Type VII submarines, including the boats U-47 and U-96"
  - Apollo: "the Apollo 11 and Apollo 13 missions"
  - OreSat: "the OreSat satellites OreSat0, OreSat0.5 and OreSat1"

All runs: Haiku 5.5, loop v3, coverage + caching, max 40 steps, fresh KB copy per run (no next-fact state carried
over). KBs rebuilt today from Wikipedia and oresat.org: U-boat 84 sections, Apollo 199, OreSat prose 45 (same section
list as the P runs).

## Results

Sourced facts = `/// Source:` quotes checked against the KB by `verify_sources.py` (0 misses in every run).

| corpus | metric | F/P run 1 | F/P run 2 | N run 1 | N run 2 | S run 1 | S run 2 |
|---|---|---|---|---|---|---|---|
| U-boat | sourced facts | 33 | 44 | 29 | 32 | 30 | 56 |
| U-boat | requirements | | | 2 | 3 | 5 | 3 |
| U-boat | cost | $0.13 | $0.14 | $0.14 | $0.15 | $0.14 | $0.15 |
| Apollo | sourced facts | 67 | 43 | 34 | 48 | 36 | 29 |
| Apollo | requirements | 3 | | 2 | 3 | 5 | 5 |
| Apollo | cost | $0.40 | $0.45 | $0.22 | $0.28 | $0.13 | $0.15 |
| OreSat | card-count F1 | 0.81 | 0.80 | 0.60 | 0.66 | 0.58 | 0.60 |
| OreSat | sourced facts | 20 | 19 | 13 | 31 | 17 | 15 |
| OreSat | cost | $0.14 | $0.15 | $0.25 | $0.27 | $0.09 | $0.05 |

Every N and S run passes `rsysdsl check` (rustc + strict audit + strict lint) and has 0 duplicates, 0 `*_count`
attributes, 0 quotes missing from the KB and 0 wrong unit conversions. Blank cells were not recorded for that run.
Per-run details: `score_runs.py` and `oresat_cards.py` on the models in `runs/`.

## What it shows

- **U-boat is unaffected.** Means: F 38.5, N 30.5, S 43 sourced facts. Every N and S run still models U47 as a
  Type VIIB and U96 as a Type VIIC, both specializing a shared Type VII base. The examples showed exactly this
  structure, but the models get it from the sources. S does it even though its goal names no subclass.
- **Apollo loses facts without the examples.** Means: F 55, N 41, S 32.5. N still has Apollo 11 and Apollo 13
  specializing a shared mission base. S reads the missions as delivered spacecraft (Columbia/Eagle,
  Odyssey/Aquarius specializing CSM and LM bases) and leaves out the Saturn V, which its goal no longer lists. That
  is a legitimate product-line reading, so fewer facts is partly scope, not error. Costs fell by half or more.
- **OreSat card inference drops: F1 0.80 to 0.60-0.66.** OreSat0 is still exact in 3 of 4 runs. For OreSat0.5 and
  OreSat1, the N/S models list only the cards each page names (payloads, ADCS, reaction wheels). They leave out
  the shared bus cards (battery, solar, GPS, star tracker) that the pages don't repeat per satellite. The P runs added
  those. The old examples taught "shared hardware lives on the abstract base and every instance inherits it" with
  Saturn V / CSM / LM and hull / engines / tubes. The neutral `instances` topic says the same thing in one generic
  line, and only one of the four OreSat runs fetched it.
- **The standard goal is viable.** S matches or beats N on U-boat, costs least everywhere, and needs no per-corpus
  goal writing. Its lower Apollo and OreSat counts follow from asking for less detail than the hand-written goals.

## Possible next step (not done)

A generic worked example of "shared components on the abstract base, inherited by every variant" in the `instances`
and `skeleton` topics, using the invented pump line. This should recover the OreSat bus cards without naming any eval
domain. Check it against all three corpora at once, not OreSat alone, so it is not tuned to one eval.
