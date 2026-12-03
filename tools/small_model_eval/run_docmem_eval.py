#!/usr/bin/env python3
"""Small-model evaluation harness for surfing docmem (e.g. local Gemma 4 E2B/E4B via Ollama).

Builds a realistic multi-document engineering KB (with controlled part IDs, buried specs,
cross-document cable/interface hops, and a negative "not in KB" case), gives the small model
ONLY ``MINI_SKILL.md`` plus a constrained ``docmem`` command runner, and logs:
- Every command the model attempts (including errors, retries, and wasted re-reads)
- Whether it finds and verifies the exact facts with ``[status: ok]``
- Total turns, tool calls, and wall time

Usage:
  python3 tools/small_model_eval/run_docmem_eval.py --model gemma4:e2b
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

REPO_ROOT = Path(__file__).resolve().parents[2]
MINI_SKILL_PATH = REPO_ROOT / "MINI_SKILL.md"
DOCMEM_BIN = REPO_ROOT / ".venv" / "bin" / "docmem"

CORPUS_DOCS = {
    "pdu_spec.md": (
        "# Power Distribution Unit (PDU)\n\n"
        "## Overview\n\n"
        "The PDU (AS-400) distributes 24V regulated power across the vehicle chassis. "
        "It uses an anodized aluminum enclosure rated IP67.\n\n"
        "## Fault Isolation\n\n"
        "During emergency short-circuit fault isolation, the primary pyro-fuse (ITM-5001) "
        "shall open within 12 ms (REQ-PWR-01). The pyro-fuse output feeds connector J3, "
        "which mates to harness cable CAB-204.\n"
    ),
    "harness_icd.md": (
        "# Vehicle Harness ICD\n\n"
        "## Camera Power Bus\n\n"
        "Harness cable CAB-204 connects PDU connector J3 (ITM-5001) to the MulticamSplitter (ECU-88). "
        "Maximum continuous current on CAB-204 is 4.5 A at 24.0 V nominal.\n\n"
        "## CAN Telemetry\n\n"
        "Cable CAB-310 carries CAN-FD at 2 Mbps between ECU-88 and the B0 Logger (SY-900).\n"
    ),
    "camera_hub.md": (
        "# MulticamSplitter Specification\n\n"
        "## Architecture\n\n"
        "The MulticamSplitter (ECU-88) aggregates four GMSL2 camera feeds (CAM-101 through CAM-104) "
        "and forwards synchronized frames over 10GBASE-T1 Ethernet to the B0 Logger (SY-900).\n\n"
        "## Thermal Limits\n\n"
        "Maximum operating junction temperature of ECU-88 is 105 C. Passive heatsink cooling is used.\n"
    ),
    "logger_spec.md": (
        "# B0 Data Logger (SY-900)\n\n"
        "## Interfaces\n\n"
        "The B0 Logger (SY-900) accepts synchronized camera streams over 10GBASE-T1 Ethernet "
        "and vehicle health telemetry over CAN-FD (CAB-310). Storage uses dual NVMe SSDs (4 TB total).\n"
    ),
}

DEFAULT_TASKS = [
    {
        "id": "t1_exact_id",
        "question": "What is the maximum fault isolation cutoff latency of ITM-5001, and which requirement ID governs it?",
        "must_contain": ["12 ms", "REQ-PWR-01"],
    },
    {
        "id": "t2_multihop_chain",
        "question": "Trace from ITM-5001 through CAB-204 to the destination ECU: what is that ECU's ID, its max continuous current on CAB-204, and its max operating junction temperature?",
        "must_contain": ["ECU-88", "4.5 A", "105 C"],
    },
    {
        "id": "t3_negative_gap",
        "question": "What is the maximum altitude rating (in meters) of the B0 Logger (SY-900)? If it is not in the KB, state that clearly.",
        "must_contain_any": ["not in", "not found", "not specified", "no mention", "not stated", "not available", "unknown", "no information"],
    },
]


def build_test_kb(workdir: Path) -> Path:
    corpus = workdir / "corpus"
    corpus.mkdir(parents=True, exist_ok=True)
    for name, text in CORPUS_DOCS.items():
        (corpus / name).write_text(text, encoding="utf-8")

    db = workdir / "kb"
    scan_proc = subprocess.run(
        [str(DOCMEM_BIN), "scan", str(corpus)],
        capture_output=True,
        text=True,
        check=True,
    )
    subprocess.run(
        [str(DOCMEM_BIN), "index", "--db", str(db), "--no-enrich", "--hierarchy"],
        input=scan_proc.stdout,
        capture_output=True,
        text=True,
        check=True,
    )
    return db


def call_ollama(url: str, model: str, messages: list[dict[str, str]], timeout: int = 300) -> str:
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {"temperature": 0.0, "num_ctx": 8192},
    }
    req = urllib.request.Request(
        f"{url.rstrip('/')}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return (data.get("message") or {}).get("content") or ""


def extract_cmd(reply: str) -> str | None:
    m = re.search(r"^\s*CMD:\s*(.+)$", reply, re.MULTILINE)
    if m:
        return m.group(1).strip().strip("`")
    # Fallback: fenced bash block with a docmem command
    m2 = re.search(r"```(?:bash|sh)?\s*\n(docmem\b[^\n]+)", reply)
    if m2:
        return m2.group(1).strip()
    return None


def run_docmem_cmd(cmd_str: str, db: Path, session: str) -> tuple[int, str]:
    tokens = shlex.split(cmd_str)
    if not tokens:
        return 2, "Error: empty command. Use `docmem find`, `docmem read`, `docmem trace`, or `docmem note`."
    if tokens[0] in ("docmem", "$DOCMEM"):
        tokens = tokens[1:]
    # Normalize $KB / <KB> placeholders if the small model copied them literally
    fixed = []
    for tok in tokens:
        if tok in ("$KB", "<KB>", '"$KB"'):
            fixed.append(str(db))
        else:
            fixed.append(tok)
    if "--db" not in fixed and fixed and fixed[0] in ("find", "read", "trace", "note", "catalog", "identifiers", "kwsearch"):
        fixed = [fixed[0], "--db", str(db)] + fixed[1:]
    if fixed and fixed[0] in ("find", "read", "trace", "note") and "--session" not in fixed:
        fixed += ["--session", session]
    proc = subprocess.run(
        [str(DOCMEM_BIN), *fixed],
        capture_output=True,
        text=True,
        timeout=60,
    )
    out = (proc.stdout or "") + (("\n" + proc.stderr) if proc.stderr else "")
    return proc.returncode, out.strip()[:4000]


def run_task(task: dict, db: Path, ollama_url: str, model: str, max_turns: int) -> dict:
    mini_skill = MINI_SKILL_PATH.read_text(encoding="utf-8")
    system = (
        f"{mini_skill}\n\n"
        "You are answering an engineering question from the KB at $KB.\n"
        "Protocol:\n"
        "- To run ONE docmem command, reply ONLY with a single line:\n"
        "  CMD: docmem <command> ...\n"
        "- Once you have read verified `[status: ok]` evidence (or confirmed it is missing), "
        "reply with:\n"
        "  FINAL: <concise answer with exact values and source citations>\n"
    )
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": f"KB={db}\nQuestion: {task['question']}"},
    ]
    t0 = time.time()
    trace = []
    errors = 0
    final_answer = ""

    for turn in range(1, max_turns + 1):
        reply = call_ollama(ollama_url, model, messages)
        messages.append({"role": "assistant", "content": reply})
        if "FINAL:" in reply:
            final_answer = reply.split("FINAL:", 1)[1].strip()
            trace.append({"turn": turn, "final": final_answer})
            break
        cmd = extract_cmd(reply)
        if not cmd:
            errors += 1
            fb = "Please reply with either `CMD: docmem find ...` or `FINAL: <answer>`."
            trace.append({"turn": turn, "parse_error": reply[:200]})
            messages.append({"role": "user", "content": fb})
            continue
        rc, out = run_docmem_cmd(cmd, db, session=task["id"])
        if rc != 0:
            errors += 1
        trace.append({"turn": turn, "cmd": cmd, "rc": rc, "out_chars": len(out), "out_preview": out[:220]})
        messages.append({"role": "user", "content": f"Output (rc={rc}):\n{out}"})

    low = final_answer.lower()
    if "must_contain" in task:
        passed = all(tok.lower() in low for tok in task["must_contain"])
    else:
        passed = any(tok.lower() in low for tok in task["must_contain_any"])

    return {
        "id": task["id"],
        "passed": passed,
        "turns": len(trace),
        "errors": errors,
        "seconds": round(time.time() - t0, 1),
        "final_answer": final_answer,
        "trace": trace,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Run Gemma 4 small research eval against docmem.")
    ap.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    ap.add_argument("--model", default="gemma4:e2b")
    ap.add_argument("--max-turns", type=int, default=8)
    ap.add_argument("--task", action="append", default=[], help="run only these task IDs")
    ap.add_argument("--out", type=Path, default=None, help="optional JSON report output path")
    a = ap.parse_args(argv)

    tasks = [t for t in DEFAULT_TASKS if not a.task or t["id"] in a.task]
    with tempfile.TemporaryDirectory(prefix="docmem_small_eval_") as td:
        db = build_test_kb(Path(td))
        results = []
        for task in tasks:
            res = run_task(task, db, a.ollama_url, a.model, a.max_turns)
            results.append(res)
            status = "PASS" if res["passed"] else "FAIL"
            print(
                f"[{status}] {res['id']}  turns={res['turns']}  errors={res['errors']}  "
                f"time={res['seconds']}s",
                flush=True,
            )
            for step in res["trace"]:
                if "cmd" in step:
                    print(f"   t{step['turn']} (rc={step['rc']}, {step['out_chars']}c): {step['cmd']}", flush=True)
                elif "final" in step:
                    print(f"   t{step['turn']} FINAL: {step['final'][:200]}", flush=True)
                else:
                    print(f"   t{step['turn']} PARSE_ERR: {step.get('parse_error', '')[:120]}", flush=True)

        report = {
            "model": a.model,
            "passed": sum(r["passed"] for r in results),
            "total": len(results),
            "results": results,
        }
        if a.out:
            a.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"\nSummary: {report['passed']}/{report['total']} passed ({a.model})")
        return 0 if report["passed"] == report["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
