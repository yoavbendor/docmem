"""Offline tests for docmem.llm: token resolution, chat routing and `Chat.complete` error handling.

No network: the OpenAI client is replaced by a fake that records the request and returns canned replies."""

import sys
from types import SimpleNamespace

import pytest

openai = pytest.importorskip("openai")

from docmem import llm


def _bad_request(message: str) -> Exception:
    # Without its constructor, which wants a response object of whichever HTTP library this openai release uses.
    err = openai.BadRequestError.__new__(openai.BadRequestError)
    Exception.__init__(err, message)
    err.message, err.status_code, err.body = message, 400, None
    return err


def _reply(text, *, prompt=7, completion=3, finish="stop"):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text), finish_reason=finish)],
        usage=SimpleNamespace(prompt_tokens=prompt, completion_tokens=completion),
    )


class FakeCompletions:
    """Plays back ``script`` (replies or exceptions) and records each request's kwargs."""

    def __init__(self, script):
        self.script = list(script)
        self.requests = []

    def create(self, **kwargs):
        self.requests.append(kwargs)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for var in ("DOCMEM_API_BASE", "DOCMEM_API_KEY", "DOCMEM_MODEL", "DOCMEM_AUTH", "DOCMEM_TOKEN_CMD",
                "DOCMEM_REASONING_EFFORT", "DOCMEM_CA_BUNDLE"):
        monkeypatch.delenv(var, raising=False)


def _chat(script):
    chat = llm.Chat("http://llm.invalid/v1", "test-key", "pump-model")
    fake = FakeCompletions(script)
    chat.client = SimpleNamespace(chat=SimpleNamespace(completions=fake))
    return chat, fake


# ---------------------------------------------------------------- api_token


def test_api_token_prefers_argument_then_env_then_none(monkeypatch):
    assert llm.api_token("explicit") == "explicit"
    monkeypatch.setenv("DOCMEM_API_KEY", "from-env")
    assert llm.api_token(None) == "from-env"
    monkeypatch.delenv("DOCMEM_API_KEY")
    assert llm.api_token(None) == "none"


def test_api_token_local_mode_ignores_key(monkeypatch):
    assert llm.api_token("secret", auth="local") == "none"
    monkeypatch.setenv("DOCMEM_AUTH", "local")
    assert llm.api_token("secret") == "none"


def test_api_token_token_cmd(monkeypatch):
    monkeypatch.setenv("DOCMEM_TOKEN_CMD", f"{sys.executable} -c \"print('  minted-token  ')\"")
    assert llm.api_token(None, auth="token-cmd") == "minted-token"

    monkeypatch.setenv("DOCMEM_TOKEN_CMD", f"{sys.executable} -c \"print('')\"")
    with pytest.raises(SystemExit, match="empty token"):
        llm.api_token(None, auth="token-cmd")

    monkeypatch.delenv("DOCMEM_TOKEN_CMD")
    with pytest.raises(SystemExit, match="requires DOCMEM_TOKEN_CMD"):
        llm.api_token(None, auth="token-cmd")


# ---------------------------------------------------------------- construction and routing


def test_chat_needs_base_and_model():
    with pytest.raises(SystemExit, match="--api-base and --model"):
        llm.Chat("http://llm.invalid/v1", None, None)
    with pytest.raises(SystemExit, match="--api-base and --model"):
        llm.Chat(None, None, "pump-model")


def test_chat_reads_base_and_model_from_env(monkeypatch):
    monkeypatch.setenv("DOCMEM_API_BASE", "http://llm.invalid/v1")
    monkeypatch.setenv("DOCMEM_MODEL", "pump-model")
    chat = llm.Chat()
    assert (chat.api_base, chat.model) == ("http://llm.invalid/v1", "pump-model")
    assert chat.usage == {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0}


def test_missing_ca_bundle_is_reported(monkeypatch, tmp_path):
    monkeypatch.setenv("DOCMEM_CA_BUNDLE", str(tmp_path / "missing.pem"))
    with pytest.raises(SystemExit, match="DOCMEM_CA_BUNDLE"):
        llm.Chat("http://llm.invalid/v1", None, "pump-model")


def test_open_chat_routes_external_vs_local(monkeypatch):
    import docmem.local_llm as local_llm

    class FakeLocal:
        def __init__(self, model=None):
            self.model = model

    monkeypatch.setattr(local_llm, "LocalChat", FakeLocal)

    # No API base anywhere -> bundled local model
    assert isinstance(llm.open_chat(model="small"), FakeLocal)
    # Explicit local preset wins even when an API base is configured
    monkeypatch.setenv("DOCMEM_API_BASE", "http://llm.invalid/v1")
    assert isinstance(llm.open_chat(model="small", llm_preset="local"), FakeLocal)
    # API base configured -> external Chat (never a silent local fallback)
    chat = llm.open_chat(model="pump-model")
    assert isinstance(chat, llm.Chat) and chat.model == "pump-model"
    assert isinstance(llm.Chat.from_config(model="pump-model"), llm.Chat)


# ---------------------------------------------------------------- complete()


def test_complete_sends_request_and_counts_usage(monkeypatch):
    chat, fake = _chat([_reply("  first  "), _reply("second", prompt=10, completion=5)])
    assert chat.complete("sys", "user") == "first"
    req = fake.requests[0]
    assert req["model"] == "pump-model"
    assert req["messages"] == [{"role": "system", "content": "sys"}, {"role": "user", "content": "user"}]
    assert req["temperature"] == 0 and req["max_tokens"] == 600
    assert "reasoning_effort" not in req

    monkeypatch.setenv("DOCMEM_REASONING_EFFORT", "low")
    assert chat.complete("sys", "user", max_tokens=None) == "second"
    req = fake.requests[1]
    assert "max_tokens" not in req and req["reasoning_effort"] == "low"
    assert chat.usage == {"calls": 2, "prompt_tokens": 17, "completion_tokens": 8}


def test_complete_drops_rejected_temperature_once_and_remembers():
    chat, fake = _chat([_bad_request("temperature is not supported for this model"), _reply("ok"), _reply("again")])
    assert chat.complete("s", "u") == "ok"
    assert "temperature" in fake.requests[0] and "temperature" not in fake.requests[1]
    assert chat.complete("s", "u") == "again"
    assert "temperature" not in fake.requests[2]
    assert chat.usage["calls"] == 2


def test_complete_context_overflow_becomes_clear_exit():
    chat, _ = _chat([_bad_request("This model's maximum context length is 8192 tokens")])
    with pytest.raises(SystemExit, match="exceeds the model context"):
        chat.complete("s", "u")


def test_complete_other_bad_request_is_raised():
    chat, _ = _chat([_bad_request("invalid model name")])
    with pytest.raises(openai.BadRequestError):
        chat.complete("s", "u")
    assert chat.usage["calls"] == 0


def test_complete_empty_answer_is_an_error():
    chat, _ = _chat([_reply("   ", finish="length")])
    with pytest.raises(ValueError, match="empty answer.*length"):
        chat.complete("s", "u")


def test_complete_json_extracts_object_or_array_from_prose():
    chat, _ = _chat([
        _reply('Sure, here it is: {"pump": "P40", "flow": 40} hope that helps'),
        _reply('```json\n[1, 2, 3]\n```'),
        _reply("no json here"),
    ])
    assert chat.complete_json("s", "u") == {"pump": "P40", "flow": 40}
    assert chat.complete_json("s", "u") == [1, 2, 3]
    with pytest.raises(ValueError, match="did not answer with JSON"):
        chat.complete_json("s", "u")


def test_ca_bundle_is_trusted_by_both_clients(monkeypatch, tmp_path):
    """A server with a certificate of the company's own authority, over real TLS. `httpx` cannot be imported: docmem does not
    depend on it, and a fresh install stopped having it."""
    import asyncio
    import shutil
    import ssl
    import subprocess
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    if not shutil.which("openssl"):
        pytest.skip("needs the openssl command")
    pem, key = tmp_path / "ca.pem", tmp_path / "key.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=localhost", "-addext",
                    "subjectAltName=DNS:localhost,IP:127.0.0.1", "-keyout", str(key), "-out", str(pem)], check=True, capture_output=True)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = b'{"object": "list", "data": [{"id": "m", "object": "model", "created": 1, "owned_by": "x"}]}'
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(pem, key)
    server.socket = ctx.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setitem(sys.modules, "httpx", None)
    monkeypatch.setenv("DOCMEM_CA_BUNDLE", str(pem))
    base = f"https://127.0.0.1:{server.server_port}/v1"
    try:
        assert llm.openai_client(base, "k", "llm").models.list().data[0].id == "m"

        from docmem.enrich import Enricher

        async def names():
            client = Enricher(base, "k", "m")
            try:
                return [m.id async for m in client.client.models.list()]
            finally:
                await client.close()

        assert asyncio.run(names()) == ["m"]
        monkeypatch.delenv("DOCMEM_CA_BUNDLE")
        with pytest.raises(openai.APIConnectionError):
            llm.openai_client(base, "k", "llm").with_options(max_retries=0).models.list()
    finally:
        server.shutdown()


def test_chat_complete_is_thread_safe_for_usage_and_temperature():
    import threading
    from concurrent.futures import ThreadPoolExecutor

    chat = llm.Chat("http://llm.invalid/v1", "test-key", "pump-model")
    lock = threading.Lock()
    state = {"rejected_once": False, "seen_temp_false": False}

    def create(**kwargs):
        with lock:
            if "temperature" in kwargs and not state["rejected_once"]:
                state["rejected_once"] = True
                raise _bad_request("temperature is not supported")
        return _reply("ok", prompt=3, completion=2)

    chat.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    with ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(lambda _: chat.complete("s", "u"), range(40)))
    assert results == ["ok"] * 40
    assert chat._send_temperature is False
    assert chat.usage == {"calls": 40, "prompt_tokens": 120, "completion_tokens": 80}


def test_command_chat_complete_is_thread_safe_for_usage(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    monkeypatch.delenv("DOCMEM_API_BASE", raising=False)
    chat = llm.CommandChat(command="cat")
    with ThreadPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(lambda i: chat.complete("s", f"u{i}"), range(18)))
    assert len(results) == 18
    assert chat.usage["calls"] == 18

