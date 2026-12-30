"""Librarian: an agent that answers a request from the knowledge base, for Claude Haiku or a stronger model outside Claude Code.

    docmem librarian --db ./kb --model claude-haiku-5-5 "Which RF links does unit B have?"

The model runs free: it decides what to look up and when it is done. The code around it is a guard, not a script:
it opens with the system map, supplies the database and the session, runs several lookups of one turn together, never
rewrites the conversation, and sends an answer back once when it has numbers that were never read. A general "check your answer
again" is left out on purpose: in our tests it found nothing more and made the model doubt what it had right.

WHICH ROUTE. For Claude Haiku (and every other Claude) use the Anthropic API: ``--model claude-...`` with ANTHROPIC_API_KEY or
the SDK's other sign-ins, and DOCMEM_API_BASE and DOCMEM_LLM_CMD *not* set, because those win. Any other model: DOCMEM_API_BASE/DOCMEM_MODEL
(an OpenAI-compatible server) or the command in DOCMEM_LLM_CMD. A small local model does better with ``docmem gather``.

HOW IT IS BUILT. `answer` is the loop and knows nothing about providers. `Library` runs the lookups. `Claude` and `Text` are the
two ways to talk to a model; both have ``say``, ``results``, ``turn`` and ``usage``. To add a provider, or to bring in a harness of your
own, write a third such class and choose it in `main`. The guide with the rules to keep: docs/HARNESS.md."""

import argparse
import asyncio
import json
import os
import re
import sys
import time

from . import store, surf, sysmap

# Guards against a run that never ends, not a schedule: Haiku usually needs 3 to 12 turns.
MAX_TURNS = 30          # turns with lookups before the model must answer
RESULT_CHARS = 16000    # one lookup's result
READ_BYTES = 12000      # one opened section or document
MAX_TOKENS = 16000      # per turn; thinking counts toward it
MAX_FLAGGED = 12        # lines with unread numbers named in the check

# The system prompt, the same for every route. It says what a complete answer is and leaves the order of work to the model. In our
# tests such a guide was worth 4-5 points over two lines of instruction. It must not change during a run (see `Claude`).
RULES = """You are the librarian of a technical knowledge base. Another agent will build a system model from your answer and \
will not open the documents. Deliver everything the knowledge base says that it needs, with sources, and say what is \
missing. The first good hit is not the answer.

How to work:
1. The system map comes with the request. Open the cards of every component the request touches (`map`), and use `query` \
for exact multi-hop trees/paths, variant diffs, SI rollups, or unit-aware conflict checks.
2. Decide what is asked: overview, list, value, interface, difference between variants, or everything for a model. \
"Everything" means: identity and variants, parts with counts, values with units, interfaces with addresses and \
frequencies, modes and states, status and known problems, conflicts, gaps.
3. Search for what the cards do not have (`find`), with different words. For a list, open the complete list (table, CSV, \
parts list) and give every entry; for a comparison open the list of each variant.
4. Prefer the authority: a configuration table or parts list over prose, the page of a variant over a general page. Never \
give one variant's value to another.
5. Open the source of each fact that matters (`read`). The map can be wrong or incomplete.
6. Report disagreement: both values, both sources.
7. "Not documented" is an answer, after three searches with different words. Never fill a gap from memory. When two sources \
together answer a point, give it with both sources and say so; that is not a gap.
Ask for several lookups in one turn when they do not depend on each other.

Answer in this form: **Answer** (the facts, grouped by component, each with its source as `file:line` or section), \
**Applies to** (which variant or revision each part holds for), **Conflicts**, **Not found** (and what you searched), \
**Complete?** (yes, no or unknown, and why)."""

# Few tools, each taking a list, so that one turn can do many lookups. Paths, sessions and scopes are not arguments: a model
# copies a placeholder like <KB> literally, so `Library` fills them in.
TEXTS = {"type": "array", "items": {"type": "string"}}
QUERY_OPS = ["schema", "conflicts", "diff", "tree", "paths", "rollup", "datalog"]
TOOLS = [
    {"name": "map", "description": "Cards of the system map: every known fact of a component with its variant and source line. "
     "`words` keeps only the facts with one of these words, also those of its parts; use it when a card is long. With "
     "`list` instead of `components`: one section of the map in full, for questions across many documents.",
     "input_schema": {"type": "object", "properties": {
         "components": {**TEXTS, "description": "component names, as the map spells them"},
         "list": {"type": "string", "enum": list(sysmap.LISTS)},
         "words": {"type": "string", "description": "for example: mass thrust"},
         "page": {"type": "integer", "description": "page of a long list"}}, "additionalProperties": False}},
    {"name": "find", "description": "Search the documents, one search per entry. Each hit has a handle (H1, H2) for `read` and "
     "names its file; the folder often names the variant.",
     "input_schema": {"type": "object", "properties": {"queries": {**TEXTS, "description": "two to six words each"}},
                      "required": ["queries"], "additionalProperties": False}},
    {"name": "read", "description": "The text itself, checked against the source. A target is a handle (H1), a file with a line "
     "(unit_b/cards.csv:5) or a file name (unit_b/cards.csv), which gives the whole document.",
     "input_schema": {"type": "object", "properties": {"targets": TEXTS}, "required": ["targets"], "additionalProperties": False}},
    {"name": "query", "description": "Exact symbolic checks and multi-hop joins over the system map. Pick `op`: 'schema' "
     "(list canonical parts, variants, attributes), 'conflicts' (unit- & bound-aware contradictions), 'diff' (compare two "
     "`variants`), 'tree' (all subparts under `part`), 'paths' (multi-hop connection chains from `part`, optional `to`), "
     "'rollup' (sum SI `attribute` under `part` for `variant`), or 'datalog' (run `datalog`, e.g. "
     "`fact(P, part_of_trans, skid), fact(P, power, V).`).",
     "input_schema": {"type": "object", "properties": {
         "op": {"type": "string", "enum": QUERY_OPS},
         "part": {"type": "string", "description": "component for tree, paths, or rollup"},
         "to": {"type": "string", "description": "optional target component for paths"},
         "attribute": {"type": "string", "description": "attribute name for rollup"},
         "variant": {"type": "string", "description": "variant name for rollup (default: common)"},
         "variants": {**TEXTS, "description": "two variant names for diff"},
         "atoms": {"type": "string", "description": "optional filter substring for schema"},
         "datalog": {"type": "string", "description": "Datalog query for op='datalog'"}},
      "required": ["op"], "additionalProperties": False}},
]

# Sent back at most once, and only when code found a concrete problem. The word KEEP saves writing the whole answer again.
CHECK = """Before this answer is final: these lines have a number that no lookup returned.
{flagged}Open their source, or correct or remove them; a number you worked out yourself may stay if the line says so. Then give the \
complete final answer again, without a word about what you changed. If nothing changes, reply with the single word KEEP."""


class Library:
    """The lookups. Everything they returned is kept, to check the answer against.

    The same for every provider; a new provider should not need changes here."""

    def __init__(self, kb, session: str, scope: str | None = None):
        self.kb, self.session, self.scope = kb, session, scope
        self.seen: list[str] = []
        self.done: dict[str, int] = {}
        self.calls: list[dict] = []
        self._query_begun = False

    def _keep(self, text: str) -> str:
        self.seen.append(text)
        return text

    async def overview(self) -> str:
        from . import sources

        sources.begin_query()
        self._query_begun = True
        self.stale = await sysmap.stale_ids(self.kb)
        return self._keep(sysmap.render(self.kb.root, self.stale))

    async def run(self, name: str, args) -> tuple[str, bool]:
        """(result, is_error). A wrong call is told what is wrong, never raised."""
        from . import sources

        self.calls.append({"tool": name, "args": args})
        problem = _problem(name, args)
        if problem:
            return problem, True
        # A model that is stuck repeats itself. Saying so costs a few tokens; the same result again costs thousands.
        key = json.dumps([name, args], sort_keys=True)
        if key in self.done:
            return "You already ran this lookup; its result is above. Try other words or another source.", True
        self.done[key] = 1
        try:
            text = await getattr(self, "_" + name)(**args)
        except (ValueError, OSError, KeyError, sources.SourceUnavailable) as e:
            return f"{name} failed: {e}", True
        if len(text) > RESULT_CHARS:  # say that it was cut, or the model takes the part for the whole
            text = text[:RESULT_CHARS] + "\n[cut here; ask for less at a time, or use `words` or `page`]"
        return self._keep(text), False

    async def _map(self, components=(), list="", words="", page=1) -> str:  # noqa: A002  (the tool's argument name)
        if components:
            return "\n\n".join(sysmap.render_card(self.kb.root, c, self.stale, words) for c in components)
        return sysmap.render(self.kb.root, self.stale, list, words, page)

    async def _find(self, queries) -> str:
        return "\n\n".join([surf.format_find(await surf.find(self.kb, q, session=self.session, scope=self.scope, no_learn=True),
                                             self.kb.root) for q in queries])

    async def _read(self, targets) -> str:
        from . import sources

        if not self._query_begun:
            sources.begin_query()
            self._query_begun = True
        return "\n\n".join([surf.format_read(await surf.read_target(self.kb, t, session=self.session, max_bytes=READ_BYTES,
                                                                    no_learn=True), self.kb.root) for t in targets])

    async def _query(self, op: str, part: str = "", to: str = "", attribute: str = "", variant: str = "common",
                     variants=(), atoms: str = "", datalog: str = "") -> str:
        from . import query as qmod

        fb = qmod.load_kb(self.kb.root, scope=self.scope)
        if op == "schema":
            return qmod.format_schema(qmod.describe_schema(fb, atoms))
        if op == "conflicts":
            res = qmod.verify_result_sources(qmod.run_query(fb, "attr_conflict(Part, Attr, Variant, Id1, Val1, Id2, Val2)."))
            return qmod._format_table(res)
        if op == "diff":
            return qmod.format_diff(qmod.diff_variants(fb, variants[0], variants[1]))
        if op == "tree":
            return qmod.format_tree(qmod.trace_tree(fb, part))
        if op == "paths":
            return qmod.format_paths(qmod.trace_paths(fb, part, to))
        if op == "rollup":
            return qmod.format_rollup(qmod.compute_rollup(fb, part, attribute, variant or "common"))
        res = qmod.verify_result_sources(qmod.run_query(fb, datalog))
        return qmod._format_table(res)


def _problem(name: str, args) -> str | None:
    """What is wrong with a call, in words the model can act on."""
    tool = next((t for t in TOOLS if t["name"] == name), None)
    if tool is None:
        return f"There is no tool {name!r}. Tools: {', '.join(t['name'] for t in TOOLS)}."
    props = tool["input_schema"]["properties"]
    if not isinstance(args, dict) or set(args) - set(props):
        return f"{name} takes only: {', '.join(props)}."
    for k, v in args.items():
        kind = props[k]["type"]
        if kind == "array" and not (isinstance(v, list) and v and all(isinstance(x, str) and x.strip() for x in v)):
            return f"{k} must be a list of texts, with at least one."
        if kind == "string" and not isinstance(v, str) or kind == "integer" and (type(v) is not int or v < 1):
            return f"{k} must be a {'text' if kind == 'string' else 'number from 1'}."
        if "enum" in props[k] and v not in props[k]["enum"]:
            return f"{k} must be one of: {', '.join(props[k]['enum'])}."
    if name == "map" and not ({"components", "list"} & set(args)):
        return "map needs `components` or `list`; the overview is already above."
    missing = next((f"{name} needs `{k}`." for k in tool["input_schema"].get("required", []) if k not in args), None)
    if missing:
        return missing
    if name == "query":
        op = args["op"]
        if op in ("tree", "paths", "rollup") and not args.get("part", "").strip():
            return f"query `{op}` needs `part`."
        if op == "rollup" and not args.get("attribute", "").strip():
            return "query `rollup` needs `attribute`."
        if op == "diff" and len(args.get("variants", ())) != 2:
            return "query `diff` needs `variants` with two variant names."
        if op == "datalog" and not args.get("datalog", "").strip():
            return "query `datalog` needs `datalog`."
    return None


class Claude:
    """Claude over the Anthropic API with its own tool calls. This is the route for Haiku.

    The conversation only grows, and `system` and `tools` never change. Two things depend on that:

    - Reasoning. Haiku 5.5 thinks between lookups and returns that as thinking blocks. They must go back unchanged, and one is valid only
      while everything before it is unchanged; after an edit the API can refuse the request.
    - Cost. The prompt cache holds for an unchanged beginning, and a cached token costs a tenth.

    So do not shorten or summarise earlier turns here. Haiku 5.5 has a window of 1M tokens; a question uses a small part of it."""

    def __init__(self, model: str, effort: str = "medium", client=None):
        if client is None:
            import anthropic
            from . import egress
            from . import llm

            base = os.environ.get("ANTHROPIC_BASE_URL") or "https://api.anthropic.com"
            egress.check_url(base.rstrip("/") + "/v1/messages", role="llm", method="POST")
            tls = llm.ca_context()
            client_kw: dict = {"max_retries": 5}
            if tls is not None:
                client_kw["http_client"] = anthropic.DefaultHttpxClient(verify=tls)
            try:
                client = anthropic.Anthropic(**client_kw)
            except anthropic.AuthenticationError as e:
                raise SystemExit(f"docmem librarian: the Anthropic API refused the key or sign-in: {e.message}") from None
            except anthropic.CredentialsError as e:
                raise SystemExit(f"docmem librarian: the Anthropic API refused the key or sign-in: {e}") from None
            except anthropic.APIStatusError as e:
                raise SystemExit(f"docmem librarian: the Anthropic API answered {e.status_code}: {e.message}") from None
            except anthropic.APIConnectionError as e:
                raise SystemExit(f"docmem librarian: no connection to the Anthropic API: {e}") from None
            except anthropic.AnthropicError as e:
                raise SystemExit(f"docmem librarian: the Anthropic API failed: {e}") from None
        self.client, self.model, self.effort = client, model, effort
        self.messages: list[dict] = []
        self.usage = {"turns": 0, "input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0,
                      "cache_creation_input_tokens": 0}

    def say(self, text: str) -> None:
        self.messages.append({"role": "user", "content": text})

    def results(self, results: list[tuple[str, str, bool]], note: str = "") -> None:
        # All results of a turn go in one message, results first and text after: the API requires that order.
        content = [{"type": "tool_result", "tool_use_id": i, "content": text, "is_error": bad} for i, text, bad in results]
        self.messages.append({"role": "user", "content": content + ([{"type": "text", "text": note}] if note else [])})

    def turn(self, answer_now: bool = False) -> tuple[str, list[tuple[str, str, dict]], str]:
        """(text, calls as (id, tool, arguments), why it stopped)."""
        import anthropic

        # Not sent on purpose: temperature, top_p, top_k and a thinking budget. Haiku 5.5 refuses them; `effort` is the control.
        # `tools` is sent also when the model must answer now, with tool_choice "none": leaving it out would change the
        # beginning of the request and lose the cache. MAX_TOKENS covers thinking and text together.
        try:
            r = self.client.messages.create(
                model=self.model, max_tokens=MAX_TOKENS, system=RULES, tools=TOOLS, messages=self.messages,
                tool_choice={"type": "none" if answer_now else "auto"},
                output_config={"effort": self.effort}, cache_control={"type": "ephemeral"})
        except anthropic.AuthenticationError as e:
            raise SystemExit(f"docmem librarian: the Anthropic API refused the key or sign-in: {e.message}") from None
        except anthropic.CredentialsError as e:
            raise SystemExit(f"docmem librarian: the Anthropic API refused the key or sign-in: {e}") from None
        except anthropic.APIStatusError as e:
            raise SystemExit(f"docmem librarian: the Anthropic API answered {e.status_code}: {e.message}") from None
        except anthropic.APIConnectionError as e:
            raise SystemExit(f"docmem librarian: no connection to the Anthropic API: {e}") from None
        self.usage["turns"] += 1
        for k in self.usage.keys() - {"turns"}:
            self.usage[k] += getattr(r.usage, k, None) or 0
        if r.content:  # every block as it came, thinking included, not only the text
            self.messages.append({"role": "assistant", "content": r.content})
        calls = [(b.id, b.name, b.input) for b in r.content if b.type == "tool_use"]
        return "\n".join(b.text for b in r.content if b.type == "text").strip(), calls, r.stop_reason


class Text:
    """Any other chat model: an OpenAI-compatible server or a command (`llm.open_chat`).

    It needs nothing from the model but text, so it works with servers that have no tool calls: the tools are described in words, and a
    turn is JSON or the answer. The price: `llm.Chat` returns only the text, so the model's reasoning is lost after each turn (the
    "notes" in the JSON stand in for it), and the whole conversation is sent again each time.

    For a server with good native tool calls, a class of its own next to this one would be better; see docs/HARNESS.md."""

    def __init__(self, chat, effort: str | None = None):
        self.chat, self.effort, self.log = chat, effort, []
        self.usage = {"turns": 0}
        self.system = (RULES + "\n\nThe lookups:\n" + "\n".join(
            f"- {t['name']} {json.dumps(t['input_schema']['properties'])}: {t['description']}" for t in TOOLS) +
            '\n\nEach reply is one of two things. To look things up, JSON only: {"notes": "what you learned and what is still '
            'missing", "calls": [{"tool": "read", "args": {"targets": ["H1", "H2"]}}]}. You get the results in the next message. '
            "To finish: a line with ANSWER: and then the full answer in Markdown.")

    def say(self, text: str) -> None:
        self.log.append(f"### Message\n{text}")

    def results(self, results: list[tuple[str, str, bool]], note: str = "") -> None:
        self.log += [f"### Result of {i}\n{text}" for i, text, _ in results]
        if note:
            self.say(note)

    def turn(self, answer_now: bool = False) -> tuple[str, list[tuple[str, str, dict]], str]:
        from .llm import parse_json

        ask = "Reply now with ANSWER: and the full answer." if answer_now else "Your next reply: JSON with calls, or ANSWER:"
        try:
            text = self.chat.complete(self.system, "\n\n".join([*self.log, f"### {ask}"]), MAX_TOKENS, reasoning_effort=self.effort)
        except ValueError as e:
            self.usage["turns"] += 1
            return "", [], f"unreadable: {e}"
        self.usage["turns"] += 1
        self.log.append(f"### Your reply\n{text}")
        ans_match = re.search(r"(?m)^ANSWER:[ \t]*(.*)$", text, re.S)
        first_brace = text.find("{")
        if answer_now:
            return (ans_match.group(1).strip() if ans_match else text.strip()), [], "end_turn"
        if ans_match and (first_brace < 0 or ans_match.start() < first_brace):
            return ans_match.group(1).strip(), [], "end_turn"
        if '"calls"' not in text:
            return (ans_match.group(1).strip() if ans_match else text.strip()), [], "end_turn"
        try:
            obj = parse_json(text)
            if not isinstance(obj, dict) or not isinstance(obj.get("calls"), list):
                raise ValueError("JSON reply must have a list in 'calls'")
            calls = obj["calls"]
            if not calls:
                return "", [], "unreadable: empty calls"
            # models often put the arguments next to "tool" instead of in "args"; both are fine
            flat = [
                (c["tool"], c["args"] if "args" in c else {k: v for k, v in c.items() if k not in ("tool", "args")})
                for c in calls
            ]
            return "", [(f"{tool} {json.dumps(args)}", tool, args) for tool, args in flat], "tool_use"
        except (ValueError, KeyError, TypeError) as e:
            return "", [], f"unreadable: {e}"


def unread(answer: str, seen: str) -> list[str]:
    """The lines of the answer with a number that no lookup returned.

    It finds invented numbers, not wrong ones: a number that was read but belongs to another variant passes."""
    have, squeezed = sysmap.number_index(seen)
    seen_low = seen.lower()
    out = []
    for line in answer.splitlines():
        plain = re.sub(r"^\s*(?:[-*]\s*)?(?:\d+[.)]\s+)?|\bH\d+\b", "", line)
        plain = re.sub(r"[:#]L?\d+(?:[-\u2013,]\s*L?\d+)*", "", plain)  # line numbers of a citation
        number = sysmap.check_numbers(plain, seen, have=have, squeezed=squeezed, source_low=seen_low)
        if number:
            out.append(f"{line.strip()[:200]}  ({number})")
    return out


async def answer(kb, model, request: str, session: str = "librarian", scope: str | None = None, check: bool = True,
                 max_turns: int = MAX_TURNS, log=None) -> dict:
    """The loop: the answer, the lookups behind it, and the lines whose numbers were never read.

    ``model`` is a `Claude`, a `Text`, or your own class with the same methods. ``model.turn`` says why the model stopped: "tool_use"
    (run the calls), "end_turn" (the text is the answer), "refusal" (stop), and anything else means the reply is not usable."""
    log = log or (lambda *_: None)
    began = time.monotonic()
    lib = Library(kb, session, scope)
    # Every run began with reading the map anyway, so it comes with the request and saves a turn.
    model.say(f"The system map:\n\n{await lib.overview()}\n\nRequest: {request}")
    draft, final, stopped, spoiled = "", "", "", 0
    for n in range(1, max_turns + 2):  # one turn more than max_turns: the last one is for the answer only
        last = n > max_turns
        text, calls, why = model.turn(answer_now=last)
        if why == "refusal":
            stopped = "the model declined the request"
            break
        if calls and why == "tool_use":
            log(f"turn {n}: " + "; ".join(f"{t} {json.dumps(a, ensure_ascii=False)}" for _, t, a in calls)[:300])
            results = [(i, *await lib.run(t, a)) for i, t, a in calls]
            model.results(results, "No more lookups: answer now." if n == max_turns else "")
            continue
        if why != "end_turn" or not text:  # cut off, empty or unreadable: say so, and never run a call that was cut
            spoiled += 1
            if spoiled > 3 or last:
                stopped = f"no usable reply ({why})"
                break
            note = f"That reply could not be used ({why}). " + ("Be brief: " if why == "max_tokens" else "") + \
                "ask for lookups, or give the full answer."
            if calls:
                model.results([(i, "not run: the reply was cut off", True) for i, _, _ in calls], note)
            else:
                model.say(note)
            continue
        if draft or last:  # this was the reply to CHECK, or the last turn: take it
            final = draft if draft and re.fullmatch(r"\W*KEEP\W*", text) else text
            break
        draft = text
        bad = unread(draft, "\n".join([request, *lib.seen])) if check else []
        if not bad:
            break
        log(f"turn {n}: {len(bad)} lines with numbers that were not read; sent back once")
        model.say(CHECK.format(flagged="".join(f"- {x}\n" for x in bad[:MAX_FLAGGED])))
    final = final or draft
    return {"request": request, "answer": final, "stopped": stopped, "unread": unread(final, "\n".join([request, *lib.seen])),
            "calls": lib.calls, "turns": model.usage["turns"], "usage": model.usage, "seconds": round(time.monotonic() - began, 1)}


def render(res: dict) -> str:
    out = [res["answer"] or "No answer."]
    if res["stopped"]:
        out += ["", f"Stopped early: {res['stopped']}."]
    if res["unread"]:
        out += ["", "**Check these lines** (a number in them was not in anything the librarian read):", *(f"- {x}" for x in res["unread"])]
    return "\n".join(out)


def main(argv=None) -> None:
    from . import llm, sources

    ap = argparse.ArgumentParser(prog="docmem librarian", description=__doc__.split("\n\n")[0],
                                 epilog="A model named claude-... uses the Anthropic API; otherwise the model is "
                                        "DOCMEM_API_BASE/DOCMEM_MODEL or the command in DOCMEM_LLM_CMD.")
    surf.add_db_argument(ap)
    ap.add_argument("request", help="what is asked; a whole paragraph is fine")
    ap.add_argument("--session", default=None, help="session for the search handles (default: a new one)")
    ap.add_argument("--scope", default=None, help="search only documents in a named scope")
    ap.add_argument("--model")
    ap.add_argument("--api-base")
    ap.add_argument("--api-key")
    ap.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"], default="medium", help="how much Claude thinks")
    ap.add_argument("--max-turns", type=int, default=MAX_TURNS)
    ap.add_argument("--no-check", action="store_true", help="take the first answer, also when it has numbers that were never read")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--quiet", action="store_true", help="no progress on standard error")
    a = ap.parse_args(argv)
    store.configure(a.db)
    sources.enable_disk_cache(a.db)
    name = a.model or os.environ.get("DOCMEM_MODEL") or ""
    # Claude goes to the Anthropic API, unless another endpoint is configured: that is taken as a deliberate choice, but said aloud,
    # because DOCMEM_API_BASE is often set for a local model and then catches Haiku too.
    if name.startswith("claude-") and not (a.api_base or os.environ.get("DOCMEM_API_BASE") or llm.command_line()):
        model = Claude(name, a.effort)
    else:
        model = Text(llm.open_chat(a.api_base, a.api_key, a.model))
        if "claude" in name and (a.api_base or os.environ.get("DOCMEM_API_BASE")):
            print(f"docmem librarian: warning: {name} runs over the OpenAI-compatible route, which loses its reasoning between turns. "
                  "For Claude unset DOCMEM_API_BASE and use the Anthropic API (docs/HARNESS.md).", file=sys.stderr)
    log = None if a.quiet else lambda *x: print("docmem librarian:", *x, file=sys.stderr, flush=True)
    res = asyncio.run(answer(store.kb_(), model, a.request, session=a.session or f"lib_{os.getpid()}_{int(time.time())}", scope=a.scope,
                             check=not a.no_check, max_turns=a.max_turns, log=log))
    print(json.dumps(res, ensure_ascii=False, indent=1) if a.json else render(res))
    if not res["answer"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
