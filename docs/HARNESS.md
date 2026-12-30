# The agent harness: how it works, and how to merge your own

For a person or a coding agent that has a harness of its own (for example for a local OpenAI-compatible server) and wants to
bring it together with this one. The code is [`docmem/librarian.py`](../docmem/librarian.py), and its comments say why each part is there. The
modeling loop in rsysdsl has the same kind of guide: `tools/modeling_loop/HARNESS.md`.

## Which route for which model

| Model | Use | How |
|---|---|---|
| **Claude Haiku 5.5 or any other Claude** | **`docmem librarian` over the Anthropic API** | `--model claude-haiku-5-5`, `ANTHROPIC_API_KEY`, and **`DOCMEM_API_BASE` and `DOCMEM_LLM_CMD` not set** |
| A strong model behind an OpenAI-compatible server | `docmem librarian`, text route | `DOCMEM_API_BASE`, `DOCMEM_MODEL` |
| A small local model (Gemma 4 E2B) | `docmem gather` | it found 65-71% of the facts this way and 21-23% as a free agent |

**The trap:** when `DOCMEM_API_BASE` is set, it wins, also for a model named `claude-...`. The run then takes the text route and prints a warning. To
use both on one machine, unset it for the Claude call:

    env -u DOCMEM_API_BASE -u DOCMEM_LLM_CMD docmem librarian --db "$KB" --model claude-haiku-5-5 "..."

A company gateway is fine for Claude when it speaks the Anthropic Messages API (`/v1/messages`): set `ANTHROPIC_BASE_URL`. If the
network guard is on, the gateway's host must be in its policy with the role `llm`.

## Why the Anthropic API for Haiku

- **It keeps its reasoning.** Haiku 5.5 thinks between lookups. The API returns that as thinking blocks, which must go back unchanged. The
  OpenAI-style client here (`docmem/llm.py`) keeps only the text, so the reasoning is gone after each turn.
- **It is cheap and quick.** Each turn sends the whole conversation again; the prompt cache makes the repeated part cost a tenth.
- **Tool calls are real.** They arrive as structured data with an id, and an error can be marked as one. The text route has to find JSON in prose.
- **Effort can be set** (`output_config.effort`).

The answers themselves were about as good over a text route (97-98% of the facts, against 94-98% over the API at medium effort). That run used a
command (`DOCMEM_LLM_CMD`), not an OpenAI-compatible server, and took 2.5 to 4.5 minutes per question instead of about one. So
the case for the API is mainly time, cost and robustness. [Results](eval/2026-12-22-haiku-harness/RESULTS.md).

## The parts

    answer()    the loop: ask, run the lookups, check, stop. Knows nothing about providers.
    Library     the four lookups (map, find, read, query). Fills in database, session and scope. Remembers what was read.
    Claude      talks to the Anthropic API.
    Text        talks to anything else, through llm.Chat (OpenAI-compatible) or a command.
    unread()    finds numbers in the answer that no lookup returned.

## Merging your harness

Your harness probably has one thing this one lacks: native tool calls over `/v1/chat/completions`. Bring that in as a third class next to
`Claude` and `Text`, and leave `answer()` and `Library` alone. The class needs:

| Member | What it does |
|---|---|
| `say(text)` | adds a user message |
| `results([(id, text, is_error)], note)` | adds the results of **all** calls of the turn, then the note if there is one |
| `turn(answer_now)` | asks the model; returns `(text, [(id, tool, arguments)], why)`. With `answer_now` it must not offer tools |
| `usage` | a dict with at least `turns` |

`why` is one of: `tool_use` (run the calls), `end_turn` (the text is the answer), `max_tokens` (cut off: the calls are not run), `refusal` (stop). Any
other text means "not usable" and is told to the model. Map the server's `finish_reason`: `tool_calls` to `tool_use`, `stop` to `end_turn`,
`length` to `max_tokens`. Arguments that are not valid JSON: return them as they are; `Library.run` answers with what is wrong.

Then choose the class in `main()`. Keep Claude first, so that a `claude-` model never lands on the OpenAI route by accident.

## Keep these when you merge

1. The conversation only grows. Do not shorten, summarise or reorder earlier turns for Claude.
2. `system` and `tools` stay the same for the whole run. A change invalidates the cache and the thinking blocks.
3. For Haiku 5.5 send no `temperature`, `top_p`, `top_k` or `budget_tokens`: the API refuses them. Local servers often do want a
   `temperature`; set it in their own class only.
4. Never run a call from a reply that was cut off: its arguments can be incomplete.
5. A failed lookup is an answer to the model, not an exception.
6. No general "check your answer again". It doubled the contradictions. Only a concrete complaint found by code goes back, once.
7. The limits (30 turns, 16,000 tokens per reply, three unusable replies) are guards against a loop that never ends, not a schedule.

## Test it

    .venv/bin/python -m pytest -q tests/test_librarian.py

The tests need no model. Add the same cases for your class: a normal run, a cut reply, broken arguments, a refusal.
