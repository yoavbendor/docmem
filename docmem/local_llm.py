"""Batteries-included local Gemma 4 E2B runtime for `docmem` (Apache 2.0 weights).

Used automatically by `Chat.from_config()` when no external API (`DOCMEM_API_BASE` /
`--api-base`) is configured, or explicitly via `--llm local`.

Execution order (one clear path, zero silent fallbacks on external API errors):
  1. Reuse an already-running loopback Gemma 4 server (`127.0.0.1:8002`, `8001`, or
     Ollama `11434`) unless `DOCMEM_LOCAL_INPROCESS=1`, keeping repeated CLI calls warm.
  2. Otherwise run `gemma-4-E2B-it` in-process via `llama-cpp-python` (`docmem[local-llm]`),
     auto-downloading the Apache 2.0 GGUF weights on first run (checked against
     `cognee_egress` and `DOCMEM_OFFLINE`), preferring GPU (CUDA / Apple Metal) when
     available and running on CPU otherwise.
"""

from __future__ import annotations

import argparse
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from typing import Any

import cognee_egress

from . import trace_log

DEFAULT_MODEL_ALIAS = "gemma4:e2b"
DEFAULT_GGUF_FILENAME = "gemma-4-E2B-it-Q4_K_M.gguf"
DEFAULT_GGUF_URL = (
    "https://huggingface.co/unsloth/gemma-4-E2B-it-GGUF/resolve/main/gemma-4-E2B-it-Q4_K_M.gguf"
)
DEFAULT_CTX = 16384
MIN_CUDA_FREE_MIB = 4096

APACHE_NOTICE = """\
Gemma 4 E2B Instruction-Tuned Model Weights
Copyright (c) Google DeepMind.
Licensed under the Apache License, Version 2.0 (the "License");
you may not use these weights except in compliance with the License.
You may obtain a copy of the License at http://www.apache.org/licenses/LICENSE-2.0
"""

_LOOPBACK_CANDIDATES = (
    "http://127.0.0.1:8002/v1",   # docmem tools/run_local_gemma.py gpu
    "http://127.0.0.1:8001/v1",   # docmem tools/run_local_gemma.py cpu
    "http://127.0.0.1:11434/v1",  # Ollama local daemon
)


def default_models_dir() -> Path:
    return Path(
        os.environ.get("DOCMEM_LOCAL_LLM_DIR", str(Path.home() / ".local" / "share" / "docmem" / "models"))
    ).expanduser()


def default_model_path() -> Path:
    override = os.environ.get("DOCMEM_LOCAL_MODEL_PATH")
    if override:
        return Path(override).expanduser()
    return default_models_dir() / DEFAULT_GGUF_FILENAME


def _is_offline() -> bool:
    return str(os.environ.get("DOCMEM_OFFLINE", "")).strip().lower() in ("1", "true", "yes", "on")


def _cuda_free_vram_mib() -> int | None:
    """Return max free VRAM in MiB across visible NVIDIA GPUs, or None if no NVIDIA GPU/driver."""
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=3,
        )
        vals = [int(x.strip()) for x in out.splitlines() if x.strip().isdigit()]
        return max(vals) if vals else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def detect_gpu(*, llama_cpp_mod: Any = None) -> dict[str, Any]:
    """Detect preferred inference backend (`cuda`, `metal`, or `cpu`)."""
    force = str(os.environ.get("DOCMEM_LOCAL_DEVICE", "")).strip().lower()
    if force == "cpu":
        return {"backend": "cpu", "n_gpu_layers": 0, "free_vram_mib": None}

    supports_offload = True
    if llama_cpp_mod is not None and hasattr(llama_cpp_mod, "llama_supports_gpu_offload"):
        try:
            supports_offload = bool(llama_cpp_mod.llama_supports_gpu_offload())
        except Exception:
            supports_offload = False

    free_mib = _cuda_free_vram_mib()
    if free_mib is not None and free_mib >= MIN_CUDA_FREE_MIB and (supports_offload or force == "gpu"):
        return {"backend": "cuda", "n_gpu_layers": -1, "free_vram_mib": free_mib}

    if sys.platform == "darwin" and (supports_offload or force == "gpu"):
        return {"backend": "metal", "n_gpu_layers": -1, "free_vram_mib": None}

    return {"backend": "cpu", "n_gpu_layers": 0, "free_vram_mib": free_mib}


def detect_loopback_server(model_hint: str | None = None) -> tuple[str, str] | None:
    """Check loopback ports for an already-running OpenAI-compatible Gemma 4 server."""
    if str(os.environ.get("DOCMEM_LOCAL_INPROCESS", "")).strip().lower() in ("1", "true", "yes"):
        return None
    hint = (model_hint or DEFAULT_MODEL_ALIAS).casefold()
    for base in _LOOPBACK_CANDIDATES:
        try:
            with urllib.request.urlopen(base.rstrip("/") + "/models", timeout=0.4) as resp:
                rows = json.load(resp).get("data") or []
        except (OSError, ValueError):
            continue
        ids = [str(r.get("id") or "") for r in rows if r.get("id")]
        # Prefer exact match, then any gemma4 model
        for mid in ids:
            if mid.casefold() == hint:
                return base, mid
        for mid in ids:
            if "gemma4" in mid.casefold() or "gemma-4" in mid.casefold():
                return base, mid
    return None


def ensure_weights(
    model_path: Path | None = None,
    *,
    url: str | None = None,
    expected_sha256: str | None = None,
) -> Path:
    """Ensure the Apache 2.0 Gemma 4 E2B GGUF weights exist locally, downloading atomically on first run."""
    target = Path(model_path) if model_path is not None else default_model_path()
    if target.is_file() and target.stat().st_size > 0:
        return target

    download_url = url or os.environ.get("DOCMEM_LOCAL_MODEL_URL") or DEFAULT_GGUF_URL
    if _is_offline():
        raise SystemExit(
            f"docmem: DOCMEM_OFFLINE is set and local Gemma 4 weights are missing at {target}.\n"
            f"Copy the Apache 2.0 GGUF file there (or set DOCMEM_LOCAL_MODEL_PATH=/path/to/model.gguf)."
        )

    cognee_egress.check_url(download_url, role="model_download", method="GET")
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(target.suffix + ".part")

    print(f"docmem: downloading local Gemma 4 E2B (Apache 2.0) to {target}...", file=sys.stderr, flush=True)
    req = urllib.request.Request(download_url, headers={"User-Agent": "docmem/0.2"})
    h = hashlib.sha256()
    downloaded = 0
    try:
        with urllib.request.urlopen(req, timeout=60) as resp, part.open("wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            last_pct = -10
            while True:
                chunk = resp.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                h.update(chunk)
                downloaded += len(chunk)
                if total > 0:
                    pct = int(downloaded * 100 / total)
                    if pct >= last_pct + 10:
                        last_pct = pct
                        print(
                            f"docmem: {pct}% ({downloaded // (1024 * 1024)} / {total // (1024 * 1024)} MiB)",
                            file=sys.stderr,
                            flush=True,
                        )
    except Exception as exc:
        if part.exists():
            part.unlink(missing_ok=True)
        raise SystemExit(f"docmem: failed to download Gemma 4 weights from {download_url}: {exc}") from None

    digest = h.hexdigest()
    if expected_sha256 and digest.casefold() != expected_sha256.casefold():
        part.unlink(missing_ok=True)
        raise SystemExit(
            f"docmem: SHA-256 mismatch for {target.name}: got {digest}, expected {expected_sha256}"
        )

    part.replace(target)
    notice = target.parent / "APACHE-2.0-GEMMA4.txt"
    if not notice.exists():
        notice.write_text(APACHE_NOTICE, encoding="utf-8")
    trace_log.emit("local_llm.download", min_level=1, path=str(target), bytes=downloaded, sha256=digest)
    return target


class LocalChat:
    """Drop-in local Gemma 4 E2B equivalent of `docmem.llm.Chat`."""

    def __init__(self, model: str | None = None, *, n_ctx: int | None = None):
        self.model = model or DEFAULT_MODEL_ALIAS
        self.n_ctx = int(n_ctx or os.environ.get("DOCMEM_LOCAL_CTX") or DEFAULT_CTX)
        self.usage = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0}
        self._delegate = None
        self._llama = None
        self.backend = "uninitialized"
        self._lock = threading.Lock()

    def _ensure_ready(self) -> None:
        with getattr(self, "_lock", None) or nullcontext():
            if self._delegate is not None or self._llama is not None:
                return

            # 1. Reuse an already-running warm loopback Gemma 4 server (Ollama / llama-server)
            found = detect_loopback_server(self.model)
            if found is not None:
                base, served_id = found
                from .llm import Chat

                self._delegate = Chat(base, "none", served_id, auth="local")
                self.model = served_id
                self.backend = f"loopback:{base}"
                trace_log.emit("local_llm.init", min_level=1, mode="loopback", base=base, model=served_id)
                return

            # 2. In-process llama-cpp-python with automatic Apache 2.0 GGUF download + GPU preference
            try:
                import llama_cpp  # type: ignore[import-not-found]
            except ImportError:
                raise SystemExit(
                    "docmem: no external API (DOCMEM_API_BASE) configured and no local Gemma 4 runtime found.\n"
                    "Install the batteries-included local runner:\n"
                    '  uv pip install "docmem[local-llm]"\n'
                    "Or start Ollama locally (`ollama pull gemma4:e2b`), or set DOCMEM_API_BASE + DOCMEM_MODEL."
                ) from None

            weights = ensure_weights()
            hw = detect_gpu(llama_cpp_mod=llama_cpp)
            self.backend = f"inprocess:{hw['backend']}"
            n_threads = max(1, (os.cpu_count() or 2) - 1)
            self._llama = llama_cpp.Llama(
                model_path=str(weights),
                n_ctx=self.n_ctx,
                n_gpu_layers=hw["n_gpu_layers"],
                n_threads=n_threads,
                verbose=False,
            )
            trace_log.emit(
                "local_llm.init",
                min_level=1,
                mode="inprocess",
                backend=hw["backend"],
                n_gpu_layers=hw["n_gpu_layers"],
                free_vram_mib=hw["free_vram_mib"],
                n_ctx=self.n_ctx,
                model_path=str(weights),
            )

    def complete(
        self,
        system: str,
        user: str,
        max_tokens: int | None = 600,
        reasoning_effort: str | None = None,
    ) -> str:
        self._ensure_ready()
        lock = getattr(self, "_lock", None) or nullcontext()
        if self._delegate is not None:
            out = self._delegate.complete(system, user, max_tokens=max_tokens, reasoning_effort=reasoning_effort)
            with lock:
                self.usage = dict(self._delegate.usage)
            return out

        kwargs: dict[str, Any] = {
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0.0,
        }
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        with lock:
            res = self._llama.create_chat_completion(**kwargs)
            self.usage["calls"] += 1
            u = res.get("usage") or {}
            self.usage["prompt_tokens"] += int(u.get("prompt_tokens") or 0)
            self.usage["completion_tokens"] += int(u.get("completion_tokens") or 0)
        choices = res.get("choices") or [{}]
        text = str((choices[0].get("message") or {}).get("content") or "").strip()
        if not text:
            raise ValueError(f"local Gemma 4 returned an empty answer (finish reason: {choices[0].get('finish_reason')})")
        return text

    def complete_json(self, system: str, user: str, max_tokens: int = 400):
        text = self.complete(system, user, max_tokens)
        m = re.search(r"\{.*\}|\[.*\]", text, re.S)
        if not m:
            raise ValueError(f"the model did not answer with JSON: {text[:200]!r}")
        return json.loads(m.group(0))


def models_main(argv=None) -> None:
    ap = argparse.ArgumentParser(
        prog="docmem models",
        description="Inspect or pre-download the bundled Apache 2.0 local Gemma 4 E2B weights.",
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="show local LLM backend, GPU detection, loopback server, and cached weights")
    pl = sub.add_parser("pull", help="download and cache the Apache 2.0 Gemma 4 E2B GGUF weights")
    pl.add_argument("--url", default=None, help="override GGUF download URL")
    pl.add_argument("--sha256", default=None, help="optional expected SHA-256 digest")
    a = ap.parse_args(argv)

    if a.cmd == "pull":
        path = ensure_weights(url=a.url, expected_sha256=a.sha256)
        print(json.dumps({"downloaded": str(path), "bytes": path.stat().st_size, "license": "Apache-2.0"}, indent=2))
        return

    try:
        import llama_cpp  # type: ignore[import-not-found]
        has_llama_cpp = True
    except ImportError:
        llama_cpp = None
        has_llama_cpp = False

    target = default_model_path()
    loopback = detect_loopback_server()
    hw = detect_gpu(llama_cpp_mod=llama_cpp)
    print(
        json.dumps(
            {
                "default_model": DEFAULT_MODEL_ALIAS,
                "license": "Apache-2.0",
                "external_api_configured": bool(os.environ.get("DOCMEM_API_BASE")),
                "loopback_server": {"base": loopback[0], "model": loopback[1]} if loopback else None,
                "llama_cpp_installed": has_llama_cpp,
                "detected_hardware": hw,
                "weights_path": str(target),
                "weights_cached": target.is_file(),
                "weights_bytes": target.stat().st_size if target.is_file() else 0,
            },
            indent=2,
        )
    )
