"""Adjustable high-verbosity debug trace logger for docmem.

Controlled by environment variables or global CLI flags placed before the subcommand:

    DOCMEM_TRACE=0|1|2|3          # 0 = off (default), 1 = commands/errors, 2 = internal ops, 3 = full stdout/stderr
    DOCMEM_TRACE_LOG=/path/to.jsonl  # optional explicit log path (default: <db>/docmem_trace.jsonl)
    DOCMEM_TRACE_STDERR=1         # optional mirror of trace lines to stderr (never touches stdout)

Or on the command line (before the subcommand):

    docmem -v   find --db "$KB" "query"       # level 1
    docmem -vv  find --db "$KB" "query"       # level 2
    docmem -vvv find --db "$KB" "query"       # level 3 (includes full captured stdout/stderr)
    docmem --trace-level 3 --trace-log /tmp/trace.jsonl --trace-stderr ask --db "$KB" "..."

Observability is strictly best-effort: logging errors never change the outcome of a command.
Credentials/tokens are redacted before writing.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import re
import sys
import time
import traceback
import uuid
from typing import Any

_LEVEL: int = 0
_LOG_PATH: Path | None = None
_TO_STDERR: bool = False
_RUN_ID: str = ""
_REAL_STDERR = sys.stderr

_SECRET_FLAGS = frozenset({"--api-key", "--token", "--password"})
_BEARER_RE = re.compile(r"(Bearer|Basic)\s+[A-Za-z0-9._\-+/=]{8,}", re.IGNORECASE)
_SK_RE = re.compile(r"\b(sk-[A-Za-z0-9_\-]{12,}|ghp_[A-Za-z0-9]{16,}|gho_[A-Za-z0-9]{16,})")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _parse_level(raw: str | int | None) -> int:
    if raw is None or raw == "":
        return 0
    if isinstance(raw, int):
        return max(0, min(3, raw))
    s = str(raw).strip().lower()
    mapping = {"off": 0, "none": 0, "false": 0, "basic": 1, "info": 1, "detailed": 2, "debug": 2, "full": 3, "all": 3}
    if s in mapping:
        return mapping[s]
    try:
        return max(0, min(3, int(s)))
    except ValueError:
        return 0


def redact_text(text: str) -> str:
    """Redact obvious bearer/API tokens from logged text."""
    if not text:
        return text
    out = _BEARER_RE.sub(r"\1 <REDACTED>", text)
    out = _SK_RE.sub("<REDACTED>", out)
    return out


def redact_argv(argv: list[str]) -> list[str]:
    """Return a copy of argv with secret flag values replaced by <REDACTED>."""
    out: list[str] = []
    hide_next = False
    for tok in argv:
        if hide_next:
            out.append("<REDACTED>")
            hide_next = False
            continue
        if tok in _SECRET_FLAGS:
            out.append(tok)
            hide_next = True
            continue
        matched_eq = False
        for flag in _SECRET_FLAGS:
            if tok.startswith(flag + "="):
                out.append(f"{flag}=<REDACTED>")
                matched_eq = True
                break
        if not matched_eq:
            out.append(redact_text(tok))
    return out


def extract_db_arg(argv: list[str]) -> Path | None:
    """Best-effort extraction of ``--db <path>`` from raw argv."""
    for i, tok in enumerate(argv):
        if tok == "--db" and i + 1 < len(argv):
            return Path(argv[i + 1]).expanduser()
        if tok.startswith("--db="):
            return Path(tok.split("=", 1)[1]).expanduser()
    return None


def parse_global_args(raw_argv: list[str]) -> tuple[list[str], int, Path | None, bool]:
    """Strip leading global trace flags (-v/-vv/-vvv, --trace-level, --trace-log, --trace-stderr)
    before the subcommand, falling back to DOCMEM_TRACE / DOCMEM_TRACE_LOG / DOCMEM_TRACE_STDERR."""
    level = _parse_level(os.environ.get("DOCMEM_TRACE") or os.environ.get("DOCMEM_LOG_LEVEL"))
    env_log = os.environ.get("DOCMEM_TRACE_LOG")
    log_path = Path(env_log).expanduser() if env_log else None
    to_stderr = str(os.environ.get("DOCMEM_TRACE_STDERR", "")).strip().lower() in ("1", "true", "yes", "on")

    i = 0
    while i < len(raw_argv):
        tok = raw_argv[i]
        if tok in ("-v", "-vv", "-vvv"):
            level = max(level, len(tok) - 1)
            i += 1
        elif tok == "--trace-level" and i + 1 < len(raw_argv):
            level = _parse_level(raw_argv[i + 1])
            i += 2
        elif tok.startswith("--trace-level="):
            level = _parse_level(tok.split("=", 1)[1])
            i += 1
        elif tok == "--trace-log" and i + 1 < len(raw_argv):
            log_path = Path(raw_argv[i + 1]).expanduser()
            i += 2
        elif tok.startswith("--trace-log="):
            log_path = Path(tok.split("=", 1)[1]).expanduser()
            i += 1
        elif tok == "--trace-stderr":
            to_stderr = True
            i += 1
        else:
            break
    return raw_argv[i:], level, log_path, to_stderr


def level() -> int:
    return _LEVEL


def enabled(min_level: int = 1) -> bool:
    return _LEVEL >= min_level


def configure(
    *,
    trace_level: int = 0,
    log_path: Path | None = None,
    to_stderr: bool = False,
    db_hint: Path | None = None,
    run_id: str | None = None,
) -> Path | None:
    """Configure the process-wide trace logger."""
    global _LEVEL, _LOG_PATH, _TO_STDERR, _RUN_ID, _REAL_STDERR
    _LEVEL = max(0, min(3, int(trace_level)))
    _TO_STDERR = bool(to_stderr)
    _RUN_ID = run_id or uuid.uuid4().hex[:12]
    _REAL_STDERR = sys.stderr
    if _LEVEL <= 0:
        _LOG_PATH = None
        return None
    if log_path is not None:
        _LOG_PATH = Path(log_path).expanduser()
    elif db_hint is not None:
        _LOG_PATH = Path(db_hint).expanduser() / "docmem_trace.jsonl"
    else:
        _LOG_PATH = Path.home() / ".local" / "share" / "docmem" / "trace.jsonl"
    return _LOG_PATH


def emit(event: str, *, min_level: int = 1, **fields: Any) -> None:
    """Write one structured trace event (no-op when disabled; never raises)."""
    if _LEVEL < min_level:
        return
    rec: dict[str, Any] = {
        "ts": _now_iso(),
        "run_id": _RUN_ID,
        "pid": os.getpid(),
        "level": min_level,
        "event": event,
    }
    for k, v in fields.items():
        if isinstance(v, Path):
            rec[k] = str(v)
        elif isinstance(v, str):
            rec[k] = redact_text(v)
        else:
            rec[k] = v
    try:
        line = json.dumps(rec, ensure_ascii=False, default=str)
        if _LOG_PATH is not None:
            _LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            is_new = not _LOG_PATH.exists()
            with _LOG_PATH.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
            if is_new:
                try:
                    os.chmod(_LOG_PATH, 0o600)
                except OSError:
                    pass
        if _TO_STDERR:
            summary = " ".join(f"{k}={v!r}" for k, v in fields.items() if k not in ("stdout", "stderr", "traceback"))
            print(f"[docmem:trace L{min_level} {event}] {summary}", file=_REAL_STDERR, flush=True)
    except Exception:
        # Observability is best-effort and must never alter command outcome.
        pass


class _TeeStream:
    """Transparently tee writes to the real stream while capturing a copy for trace logging."""

    def __init__(self, real_stream, buf: io.StringIO):
        self._real = real_stream
        self._buf = buf

    def write(self, data: str) -> int:
        self._buf.write(data)
        return self._real.write(data)

    def flush(self) -> None:
        self._real.flush()

    def isatty(self) -> bool:
        return bool(getattr(self._real, "isatty", lambda: False)())

    @property
    def encoding(self):
        return getattr(self._real, "encoding", "utf-8")

    def fileno(self) -> int:
        return self._real.fileno()

    def __getattr__(self, name: str):
        return getattr(self._real, name)


@contextmanager
def trace_command(cmd: str, argv: list[str], *, db_hint: Path | None = None):
    """Wrap a CLI command execution: logs start, end, duration, exit code, exceptions, and
    captured stdout/stderr (counts at level >= 1, full text at level >= 3)."""
    if _LEVEL <= 0:
        yield
        return

    t0 = time.perf_counter()
    safe_argv = redact_argv(argv)
    emit(
        "cmd_start",
        min_level=1,
        cmd=cmd,
        argv=safe_argv,
        cwd=os.getcwd(),
        db=str(db_hint) if db_hint else None,
        trace_level=_LEVEL,
        log_path=str(_LOG_PATH) if _LOG_PATH else None,
    )

    out_buf = io.StringIO()
    err_buf = io.StringIO()
    orig_out, orig_err = sys.stdout, sys.stderr
    sys.stdout = _TeeStream(orig_out, out_buf)  # type: ignore[assignment]
    sys.stderr = _TeeStream(orig_err, err_buf)  # type: ignore[assignment]

    exit_code = 0
    exc_info: dict[str, Any] = {}
    try:
        yield
    except SystemExit as e:
        code = e.code
        if code is None:
            exit_code = 0
        elif isinstance(code, int):
            exit_code = code
        else:
            exit_code = 1
            exc_info = {"error_type": "SystemExit", "error": str(code)}
        raise
    except BaseException as e:
        exit_code = 1
        exc_info = {
            "error_type": type(e).__name__,
            "error": str(e),
            "traceback": traceback.format_exc(),
        }
        raise
    finally:
        sys.stdout, sys.stderr = orig_out, orig_err
        dur_ms = round((time.perf_counter() - t0) * 1000, 1)
        out_txt = out_buf.getvalue()
        err_txt = err_buf.getvalue()
        extra: dict[str, Any] = {
            "cmd": cmd,
            "argv": safe_argv,
            "exit_code": exit_code,
            "duration_ms": dur_ms,
            "stdout_bytes": len(out_txt.encode("utf-8", errors="replace")),
            "stdout_lines": out_txt.count("\n") + (1 if out_txt and not out_txt.endswith("\n") else 0),
            "stderr_bytes": len(err_txt.encode("utf-8", errors="replace")),
            "stderr_lines": err_txt.count("\n") + (1 if err_txt and not err_txt.endswith("\n") else 0),
            **exc_info,
        }
        if _LEVEL >= 3:
            extra["stdout"] = out_txt
            extra["stderr"] = err_txt
        emit("cmd_end", min_level=1, **extra)
