"""HTTP adapters for Gemini, OpenAI-compatible providers (Groq/OpenRouter/Ollama), & Guard."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

import httpx


@dataclass
class ProviderCallResult:
    ok: bool
    text: str = ""
    status_code: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    retry_after_seconds: int | None = None
    is_quota_exhausted: bool = False
    error: str = ""


def _parse_retry_after(headers: httpx.Headers) -> int | None:
    raw = headers.get("retry-after")
    if not raw:
        return None
    try:
        return max(1, int(float(raw)))
    except ValueError:
        return None


def _is_quota_error(body_text: str) -> bool:
    low = (body_text or "").lower()
    return any(k in low for k in ("resource_exhausted", "daily", "quota", "limit: 0", "tpd", "rpd"))


def provider_has_credentials(provider: str) -> tuple[bool, str]:
    if provider == "gemini":
        ok = bool(os.environ.get("GEMINI_API_KEY", "").strip())
        return ok, "GEMINI_API_KEY"
    if provider in ("groq", "groq_prompt_guard"):
        ok = bool(os.environ.get("GROQ_API_KEY", "").strip())
        return ok, "GROQ_API_KEY"
    if provider == "openrouter":
        ok = bool(os.environ.get("OPENROUTER_API_KEY", "").strip())
        return ok, "OPENROUTER_API_KEY"
    if provider == "ollama":
        ok = bool(os.environ.get("OLLAMA_BASE_URL", "").strip())
        return ok, "OLLAMA_BASE_URL"
    return False, "UNKNOWN"


def call_provider(
    *,
    provider: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    client: httpx.Client,
    timeout: float = 55.0,
) -> ProviderCallResult:
    """Executes a single tool-free JSON completion call against the named provider."""
    if provider == "gemini":
        return _call_gemini(model, system_prompt, user_prompt, client, timeout)
    if provider == "groq":
        return _call_openai_compat(
            base_url="https://api.groq.com/openai/v1",
            api_key=os.environ.get("GROQ_API_KEY", "").strip(),
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            client=client,
            timeout=timeout,
            json_mode=True,
        )
    if provider == "groq_prompt_guard":
        return _call_openai_compat(
            base_url="https://api.groq.com/openai/v1",
            api_key=os.environ.get("GROQ_API_KEY", "").strip(),
            model=model,
            system_prompt="",
            user_prompt=user_prompt[:1800],
            client=client,
            timeout=min(timeout, 25.0),
            json_mode=False,
        )
    if provider == "openrouter":
        return _call_openai_compat(
            base_url="https://openrouter.ai/api/v1",
            api_key=os.environ.get("OPENROUTER_API_KEY", "").strip(),
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            client=client,
            timeout=timeout,
            json_mode=True,
            extra_headers={
                "HTTP-Referer": "https://github.com/agent-scout",
                "X-Title": "agent-scout",
            },
        )
    if provider == "ollama":
        base_url = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1").rstrip("/")
        return _call_openai_compat(
            base_url=base_url,
            api_key="ollama",
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            client=client,
            timeout=timeout,
            json_mode=True,
        )
    return ProviderCallResult(ok=False, error=f"Unsupported provider: {provider}")


def _call_gemini(
    model: str,
    system_prompt: str,
    user_prompt: str,
    client: httpx.Client,
    timeout: float,
) -> ProviderCallResult:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return ProviderCallResult(ok=False, error="missing_api_key")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    gen_cfg: dict[str, Any] = {"responseMimeType": "application/json"}
    if model.startswith(("gemini-4-", "gemini-3.8-", "gemini-3.6-")):
        gen_cfg["thinkingConfig"] = {"thinkingLevel": "low"}
    payload: dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": gen_cfg,
    }
    if system_prompt:
        payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}
    try:
        resp = client.post(
            url,
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json=payload,
            timeout=timeout,
        )
    except httpx.HTTPError as exc:
        return ProviderCallResult(ok=False, error=f"http_error:{type(exc).__name__}")

    if resp.status_code != 200:
        return ProviderCallResult(
            ok=False,
            status_code=resp.status_code,
            retry_after_seconds=_parse_retry_after(resp.headers),
            is_quota_exhausted=resp.status_code == 429 and _is_quota_error(resp.text),
            error=f"http_{resp.status_code}",
        )
    try:
        body = resp.json()
        text = body["candidates"][0]["content"]["parts"][0]["text"]
        usage = body.get("usageMetadata", {})
        return ProviderCallResult(
            ok=True,
            text=str(text),
            status_code=200,
            tokens_in=int(usage.get("promptTokenCount", 0)),
            tokens_out=int(usage.get("candidatesTokenCount", 0)),
        )
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        return ProviderCallResult(ok=False, status_code=200, error=f"parse_error:{exc}")


def _call_openai_compat(
    *,
    base_url: str,
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    client: httpx.Client,
    timeout: float,
    json_mode: bool,
    extra_headers: dict[str, str] | None = None,
) -> ProviderCallResult:
    if not api_key:
        return ProviderCallResult(ok=False, error="missing_api_key")
    messages: list[dict[str, str]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": user_prompt})
    payload: dict[str, Any] = {"model": model, "messages": messages}
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    if extra_headers:
        headers.update(extra_headers)
    try:
        resp = client.post(
            f"{base_url}/chat/completions", headers=headers, json=payload, timeout=timeout
        )
    except httpx.HTTPError as exc:
        return ProviderCallResult(ok=False, error=f"http_error:{type(exc).__name__}")

    if resp.status_code != 200:
        return ProviderCallResult(
            ok=False,
            status_code=resp.status_code,
            retry_after_seconds=_parse_retry_after(resp.headers),
            is_quota_exhausted=resp.status_code == 429 and _is_quota_error(resp.text),
            error=f"http_{resp.status_code}",
        )
    try:
        body = resp.json()
        text = body["choices"][0]["message"]["content"]
        usage = body.get("usage", {})
        return ProviderCallResult(
            ok=True,
            text=str(text),
            status_code=200,
            tokens_in=int(usage.get("prompt_tokens", 0)),
            tokens_out=int(usage.get("completion_tokens", 0)),
        )
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        return ProviderCallResult(ok=False, status_code=200, error=f"parse_error:{exc}")
