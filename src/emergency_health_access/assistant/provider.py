"""OpenRouter chat-completions client, restricted to free models by default.

This is the only module that knows about the provider. The adapter needs an
object with ``name`` and ``complete(messages, tools)``.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from typing import Any, Mapping

import httpx2

API_URL = "https://openrouter.ai/api/v1/chat/completions"
FREE_ROUTER = "openrouter/free"
# GLM is first because its free endpoint is on OpenRouter's zero-data-retention list.
DEFAULT_MODELS = (
    "z-ai/glm-5.3:free",
    "google/gemma-4-31b-it:free",
    "nvidia/nemotron-3.5-super-vl:free",
)
MAX_RESPONSE_BYTES = 2_000_000


class ProviderError(RuntimeError):
    """A provider failure with a stable code. Never carries provider text or credentials."""

    def __init__(self, code: str, *, retryable: bool = False):
        super().__init__(code)
        self.code = code
        self.retryable = retryable


@dataclass(frozen=True)
class ProviderConfig:
    api_key: str = field(repr=False)
    models: tuple[str, ...] = DEFAULT_MODELS
    timeout_s: float = 45.0
    max_tokens: int = 4000
    data_collection: str = "allow"

    def __post_init__(self):
        if not self.api_key.strip():
            raise ProviderError("PROVIDER_NOT_CONFIGURED")
        if (not self.models or not 0 < self.timeout_s <= 300 or not 0 < self.max_tokens <= 32000
                or self.data_collection not in {"allow", "deny"}
                # A paid model anywhere in the list could be billed through fallback.
                or any(m != FREE_ROUTER and not m.endswith(":free") for m in self.models)):
            raise ProviderError("PROVIDER_BAD_CONFIG")

    @classmethod
    def load(cls, secrets: Mapping[str, Any] | None = None) -> "ProviderConfig":
        """Read server-side settings. Pass ``st.secrets`` from Streamlit; the environment wins."""
        def get(name, default=""):
            value = os.environ.get(name)
            if not value and secrets is not None:
                try:
                    value = secrets.get(name)
                except FileNotFoundError:  # Streamlit raises this when no secrets file exists.
                    value = None
            return str(value or default).strip()

        models = tuple(m.strip() for m in get("ASK_GIS_MODELS").split(",") if m.strip())
        try:
            timeout = float(get("ASK_GIS_TIMEOUT_SECONDS", "45"))
            max_tokens = int(get("ASK_GIS_MAX_TOKENS", "4000"))
        except ValueError:
            raise ProviderError("PROVIDER_BAD_CONFIG") from None
        return cls(api_key=get("OPENROUTER_API_KEY"), models=models or DEFAULT_MODELS,
                   timeout_s=timeout, max_tokens=max_tokens,
                   data_collection=get("ASK_GIS_DATA_COLLECTION", "allow").lower())


def _status_error(status: int) -> ProviderError:
    if status in (401, 403):
        return ProviderError("PROVIDER_AUTH")
    if status in (402, 429):
        return ProviderError("PROVIDER_LIMIT_REACHED", retryable=True)
    if status in (408, 504):
        return ProviderError("PROVIDER_TIMEOUT", retryable=True)
    if status >= 500:
        return ProviderError("PROVIDER_UNAVAILABLE", retryable=True)
    return ProviderError("PROVIDER_BAD_REQUEST")


class OpenRouterProvider:
    name = "openrouter"

    def __init__(self, config: ProviderConfig, *, transport: httpx2.BaseTransport | None = None):
        self._config = config
        self._transport = transport

    def complete(self, messages: list[dict], tools: list[dict] | None = None) -> dict[str, Any]:
        """Return ``{"model", "content", "tool_calls": [{"name", "arguments"}]}``."""
        config = self._config
        body: dict[str, Any] = {
            "models": list(config.models), "messages": messages, "temperature": 0,
            "max_tokens": config.max_tokens, "reasoning": {"effort": "low"},
            "provider": {"data_collection": config.data_collection},
        }
        if tools:
            body.update(tools=tools, tool_choice="auto")
        payload = self._post(body)
        # Generation errors can arrive inside an HTTP 200 response.
        error = payload.get("error")
        if error:
            code = error.get("code") if isinstance(error, dict) else None
            raise _status_error(code if isinstance(code, int) else 502)
        try:
            choice = payload["choices"][0]
            if choice.get("error") or choice.get("finish_reason") == "error":
                raise ProviderError("PROVIDER_UNAVAILABLE", retryable=True)
            message = choice["message"]
            calls = [{"name": c["function"]["name"], "arguments": c["function"]["arguments"]}
                     for c in message.get("tool_calls") or []]
            content = message.get("content") or ""
        except (KeyError, IndexError, TypeError, AttributeError):
            raise ProviderError("PROVIDER_BAD_RESPONSE", retryable=True) from None
        # A length cut-off leaves partial arguments or a partial answer.
        if not isinstance(content, str) or choice.get("finish_reason") == "length":
            raise ProviderError("PROVIDER_BAD_RESPONSE", retryable=True)
        return {"model": str(payload.get("model") or config.models[0]),
                "content": content, "tool_calls": calls}

    def _post(self, body: dict) -> dict:
        # The read timeout alone is not enough: keep-alive bytes sent while a model
        # is queued would reset it, so the whole request also has a deadline.
        deadline = time.monotonic() + self._config.timeout_s
        chunks, size = [], 0
        try:
            with httpx2.Client(timeout=self._config.timeout_s, transport=self._transport) as client:
                with client.stream("POST", API_URL, json=body, headers={
                        "Authorization": f"Bearer {self._config.api_key}"}) as response:
                    if response.status_code != 200:
                        raise _status_error(response.status_code)
                    for chunk in response.iter_bytes():
                        size += len(chunk)
                        if time.monotonic() > deadline:
                            raise ProviderError("PROVIDER_TIMEOUT", retryable=True)
                        if size > MAX_RESPONSE_BYTES:
                            raise ProviderError("PROVIDER_BAD_RESPONSE")
                        chunks.append(chunk)
        except httpx2.TimeoutException:
            raise ProviderError("PROVIDER_TIMEOUT", retryable=True) from None
        except (httpx2.HTTPError, httpx2.InvalidURL, UnicodeError):
            raise ProviderError("PROVIDER_UNAVAILABLE", retryable=True) from None
        try:
            payload = json.loads(b"".join(chunks))
        except ValueError:
            payload = None
        if not isinstance(payload, dict):
            raise ProviderError("PROVIDER_BAD_RESPONSE", retryable=True)
        return payload
