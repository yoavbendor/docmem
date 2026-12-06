# Haiku 5.5 end to end: docmem `next-fact` + `modeling_agent_loop.py`, full tracing (2026-12-05)

**Question:** is the loop good enough with Haiku 5.5 (`claude-haiku-5-5`) driving both docmem and the
model builder? Does it make a sound model, with correct requirement references, provenance back to the
source, and a hierarchy where shared parts are defined once and reused by several instances (two U-boats,
two Apollo missions)?

**Answer:**
- **Loop v1:** not good enough. It produces valid but flat models, and roughly 1 attribute in 10 cites its
  source.
- **Loop v2 (this commit):** all six runs (3 per domain) pass `cargo test` and `rsysdsl check`. They show:
  - a source line with a verbatim quote on every attribute;
  - every requirement satisfied and cited to a real section;
  - abstract classes specialized into U-47 (VIIB) / U-96 (VIIC) and Apollo 11 / Apollo 13 mission parts
    that share the same hardware definitions.

  It costs $0.05–0.32 and takes 4–8 min per model.

## Setup
- **KBs:** same as before. Full scopes `apollo_11_13` (9 docs / 199 sections) and `type_vii`
  (8 docs / 84 sections).
- **docmem LLM:** Haiku 5.5 via `DOCMEM_API_BASE=https://api.anthropic.com/v1/` (used by `next-fact`).
- **Builder:** `modeling_agent_loop.py --provider anthropic --model claude-haiku-5-5 --max-steps 40`.
- **Tracing:** `DOCMEM_TRACE=3`, `RSYSDSL_TRACE=3`, and the new `transcript.jsonl`, which records the system
  and user prompts, every response block, every tool input, and every tool result exactly as the model saw
  it. B3 adds `--trace-thinking`, which returns Haiku's summarized reasoning.
- **Runs:** each in its own directory with `lib.rs`, gzipped traces and the run script.
  - `h55a_*`: loop v1, the original goals (as in f133a6d).
  - `h55b1_*`: loop v2, the same goals.
  - `h55b2_*`: loop v2. The goals add *"model U-47 (VIIB) and U-96 (VIIC) as instances of the shared
    definitions"* and *"model Apollo 11 and Apollo 13 as two mission parts reusing the same Saturn V / CSM /
    LM / AGC defs"*.
  - `h55b3_*`: a repeat of B2 with `--trace-thinking`. `h55b3fail_uboat` is the run that exposed the
    max-tokens bug (see below).
- **Scoring tools:** `harness/quality.py` (hierarchy, requirement links, provenance paths checked against
  the KB section list), `harness/verify_sources.py` (each quoted source string must occur in the KB text),
  and `num_audit.py` (numbers not in the KB). Conversions were recomputed for every `A unit = B unit` pair.

## Results
| | A Apollo | A U-boat | B1 Apollo | B1 U-boat | B2 Apollo | B2 U-boat | B3 Apollo | B3 U-boat |
|---|---|---|---|---|---|---|---|---|
| `cargo test` + `rsysdsl check` | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS |
| steps / writes (failed) | 6 / 1 (0) | 7 / 1 (0) | 10 / 2 (1) | 8 / 2 (1) | 10 / 2 (0) | 10 / 4 (3) | 12 / 3 (1) | 11 / 1 (0) |
| parts (abstract) | 10 (0) | 12 (0) | 24 (3) | 13 (2) | 19 (1) | 16 (2) | 23 (2) | 15 (3) |
| specializations / redefines | 3 / 0 | 0 / 0 | 8 / 18 | 3 / 2 | 2 / 0 | 6 / 3 | 4 / 5 | 4 / 2 |
| instances modelled | – | – (2 orphan variant parts) | Apollo11/13 (empty) | – (not asked) | Apollo11/13 + mission facts | U47 ⊂ VIIB, U96 ⊂ VIIC | Apollo11/13 + facts | U47Boat, U96Boat |
| requirements (satisfied) | 1 (1) | 2 (2) | 3 (3) | 2 (2) | 2 (2) | 3 (3) | 2 (2) | 3 (3) |
| requirement source paths valid† | 2/2 | 2/2 | 3/3 | 2/2 | 2/2 | 3/3 | 2/2 | 3/3 |
| part provenance paths valid† | 5/6 | 16/16 | 17/18 | 9/9 | 17/17 | 13/14 | 20/20 | 14/14 |
| attributes with a source line | **4/43** | **4/32** | 55/55 | 25/25 | 37/37 | 55/55 | 41/41 | 52/52 |
| quoted source strings found verbatim in KB | – | – | 58/58 | 25/26 | 37/37 | 61/61 | 42/42 | 51/54* |
| unit conversions recomputed: wrong | 0/1 | 0/10 | 0/47 | 0/7 | 0/28 | 0/26 | 0/39 | 0/21 |
| fabricated numbers / excluded mentions | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| TBDs | 1 | 7 | 2 | 3 | 1 | 4 | 3 | 3 |
| docmem calls / `next-fact` | 15 / 0 | 15 / 1 | 14 / 1 (targeted) | 12 / 0 | 11 / 0 | 15 / 0 | 13 / 0 | 22 / 13 (targeted) |
| structural review sent it back | – | – | no | no | yes (1 issue) | no | yes (1 issue) | no |
| wall time / cost (list price) | 3.7 min / $0.03 | 4.1 / $0.04 | 6.2 / $0.13 | 4.4 / $0.05 | 4.8 / $0.07 | 6.2 / $0.13 | 6.4 / $0.32 | 8.2 / $0.06 |

\* The 3 misses are parser artefacts: the quotes contain an inch mark (`21\"`). The B1 U-boat miss is a
table row paraphrased as "Speed: 30 kn / 40 kn / 44 kn".

† Rescored on 2026-12-06 after a scorer fix (see Corrections at the end). A and B1 Apollo were not rescored.
Provenance-path misses are almost all the model dropping the year in a doc title ("German submarine U-47 ›
Design" instead of "German submarine U-47 (1938) › Design") on `Provenance:` lines. The per-attribute
`Source:` lines keep it.

## What the traces showed (loop v1, runs A)
1. **The tool output cap silently dropped evidence.** `run_docmem` output was cut at 8000 chars. Haiku reads
   5–9 handles per call, so 14 of 16 `read` calls were truncated, and only 40 of 68 requested handles were
   even partly shown. The model said "several reads were truncated" and re-read a few, but it marked
   values "not in the verified passages" (TBD) that were in the cut text. Example: A U-boat has 7 TBDs; B1
   has 3.
2. **Stale docmem session state.** `find` and `read` used the KB's `default` session, so passages read by
   *earlier runs* showed up as "(already read)". Haiku's reasoning in B3 (whose session name was reused by
   the aborted first attempt) treats that flag as "a rule against re-reading" and works around it.
3. **Why `next-fact` was (almost) never called.** It was a sequential miner in title order with no query,
   so it couldn't fetch the fact the builder needed. The first U-boat call returned 3 trivial facts about
   the 8.8 cm gun (sections 2/84). The v1 prompt only mentions it as an alternative way to verify. A
   builder that needs specific specs, with quotes and line numbers for provenance, gets them faster from
   `find` → `read`.
   With `--section` targeting (v2), it gets used when reads are short or discouraged (B1 Apollo: 1 call,
   8 Saturn V spec facts; B3 U-boat: 13 targeted calls). With complete reads, Haiku mostly prefers reading.
4. **Nothing asked for hierarchy, reuse or per-attribute provenance.** The prompt asked for provenance per
   *part* only. "Share common subsystems across variants" was a single line and nothing enforced it, so A
   U-boat left `TypeVIIBVariant` and `PressureHullVIIC41` as orphan part defs.
5. **The verify step only ran `cargo test`.** `rsysdsl check` (strict audit + lint, with `fix:` hints) and
   its trace never ran inside the loop.
6. **Output-limit stop ended runs with no model** (found in B2/B3 with summarized thinking). Haiku 5.5
   drafted the whole ~20 kB `lib.rs` *in its reasoning*, hit `max_tokens=32768` and returned no tool call
   (`h55b3fail_uboat`). Or the `write_and_test_model` input was cut (B2 U-boat, 1 of its 3 failed writes).
   The loop treated "no tool call" as done and stopped.
7. **Thinking is invisible by default.** Haiku 5.5 returns empty thinking blocks unless
   `thinking.display = "summarized"` is requested.

## Loop v2 changes (`tools/modeling_agent_loop.py`, `--loop-version 2` is the default; `1` reproduces run A)
- `transcript.jsonl` is always written. `--trace-thinking` requests summarized reasoning.
- Tool output cap of 24 000 chars (`DOCMEM_TOOL_OUTPUT_CHARS`), plus an explicit
  `[TRUNCATED … Not shown in full: H12 H14 …]` notice naming the handles to re-read. This removed all
  truncation in B1–B3.
- A fresh docmem `--session <run>-<timestamp>` is injected into `find`/`read`/`trace`/`outline`, so there is
  no cross-run "(already read)".
- After every `cargo test`, the loop also runs `rsysdsl check --format markdown` (traced) and returns both
  results.
- Prompt: research protocol (≤3 handles per read; `next-fact --section <path>` as a targeted extractor) and a
  quality bar:
  - per-attribute `/// Source: <path> (line N): "quote"`;
  - define-once and reuse via abstract parents, with `specializes` and `redefines` only for differences;
  - named instances specialize their class;
  - no orphan defs.
- One structural review before `finish` (orphan part defs, attributes without a source line, rationales
  without a path) sends the model back once. It fired in B2 and B3 Apollo, and both fixed it.
- `max_tokens` stop: partial tool calls are never executed. The model is told to think briefly and put
  the code directly into the tool call. B3 U-boat was rerun with `--max-tokens 64000`.
- docmem `next-fact --section PATH_PREFIX` (repeatable) mines and returns only facts from matching
  sections.
- `DOCMEM_TOOL_TIMEOUT` (from the Gemma run) still applies.

## Remaining weaknesses (v2) and recommendations
1. **Instance attributes are declared per instance, not on the class and redefined.**
   - What happens: U47 and U96 each declare displacement, length, beam and speeds as new attributes. Only
     3 `redefines` in B2 U-boat.
   - Recommendation: declare them on `TypeViiClass` (TBD or class value) and redefine per boat. Add a
     review check that flags the same attribute name in two sibling specializations without `redefines`.
2. **Multiplicity is an attribute, not a usage.**
   - What happens: `S1cStage` has one `f1_engine: F1Engine` usage plus `f1_engine_count = 5`.
   - Recommendation: have the MINI_SKILL show how rsysdsl expresses multiplicity, and let the review flag
     `*_count` next to a single usage.
3. **Requirements are few** (1–3, all satisfied, all cited).
   - Recommendation: if more coverage is wanted, ask for a requirement per stated limit (snorkel speed,
     diving depth/time, DPS throttle range, SPS delta-v) and add a review check of at least one
     requirement per subsystem with a stated limit.
4. **Provenance paths drop parenthesised title parts on `Provenance:` lines.**
   - Recommendation: have the review compare every path against `docmem` section paths. The loop could
     fetch the list once with `outline`.
5. **Cost spikes once the context passes 100k tokens.**
   - What happens: B3 Apollo cost $0.32 vs $0.07 for B2, because the prompts entered the >100k price tier.
   - Recommendation: use prompt caching for the system prompt and older tool results, or drop old `read`
     outputs from the history once a write passes.
6. **`next-fact` is optional for a strong model.**
   - Keep it for small or local models and for pre-mining.
   - For Haiku, either pre-mine the scope once with targeted `--section` calls and pass a compact digest,
     or leave it as a targeted tool, as in v2.
7. **Variance is moderate.**
   - B2 and B3 are the same configuration, but Apollo parts were 19 vs 23 and U-boat failed writes were 3
     vs 0.
   - Run three seeds per configuration before drawing fine-grained conclusions.
8. **docmem trace records still lack `"tool": "docmem"`**, carried over from the earlier evaluation.

## Compared with earlier runs
- **f133a6d** (API Haiku, loop v1, same KBs) matches run A: valid, flat, few sources per attribute.
- **04067ba** (Haiku builder + Gemma docmem, subset) had the same flat shape: 10 parts, 0 abstract.
- **Local-Haiku baseline** had the best v1 hierarchy (22 parts, 3 abstract, 28 redefines) but no
  boat/mission instances.

Loop v2 is the first configuration that, at the same time:
- models the instances;
- reuses shared definitions;
- cites every attribute verbatim.

## Runs C: override lint + worked example (2026-12-06)
Change under test (rsysdsl, same branch). Nothing else changed: same loop v2, same goals, same KBs as B2/B3.
- `rsysdsl lint` has two new warnings. The scaffold test requires zero warnings, so both block `cargo test` in the loop.
  - `renamed_inherited_attribute`: a new attribute whose name contains an inherited attribute's name (same
    unit), with only the part's own name or ancestor names added. Example: `TorpedoG7a.torpedoLength` vs
    inherited `length`. The suggested fix is `redefines = "length"`.
  - `repeated_sibling_attribute`: the same attribute (name and unit) is declared separately in two or more
    child branches of a common ancestor that does not declare it. The suggested fix is to declare it once on
    the ancestor and redefine it per child.
- rsysdsl's MINI_SKILL adds an "Override, never copy" paragraph with a worked example (see Corrections:
  this text never reached the loop's prompt in runs C). Abstract
  `TypeViiBoat` declares `surface_displacement` as TBD ("varies by boat"), and `U96` uses
  `redefines = "surfaceDisplacement", default = 769000.0`. It also fixes the existing example to camelCase
  `redefines` and adds a row for each new code to the fix table.

Duplicate and override counts, from the new lint run over each final model:

| run | check | renamed copies | repeated sibling attrs | redefines | specializations | abstract | cost | writes (failed) |
|---|---|---|---|---|---|---|---|---|
| B1 Apollo | PASS | 0 | 1 | 18 | 8 | 3 | $0.130 | 2 (1) |
| B2 Apollo | PASS | 0 | 0 | 0 | 2 | 1 | $0.065 | 2 (0) |
| B3 Apollo | PASS | 0 | 0 | 5 | 4 | 2 | $0.318 | 3 (1) |
| **C1 Apollo** | PASS | 0 | 0 | 16 | 8 | 3 | $0.066 | 2 (1) |
| **C2 Apollo** | PASS | 0 | 0 | 0 | 2 | 1 | $0.208 | 4 (3) |
| B1 U-boat | PASS | 0 | 0 | 2 | 3 | 2 | $0.050 | 2 (1) |
| B2 U-boat | PASS | 1 | 16 | 3 | 6 | 2 | $0.130 | 4 (3) |
| B3 U-boat | PASS | 0 | 8 | 2 | 4 | 3 | $0.059 | 1 (0) |
| **C1 U-boat** | PASS | 0 | 0 | 26 | 7 | 2 | $0.116 | 2 (1) |
| **C2 U-boat** | PASS | 0 | 0 | 30 | 6 | 2 | $0.273 | 4 (2) |

Other quality measures did not get worse:
- Quotes: C1 43/0 and 49/1, C2 31/0 and 50/1 (checked/not in KB). The C2 U-boat miss is a paraphrase,
  "The gun weighed 776 kg".
- Unit conversions: 0 wrong in all four runs.
- Excluded topics: 0 hits.
- Instances modelled in every run: U47/U96, and Apollo 11/13 mission parts.
- Requirement paths: all valid (rescored, see Corrections).
- Provenance paths (rescored): Apollo 15/17 and 14/15 valid; U-boat 13/16 and 14/15. The misses are
  paths with notes or two sections in them, e.g. `Type VII submarine › Design / Armament`.

What the traces show:
- The lint did its job inside the loop. In C1 U-boat the first write failed with
  `repeated_sibling_attribute` on `TypeViiBoat` (13 attributes repeated on U47/U96). Haiku moved them to
  the abstract class as TBD and redefined them per boat, which is the example's pattern. In C2 Apollo a
  write failed on one attribute repeated across the mission parts, and the next write fixed it.
- U-boat is where duplication was a problem (B2: 17 duplicate names, B3: 8). Both C runs have 0, and
  redefines rose from 2–3 to 26–30. Boat-varying values now sit on `U47`/`U96` as overrides of the
  class's TBDs.
- Apollo had little duplication to begin with. C2 Apollo is flat (0 redefines, like B2), but it is not
  duplicated either. The lint stops copies; it does not force abstraction when the parts share no
  attributes.
- Cost is in the same range as B (C mean $0.166, B2/B3 mean $0.143). C2 spent more because its context
  passed 100k tokens (the higher price tier) after 3 failed writes, 1 of them from the new lint.

Verdict: better on the target issue. Duplicate attributes went from 25 across the six B runs to 0 across
the four C runs. U-boat overrides went up roughly 10×. Pass rate (4/4) and source quality held. Still open
(see the list above): multiplicity modelled as `*_count`, and few requirements.


## Corrections (2026-12-06)

Two claims above were wrong. Both were found while building loop v3.

1. **The rsysdsl MINI_SKILL never reached the loop's prompt.** `modeling_agent_loop.py` (loop v1 and v2)
   puts docmem's own `MINI_SKILL.md` in the system prompt, not rsysdsl's. So the "Override, never copy"
   example was not seen in runs C. The C gains (0 duplicates, 26-30 U-boat redefines) came from the two
   lint warnings alone, through the failed `cargo test` messages. Loop v3 now includes rsysdsl's
   MINI_SKILL.
2. **The "(1940)" provenance problem was a scorer bug.** `harness/quality.py` cut each path at the first
   " (", which also removed a title's own parentheses, such as "German submarine U-96 (1940)". The models
   wrote those paths correctly. The scorer now cuts only at " (line". Rescored, B2/B3 U-boat provenance is
   13/14 and 14/14 (was 8/14 and 9/14), and every requirement path in B and C is valid.

## Runs D: architecture first, loop v3 (2026-12-06)

What changed (rsysdsl + docmem, branch `claude/modeling-architecture-first`):

1. **One file per package.** `rsysdsl new --split` scaffolds `types.rs`, `requirements.rs`,
   `subsystems.rs`, `context.rs`, each `include!`d at top level so rustc errors point at the right file.
2. **Library reference.** `.agents/skills/rsysdsl-modeling/references/REFERENCE.md` has short compiled
   examples per topic (skeleton, override, multiplicity, tbd, source, units, requirement, connect,
   instances). The loop gives the model rsysdsl's MINI_SKILL in the prompt and an `rsysdsl_reference`
   tool for one topic at a time.
3. **Compiled skeleton first.** Loop v3 (now the default) has two phases. Skeleton: every part, port,
   interface, connection and requirement shell, with attributes as TBD; values are refused. It must pass
   `cargo test` + `rsysdsl check` before the fill phase starts. Fill: values with sources.
4. **Grounding checks.** `#[sysml::package(require_source)]` makes rustc reject any valued attribute or
   requirement without a `/// Source:` line. New lint `count_attribute_instead_of_multiplicity` flags
   `*_count` attributes and suggests `mult = "n"` with `[T; n]`. At finish the loop checks that quoted
   sources appear in the passages the model actually read. A scaffold test fails on a TBD with no reason.
5. **Patch tool.** `edit_file` replaces one exact snippet in one file, so fixes do not resend the model.
6. **Rubric review.** One self-review at finish: shared structure abstract, limits as requirements,
   values on the right part, counts as multiplicity, TBDs justified.
7. Connections can now name one element of a multiplied part: `from = diesel[0].air_in` (emits
   `diesel.airIn`). D1 U-boat hit this gap.

Results, scored with the fixed harness (`runs_cd_scores.jsonl`):

| run | check | cost | input tokens | failed checks (skeleton / fill) | parts (abstract) | redefines | duplicates | `*_count` | valued attrs | quotes checked / not in KB | TBDs |
|---|---|---|---|---|---|---|---|---|---|---|---|
| C1 Apollo | PASS | $0.066 | 0.37M | 1 full write | 21 (3) | 16 | 0 | 0 | 42 | 43 / 0 | 9 |
| C2 Apollo | PASS | $0.208 | 0.67M | 3 full writes | 19 (1) | 0 | 0 | 2 | 32 | 31 / 0 | 1 |
| **D1 Apollo** | PASS | $0.219 | 0.89M | 4 / 0 | 21 (3) | 12 | 0 | 0 | 37 | 38 / 0 | 10 |
| **D2 Apollo** | PASS | $0.111 | 0.88M | 0 / 2 | 23 (2) | 9 | 0 | 0 | 37 | 43 / 0 | 7 |
| C1 U-boat | PASS | $0.116 | 0.45M | 1 full write | 17 (1) | 26 | 0 | 0 | 50 | 49 / 1 | 17 |
| C2 U-boat | PASS | $0.273 | 0.70M | 2 full writes | 16 (2) | 30 | 0 | 0 | 52 | 50 / 1 | 19 |
| **D1 U-boat** | PASS | $0.436 | 1.36M | 3 / 1 | 16 (2) | 10 | 0 | 0 | 23 | 25 / 0 | 9 |
| **D2 U-boat** | PASS | $0.082 | 0.59M | 0 / 0 | 15 (3) | 12 | 0 | 0 | 25 | 25 / 1* | 13 |

\* The inch-mark parser artefact (`21\"`), not a real miss.

What it shows:
- **Structure errors moved to the cheap phase.** In D1 all 4 Apollo failures and 3 of 4 U-boat failures
  were in the skeleton, where a rewrite costs a small file. D2 U-boat passed both phases first time.
- **Every value is sourced, by construction.** rustc refuses a value without a Source line, and 0 quotes
  were missing from the KB (one artefact). No `*_count` attributes in any D run (C2 Apollo had 2).
- **The rubric review did real modelling work.** In D2 Apollo it introduced an abstract `ApolloMission`
  holding the shared Saturn V/CSM/LM usages and added a throttle-range requirement.
- **Coverage dropped on the U-boat.** D U-boat has about half the sourced facts of C (25 vs 49-50 quotes).
  Fewer redefines (10-12 vs 26-30) follow from this: C mostly redefined per-boat TBDs. Apollo coverage held
  (37-43 vs 31-43). The skeleton phase uses steps and tokens the fill phase then lacks, and Haiku stops
  once the checks pass.
- **Cost is mixed.** D mean $0.212 vs C $0.166, but D1 U-boat ($0.436, 1.36M input tokens) is most of the
  gap; D2 averaged $0.097.

Verdict: architecture first gives sound, fully sourced, earlier-failing models with 0 duplicates and 0
count attributes. The next gap is coverage: add a fill-phase step that walks the KB sections with
`docmem next-fact --section` and asks for each section's facts before finish is allowed.

## Runs E and F: coverage step, then coverage + prompt caching (2026-12-06)

Runs D lost U-boat coverage: Haiku stopped once the checks passed, with about half the sourced facts of
runs C. Two changes on top of loop v3:

- **Coverage step** (`--coverage on`, default). At `finish`, the loop lists every scope section that states
  a number, is not excluded, and that the model never read (`docmem scope sections`). It ranks them by
  goal relevance and shows their text, with exact source paths and line numbers, in up to 6 rounds of about
  14k characters. "Nothing to add" is accepted. Runs E.
- **Prompt caching** (`--cache on`, default). An explicit breakpoint on the system prompt, plus automatic
  caching of the growing conversation. Runs F = coverage + caching.

Sourced facts = quotes checked against the KB (all runs: 0 real misses). Cost at Haiku 5.5 list prices.

| | C1 | C2 | D1 | D2 | E1 | E2 | **F1** | **F2** |
|---|---|---|---|---|---|---|---|---|
| Apollo sourced facts | 43 | 31 | 38 | 43 | 52 | 33 | **67** | **43** |
| U-boat sourced facts | 49 | 50 | 25 | 25 | 41 | 38 | **33** | **44** |
| Apollo cost | $0.07 | $0.21 | $0.22 | $0.11 | $1.75 | $0.99 | $0.40 | $0.45 |
| U-boat cost | $0.12 | $0.27 | $0.44 | $0.08 | $1.05 | $1.08 | $0.13 | $0.14 |
| Apollo / U-boat output tokens | 58k / 59k | 67k / 83k | 65k / 52k | 47k / 46k | 75k / 66k | 57k / 73k | 83k / 60k | 96k / 61k |
| Apollo / U-boat check cycles (failed) | 2(1) / 2(1) | 4(3) / 4(2) | 8(4) / 14(4) | 9(2) / 6(0) | 27(0) / 20(4) | 17(3) / 21(6) | 21(2) / 10(0) | 25(3) / 13(0) |
| Apollo / U-boat redefines | 16 / 26 | 0 / 30 | 12 / 10 | 9 / 12 | 20 / 20 | 0 / 22 | 6 / 17 | 14 / 24 |
| `*_count` attrs, duplicates | 2, 0 | | 0, 0 | | 0, 0 | | 0, 0 | |
| wrong unit conversions | 0 | 0 | 0 | 0 | 1 (10 in = 3.9 m) | 0 | 0 | 0 |

Means per run:

| round | sourced facts | cost | cost per fact | output tokens | output tokens per fact |
|---|---|---|---|---|---|
| C (lint only) | 43.3 | $0.166 | $0.0038 | 67k | 1,550 |
| D (architecture first) | 32.8 | $0.212 | $0.0065 | 53k | 1,620 |
| E (+ coverage) | 41.0 | $1.219 | $0.0297 | 68k | 1,650 |
| **F (+ coverage + caching)** | **46.8** | **$0.279** | **$0.0060** | 75k | **1,610** |

What it shows:
- **Coverage brings the facts back.** U-boat went from 25 (D) to 33-44 (E/F), about 80% of C. Apollo F1
  is the richest model of any run (67 sourced facts, 3 requirements).
- **Without caching, coverage is too expensive.** Each coverage round resends a context above 100k tokens
  at the higher price tier: E cost 6x D. Caching cut the same work by 4.4x (F vs E). F reads 90-96% of
  its input from cache.
- **Soundness holds.** F: all checks pass, 0 duplicates, 0 `*_count`, 0 quote misses, 0 wrong conversions.
- **Output tokens per fact are flat across all rounds (about 1,600).** The changes change what the
  model writes, not how efficiently it writes it.
- **More cycles, but cheap ones.** F runs 10-25 check cycles, almost all small `edit_file` patches that
  pass first time (U-boat F: 0 failed).
- Apollo coverage is still partial: after 6 rounds, 62-85 of 164 numeric sections remain unread. The
  U-boat scope (70 sections) is fully covered in 4-5 rounds.

Verdict: loop v3 + coverage + caching (runs F) is the best configuration so far. It beats C on facts
(46.8 vs 43.3 mean), with stricter structure and zero grounding errors, at about 1.6x C's cost per fact.
U-boat is still below C (38.5 vs 49.5 mean). Two runs per configuration is a small sample: treat
differences of a few facts as noise.
