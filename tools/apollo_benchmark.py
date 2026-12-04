#!/usr/bin/env python3
"""Apollo Program -> model ONLY Apollo 11 & Apollo 13 (with common parts) benchmark.

Simulates a wide corporate knowledge base containing multiple missions/variants
(including distractors Apollo 1, 8, 10, 12, 15, 17) alongside shared spacecraft
hardware, and evaluates:
  1. `docmem scope` purity (0% distractor mission leakage into `apollo_11_13`).
  2. Scoped `docmem find --scope apollo_11_13` isolation against distractor queries.
  3. `docmem next-fact` extraction quality, deterministic quote/number rejection rate,
     latency, and `rsysdsl reconcile` KgExport generation using Gemma 4 (local or
     corporate-hosted) or any OpenAI-compatible API.

Usage:
  # 1. Build the 15-article Apollo Wikipedia KB + scope and verify 0% distractor leakage (no LLM needed):
  python3 tools/apollo_benchmark.py --work-dir /tmp/apollo_bench --build-only

  # 2. Run `docmem next-fact` with local Gemma 4 or your corporate LLM server:
  DOCMEM_API_BASE=https://llm.corp.example/v1 DOCMEM_MODEL=gemma-4-27b \\
      python3 tools/apollo_benchmark.py --work-dir /tmp/apollo_bench --max-calls 15 --batch 3

  # Or with local Ollama/llama.cpp Gemma 4 preset:
  python3 tools/apollo_benchmark.py --work-dir /tmp/apollo_bench --llm gemma-gpu --max-calls 15 --batch 3
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
import time

REPO_ROOT = Path(__file__).resolve().parent.parent

TARGET_MISSIONS = [
    "Apollo 11",
    "Apollo 13",
]

SHARED_HARDWARE = [
    "Saturn V",
    "Apollo command and service module",
    "Apollo Lunar Module",
    "Apollo Guidance Computer",
    "Rocketdyne F-1",
    "Rocketdyne J-2",
    "Descent propulsion system",
]

DISTRACTOR_MISSIONS = [
    "Apollo 1",
    "Apollo 8",
    "Apollo 10",
    "Apollo 12",
    "Apollo 15",
    "Apollo 17",
]

ALL_PAGES = TARGET_MISSIONS + SHARED_HARDWARE + DISTRACTOR_MISSIONS
SCOPE_NAME = "apollo_11_13"


def _docmem_bin() -> str:
    venv_bin = REPO_ROOT / ".venv" / "bin" / "docmem"
    return str(venv_bin) if venv_bin.exists() else "docmem"


def _run(cmd: list[str], *, env: dict[str, str], check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, env=env, text=True, capture_output=True)
    if check and proc.returncode != 0:
        sys.stderr.write(f"Command failed ({proc.returncode}): {' '.join(cmd)}\n")
        if proc.stderr:
            sys.stderr.write(proc.stderr + "\n")
        raise SystemExit(proc.returncode)
    return proc


def build_kb(docmem: str, kb_dir: Path, scan_file: Path, env: dict[str, str], *, rebuild: bool) -> None:
    if (kb_dir / "docmem.json").exists() and not rebuild:
        print(f"[apollo] Reusing existing KB at {kb_dir} (pass --rebuild to re-fetch)")
        return

    kb_dir.mkdir(parents=True, exist_ok=True)
    if not scan_file.exists() or rebuild:
        print(f"[apollo] Scanning {len(ALL_PAGES)} Wikipedia articles via `docmem scan-mediawiki`...")
        cmd = [
            docmem,
            "scan-mediawiki",
            "--api",
            "https://en.wikipedia.org/w/api.php",
        ]
        for title in ALL_PAGES:
            cmd.extend(["--title", title])
        proc = _run(cmd, env=env)
        scan_file.write_text(proc.stdout, encoding="utf-8")

    print(f"[apollo] Indexing {scan_file} into {kb_dir} (with --hierarchy)...")
    with scan_file.open("r", encoding="utf-8") as fh:
        proc = subprocess.run(
            [docmem, "index", "--db", str(kb_dir), "--hierarchy", "--no-enrich"],
            stdin=fh,
            env=env,
            text=True,
            capture_output=True,
        )
        if proc.returncode != 0:
            sys.stderr.write(proc.stderr + "\n")
            raise SystemExit(proc.returncode)

    ttl = REPO_ROOT / "examples" / "engineering_ontology.ttl"
    if ttl.exists():
        print(f"[apollo] Loading starter SKOS ontology from {ttl.name}...")
        _run([docmem, "ontology", "load", "--db", str(kb_dir), "--skos", str(ttl)], env=env)
        _run([docmem, "classify", "--db", str(kb_dir)], env=env)


def build_and_verify_scope(docmem: str, kb_dir: Path, env: dict[str, str]) -> dict:
    cmd = [docmem, "scope", "--db", str(kb_dir), "save", SCOPE_NAME]
    for title in TARGET_MISSIONS + SHARED_HARDWARE:
        cmd.extend(["--title", title])
    for distractor in ("Apollo 12", "Apollo 15", "Apollo 17", "Apollo 8", "Apollo 10"):
        cmd.extend(["--exclude-title", distractor])
    proc = _run(cmd, env=env)
    scope_data = json.loads(proc.stdout)

    # Check scope purity against all distractors (exact title match)
    scope_titles = {d["title"] for d in scope_data.get("documents", [])}
    allowed_uris = {d["uri"] for d in scope_data.get("documents", [])}
    leaked = sorted(scope_titles.intersection(DISTRACTOR_MISSIONS))

    # Also test `docmem find --scope` on a distractor-specific query (Apollo 12 lightning / SCE to AUX)
    find_proc = _run(
        [
            docmem,
            "find",
            "--db",
            str(kb_dir),
            "--scope",
            SCOPE_NAME,
            "--json",
            "Apollo 12 lightning strike SCE to AUX",
        ],
        env=env,
    )
    find_hits = json.loads(find_proc.stdout).get("hits", [])
    find_leaked = [h["uri"] for h in find_hits if h.get("uri") not in allowed_uris]

    print(
        f"[apollo] Scope '{SCOPE_NAME}': {scope_data['document_count']} docs, "
        f"{scope_data['section_count']} sections | "
        f"scope_leaks={len(leaked)} | find_leaks={len(find_leaked)}"
    )
    if leaked or find_leaked:
        print(f"[apollo] WARNING: leaked distractors: scope={leaked}, find={find_leaked}")
    return {"scope": scope_data, "scope_leaks": leaked, "find_leaks": find_leaked}


def run_next_fact_benchmark(
    docmem: str,
    kb_dir: Path,
    env: dict[str, str],
    *,
    llm: str | None,
    api_base: str | None,
    model: str | None,
    batch: int,
    max_calls: int,
    kg_out: Path | None,
    no_think: bool = False,
) -> dict:
    collected: list[dict] = []
    t0 = time.perf_counter()
    last_progress: dict = {}

    for call_idx in range(1, max_calls + 1):
        cmd = [
            docmem,
            "next-fact",
            "--db",
            str(kb_dir),
            "--scope",
            SCOPE_NAME,
            "--batch",
            str(batch),
            "--json",
        ]
        if call_idx == 1:
            cmd.append("--reset")
        if llm:
            cmd.extend(["--llm", llm])
        if api_base:
            cmd.extend(["--api-base", api_base])
        if model:
            cmd.extend(["--model", model])
        if no_think:
            cmd.append("--no-think")

        proc = _run(cmd, env=env)
        res = json.loads(proc.stdout)
        last_progress = res.get("progress") or {}
        collected.extend(res.get("facts") or [])
        print(
            f"[apollo] call {call_idx:02d}: +{len(res.get('facts') or [])} facts | "
            f"sections {last_progress.get('sections_mined', 0)}/{last_progress.get('sections_total', 0)} | "
            f"emitted={last_progress.get('emitted_facts', 0)} | "
            f"rejected={last_progress.get('rejected_facts', 0)}"
        )
        if res.get("done"):
            break

    elapsed = round(time.perf_counter() - t0, 2)
    by_kind = Counter(f.get("kind", "unknown") for f in collected)
    by_scope_tag = Counter(f.get("scope_tag", "common") for f in collected)
    fact_leaks = [
        f["fact_id"]
        for f in collected
        if any(dm in f.get("provenance", {}).get("doc_title", "") for dm in DISTRACTOR_MISSIONS)
    ]

    if kg_out is not None:
        _run(
            [docmem, "next-fact", "--db", str(kb_dir), "--scope", SCOPE_NAME, "--export-kg", str(kg_out)],
            env=env,
        )

    summary = {
        "scope": SCOPE_NAME,
        "elapsed_s": elapsed,
        "facts_collected": len(collected),
        "by_kind": dict(by_kind),
        "by_scope_tag": dict(by_scope_tag),
        "fact_distractor_leaks": len(fact_leaks),
        "progress": last_progress,
        "kg_export": str(kg_out) if kg_out else None,
        "trace_log": env.get("DOCMEM_TRACE_LOG"),
    }
    print("\n=== Apollo 11 & 13 Benchmark Summary ===")
    print(json.dumps(summary, indent=2))
    return summary


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Apollo 11 & 13 scoped modeling fact benchmark for docmem.")
    ap.add_argument("--work-dir", type=Path, default=Path("/tmp/docmem_apollo_bench"))
    ap.add_argument("--rebuild", action="store_true", help="re-fetch Wikipedia pages and rebuild the KB")
    ap.add_argument("--build-only", action="store_true", help="build KB + verify scope purity and exit (no LLM)")
    ap.add_argument("--llm", choices=("api", "gemma-cpu", "gemma-gpu"), default=None)
    ap.add_argument("--api-base", default=None)
    ap.add_argument("--model", default=None)
    ap.add_argument("--batch", type=int, default=3, help="facts per next-fact call (default: 3)")
    ap.add_argument("--max-calls", type=int, default=15, help="max next-fact calls (default: 15)")
    ap.add_argument("--no-think", action="store_true", help="disable model thinking/reasoning tokens")
    ap.add_argument("--export-kg", type=Path, default=None, help="optional KgExport JSON output path")
    a = ap.parse_args(argv)

    docmem = _docmem_bin()
    work_dir = a.work_dir.expanduser().resolve()
    kb_dir = work_dir / "kb"
    scan_file = work_dir / "apollo.jsonl"
    trace_file = work_dir / "apollo_trace.jsonl"

    env = dict(os.environ)
    env.setdefault("DOCMEM_TRACE", "3")
    env.setdefault("DOCMEM_TRACE_LOG", str(trace_file))

    build_kb(docmem, kb_dir, scan_file, env, rebuild=a.rebuild)
    build_and_verify_scope(docmem, kb_dir, env)
    if a.build_only:
        print(f"[apollo] Build & purity check complete. Trace log: {trace_file}")
        return

    kg_out = a.export_kg or (work_dir / "apollo_11_13_kg.json")
    run_next_fact_benchmark(
        docmem,
        kb_dir,
        env,
        llm=a.llm,
        api_base=a.api_base,
        model=a.model,
        batch=a.batch,
        max_calls=a.max_calls,
        kg_out=kg_out,
        no_think=a.no_think,
    )


if __name__ == "__main__":
    main()
