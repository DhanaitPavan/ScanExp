import json
import re
from typing import Any, Protocol

import httpx

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger("scanexp.llm")

_JSON_BLOCK_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.S)


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object cleanly from raw LLM output (handling optional markdown fences)."""
    cleaned = raw_text.strip()
    fence_match = _JSON_BLOCK_RE.search(cleaned)
    if fence_match:
        cleaned = fence_match.group(1)
    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise ValueError("LLM response root must be a JSON object.")
    return parsed


class LlmProvider(Protocol):
    """Modular provider interface for structured JSON reasoning."""

    provider_name: str
    model_name: str
    is_configured: bool

    async def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
    ) -> dict[str, Any]: ...

    async def generate_text(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
    ) -> str: ...


class EvidenceOnlyProvider:
    """Deterministic fallback used when no external LLM provider is configured.

    Never invents scientific findings, quantities, or citations.
    """

    provider_name = "evidence_only"
    model_name = "deterministic-v1"
    is_configured = False

    async def generate_json(
        self,
        *,
        system_prompt: str,  # noqa: ARG002
        user_prompt: str,  # noqa: ARG002
        temperature: float = 0.0,  # noqa: ARG002
    ) -> dict[str, Any]:
        return {}

    async def generate_text(
        self,
        *,
        system_prompt: str,  # noqa: ARG002
        messages: list[dict[str, str]],
        temperature: float = 0.2,  # noqa: ARG002
    ) -> str:
        last = messages[-1]["content"] if messages else ""
        return (
            "No LLM API key is configured in `backend/.env` (`LLM_PROVIDER=none`).\n\n"
            f"**Extracted text received:**\n> {last[:800]}"
        )


class OpenAICompatibleProvider:
    """REST adapter for OpenAI or any OpenAI-compatible chat-completions endpoint."""

    provider_name = "openai"

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "gpt-4o-mini",
        base_url: str = "https://api.openai.com/v1",
        provider_name: str = "openai",
        timeout_seconds: float = 30.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self.provider_name = provider_name
        self.model_name = model or "gpt-4o-mini"
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._http_client = http_client
        self.is_configured = bool(api_key)

    async def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
    ) -> dict[str, Any]:
        payload = {
            "model": self.model_name,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        owns_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(timeout=self._timeout)
        try:
            resp = await client.post(
                f"{self._base_url}/chat/completions",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            return extract_json_object(str(content))
        finally:
            if owns_client:
                await client.aclose()

    async def generate_text(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
    ) -> str:
        payload = {
            "model": self.model_name,
            "temperature": temperature,
            "messages": [{"role": "system", "content": system_prompt}, *messages],
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        owns_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(timeout=self._timeout)
        try:
            resp = await client.post(
                f"{self._base_url}/chat/completions",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            return str(data["choices"][0]["message"]["content"]).strip()
        finally:
            if owns_client:
                await client.aclose()


class GeminiProvider:
    """REST adapter for Google Gemini generateContent API with JSON output mode."""

    provider_name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "gemini-2.0-flash",
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        timeout_seconds: float = 30.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self.model_name = model or "gemini-2.0-flash"
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._http_client = http_client
        self.is_configured = bool(api_key)

    async def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
    ) -> dict[str, Any]:
        url = f"{self._base_url}/models/{self.model_name}:generateContent"
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "responseMimeType": "application/json",
            },
        }
        owns_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(timeout=self._timeout)
        try:
            resp = await client.post(url, params={"key": self._api_key}, json=payload)
            resp.raise_for_status()
            data = resp.json()
            content = data["candidates"][0]["content"]["parts"][0]["text"]
            return extract_json_object(str(content))
        finally:
            if owns_client:
                await client.aclose()

    async def generate_text(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
    ) -> str:
        url = f"{self._base_url}/models/{self.model_name}:generateContent"
        contents = [
            {
                "role": "model" if m["role"] == "assistant" else "user",
                "parts": [{"text": m["content"]}],
            }
            for m in messages
        ]
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": {"temperature": temperature},
        }
        owns_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(timeout=self._timeout)
        try:
            resp = await client.post(url, params={"key": self._api_key}, json=payload)
            resp.raise_for_status()
            data = resp.json()
            return str(data["candidates"][0]["content"]["parts"][0]["text"]).strip()
        finally:
            if owns_client:
                await client.aclose()


class AnthropicProvider:
    """REST adapter for Anthropic Messages API returning structured JSON."""

    provider_name = "anthropic"

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "claude-3-5-sonnet-latest",
        base_url: str = "https://api.anthropic.com/v1",
        timeout_seconds: float = 30.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self.model_name = model or "claude-3-5-sonnet-latest"
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._http_client = http_client
        self.is_configured = bool(api_key)

    async def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
    ) -> dict[str, Any]:
        payload = {
            "model": self.model_name,
            "max_tokens": 2048,
            "temperature": temperature,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        headers = {
            "x-api-key": self._api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        owns_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(timeout=self._timeout)
        try:
            resp = await client.post(
                f"{self._base_url}/messages",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            text = data["content"][0]["text"]
            return extract_json_object(str(text))
        finally:
            if owns_client:
                await client.aclose()

    async def generate_text(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
    ) -> str:
        payload = {
            "model": self.model_name,
            "max_tokens": 2048,
            "temperature": temperature,
            "system": system_prompt,
            "messages": messages,
        }
        headers = {
            "x-api-key": self._api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        owns_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(timeout=self._timeout)
        try:
            resp = await client.post(
                f"{self._base_url}/messages",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            return str(data["content"][0]["text"]).strip()
        finally:
            if owns_client:
                await client.aclose()


def get_llm_provider(
    settings: Settings,
    *,
    http_client: httpx.AsyncClient | None = None,
) -> LlmProvider:
    """Resolve the configured modular LLM provider cleanly from backend-only Settings."""
    choice = (settings.llm_provider or "none").strip().lower()
    api_key = (settings.llm_api_key or "").strip()

    if choice == "none" or not api_key:
        if choice != "none" and not api_key:
            logger.warning(
                "LLM provider configured without API key; falling back to evidence_only",
                extra={"fields": {"provider": choice}},
            )
        return EvidenceOnlyProvider()

    if choice in {"openai", "openai_compatible"}:
        return OpenAICompatibleProvider(
            api_key=api_key,
            model=settings.llm_model or "gpt-4o-mini",
            base_url=settings.llm_base_url or "https://api.openai.com/v1",
            timeout_seconds=settings.llm_timeout_seconds,
            http_client=http_client,
        )
    if choice == "groq":
        return OpenAICompatibleProvider(
            api_key=api_key,
            model=settings.llm_model or "qwen/qwen3.8-27b",
            base_url=settings.llm_base_url or "https://api.groq.com/openai/v1",
            provider_name="groq",
            timeout_seconds=settings.llm_timeout_seconds,
            http_client=http_client,
        )
    if choice == "gemini":
        return GeminiProvider(
            api_key=api_key,
            model=settings.llm_model or "gemini-2.0-flash",
            base_url=settings.llm_base_url or "https://generativelanguage.googleapis.com/v1beta",
            timeout_seconds=settings.llm_timeout_seconds,
            http_client=http_client,
        )
    if choice == "anthropic":
        return AnthropicProvider(
            api_key=api_key,
            model=settings.llm_model or "claude-3-5-sonnet-latest",
            base_url=settings.llm_base_url or "https://api.anthropic.com/v1",
            timeout_seconds=settings.llm_timeout_seconds,
            http_client=http_client,
        )

    logger.warning(
        "Unknown LLM provider; falling back to evidence_only",
        extra={"fields": {"provider": choice}},
    )
    return EvidenceOnlyProvider()
