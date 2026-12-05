#!/usr/bin/env python3
"""Closed-loop Big-Brain (`Haiku` / `GPT-6-Luna` / `Gemini`) <-> `docmem` <-> `rsysdsl` modeling agent.

Encodes the exact prompt, scaffold-preservation, scoping, and full-tracing workflow proven
in the Apollo 11/13 and U-boat experiments:
  1. Preserves the full `rsysdsl new` scaffolded `src/lib.rs` (imports, 4-layer macros,
     `build_model()`, `audit_model_with_stdlib`, `lint_model`).
  2. Equips the modeling agent with `run_docmem` (scoped `find --scope`, `outline`,
     multi-handle `read`, `trace`, `note`, `next-fact`) guided by `MINI_SKILL.md`.
  3. Runs `cargo test` (`rustc` + Open-MBEE OMG stdlib audit + strict lint) after every edit
     until `rc=0`, then emits `.sysml` and runs `rsysdsl reconcile` when a KG export is present.
  4. Captures unified full-verbosity traces (`DOCMEM_TRACE=3`, `RSYSDSL_TRACE=3`,
     `rsysdsl/tools/trace_watch.py`, and `agent_trace.jsonl`) in `--log-dir`.

Supports any OpenAI-compatible gateway (corporate `DOCMEM_API_BASE` + `DOCMEM_AUTH=token-cmd`
+ `DOCMEM_CA_BUNDLE`, Google AI Studio `GEMINI_API_KEY`, local Ollama) as well as native
Anthropic API (`--provider anthropic` with `ANTHROPIC_API_KEY`).
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

REPO_ROOT = Path(__file__).resolve().parent.parent
MINI_SKILL_PATH = REPO_ROOT / "MINI_SKILL.md"


def _docmem_bin() -> Path:
    venv = REPO_ROOT / ".venv" / "bin" / "docmem"
    return venv if venv.exists() else Path("docmem")


V2_RULES = (
    "\n\n### Research protocol (loop v2)\n"
    "- `read` at most 3 handles per call; long outputs are cut and the cut handles are listed for you to re-read.\n"
    "- `next-fact` is a *targeted* extractor: after `find` shows a spec-dense section, run "
    "`['next-fact', '--db', '<KB>', '--scope', '<SCOPE>', '--section', '<exact section path from the Source: line>', '--batch', '8']` "
    "to get verified facts (claim, fields, verbatim quote, line). Prefer it for numeric specs; it is cheap.\n"
    "\n### Quality bar (loop v2, checked before `finish`)\n"
    "- **Per-attribute provenance:** every `#[sysml::attr(default = ...)]` has a `///` line directly above it: "
    "`/// Source: <section path exactly as docmem prints it> (line N): \"<short verbatim quote>\"`. Requirement "
    "`rationale` cites the same way and quotes the sentence that states the requirement.\n"
    "- **Hierarchy & reuse:** define each kind of equipment ONCE and reuse it. Put what several variants/instances "
    "share in an `#[sysml::part(abstract)]` parent (with the shared part usages and attributes), then "
    "`#[sysml::specializes(Parent)]` per variant/instance and `#[sysml::attr(redefines = \"camelCaseName\", ...)]` "
    "only for values that differ. Instances named in the goal (e.g. specific boats or missions) are parts that "
    "specialize their class and compose the shared hardware defs; never copy a def per instance.\n"
    "- **No orphans:** every concrete part def is either used as a part usage, specialized, or is the single "
    "top-level context. Variants must specialize their base, not float beside it.\n"
)


def _build_system_prompt(kb: Path, scope: str, goal: str, exclude_note: str, loop_version: int = 1) -> str:
    mini_skill = MINI_SKILL_PATH.read_text(encoding="utf-8") if MINI_SKILL_PATH.exists() else ""
    excl = f"\n- **Hard exclusion:** {exclude_note} (never mention excluded variants, even in comments)." if exclude_note else ""
    return (
        "You are an expert Rust + SysML v2 systems engineer authoring an `rsysdsl` model crate.\n"
        f"You have `run_docmem` to query the knowledge base at `{kb}` (scope: `{scope}`).\n"
        "Follow `MINI_SKILL.md` strictly:\n\n"
        f"{mini_skill}\n\n"
        "### Modeling Rules (MUST follow)\n"
        f"- **Always pass `--db {kb}`** to `run_docmem`, and **`--scope {scope}`** on every `find` call.\n"
        "- **Verify before modeling:** never cite or model a fact you have not read with `[status: ok]` "
        "(via `read H1 H2 ...` or `next-fact --scope`).\n"
        "- **Preserve the scaffold contract:** keep `use sysml_dsl::prelude::*;`, the exact 4 package names, "
        "`pub fn build_model() -> Model`, and `#[cfg(test)] mod tests` (`audit_model_with_stdlib` + `lint_model`) "
        "from the scaffolded `src/lib.rs`.\n"
        "- **Units & counts:** SI units only (`m`, `m/s`, `W`, `s`, `kg`, `Pa`, `N`, `V`, `A`, `Hz`) on `Quantity<f64>` "
        "(convert non-SI units like `kn`, `lb`, `ft`, `PS`, `nmi` to SI and note the original in `///` doc comments). "
        "Dimensionless counts use `#[sysml::attr(default = ..., dimensionless)]` on `f64` with names ending in `_count`.\n"
        "- **No invented numbers:** if a requirement has no numeric threshold in the source, use `tbd_value = \"...\"`.\n"
        "- **Interfaces & reuse:** with 3+ interfaces, declare an `#[sysml::interface(abstract)]` parent and "
        "`#[sysml::specializes(...)]`. Share common subsystems across variants; do NOT duplicate identical port sets "
        "across sibling concrete parts.\n"
        "- **Provenance:** add `/// Provenance: <doc> › <section>` on every part and `#[sysml::rationale(\"Source: ...\")]` "
        "on every requirement."
        f"{excl}"
        f"{V2_RULES if loop_version >= 2 else ''}\n\n"
        f"### Mission Goal\n{goal}\n\n"
        "Loop: research with `run_docmem` -> write & verify with `write_and_test_model` until `cargo test` returns `rc=0` "
        "(0 compiler errors, 0 Open-MBEE audit warnings, 0 lint findings) -> call `finish`."
    )


TOOLS_OPENAI = [
    {
        "type": "function",
        "function": {
            "name": "run_docmem",
            "description": (
                "Run a `docmem` CLI subcommand (e.g. ['find', '--db', '<KB>', '--scope', '<SCOPE>', 'query'], "
                "['outline', '--db', '<KB>', 'H1'], ['read', '--db', '<KB>', 'H1', 'H2'], "
                "['trace', '--db', '<KB>', 'H1'], ['next-fact', '--db', '<KB>', '--scope', '<SCOPE>', '--batch', '3'])."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "args": {"type": "array", "items": {"type": "string"}, "description": "Arguments after `docmem`."}
                },
                "required": ["args"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_and_test_model",
            "description": "Write the complete updated `src/lib.rs` and run `cargo test` (rustc + OMG stdlib audit + strict lint).",
            "parameters": {
                "type": "object",
                "properties": {
                    "rust_code": {"type": "string", "description": "Complete Rust source code for `src/lib.rs`."}
                },
                "required": ["rust_code"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "finish",
            "description": "Call once `cargo test` passes (`rc=0`) to finalize the modeling session.",
            "parameters": {
                "type": "object",
                "properties": {"summary": {"type": "string"}},
                "required": ["summary"],
            },
        },
    },
]

TOOLS_ANTHROPIC = [
    {
        "name": t["function"]["name"],
        "description": t["function"]["description"],
        "input_schema": t["function"]["parameters"],
    }
    for t in TOOLS_OPENAI
]


def _structural_review(lib: str) -> list[str]:
    """Cheap static review of lib.rs: orphan part defs, attributes without a source comment,
    requirements without a quoted rationale. Returns human-readable issues (empty = pass)."""
    lines = lib.splitlines()
    issues: list[str] = []
    parts: dict[str, str] = {}
    for i, line in enumerate(lines):
        m = re.match(r"\s*pub struct (\w+)", line)
        if not m:
            continue
        j, head = i - 1, []
        while j >= 0 and lines[j].strip() and not lines[j].strip().endswith(("{", "}", ";")):
            head.append(lines[j].strip()); j -= 1
        h = " ".join(head)
        if "sysml::part" in h:
            parts[m.group(1)] = h
    used = set(re.findall(r"pub \w+: \[?(\w+)", lib)) | set(re.findall(r"specializes\((\w+)\)", lib))
    orphans = [n for n, h in parts.items() if n not in used and "part(abstract)" not in h]
    if len(orphans) > 1:
        issues.append(f"part defs neither used as a part usage nor specialized (only one top-level context allowed): {', '.join(orphans)}")
    missing = 0
    for i, line in enumerate(lines):
        if re.search(r"sysml::attr\(.*default\s*=", line):
            j = i - 1
            while j >= 0 and lines[j].strip().startswith("#["):
                j -= 1
            if not (j >= 0 and lines[j].strip().startswith("///") and ("Source" in lines[j] or "\"" in lines[j])):
                missing += 1
    if missing:
        issues.append(f"{missing} attribute(s) with a default value lack a `/// Source: <path> (line N): \"quote\"` line directly above")
    for m in re.finditer(r'rationale\("([^"]*)"\)', lib):
        if "›" not in m.group(1):
            issues.append(f"requirement rationale without a section path: {m.group(1)[:80]}")
    return issues


def _extract_rust(raw: str) -> str:
    m = re.search(r"```rust\s*\n(.*?)```", raw, re.S) or re.search(r"```\s*\n(.*?)```", raw, re.S)
    if m:
        return m.group(1).strip() + "\n"
    txt = re.sub(r"^```(?:rust)?\s*\n", "", raw.strip())
    txt = re.sub(r"\n```\s*$", "", txt)
    return txt.strip() + "\n"


def _run_openai_loop(args, system_prompt: str, user_prompt: str, exec_tool, log_ev) -> None:
    from docmem import llm as docmem_llm

    api_base = args.api_base or os.environ.get("DOCMEM_API_BASE")
    if not api_base and os.environ.get("GEMINI_API_KEY"):
        api_base = "https://generativelanguage.googleapis.com/v1beta/openai/"
    api_key = args.api_key or os.environ.get("DOCMEM_API_KEY") or os.environ.get("GEMINI_API_KEY")
    if not api_base:
        raise SystemExit("modeling_agent_loop: set --api-base or DOCMEM_API_BASE (or use --provider anthropic)")
    client = docmem_llm.openai_client(api_base, api_key, role="llm", auth=os.environ.get("DOCMEM_AUTH"))

    messages: list[dict] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    for step in range(1, args.max_steps + 1):
        print(f"[agent] Step {step}/{args.max_steps}: calling {args.model}...", flush=True)
        t0 = time.perf_counter()
        kwargs: dict = {
            "model": args.model,
            "temperature": 0,
            "max_tokens": args.max_tokens,
            "tools": TOOLS_OPENAI,
            "messages": messages,
        }
        if args.reasoning_effort:
            kwargs["reasoning_effort"] = args.reasoning_effort

        resp = None
        for attempt in range(4):
            try:
                resp = client.chat.completions.create(**kwargs)
                break
            except Exception as exc:
                if "503" in str(exc) or "429" in str(exc):
                    wait = 5 * (attempt + 1)
                    print(f"  [retry] transient {exc}; sleeping {wait}s...", flush=True)
                    time.sleep(wait)
                else:
                    raise
        if resp is None:
            raise SystemExit("modeling_agent_loop: exhausted retries on 429/503")

        dt = round(time.perf_counter() - t0, 2)
        msg = resp.choices[0].message
        tool_calls = msg.tool_calls or []
        usage = {
            "prompt_tokens": resp.usage.prompt_tokens if resp.usage else None,
            "completion_tokens": resp.usage.completion_tokens if resp.usage else None,
        }
        print(f"[agent] Step {step}: {dt}s | tok={usage} | tools={[tc.function.name for tc in tool_calls]}", flush=True)
        log_ev({"step": step, "provider": "openai", "model": args.model, "llm_seconds": dt, "usage": usage, "tools": [tc.function.name for tc in tool_calls]})

        # Preserve full model_dump (including Gemini thought_signature on tool_calls)
        messages.append(msg.model_dump(exclude_none=True))
        if not tool_calls:
            print("[agent] Model returned text without tool calls; stopping.", flush=True)
            break

        for tc in tool_calls:
            fn = tc.function.name
            fn_args = json.loads(tc.function.arguments or "{}")
            done, result = exec_tool(fn, fn_args)
            if done:
                return
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})


def _transcript(args, record: dict) -> None:
    """Full-fidelity trace (prompts, every model response block, every tool result) for offline review."""
    path = getattr(args, "transcript_path", None)
    if path is None:
        return
    with Path(path).open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def _run_anthropic_loop(args, system_prompt: str, user_prompt: str, exec_tool, log_ev) -> None:
    import urllib.request

    api_key = args.api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise SystemExit("modeling_agent_loop: --provider anthropic requires ANTHROPIC_API_KEY or --api-key")
    base = (args.api_base or os.environ.get("ANTHROPIC_BASE_URL") or "https://api.anthropic.com").rstrip("/")
    url = f"{base}/v1/messages"
    messages: list[dict] = [{"role": "user", "content": user_prompt}]
    send_temperature = True

    for step in range(1, args.max_steps + 1):
        print(f"[agent] Step {step}/{args.max_steps}: calling Anthropic {args.model}...", flush=True)
        t0 = time.perf_counter()
        body = {
            "model": args.model,
            "max_tokens": args.max_tokens,
            "temperature": 0,
            "system": system_prompt,
            "tools": TOOLS_ANTHROPIC,
            "messages": messages,
        }
        if not send_temperature:
            body.pop("temperature")
        if getattr(args, "trace_thinking", False):
            # ask adaptive-thinking models to return summarized reasoning so transcript.jsonl shows *why* each call was made
            body.pop("temperature", None)
            body["thinking"] = {"type": "adaptive", "display": "summarized"}
        data = None
        for attempt in range(4):
            req = urllib.request.Request(
                url,
                data=json.dumps(body).encode("utf-8"),
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=300) as r:
                    data = json.load(r)
                break
            except Exception as exc:
                err_body = ""
                if hasattr(exc, "read"):
                    try:
                        err_body = exc.read().decode("utf-8", "replace")
                    except Exception:
                        err_body = ""
                # Newer models (e.g. claude-haiku-5-5) reject `temperature`; drop it and retry once.
                if "temperature" in err_body and "temperature" in body:
                    print("  [retry] model rejects temperature; retrying without it", flush=True)
                    body.pop("temperature")
                    send_temperature = False
                    continue
                if "529" in str(exc) or "503" in str(exc) or "429" in str(exc):
                    wait = 5 * (attempt + 1)
                    print(f"  [retry] transient {exc}; sleeping {wait}s...", flush=True)
                    time.sleep(wait)
                else:
                    if err_body:
                        print(f"  [error] {exc}: {err_body[:500]}", flush=True)
                    raise
        if data is None:
            raise SystemExit("modeling_agent_loop: exhausted retries")

        dt = round(time.perf_counter() - t0, 2)
        blocks = data.get("content") or []
        tool_uses = [b for b in blocks if b.get("type") == "tool_use"]
        usage = data.get("usage") or {}
        print(f"[agent] Step {step}: {dt}s | usage={usage} | tools={[b['name'] for b in tool_uses]}", flush=True)
        log_ev({"step": step, "provider": "anthropic", "model": args.model, "llm_seconds": dt, "usage": usage, "tools": [b["name"] for b in tool_uses]})
        _transcript(args, {"step": step, "kind": "response", "stop_reason": data.get("stop_reason"), "content": blocks, "usage": usage})

        messages.append({"role": "assistant", "content": blocks})
        cut = data.get("stop_reason") == "max_tokens"
        if cut:
            log_ev({"step": step, "event": "max_tokens", "tool_uses": [b["name"] for b in tool_uses]})
            print(f"[agent] Step {step}: hit max_tokens ({args.max_tokens}); asking the model to retry concisely.", flush=True)
            note = (f"Your previous response hit the {args.max_tokens}-token output limit"
                    + (" before any tool call" if not tool_uses else " and the tool call was cut off")
                    + ". Do not draft the code in your reasoning: think briefly, then put the complete `src/lib.rs` "
                      "directly into `write_and_test_model`.")
            if not tool_uses:
                messages.append({"role": "user", "content": note})
                continue
        if not tool_uses:
            print("[agent] Model returned text without tool calls; stopping.", flush=True)
            break

        tool_results = []
        for b in tool_uses:
            if cut:
                # a tool call cut at max_tokens has a partial input: never execute it
                tool_results.append({"type": "tool_result", "tool_use_id": b["id"], "is_error": True, "content": note})
                continue
            done, result = exec_tool(b["name"], b.get("input") or {})
            if done:
                return
            tool_results.append({"type": "tool_result", "tool_use_id": b["id"], "content": result})
        messages.append({"role": "user", "content": tool_results})
        _transcript(args, {"step": step, "kind": "tool_results", "content": tool_results})


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Closed-loop docmem <-> rsysdsl modeling agent with full tracing.")
    ap.add_argument("--kb", type=Path, required=True, help="path to docmem KB directory")
    ap.add_argument("--scope", required=True, help="named docmem scope (`docmem scope save`)")
    ap.add_argument("--crate-dir", type=Path, required=True, help="target rsysdsl crate directory (scaffolded if absent)")
    ap.add_argument("--crate-name", required=True, help="snake_case crate name for `rsysdsl new`")
    ap.add_argument("--rsysdsl-repo", type=Path, default=Path("/home/antigravity/yoavbendor/rsysdsl"), help="path to rsysdsl repository")
    ap.add_argument("--goal", required=True, help="modeling goal statement")
    ap.add_argument("--exclude-note", default="", help="optional hard exclusion instruction (e.g. 'Exclude Type IX / Apollo 12')")
    ap.add_argument("--seed-facts", type=Path, default=None, help="optional JSON file of pre-mined verified facts (`mined_state.json` or `kg.json`)")
    ap.add_argument("--log-dir", type=Path, required=True, help="directory for docmem_trace.jsonl, rsysdsl_trace.jsonl, agent_trace.jsonl")
    ap.add_argument("--provider", choices=("openai", "anthropic"), default="openai", help="openai (corporate gateway / Gemini / Ollama) or anthropic (native Claude API)")
    ap.add_argument("--api-base", default=None, help="API base URL (defaults to DOCMEM_API_BASE or GEMINI/Anthropic default)")
    ap.add_argument("--api-key", default=None, help="API key (defaults to DOCMEM_API_KEY / GEMINI_API_KEY / ANTHROPIC_API_KEY)")
    ap.add_argument("--model", required=True, help="model ID (e.g. claude-haiku-4-5, gpt-6-luna, gemini-flash-latest)")
    ap.add_argument("--reasoning-effort", default=None, help="optional reasoning_effort (e.g. low, none)")
    ap.add_argument("--max-tokens", type=int, default=32768)
    ap.add_argument("--max-steps", type=int, default=12)
    ap.add_argument("--loop-version", type=int, choices=(1, 2), default=2,
                    help="1 = original loop; 2 = larger tool output + cut-handle notice, per-run docmem session, "
                         "targeted next-fact guidance, quality bar in the prompt, rsysdsl check after cargo test, "
                         "and one structural review before finish")
    ap.add_argument("--trace-thinking", action="store_true",
                    help="Anthropic adaptive-thinking models: request summarized thinking so transcript.jsonl records the reasoning")
    ap.add_argument("--dry-run", action="store_true", help="print resolved config and system prompt, then exit")
    a = ap.parse_args(argv)

    a.log_dir.mkdir(parents=True, exist_ok=True)
    docmem_trace = a.log_dir / "docmem_trace.jsonl"
    rsysdsl_trace = a.log_dir / "rsysdsl_trace.jsonl"
    agent_trace = a.log_dir / "agent_trace.jsonl"

    system_prompt = _build_system_prompt(a.kb, a.scope, a.goal, a.exclude_note, a.loop_version)
    if a.dry_run:
        print(json.dumps({"provider": a.provider, "model": a.model, "kb": str(a.kb), "scope": a.scope, "crate_dir": str(a.crate_dir), "log_dir": str(a.log_dir)}, indent=2))
        print("\n--- SYSTEM PROMPT ---\n" + system_prompt[:1500])
        return

    # 1. Scaffold crate via `rsysdsl new` if it does not exist yet
    rsys_env = dict(os.environ)
    rsys_env["RSYSDSL_TRACE"] = "3"
    rsys_env["RSYSDSL_TRACE_LOG"] = str(rsysdsl_trace)
    if not (a.crate_dir / "Cargo.toml").exists():
        print(f"[setup] Scaffolding {a.crate_name} at {a.crate_dir}...", flush=True)
        subprocess.run(
            ["cargo", "run", "-q", "--bin", "rsysdsl", "--", "new", "--dir", str(a.crate_dir), a.crate_name],
            cwd=str(a.rsysdsl_repo), env=rsys_env, check=True,
        )

    # 2. Start `rsysdsl/tools/trace_watch.py` on <crate_dir>/src
    watcher = None
    watch_script = a.rsysdsl_repo / "tools" / "trace_watch.py"
    if watch_script.exists():
        watcher = subprocess.Popen(
            [sys.executable, str(watch_script), "--log", str(rsysdsl_trace), "--level", "3", str(a.crate_dir / "src")],
            cwd=str(a.rsysdsl_repo), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

    lib_rs = a.crate_dir / "src" / "lib.rs"
    docmem_bin = _docmem_bin()

    def log_ev(ev: dict) -> None:
        with agent_trace.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(ev, ensure_ascii=False) + "\n")

    review_state = {"done": False}
    # unique per invocation: a rerun into the same log dir must not inherit "(already read)" marks
    session_name = f"{a.log_dir.name}-{int(time.time())}"

    def exec_tool(name: str, fn_args: dict) -> tuple[bool, str]:
        if name == "run_docmem":
            env = dict(os.environ)
            env["DOCMEM_TRACE"] = "3"
            env["DOCMEM_TRACE_LOG"] = str(docmem_trace)
            dargs = [str(x) for x in (fn_args.get("args") or [])]
            if a.loop_version >= 2 and dargs and dargs[0] in ("find", "read", "trace", "outline") and "--session" not in dargs:
                # fresh handle/read-tracking session per run: no "(already read)" carry-over from earlier runs
                dargs = [dargs[0], "--session", session_name] + dargs[1:]
            cmd = [str(docmem_bin)] + dargs
            t0 = time.perf_counter()
            limit = float(os.environ.get("DOCMEM_TOOL_TIMEOUT", "120"))
            try:
                proc = subprocess.run(cmd, env=env, text=True, capture_output=True, timeout=limit)
            except subprocess.TimeoutExpired:
                dt = round(time.perf_counter() - t0, 2)
                log_ev({"tool": "run_docmem", "args": fn_args.get("args"), "rc": "timeout", "seconds": dt, "out_chars": 0})
                print(f"  [docmem] {' '.join(cmd[1:])} -> TIMEOUT after {limit:.0f}s", flush=True)
                return False, f"ERROR: docmem command timed out after {limit:.0f}s (no output). Use find/read instead."
            dt = round(time.perf_counter() - t0, 2)
            out = (proc.stdout or "") + ("\nSTDERR:\n" + proc.stderr if proc.stderr else "")
            log_ev({"tool": "run_docmem", "args": fn_args.get("args"), "rc": proc.returncode, "seconds": dt, "out_chars": len(out)})
            print(f"  [docmem] {' '.join(cmd[1:])} -> rc={proc.returncode} ({dt}s)", flush=True)
            cap = 8000 if a.loop_version < 2 else int(os.environ.get("DOCMEM_TOOL_OUTPUT_CHARS", "24000"))
            if len(out) <= cap:
                return False, out
            shown = out[:cap]
            if a.loop_version >= 2:
                wanted = [x for x in dargs if re.fullmatch(r"H\d+", x)]
                full = set(re.findall(r"=== (H\d+) \[", shown[: shown.rfind("=== H")] if "=== H" in shown else ""))
                cut = [h for h in wanted if h not in full]
                shown += (f"\n\n[TRUNCATED at {cap} chars of {len(out)}. Not shown in full: {' '.join(cut) or 'tail of output'}. "
                          "Re-read those handles in a separate call.]")
            return False, shown

        if name == "write_and_test_model":
            code = _extract_rust(fn_args.get("rust_code", ""))
            lib_rs.write_text(code, encoding="utf-8")
            t0 = time.perf_counter()
            proc = subprocess.run(
                ["cargo", "test", "--manifest-path", str(a.crate_dir / "Cargo.toml")],
                cwd=str(a.rsysdsl_repo), env=rsys_env, text=True, capture_output=True, timeout=240,
            )
            dt = round(time.perf_counter() - t0, 2)
            out = (proc.stdout or "") + "\n" + (proc.stderr or "")
            log_ev({"tool": "write_and_test_model", "code_chars": len(code), "rc": proc.returncode, "seconds": dt, "tail": out[-2000:]})
            print(f"  [cargo test] rc={proc.returncode} ({dt}s, {len(code)}c)", flush=True)
            result = f"cargo test rc={proc.returncode}\n" + out[-4000:]
            if a.loop_version >= 2:
                rbin = a.rsysdsl_repo / "target" / "release" / "rsysdsl"
                rcmd = [str(rbin) if rbin.exists() else "rsysdsl", "check", str(a.crate_dir), "--format", "markdown",
                        "--trace-log", str(a.log_dir / "check_trace.jsonl"), "--trace-level", "2"]
                t1 = time.perf_counter()
                chk = subprocess.run(rcmd, env=rsys_env, text=True, capture_output=True, timeout=300)
                log_ev({"tool": "rsysdsl_check", "rc": chk.returncode, "seconds": round(time.perf_counter() - t1, 2),
                        "tail": (chk.stdout + chk.stderr)[-2000:]})
                print(f"  [rsysdsl check] rc={chk.returncode}", flush=True)
                result += f"\n\nrsysdsl check rc={chk.returncode}\n" + (chk.stdout + chk.stderr)[-3000:]
            return False, result

        if name == "finish":
            if a.loop_version >= 2 and not review_state["done"]:
                review_state["done"] = True
                issues = _structural_review(lib_rs.read_text(encoding="utf-8"))
                log_ev({"tool": "structural_review", "issues": issues})
                if issues:
                    print(f"  [review] {len(issues)} issue(s); asking for one revision", flush=True)
                    return False, ("Not finished yet. Structural review found:\n- " + "\n- ".join(issues) +
                                   "\nFix these (keep cargo test and rsysdsl check passing), then call `finish` again.")
            summary = fn_args.get("summary", "")
            log_ev({"event": "finish", "summary": summary})
            print("\n=== MODELING AGENT FINISHED ===\n" + summary, flush=True)
            return True, "ok"

        return False, f"Unknown tool: {name}"

    seed_block = ""
    if a.seed_facts and a.seed_facts.exists():
        seed_block = f"\n\nPre-mined verified facts (`{a.seed_facts.name}`):\n```json\n{a.seed_facts.read_text(encoding='utf-8')[:12000]}\n```"

    user_prompt = (
        f"Current `src/lib.rs` in `{a.crate_dir}`:\n```rust\n{lib_rs.read_text(encoding='utf-8')}\n```"
        f"{seed_block}\n\n"
        "Use `run_docmem` to find & verify any needed facts, update `src/lib.rs` via `write_and_test_model` "
        "until `cargo test` exits with `rc=0`, and then call `finish`."
    )

    try:
        a.transcript_path = a.log_dir / "transcript.jsonl"
        _transcript(a, {"step": 0, "kind": "prompts", "system": system_prompt, "user": user_prompt,
                        "model": a.model, "max_steps": a.max_steps})
        if a.provider == "anthropic":
            _run_anthropic_loop(a, system_prompt, user_prompt, exec_tool, log_ev)
        else:
            _run_openai_loop(a, system_prompt, user_prompt, exec_tool, log_ev)
    finally:
        if watcher is not None:
            watcher.terminate()
            try:
                watcher.wait(timeout=5)
            except subprocess.TimeoutExpired:
                watcher.kill()
        print(f"[logs] docmem={docmem_trace} | rsysdsl={rsysdsl_trace} | agent={agent_trace}", flush=True)


if __name__ == "__main__":
    main()
