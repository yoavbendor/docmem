"""Tests for batteries-included local Gemma 4 E2B default (`docmem/local_llm.py` & `Chat.from_config`)."""

import hashlib
import io
import json
from pathlib import Path
import sys
import types

import pytest

from docmem import llm, local_llm, trace_log


def test_chat_from_config_selects_external_or_local(monkeypatch):
    monkeypatch.delenv("DOCMEM_API_BASE", raising=False)
    monkeypatch.delenv("DOCMEM_MODEL", raising=False)

    # No external API configured -> defaults to bundled local Gemma 4 E2B
    c_default = llm.Chat.from_config()
    assert isinstance(c_default, local_llm.LocalChat)

    # External API configured -> returns external Chat (never silently local)
    monkeypatch.setenv("DOCMEM_API_BASE", "https://llm.corp.example/v1")
    monkeypatch.setenv("DOCMEM_MODEL", "gpt-6-luna")
    c_ext = llm.Chat.from_config()
    assert isinstance(c_ext, llm.Chat)
    assert c_ext.api_base == "https://llm.corp.example/v1"

    # Explicit llm_preset="local" overrides external env vars
    c_forced = llm.Chat.from_config(llm_preset="local")
    assert isinstance(c_forced, local_llm.LocalChat)


def test_detect_gpu_cuda_threshold_and_cpu_fallback(monkeypatch):
    monkeypatch.delenv("DOCMEM_LOCAL_DEVICE", raising=False)
    monkeypatch.setattr(sys, "platform", "linux")

    # >= 4096 MiB free VRAM -> CUDA offload
    monkeypatch.setattr(local_llm, "_cuda_free_vram_mib", lambda: 8192)
    hw = local_llm.detect_gpu()
    assert hw["backend"] == "cuda" and hw["n_gpu_layers"] == -1

    # < 4096 MiB free VRAM -> CPU fallback
    monkeypatch.setattr(local_llm, "_cuda_free_vram_mib", lambda: 2048)
    hw_low = local_llm.detect_gpu()
    assert hw_low["backend"] == "cpu" and hw_low["n_gpu_layers"] == 0

    # Forced CPU override
    monkeypatch.setenv("DOCMEM_LOCAL_DEVICE", "cpu")
    monkeypatch.setattr(local_llm, "_cuda_free_vram_mib", lambda: 24576)
    assert local_llm.detect_gpu()["backend"] == "cpu"


def test_ensure_weights_offline_egress_download_and_sha256(tmp_path, monkeypatch):
    target = tmp_path / "models" / "gemma-4-E2B-it-Q4_K_M.gguf"

    # 1. Offline mode fails fast when weights are missing
    monkeypatch.setenv("DOCMEM_OFFLINE", "1")
    with pytest.raises(SystemExit, match="DOCMEM_OFFLINE"):
        local_llm.ensure_weights(target)
    monkeypatch.delenv("DOCMEM_OFFLINE", raising=False)

    # 2. Download checks cognee_egress, verifies SHA-256, writes APACHE-2.0 notice
    payload = b"GGUF-fake-gemma4-e2b-weights-for-test"
    good_sha = hashlib.sha256(payload).hexdigest()
    egress_calls = []
    monkeypatch.setattr(
        local_llm.cognee_egress,
        "check_url",
        lambda url, role, method: egress_calls.append((url, role, method)),
    )

    class _FakeResp(io.BytesIO):
        headers = {"Content-Length": str(len(payload))}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self.close()

    monkeypatch.setattr(local_llm.urllib.request, "urlopen", lambda req, timeout=60: _FakeResp(payload))

    # Bad SHA-256 rejects and cleans up .part file
    with pytest.raises(SystemExit, match="SHA-256 mismatch"):
        local_llm.ensure_weights(target, url="https://example.test/model.gguf", expected_sha256="0" * 64)
    assert not target.exists()
    assert not target.with_suffix(".gguf.part").exists()

    # Good SHA-256 succeeds and writes Apache 2.0 notice
    got = local_llm.ensure_weights(target, url="https://example.test/model.gguf", expected_sha256=good_sha)
    assert got == target and target.read_bytes() == payload
    assert (target.parent / "APACHE-2.0-GEMMA4.txt").exists()
    assert egress_calls and egress_calls[0][1] == "model_download"

    # Second call uses cached file without calling urlopen again
    monkeypatch.setattr(
        local_llm.urllib.request,
        "urlopen",
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("should use cached weights")),
    )
    assert local_llm.ensure_weights(target) == target


def test_local_chat_inprocess_llama_cpp_and_trace(tmp_path, monkeypatch):
    weights = tmp_path / "gemma-4-E2B-it-Q4_K_M.gguf"
    weights.write_bytes(b"fake-gguf")
    monkeypatch.setenv("DOCMEM_LOCAL_MODEL_PATH", str(weights))
    monkeypatch.setenv("DOCMEM_LOCAL_INPROCESS", "1")
    monkeypatch.setattr(local_llm, "_cuda_free_vram_mib", lambda: None)
    monkeypatch.setattr(sys, "platform", "linux")

    created_kwargs = {}

    class _FakeLlama:
        def __init__(self, **kw):
            created_kwargs.update(kw)

        def create_chat_completion(self, **kw):
            return {
                "choices": [{"message": {"content": '{"ok": true}'}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 5},
            }

    fake_mod = types.ModuleType("llama_cpp")
    fake_mod.Llama = _FakeLlama
    fake_mod.llama_supports_gpu_offload = lambda: False
    monkeypatch.setitem(sys.modules, "llama_cpp", fake_mod)

    trace_file = tmp_path / "trace.jsonl"
    trace_log.configure(trace_level=1, log_path=trace_file)
    try:
        lc = local_llm.LocalChat()
        out = lc.complete_json("sys", "usr")
        assert out == {"ok": True}
        assert lc.usage == {"calls": 1, "prompt_tokens": 12, "completion_tokens": 5}
        assert lc.backend == "inprocess:cpu"
        assert created_kwargs["model_path"] == str(weights)
        assert created_kwargs["n_gpu_layers"] == 0
        events = [json.loads(line)["event"] for line in trace_file.read_text(encoding="utf-8").splitlines()]
        assert "local_llm.init" in events
    finally:
        trace_log.configure(trace_level=0)


def test_models_status_cli(capsys, monkeypatch):
    monkeypatch.setattr(local_llm, "detect_loopback_server", lambda *a, **kw: None)
    local_llm.models_main(["status"])
    data = json.loads(capsys.readouterr().out)
    assert data["default_model"] == "gemma4:e2b"
    assert data["license"] == "Apache-2.0"


def test_local_chat_serializes_init_and_completion(tmp_path, monkeypatch):
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    weights = tmp_path / "gemma-4-E2B-it-Q4_K_M.gguf"
    weights.write_bytes(b"fake-gguf")
    monkeypatch.setenv("DOCMEM_LOCAL_MODEL_PATH", str(weights))
    monkeypatch.setenv("DOCMEM_LOCAL_INPROCESS", "1")
    monkeypatch.setattr(local_llm, "_cuda_free_vram_mib", lambda: None)
    monkeypatch.setattr(sys, "platform", "linux")

    state = {"inits": 0, "active": 0, "max_active": 0}
    probe_lock = threading.Lock()

    class _FakeLlama:
        def __init__(self, **kw):
            with probe_lock:
                state["inits"] += 1
            time.sleep(0.02)

        def create_chat_completion(self, **kw):
            with probe_lock:
                state["active"] += 1
                state["max_active"] = max(state["max_active"], state["active"])
            try:
                time.sleep(0.005)
                return {
                    "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 4, "completion_tokens": 2},
                }
            finally:
                with probe_lock:
                    state["active"] -= 1

    fake_mod = types.ModuleType("llama_cpp")
    fake_mod.Llama = _FakeLlama
    fake_mod.llama_supports_gpu_offload = lambda: False
    monkeypatch.setitem(sys.modules, "llama_cpp", fake_mod)

    lc = local_llm.LocalChat()
    with ThreadPoolExecutor(max_workers=6) as ex:
        out = list(ex.map(lambda _: lc.complete("s", "u"), range(12)))
    assert out == ["ok"] * 12
    assert state["inits"] == 1
    assert state["max_active"] == 1
    assert lc.usage == {"calls": 12, "prompt_tokens": 48, "completion_tokens": 24}

