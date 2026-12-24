"""Tests for adjustable high-verbosity debug tracing (docmem.trace_log)."""

import json
import os
from pathlib import Path
import subprocess
import sys

from docmem import store, trace_log


def test_parse_global_args_and_redaction(monkeypatch):
    monkeypatch.delenv("DOCMEM_TRACE", raising=False)
    monkeypatch.delenv("DOCMEM_LOG_LEVEL", raising=False)
    monkeypatch.delenv("DOCMEM_TRACE_LOG", raising=False)
    monkeypatch.delenv("DOCMEM_TRACE_STDERR", raising=False)

    rest, lvl, logp, to_err = trace_log.parse_global_args(
        ["-vvv", "--trace-log", "/tmp/x.jsonl", "--trace-stderr", "find", "--db", "/tmp/kb", "foo"]
    )
    assert rest == ["find", "--db", "/tmp/kb", "foo"]
    assert lvl == 3
    assert logp == Path("/tmp/x.jsonl")
    assert to_err is True

    red = trace_log.redact_argv(["ask", "--api-key", "sk-secret1234567890", "--token=abc", "hello"])
    assert red == ["ask", "--api-key", "<REDACTED>", "--token=<REDACTED>", "hello"]
    assert "<REDACTED>" in trace_log.redact_text("Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.abcdef")


def test_cli_trace_levels_and_error_capture(tmp_path):
    trace_file = tmp_path / "trace.jsonl"
    cli = [sys.executable, "-m", "docmem"]

    # Level 0 (default): no file written
    env0 = {k: v for k, v in os.environ.items() if not k.startswith("DOCMEM_TRACE")}
    r0 = subprocess.run([*cli, "--help"], text=True, capture_output=True, env=env0)
    assert r0.returncode == 0
    assert not trace_file.exists()

    # Level 1 on unknown command: records cmd_start + cmd_end with non-zero exit code, no full stdout
    env1 = {**env0, "DOCMEM_TRACE": "1", "DOCMEM_TRACE_LOG": str(trace_file)}
    r1 = subprocess.run([*cli, "search", "--db", str(tmp_path / "kb")], text=True, capture_output=True, env=env1)
    assert r1.returncode != 0
    recs = [json.loads(line) for line in trace_file.read_text(encoding="utf-8").splitlines()]
    assert [r["event"] for r in recs] == ["cmd_start", "cmd_end"]
    assert recs[1]["exit_code"] == 1
    assert recs[1]["argv"] == ["--db", str(tmp_path / "kb")]
    assert "Did you mean `docmem find`" in recs[1].get("error", "")
    assert "stdout" not in recs[1]

    # Level 3 via CLI flags (-vvv): captures full stdout on scan
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "a.md").write_text("# Title\n\nHello world.\n", encoding="utf-8")
    trace3 = tmp_path / "trace3.jsonl"
    r3 = subprocess.run(
        [*cli, "-vvv", "--trace-log", str(trace3), "scan", str(corpus)],
        text=True,
        capture_output=True,
        env=env0,
    )
    assert r3.returncode == 0
    recs3 = [json.loads(line) for line in trace3.read_text(encoding="utf-8").splitlines()]
    end3 = [r for r in recs3 if r["event"] == "cmd_end"][-1]
    assert end3["exit_code"] == 0
    assert "Hello world." in end3["stdout"]
    assert end3["stdout_lines"] >= 3


def test_lazy_embedder_allows_non_embedding_commands_without_api_base(tmp_path):
    """Non-embedding commands (e.g. stats/read/trace/compact) on an openai:-embedded KB
    must not crash when DOCMEM_API_BASE is unset, and store.configure() picks up DOCMEM_API_BASE."""
    db = tmp_path / "kb_openai"
    db.mkdir()
    (db / "docmem.json").write_text(
        json.dumps({"protocol": 1, "store": store.STORE_FORMAT, "embed": "openai:text-embedding-3-small", "dims": 8}),
        encoding="utf-8",
    )
    env = {k: v for k, v in os.environ.items() if not k.startswith("DOCMEM_")}
    r = subprocess.run(
        [sys.executable, "-m", "docmem", "-vv", "--trace-log", str(tmp_path / "t.jsonl"), "stats", "--db", str(db)],
        text=True,
        capture_output=True,
        env=env,
    )
    assert r.returncode == 0, r.stderr
    data = json.loads(r.stdout)
    assert data["embed"] == "openai:text-embedding-3-small"
