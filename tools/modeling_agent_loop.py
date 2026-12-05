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


def _build_system_prompt(kb: Path, scope: str, goal: str, exclude_note: str) -> str:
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
        f"{excl}\n\n"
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

        messages.append({"role": "assistant", "content": blocks})
        if not tool_uses:
            print("[agent] Model returned text without tool calls; stopping.", flush=True)
            break

        tool_results = []
        for b in tool_uses:
            done, result = exec_tool(b["name"], b.get("input") or {})
            if done:
                return
            tool_results.append({"type": "tool_result", "tool_use_id": b["id"], "content": result})
        messages.append({"role": "user", "content": tool_results})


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
    ap.add_argument("--dry-run", action="store_true", help="print resolved config and system prompt, then exit")
    a = ap.parse_args(argv)

    a.log_dir.mkdir(parents=True, exist_ok=True)
    docmem_trace = a.log_dir / "docmem_trace.jsonl"
    rsysdsl_trace = a.log_dir / "rsysdsl_trace.jsonl"
    agent_trace = a.log_dir / "agent_trace.jsonl"

    system_prompt = _build_system_prompt(a.kb, a.scope, a.goal, a.exclude_note)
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

    def exec_tool(name: str, fn_args: dict) -> tuple[bool, str]:
        if name == "run_docmem":
            env = dict(os.environ)
            env["DOCMEM_TRACE"] = "3"
            env["DOCMEM_TRACE_LOG"] = str(docmem_trace)
            cmd = [str(docmem_bin)] + [str(x) for x in (fn_args.get("args") or [])]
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
            return False, out[:8000]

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
            return False, f"cargo test rc={proc.returncode}\n" + out[-4000:]

        if name == "finish":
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
