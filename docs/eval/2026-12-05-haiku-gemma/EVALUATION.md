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

## Recommendations
1. Use grammar/JSON-schema-constrained output (llama.cpp `response_format`/grammar) for local Gemma.
2. Prefix each window with the leaf section heading and penalise subject == doc title when the section is deeper.
3. Order `next-fact` mining by measurement density (or a spec-section heuristic), not title order.
4. Tag `scope_tag` from excluded-title mentions in the evidence sentence; drop or flag those facts.
5. In `modeling_agent_loop.py`, verify with `rsysdsl check` (traced) instead of bare `cargo test`; default `--rsysdsl-repo` from env/sibling instead of `/home/antigravity/...`.
6. Keep wikitables (render as `key: value` lines) in scan-mediawiki.
7. Nudge agents toward `next-fact` (or seed facts): neither API run used it, even with a working extractor configured.
8. Attribute class-vs-variant: have the agent cite the subclass sentence for per-variant values (both Haiku variants slipped here on U-boat).

Artifacts: see this directory (`baseline_local_haiku/`, `baseline_api_haiku/`, `gemma_*_rescored.json.gz`, `haiku_*_extract_rescored.json.gz`, `harness/`). HANDOVER.md explains how to continue.
