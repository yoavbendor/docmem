# Haiku outside Claude Code: which harness is enough?

Question: Haiku 5.5 works well as a librarian in Claude Code and worse in a self-made harness. What makes the difference?

Haiku 5.5 at medium effort, the same knowledge bases and questions, a fresh copy of the knowledge base for every run. OreSat: 35 files, 12
questions, with the system map. Apollo: 401 articles, 10 questions, without a map. The score is the share of checklist facts in the
answer, graded by a second model. The questions are in [`../2026-12-22-gather`](../2026-12-22-gather).

| Harness | OreSat | Apollo | contradictions |
|---|---|---|---|
| One shot: search once, then answer (`docmem ask`) | 62% | 61% | 2 + 4 |
| Tool loop, two lines of instruction | 89% | 82% | 5 + 2 |
| Tool loop with `MINI_SKILL.md`, without Claude Code's own prompt | 94% | 86% | 3 + 2 |
| Claude Code with `MINI_SKILL.md` | 94% | 92% | 2 + 3 |
| **`docmem librarian`, Anthropic API, medium effort** (default) | **98%** | **94%** | 5 + 1 |
| **`docmem librarian`, Anthropic API, high effort** | **97%** | **100%** | 3 + 2 |
| `docmem librarian` over the text route (`DOCMEM_LLM_CMD`) | 97% | 98% | 1 + 2 |

Per question over the API: medium 43 s and $0.008 on OreSat, 76 s and $0.007 on Apollo; high 72 s and 116 s, $0.014 and $0.013. No request
failed.

## What we learned

1. **Let it run free, in a loop.** One shot against any loop is the largest gap. Fixed steps (`docmem gather`) reached 86-89%.
2. **Claude Code's own prompt is not the secret.** On OreSat the same loop without it scored the same; on Apollo it was 6 points lower,
   which is within what one run can vary.
3. **The guide is worth 4-5 points**: what counts as complete, prefer the authority, keep variants apart, what the answer must contain.
4. **"Check your answer again" did not help.** In an earlier version it found nothing more (94% against 95%), took 40% longer and doubled the
   contradictions (6 against 3), because Haiku began to doubt what it had right. A check by code with a concrete complaint (this number was
   never read) stays.

## Rules for your own harness

| Do | Why |
|---|---|
| Loop until the model gives an answer; allow about 30 turns | it needs 3 to 12 |
| Send the whole conversation back each turn, unchanged, thinking blocks included | Haiku 5.5 thinks between lookups. Rewriting or dropping earlier turns loses that and the prompt cache |
| Use the Anthropic API, not an OpenAI-compatible bridge | our bridge code (`docmem.llm`) keeps only the text, so the reasoning is lost each turn |
| Set `output_config.effort`; send no `temperature` and no thinking budget | the default is medium; Haiku 5.5 refuses the other two |
| `max_tokens` of 16,000; never run a call from a reply that was cut off | thinking counts toward the limit |
| Few tools that take lists; run all calls of a turn, return all results in one message | fewer turns |
| Fill in paths, sessions and scopes in code | the model copies placeholders |
| Answer a wrong call with what is wrong | it corrects itself in the next turn |
| Put the overview (the map) in the first message | every run starts with it anyway |

## Limits

- One run per question and harness, so differences of a few points are noise. The gap from one shot to a loop is not.
- `docmem librarian` was tuned while looking at OreSat answers. Apollo was not looked at while it was written.
- The text route takes 2.5 to 4.5 minutes per question, because every turn starts a new program and sends everything again.
- After these runs one sentence of the number check changed: a corrected answer no longer opens with remarks about the correction.
