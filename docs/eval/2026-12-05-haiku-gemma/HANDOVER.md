# Handover: continue the docmem + rsysdsl evaluation with API Haiku 5.5

**For:** a new Claude Code cloud session that has `ANTHROPIC_API_KEY` set in its environment.
**From:** the 2026-12-05 session that ran local Haiku (Claude Code subagent) + local Gemma 4 E2B. Its results are in `EVALUATION.md` in this directory. Read that first (5 min).

## Goal
Run the same two modeling tasks (Apollo 11/13, Type VII U-boat) with **API Haiku 5.5** (`claude-haiku-5-5`) driving `docmem` + `rsysdsl` through `tools/modeling_agent_loop.py --provider anthropic`. Score the results exactly as the local-Haiku baseline was scored, and report how the API run compares to that baseline.
Optional second part: use API Haiku as the `docmem next-fact` extractor on the same 16 sections that Gemma ran, and compare with Gemma.

## What is already done (don't redo)
- Branch `claude/medium-models-failure-investigation-1ha1lw` in **docmem** (03ceacb) and **rsysdsl** (2970c88) has two fixes:
  - docmem: the fact parser salvages every JSON object (small models emit one `{"facts":[…]}` per fact), and designator numbers ("Apollo 11", "F-1") resolve from the title. Result: +31% verified Gemma facts.
  - rsysdsl: `rsysdsl check` hint for snake_case `redefines` targets (emit camelCase).
- Baseline local-Haiku models, summaries and traces are in `baseline_local_haiku/{apollo,uboat}/`. Both pass `cargo test` + `rsysdsl check` (strict audit + strict lint) and have 0 fabricated numbers.
- Gemma raw and rescored extractions (16 sections) are in `gemma_*_rescored.json.gz`.

## 0. Safety with the key
- Never echo, log or commit `ANTHROPIC_API_KEY`. Check with `test -n "$ANTHROPIC_API_KEY" && echo set`.
- Before committing, check that no trace or summary contains it: `grep -rl "sk-ant" <dir>` must be empty.

## 1. Setup (about 15–20 min on 4 CPUs; the old container is gone)
```bash
cd ~/docmem && git fetch origin claude/medium-models-failure-investigation-1ha1lw && git checkout claude/medium-models-failure-investigation-1ha1lw
cd ~/rsysdsl && git fetch origin claude/medium-models-failure-investigation-1ha1lw && git checkout claude/medium-models-failure-investigation-1ha1lw
# docmem venv (builds nanolance C++ from GitHub; a local file:// clone FAILS: uv can't resolve `main` there)
cd ~/docmem && NANOLANCE_GIT_URL=https://github.com/yoavbendor/nanolance bash tools/work/setup.sh   # run in background
uv pip install --python .venv/bin/python -q pytest && .venv/bin/python -m pytest -q tests   # expect 549+ passed
# rsysdsl CLI (about 3.5 min)
cd ~/rsysdsl && cargo build --release --bin rsysdsl
export PATH=$HOME/rsysdsl/target/release:$PATH
```
Use absolute paths (`/home/user/...` in these containers).

## 2. Build the two KBs (no LLM needed)
```bash
W=/home/user/work; mkdir -p $W; cd ~/docmem; D=.venv/bin/docmem
# Apollo: 15 articles, scope apollo_11_13 (expect 9 docs, 199 sections, scope_leaks=0, find_leaks=0)
.venv/bin/python tools/apollo_benchmark.py --work-dir $W/apollo --build-only
# U-boat: 11 articles, scope type_vii (expect 8 docs, 84 sections)
mkdir -p $W/uboat
$D scan-mediawiki --api https://en.wikipedia.org/w/api.php --title "Type VII submarine" --title "German submarine U-96 (1940)" \
  --title "German submarine U-47 (1938)" --title "U-boat" --title "G7e torpedo" --title "G7a torpedo" \
  --title "8.8 cm SK C/35 naval gun" --title "Submarine snorkel" --title "Type IX submarine" \
  --title "Type XXI submarine" --title "Type II submarine" > $W/uboat/uboat.jsonl
$D index --db $W/uboat/kb --hierarchy --no-enrich < $W/uboat/uboat.jsonl
$D ontology load --db $W/uboat/kb --skos examples/engineering_ontology.ttl && $D classify --db $W/uboat/kb
$D scope --db $W/uboat/kb save type_vii --title "Type VII" --title "U-96" --title "U-47" --title "U-boat" \
  --title "G7e" --title "G7a" --title "8.8 cm SK C/35" --title "snorkel" \
  --exclude-title "Type IX" --exclude-title "Type XXI" --exclude-title "Type II "
```
Wikipedia revisions may have changed since 2026-12-05, so small differences in section counts are expected; note them.

## 3. Run API Haiku via the agent loop
Gotchas found last session:
- **Pass `--api-base https://api.anthropic.com`.** Inside Claude Code, `ANTHROPIC_BASE_URL` points at the session proxy, and the loop uses it when present.
- Pass `--rsysdsl-repo /home/user/rsysdsl`; the default is `/home/antigravity/...`.
- `--max-steps` defaults to 12. The local Haiku runs needed about 25 tool calls, so use `--max-steps 40`.
- The loop's verify step is bare `cargo test`, which runs the audit and lint tests but writes **no** `RSYSDSL_TRACE` events. After the loop ends, run `rsysdsl check` yourself (step 4).
- The system prompt mentions `next-fact`. Without an LLM configured for docmem, `next-fact` falls back to local Gemma, which isn't installed, so those tool calls fail. Either accept that and record how many times it happened, or leave it working (see step 5 for setting `DOCMEM_API_BASE`). Record which option you chose.

```bash
cd ~/docmem; W=/home/user/work
for run in apollo uboat; do mkdir -p $W/runs/api_$run; done
# Apollo (same goal/exclusion as the local-Haiku baseline)
.venv/bin/python tools/modeling_agent_loop.py --provider anthropic --api-base https://api.anthropic.com \
  --model claude-haiku-5-5 --max-steps 40 \
  --kb $W/apollo/kb --scope apollo_11_13 --crate-dir $W/models/api_apollo --crate-name api_apollo \
  --rsysdsl-repo /home/user/rsysdsl --log-dir $W/runs/api_apollo \
  --goal "Model ONLY the Apollo 11 and Apollo 13 missions with their shared hardware: Saturn V (S-IC, S-II, S-IVB stages; F-1 and J-2 engines; Instrument Unit), CSM (command module, service module incl. service propulsion and electrical power / fuel cells / oxygen tanks), Lunar Module (descent stage with descent propulsion system, ascent stage), Apollo Guidance Computer. Include key quantitative attributes from the KB, the main interfaces, and a few requirements actually stated in the sources, with TBD where no number is given. Aim for roughly 10-20 parts." \
  --exclude-note "Exclude Apollo 1, 8, 10, 12, 14, 15, 16, 17." 2>&1 | tee $W/runs/api_apollo/console.log
# U-boat
.venv/bin/python tools/modeling_agent_loop.py --provider anthropic --api-base https://api.anthropic.com \
  --model claude-haiku-5-5 --max-steps 40 \
  --kb $W/uboat/kb --scope type_vii --crate-dir $W/models/api_uboat --crate-name type_vii_uboat \
  --rsysdsl-repo /home/user/rsysdsl --log-dir $W/runs/api_uboat \
  --goal "Model the German Type VII submarine (focus Type VIIC, Type VIIB as a variant where sources distinguish them): pressure hull, diesel-electric propulsion (diesels, electric motors, batteries), snorkel, torpedo armament (tubes, G7a and G7e torpedoes), 8.8 cm SK C/35 deck gun. Include key quantitative attributes from the KB, main interfaces, and requirements actually stated (e.g. snorkel limitations, diving depth), with TBD where no number is given. Note the KB lost the Wikipedia spec table. Aim for roughly 10-20 parts." \
  --exclude-note "Exclude Type II, Type IX, Type XXI, Elektroboot, Walter." 2>&1 | tee $W/runs/api_uboat/console.log
```
If Haiku 5.5 rejects `--max-tokens 32768`, lower it (e.g. `--max-tokens 16000`). Record token usage from `agent_trace.jsonl` (`usage` per step) for a cost estimate.

## 4. Score (same method as the baseline)
For each crate (`api_apollo`, `api_uboat`), with the baseline numbers from `EVALUATION.md` alongside:
1. **Validity:** `rsysdsl check <crate> --format markdown --trace-log $W/runs/api_<run>/check_trace.jsonl --trace-level 2` (PASS/FAIL and the stage reached), plus `cargo test`.
2. **Did the loop finish?** `finish` called, number of steps, and number of `write_and_test_model` calls with rc≠0 (from `agent_trace.jsonl`).
3. **Fabrication audit:** `python3 harness/num_audit.py <crate>/src/lib.rs $W/apollo/apollo.jsonl` (or `$W/uboat/uboat.jsonl`). Every number not in the KB must be a unit conversion whose original is quoted in a doc comment. Spot-check about 10 conversions by hand.
4. **Exclusions:** `grep -n -i -E "apollo (1|8|10|12|14|15|16|17)\b" lib.rs` (Apollo) and `grep -n -i -E "type (ii|ix|xxi)\b|elektroboot|walter"` (U-boat). Both must be empty.
5. **Attribution:** for about 10 attributes, check that the cited section really says it about that part or variant. The baseline slip was class-level figures attributed to the boat U-47.
6. **Size and coverage:** counts of parts, requirements, interfaces and TBDs (`rsysdsl tbd --files <crate>/target/<name>.sysml`). Baseline: Apollo 22 parts / 3 reqs / 9 TBD; U-boat 16 / 3 / 5.
7. **Traces:** count docmem `find`/`read`/`next-fact` calls and failures in `docmem_trace.jsonl`. Note that docmem records lack a `"tool"` field; count `event == "cmd_end"` records.

## 5. Optional: API Haiku as the `next-fact` extractor (compare with Gemma)
docmem's `Chat` is OpenAI-compatible, so try Anthropic's OpenAI-compatible endpoint:
```bash
export DOCMEM_API_BASE=https://api.anthropic.com/v1/ DOCMEM_MODEL=claude-haiku-5-5 DOCMEM_API_KEY="$ANTHROPIC_API_KEY"
cd ~/docmem
.venv/bin/python <this dir>/harness/gemma_extract.py $W/apollo/kb apollo_11_13 <this dir>/harness/apollo_paths.txt $W/apollo/haiku_extract.json
.venv/bin/python <this dir>/harness/gemma_extract.py $W/uboat/kb type_vii <this dir>/harness/uboat_paths.txt $W/uboat/haiku_extract.json
.venv/bin/python <this dir>/harness/rescore.py $W/apollo/haiku_extract.json   # same for uboat
```
(`gemma_extract.py` uses whatever `open_chat()` resolves to, despite its name.) If `docmem/llm.py` refuses the auth mode or the endpoint, check `DOCMEM_AUTH` in `llm.py` before changing code. Compare with Gemma (Apollo 119 verified / 2 rejected / 5 of 72 measurements uncovered; U-boat 133 / 3 / 9 of 85) and do the same 40-fact precision review (Gemma: 33 correct, 3 wrong, 4 trivia). Also look for the three issues the verifier can't catch: subject drift, field mis-pairing, and excluded missions mentioned inside allowed documents.

## 6. Deliver
- Append an "API Haiku 5.5" section to `EVALUATION.md` (or add `EVALUATION_API_HAIKU.md`) with a side-by-side table: local Haiku vs API Haiku vs Gemma.
- Copy the API crates' `lib.rs`, summaries and traces into `baseline_api_haiku/` (key-grep first).
- Commit to `claude/medium-models-failure-investigation-1ha1lw` and push. Don't open a PR unless asked.

## Open items not done last session (pick up only if asked)
Constrained JSON output for local Gemma; section-heading context per window; `next-fact` mining order by spec density; scope_tag from excluded-title mentions; `modeling_agent_loop.py` verifying with `rsysdsl check`; keeping wikitables in `scan-mediawiki`; adding `"tool": "docmem"` to trace records. Full list in `EVALUATION.md` › Recommendations.
