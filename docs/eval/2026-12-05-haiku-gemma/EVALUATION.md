# docmem + rsysdsl small/medium-model evaluation: Apollo 11/13 and Type VII U-boat (CPU sandbox)

## Setup
- 4-core CPU, 15 GB RAM, no GPU. docmem @ f274bdd (local Gemma 4 E2B default), rsysdsl @ bc45bae.
- Gemma 4 E2B Q4_K_M (Apache 2.0), llama-cpp-python 0.3.38. A warm loopback server on :8001 is auto-detected by docmem.
- KBs: `apollo_benchmark.py --build-only` (15 articles; scope `apollo_11_13` = 9 docs, 199 sections) and a U-boat KB (11 articles; scope `type_vii` = 8 docs, 84 sections; Type II/IX/XXI as distractors).
- Scope purity: 0 doc leaks and 0 `find --scope` leaks on distractor queries (Apollo 1 query; 4 U-boat queries, 32 hits).

## Haiku (local Claude Code subagent) → rsysdsl
| | Apollo 11/13 | Type VII |
|---|---|---|
| final `cargo test` + `rsysdsl check` (independent re-run) | PASS | PASS |
| strict audit / strict lint | 0/0, clean | 0/0, clean |
| parts / reqs / interfaces | 19+3 abstract / 3 / 1 + 7 TBD channels | 16 (4 abstract) / 3 / 4 + abstract parent |
| TBDs | 9 | 5 |
| wall time | 6.5 min | 6.1 min |
| numbers in model not literally in KB | 94, all unit conversions (originals quoted; ~20 spot-checked correct) | 44, all conversions; correct |
| fabricated numbers | 0 | 0 |
| excluded-variant mentions | 0 | 0 |
| attribution slips | none found | 2 (17.9 kn labelled U-47; generic Type VII 8700 nmi labelled U-47/VIIB) |

Trace findings (DOCMEM_TRACE/RSYSDSL_TRACE=3 + trace_watch):
- Each trace has only ONE `rsysdsl check` (failing). The other "iterations" were plain `cargo test`, which emits no RSYSDSL trace. Agents self-reported ~25 docmem calls; the trace shows 12–14.
- Both runs failed on the same issue: `redefines = "snake_name"` passes the compile-time check but is emitted verbatim → "unresolved reference" with a misleading "check imports" hint. **Fixed the hint** (rsysdsl 2970c88).
- Lint `duplicate_part_shape` forced abstract parents (good, hint was actionable).
- docmem trace records lack `"tool": "docmem"` (rsysdsl/watch records have it).

## Gemma 4 E2B (CPU) → `docmem next-fact` extractor
Throughput: ~7.5 tok/s generate, ~250 tok/s prefill. 1.5–10 min per section, so a full 199-section mine is ~12 h on this CPU. Evaluated on 16 spec-dense sections via the real `_extract_facts_from_section` (harness logs raw output).

**Root-cause failure (fixed, docmem 03ceacb):** Gemma emits one `{"facts":[…]}` per fact or bare objects followed by stray `]}`. `_parse_json_response` kept only the first object. On the S-IC section, 2 facts were kept out of 26 that verify. Across all 16 sections: **192 → 252 verified facts (+31%)**, uncovered measured values 14/157.
Also fixed: name-like fields carrying designators ("Apollo 11", "F-1", "U-96") were rejected as `number_not_in_source` when the passage didn't repeat them. They now resolve against the doc title / section path (values are still strict).

| | Apollo (8 sect.) | U-boat (8 sect.) |
|---|---|---|
| verified (fixed parser) | 119 | 133 |
| verified (original parser) | 93 | 99 |
| rejected | 2 | 3 |
| measured values uncovered | 5/72 | 9/85 |
| Gemma time | 27 min | 31 min |

Precision (40 random facts, manual): 33 correct+useful, 3 wrong/misleading (unit "isp"; +120 t delta stored as absolute displacement; narrative misread), 4 trivia. Verifier-invisible issues:
1. Subject drift: stage specs attributed to the whole "Apollo Lunar Module" (window loses sub-section context).
2. Field mis-pairing when numbers co-occur (`{"mass":"6.4","unit":"psi","pressure":"3000"}`).
3. In-document scope leakage: excluded missions inside allowed docs ("Apollo 15–17 batteries", "238 lb on Apollo 17") come through with scope_tag `common`.

## Data issues (docmem scan-mediawiki)
- Wikitables/infobox spec tables are dropped: "Type VII › Specifications" = 18 bytes; "Rocketdyne F-1 › Design › Specifications" = "Sources:". Gemma hallucinated a fact from the heading; the verifier caught it.
- `{{GS|U-xx}}`-style templates vanish: "except for , , , , and ,".
- `next-fact` mines in title order, so with a slow local model the first hours go to Apollo 11 mission narrative.
- `scope --exclude-title` is substring-based: excluding "Apollo 1" would also drop Apollo 11/13.
- Starter engineering ontology tags U-boat sections as "Functional Safety & ASIL".

## API Haiku 5.5 (`claude-haiku-5-5`, run 2026-12-05 in a fresh cloud container)
Same KBs rebuilt from Wikipedia: Apollo scope `apollo_11_13` = 9 docs / 199 sections, 0 scope/find leaks; U-boat `type_vii` = 8 docs / 84 sections (identical to the baseline). docmem tests: 549 passed. Driver: `tools/modeling_agent_loop.py --provider anthropic --api-base https://api.anthropic.com --model claude-haiku-5-5 --max-steps 40` (default `--max-tokens 32768` was accepted). `DOCMEM_API_BASE` was pointed at Anthropic's OpenAI-compatible endpoint with Haiku 5.5 so `next-fact` would work, but neither run called `next-fact`.

**Code fixes needed to run at all:** Haiku 5.5 rejects `temperature` (HTTP 400 "`temperature` is deprecated for this model"). Both `modeling_agent_loop.py` (Anthropic path) and `docmem/llm.py` (`Chat.complete`) sent `temperature: 0`. Both now drop it after that 400 and remember it; the loop also prints API error bodies. 549 tests still pass.

### Agent loop: local Haiku (baseline) vs API Haiku 5.5
| | Apollo local | Apollo API | U-boat local | U-boat API |
|---|---|---|---|---|
| `cargo test` + `rsysdsl check` (independent re-run) | PASS | PASS (reached lint) | PASS | PASS (reached lint) |
| strict audit / strict lint | clean | clean | clean | clean |
| loop finished (`finish` called) | n/a (subagent) | yes, 9 steps | n/a | yes, 9 steps |
| `write_and_test_model` calls (rc≠0) | — | 3 (2: OMG audit redefinition errors from attributes on abstract parents) | — | 1 (0) |
| parts (abstract) | 22 (3) | 22 (2) | 16 (4) | 10 (0) |
| requirements | 3 | 2 | 3 | 3 |
| interface defs | 1 + 7 TBD channels | 3 + 1 abstract (3 port defs) | 4 + abstract parent | 2 (2 port defs) |
| TBDs | 9 | 3 | 5 | 5 |
| numbers not literally in KB | 94, all conversions | 48, all conversions (all 48 checked) | 44, all conversions | 20, all conversions/derived (all checked) |
| fabricated numbers | 0 | 0 | 0 | 0 |
| excluded-variant mentions | 0 | 0 | 0 | 0 |
| attribution slips | none | none found (~12 checked) | 2 | 2 (see below) |
| docmem calls (trace `cmd_end`) | 12–14 | 12 (4 find, 7 read, 1 note), 0 failed | 12–14 | 16 (7 find, 9 read), 0 failed |
| wall time | 6.5 min | ~5.4 min (247 s LLM + 78 s tools) | 6.1 min | ~3.6 min (120 s LLM + 94 s tools) |
| tokens in / out (thinking) | — | 418k / 67k (34k) | — | 253k / 30k (21k) |
| cost at list price ($0.10 / $0.50 per MTok, prompts ≤100k) | — | ~$0.075 | — | ~$0.040 |

U-boat attribution slips (API): (1) `DieselEngine.rated_power = 2800 bhp` per engine, but the source says "a few of the early Type VIIC" had the 2800 bhp MAN (others 3200 bhp Germaniawerft), and the figure is the boat's installation, not one engine; (2) boat top speed (17 kn) is placed on the `DieselEngine` part. Also the 220-round gun allowance comes from the U-47/U-96 boat articles and is used as a class value (minor). Apollo checks: 50000 ft pericynthion requirement (DPS › Requirements), APS 3500 lbf / 311 isp / 5187 lb, DPS 10125 lbf / 311 s, CSM 54060 lb / 20500 lbf / 314 s / 9200 ft/s, O2 tanks 326 lb, AGC Block II ~2800 ICs, 16-bit word: all correct and attributed to the right part.

Read: API Haiku 5.5 matches the baseline on validity and fabrication (both 0), is faster and smaller. On U-boat it modelled fewer parts (10 vs 16, no abstract parents) and repeated the same kind of class-vs-variant attribution slip. It did not try `next-fact`.

### API Haiku 5.5 as the `next-fact` extractor (same 16 sections as Gemma)
docmem `Chat` via `DOCMEM_API_BASE=https://api.anthropic.com/v1/` (OpenAI-compatible endpoint, Bearer key) works once `temperature` is dropped. Raw + rescored output: `haiku_{apollo,uboat}_extract_rescored.json.gz`.

| | Gemma Apollo | Haiku 5.5 Apollo | Gemma U-boat | Haiku 5.5 U-boat |
|---|---|---|---|---|
| verified (current parser) | 119 | 206 | 133 | 240 |
| rejected | 2 | 1 (quote not found) | 3 | 2 (number not in source) |
| parse errors | — | 0 | — | 0 |
| measured values uncovered | 5/72 | 1/72 | 9/85 | 1/85 |
| time | 27 min | 2.2 min | 31 min | 2.7 min |

Precision (40 random facts, seed 7, manual): 34 correct+useful, 1 misleading (unit "isp" copied verbatim from the source, the same issue Gemma had), 5 trivia (shipyard count, training role, 1943 sailing order, July 1944 gun re-install, minelaying patrol). Gemma: 33 / 3 / 4.
Verifier-invisible issues:
1. Subject drift: rare. Apollo: 5/206 facts have subject = doc title; U-boat 78/240, but those are class-level sections (Type VII › Armament, G7a technical data) where the doc title is the right subject.
2. Field mis-pairing: none found. Multi-number facts use explicit per-field units (`mass`/`unit_mass`, `pressure`/`unit_pressure`).
3. Excluded missions inside allowed docs: still extracted (12 facts mention Apollo 9–17 hardware), but 11 of 12 carry a specific `scope_tag` ("Apollo 15–17", "Apollo 14 onward", "Apollo 12") instead of `common`. One battery spec stayed `common`. So recommendation 4 can key off `scope_tag` for Haiku output.

## Haiku 5.5 as model builder + default local Gemma 4 E2B as docmem's LLM (page subset)
Reading of the request: Haiku 5.5 (API) drives `modeling_agent_loop.py` and writes the rsysdsl model; docmem's LLM (`next-fact` extractor) is the default local Gemma 4 E2B, not the API. rsysdsl itself has no LLM in this loop. For speed the scope was cut to 4 pages per domain:
- `apollo_subset`: Saturn V, Apollo Lunar Module, Apollo command and service module, Apollo 13 (99 sections). No AGC, F-1 or J-2 pages.
- `type_vii_subset`: Type VII submarine, G7e torpedo, Submarine snorkel, 8.8 cm SK C/35 (28 sections). No G7a, U-96 or U-47 pages.
Goals and exclusion notes were unchanged from the full runs.

Setup: llama-cpp-python 0.3.38, `gemma-4-E2B-it-Q4_K_M.gguf` served warm on 127.0.0.1:8001 (`llama_cpp.server --n_ctx 16384 --n_threads 4 --logits_all false`; without `--logits_all false` it tries to allocate 16 GiB). `DOCMEM_API_BASE` unset, so docmem auto-detects the loopback Gemma.

Because a live Gemma `next-fact` call is slow, Gemma first mined the subset's spec sections (4 Apollo, 6 U-boat, the same sections as the Gemma rows above) with `harness/gemma_extract.py`. The verified facts were passed to the loop as `--seed-facts` (U-boat: all 68; Apollo: the 59 quantitative facts, to fit the loop's 12000-char seed cap). `next-fact` stayed available to Haiku on Gemma. The loop now takes `DOCMEM_TOOL_TIMEOUT` (set to 600 s here; default 120 s) and returns a timeout message to the model instead of crashing. A single live `docmem next-fact --scope type_vii_subset --batch 3` on the warm Gemma took **132 s**, over the old 120 s limit.

| | Apollo: local Haiku (full) | Apollo: API Haiku (full) | **Apollo: Haiku + Gemma (subset)** | U-boat: local Haiku (full) | U-boat: API Haiku (full) | **U-boat: Haiku + Gemma (subset)** |
|---|---|---|---|---|---|---|
| Gemma pre-mining | — | — | 97 verified / 1 rejected, 20.5 min | — | — | 68 verified / 2 rejected, 14.5 min |
| `cargo test` + `rsysdsl check` | PASS | PASS | PASS (lint) | PASS | PASS | PASS (lint) |
| loop steps / `write_and_test_model` (rc≠0) | — | 9 / 3 (2) | 11 / 3 (2: compile errors, then OMG audit) | — | 9 / 1 (0) | 9 / 2 (1: audit test) |
| parts / reqs / interface defs | 22 / 3 / 1+7 TBD | 22 / 2 / 3+1 | 10 / 3 / 2 | 16 / 3 / 4 | 10 / 3 / 2 | 10 / 2 / 1 |
| TBDs | 9 | 3 | 2 (AGC cycle time: AGC page not in subset) | 5 | 5 | 6 (incl. G7a range: G7a page not in subset) |
| numbers not literally in KB | 94, conversions | 48, conversions | 40, all conversions (all checked) | 44, conversions | 20, conversions | 25, all conversions (all checked) |
| fabricated numbers / excluded mentions | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| attribution slips | none | none | none found (checked S-IVB 225000 lbf, heat shield 3000 lb, DPS 10–60% throttle) | 2 | 2 | 1–2 (2800 bhp still on one `DieselEngine`, now with 3200 bhp noted as the alternative; saddle-tank "range" is the *added* range) |
| docmem calls | 12–14 | 12 | 16 (9 find, 7 read), 0 `next-fact` | 12–14 | 16 | 16 (9 find, 7 read), 0 `next-fact` |
| Haiku wall time | 6.5 min | ~5.4 min | ~4.0 min (161 s LLM + 79 s tools) | 6.1 min | ~3.6 min | ~3.9 min (137 s LLM + 98 s tools) |
| tokens in / out | — | 418k / 67k | 438k / 44k | — | 253k / 30k | 369k / 35k |
| Haiku cost (list price) | — | ~$0.075 | ~$0.066 | — | ~$0.040 | ~$0.055 |

Findings:
1. Haiku again **never called `next-fact`**, even with a working Gemma behind it. Gemma's only effect is the seed block. About half of the distinct numbers in the models' doc comments also appear in the seed (Apollo 21/47, U-boat 21/42), but Haiku still ran the same `find`/`read` pattern (16 calls) and re-read the sources. The seed did not reduce lookups.
2. Quality matches the full runs: both models pass, 0 fabricated numbers, 0 excluded mentions, and every conversion is correct. The smaller page set shows up as honest TBDs, not invented values.
3. Apollo is smaller (10 parts vs 22) because the subset drops the F-1, J-2 and AGC pages.
4. Cost is dominated by Gemma time on CPU (35 min for 10 sections). The Haiku part is about 4 minutes and under $0.07 per model. A live Gemma `next-fact` (132 s for 3 facts) would not fit the loop's old 120 s timeout.

Artifacts: `baseline_haiku_builder_gemma_docmem/{apollo,uboat}/` (lib.rs, summary, traces, `seed_facts.json`, `gemma_extract.json.gz`, `gemma_paths.txt`), run scripts, `live_next_fact_uboat.txt`.

## Haiku 5.5 end to end (docmem `next-fact` + agent loop), full tracing, loop v2
Full write-up: [`haiku55_end_to_end/FINDINGS.md`](haiku55_end_to_end/FINDINGS.md) (runs, transcripts, scoring scripts `harness/quality.py`, `harness/verify_sources.py`).
- **Loop v1 (run A)** with Haiku 5.5 on both sides passes, but its models are flat. Neither domain has an abstract parent, U-boat has 2 orphan variant parts, there are no boat or mission instances, and only 4 of 43 / 4 of 32 attributes cite a source.
- **Causes found in the traces:**
  - 14 of 16 `read` calls were cut at the loop's 8000-char tool limit, so only 40 of 68 handles were shown.
  - Cross-run "(already read)" state in docmem's default session.
  - `next-fact` could not be targeted (title-order miner).
  - No hierarchy or provenance bar in the prompt, and no `rsysdsl check` in the loop.
  - A `max_tokens` stop (Haiku drafting the whole file in its reasoning) ended runs with no model.
- **Loop v2 (default now; `--loop-version 1` reproduces A) results:** 6/6 runs pass `cargo test` + `rsysdsl check`.
  - 100% of attributes carry a `Source: <path> (line N): "quote"` line, and the quotes are verbatim in the KB.
  - All recomputed unit conversions are correct, with 0 fabricated numbers and 0 excluded mentions.
  - With instance goals, U-47 (⊂ Type VIIB) and U-96 (⊂ Type VIIC) and Apollo 11 / Apollo 13 mission parts specialize abstract classes and reuse the same hardware defs.
  - Cost is $0.05–0.32 and wall time 4–8 min per model.
- **v2 changes:**
  - transcript.jsonl and `--trace-thinking`;
  - 24k tool output cap with a cut-handle notice;
  - a per-run docmem session;
  - `rsysdsl check` after each `cargo test`;
  - the quality bar in the prompt and a one-shot structural review before `finish`;
  - `max_tokens` recovery;
  - docmem `next-fact --section`.
- **Still to do:**
  - Put instance attributes on the class and redefine them per instance; boats currently re-declare them.
  - Use real multiplicity instead of `*_count` attributes.
  - Add more requirements per stated limit.
  - Validate provenance paths in the review.
  - Use prompt caching, since the context goes past 100k tokens.
  - Run several seeds per configuration.


### Follow-up: override lint + worked example (runs C, 2026-12-06)
- rsysdsl lint now warns on `renamed_inherited_attribute` and `repeated_sibling_attribute`. rsysdsl's
  MINI_SKILL also gained a TypeViiBoat → U96 `redefines` example, but (corrected 2026-12-06) the loop did
  not put that file in the prompt, so the gains below come from the lint alone.
- Two more runs per domain (C1, C2), all PASS.
- Duplicate or repeated attributes: 0 in all four C runs, vs 25 across the six B runs (B2 U-boat 17,
  B3 U-boat 8).
- U-boat `redefines`: 26 and 30, vs 2–3 in B.
- Quotes, unit conversions and exclusions are unchanged. Cost is $0.07–0.27 per run.
- Details: `haiku55_end_to_end/FINDINGS.md` § Runs C.

### Follow-up: architecture first, loop v3 (runs D, 2026-12-06)
- One file per package, a compiled skeleton phase before values, rustc-enforced Source lines
  (`require_source`), a multiplicity lint, a library reference tool, an edit tool and a rubric review.
- Four runs, all PASS, 0 duplicates, 0 `*_count` attributes, 0 real quote misses.
- Most structural failures now happen in the skeleton phase. The rubric review added an abstract mission
  base in D2 Apollo.
- U-boat coverage fell to about half of C (25 vs 49-50 sourced facts); Apollo held. Cost $0.08-0.44.
- Details: `haiku55_end_to_end/FINDINGS.md` § Runs D.

### Follow-up: coverage step + prompt caching (runs E, F, 2026-12-06)
- Coverage step: before finish, the loop shows the model every relevant scope section it never read,
  ranked by goal relevance (up to 6 rounds). Prompt caching on the system prompt and conversation.
- F (both on): mean 46.8 sourced facts vs 43.3 (C) and 32.8 (D); U-boat 33-44 vs 25 in D; Apollo up to 67.
  Mean cost $0.28 per run (E without caching: $1.22). Output tokens per fact flat at about 1,600.
- Details: `haiku55_end_to_end/FINDINGS.md` § Runs E and F.

## Recommendations
1. Use grammar/JSON-schema-constrained output (llama.cpp `response_format`/grammar) for local Gemma.
2. Prefix each window with the leaf section heading and penalise subject == doc title when the section is deeper.
3. Order `next-fact` mining by measurement density (or a spec-section heuristic), not title order.
4. Tag `scope_tag` from excluded-title mentions in the evidence sentence; drop or flag those facts.
5. In `modeling_agent_loop.py`, verify with `rsysdsl check` (traced) instead of bare `cargo test`; default `--rsysdsl-repo` from env/sibling instead of `/home/antigravity/...`.
6. Keep wikitables (render as `key: value` lines) in scan-mediawiki.
7. Nudge agents toward `next-fact` (or seed facts): none of the four API runs used it, even with a working extractor (API Haiku or local Gemma) configured. Seeded facts did not reduce `find`/`read` calls either.
8. Attribute class-vs-variant: have the agent cite the subclass sentence for per-variant values (both Haiku variants slipped here on U-boat).

Artifacts: see this directory (`baseline_local_haiku/`, `baseline_api_haiku/`, `gemma_*_rescored.json.gz`, `haiku_*_extract_rescored.json.gz`, `harness/`). HANDOVER.md explains how to continue.
