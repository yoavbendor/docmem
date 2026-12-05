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

## API Haiku
Not run: no Anthropic API key in this environment. Network secrets can't be saved for api.anthropic.com, so it has to go in an environment variable (visible to every session/command on that environment). `modeling_agent_loop.py --provider anthropic` dry-runs and fails only on the missing key. Note that inside Claude Code `ANTHROPIC_BASE_URL` points at the session proxy; pass `--api-base https://api.anthropic.com`.

## Recommendations
1. Use grammar/JSON-schema-constrained output (llama.cpp `response_format`/grammar) for local Gemma.
2. Prefix each window with the leaf section heading and penalise subject == doc title when the section is deeper.
3. Order `next-fact` mining by measurement density (or a spec-section heuristic), not title order.
4. Tag `scope_tag` from excluded-title mentions in the evidence sentence; drop or flag those facts.
5. In `modeling_agent_loop.py`, verify with `rsysdsl check` (traced) instead of bare `cargo test`; default `--rsysdsl-repo` from env/sibling instead of `/home/antigravity/...`.
6. Keep wikitables (render as `key: value` lines) in scan-mediawiki.

Artifacts: see this directory (`baseline_local_haiku/`, `gemma_*_rescored.json.gz`, `harness/`). HANDOVER.md explains how to continue.
