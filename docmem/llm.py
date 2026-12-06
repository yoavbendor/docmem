"""The OpenAI-compatible chat endpoint the user names: --api-base, --api-key, --model (or DOCMEM_API_BASE,
DOCMEM_API_KEY, DOCMEM_MODEL). Nothing here is written to disk.

``DOCMEM_CA_BUNDLE`` names a PEM file of certificate authorities to trust for these calls, for a server
behind a corporate TLS proxy whose certificate is not in the bundle the client ships with."""
import json
import os
import re

import cognee_egress


def api_token(api_key: str | None, auth: str | None = None) -> str:
    """Resolve the configured API token without persisting it."""
    mode = auth if auth is not None else os.environ.get("DOCMEM_AUTH")
    if mode == "token-cmd":
        import shlex
        import subprocess

        cmd = os.environ.get("DOCMEM_TOKEN_CMD")
        if not cmd:
            raise SystemExit("docmem: DOCMEM_AUTH=token-cmd requires DOCMEM_TOKEN_CMD")
        token = subprocess.check_output(shlex.split(cmd), text=True).strip()
        if not token:
            raise SystemExit("docmem: DOCMEM_TOKEN_CMD returned an empty token")
        return token
    if mode == "local":
        return "none"
    return api_key or os.environ.get("DOCMEM_API_KEY") or "none"


def openai_client(api_base: str, api_key: str | None, role: str, auth: str | None = None):
    """An OpenAI client for ``api_base``, checked against the egress policy under ``role``."""
    from openai import OpenAI

    cognee_egress.check_url(api_base, role=role, method="POST")  # no-op without a policy
    http_client = None
    ca_bundle = os.environ.get("DOCMEM_CA_BUNDLE")
    if ca_bundle:
        import httpx

        if not os.path.isfile(ca_bundle):
            raise SystemExit(f"docmem: DOCMEM_CA_BUNDLE={ca_bundle} is not a file")
        http_client = httpx.Client(verify=ca_bundle)
    return OpenAI(base_url=api_base, api_key=api_token(api_key, auth=auth),
                  http_client=http_client)


def open_chat(
    api_base: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
    auth: str | None = None,
    llm_preset: str | None = None,
):
    """Return an external `Chat` when an API base is configured, or the bundled local
    Gemma 4 E2B `LocalChat` when no external API is configured (or `llm_preset == 'local'`).

    Looks up `Chat` at module level so tests that monkeypatch `docmem.llm.Chat` work unchanged.
    Never silently falls back to local Gemma 4 if an external API IS configured and fails."""
    if llm_preset == "local":
        from .local_llm import LocalChat

        return LocalChat(model=model)
    resolved_base = api_base or os.environ.get("DOCMEM_API_BASE")
    if resolved_base:
        return Chat(resolved_base, api_key, model, auth=auth)
    from .local_llm import LocalChat

    return LocalChat(model=model)


class Chat:
    def __init__(self, api_base=None, api_key=None, model=None, auth=None):
        self.api_base = api_base or os.environ.get("DOCMEM_API_BASE")
        self.model = model or os.environ.get("DOCMEM_MODEL")
        if not self.api_base or not self.model:
            raise SystemExit("docmem: answering needs --api-base and --model (or DOCMEM_API_BASE, DOCMEM_MODEL)")
        self.client = openai_client(self.api_base, api_key, role="llm", auth=auth)
        self.usage = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0}

    @classmethod
    def from_config(
        cls,
        api_base: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        auth: str | None = None,
        llm_preset: str | None = None,
    ):
        """Return an external `Chat` when an API base is configured, or the bundled local
        Gemma 4 E2B `LocalChat` when no external API is configured (or `llm_preset == 'local'`).

        Never silently falls back to local Gemma 4 if an external API IS configured and fails."""
        return open_chat(api_base, api_key, model, auth=auth, llm_preset=llm_preset)

    def complete(
        self,
        system: str,
        user: str,
        max_tokens: int | None = 600,
        reasoning_effort: str | None = None,
    ) -> str:
        from openai import BadRequestError

        kwargs: dict = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        if getattr(self, "_send_temperature", True):
            kwargs["temperature"] = 0
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        effort = reasoning_effort or os.environ.get("DOCMEM_REASONING_EFFORT")
        if effort:
            kwargs["reasoning_effort"] = effort
        try:
            try:
                r = self.client.chat.completions.create(**kwargs)
            except BadRequestError as e:
                # Newer models (e.g. claude-haiku-5-5) reject `temperature`; drop it for this Chat.
                if "temperature" in kwargs and "temperature" in str(e).lower():
                    self._send_temperature = False
                    kwargs.pop("temperature")
                    r = self.client.chat.completions.create(**kwargs)
                else:
                    raise
        except BadRequestError as e:
            message = str(e)
            low = message.lower()
            if (
                "maximum context length" in low
                or "context_length_exceeded" in low
                or "longer than the context length" in low
            ):
                raise SystemExit(f"docmem: answer exceeds the model context: {message}\n"
                                 "Use fewer passages with -k, or increase the local server context. "
                                 "Fewer passages can miss relevant evidence.") from None
            raise
        self.usage["calls"] += 1
        if r.usage:
            self.usage["prompt_tokens"] += r.usage.prompt_tokens or 0
            self.usage["completion_tokens"] += r.usage.completion_tokens or 0
        text = (r.choices[0].message.content or "").strip()
        if not text:
            raise ValueError(f"the model returned an empty answer (finish reason: {r.choices[0].finish_reason})")
        return text

    def complete_json(self, system: str, user: str, max_tokens: int = 400):
        text = self.complete(system, user, max_tokens)
        m = re.search(r"\{.*\}|\[.*\]", text, re.S)
        if not m:
            raise ValueError(f"the model did not answer with JSON: {text[:200]!r}")
        return json.loads(m.group(0))
