"""Provider-agnostic LLMRouter with Pydantic validation, caching, cooldowns, and budgets."""

from __future__ import annotations

import hashlib
import json
import re
import time
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from scout.llm.providers import call_provider, provider_has_credentials
from scout.memory.db import ScoutDB

T = TypeVar("T", bound=BaseModel)

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.S)


def _strip_json_fences(raw: str) -> str:
    return _CODE_FENCE_RE.sub("", (raw or "").strip()).strip()


def _make_cache_key(task: str, tier: str, user_prompt: str, schema_name: str) -> str:
    digest = hashlib.sha256(f"{task}|{tier}|{schema_name}|{user_prompt}".encode()).hexdigest()
    return f"{task}:{digest[:24]}"


def _guard_verdict_is_flagged(verdict_text: str, threshold: float = 0.5) -> bool:
    """Prompt Guard may answer with a label (INJECTION/JAILBREAK/BENIGN) or a 0-1 score."""
    text = verdict_text.strip().upper()
    if "INJECTION" in text or "JAILBREAK" in text or "MALICIOUS" in text:
        return True
    try:
        return float(text) >= threshold
    except ValueError:
        return False


class LLMRouter:
    """Routes structured JSON LLM calls across configured free-tier provider chains."""

    def __init__(
        self,
        db: ScoutDB,
        llm_config: dict[str, Any],
        *,
        client: httpx.Client | None = None,
    ) -> None:
        self.db = db
        self.cfg = llm_config or {}
        self._own_client = client is None
        self.client = client or httpx.Client(timeout=55.0)
        self.default_cooldown = int(self.cfg.get("default_cooldown_seconds", 90))
        self.quota_cooldown = int(self.cfg.get("quota_cooldown_seconds", 3600))

    def close(self) -> None:
        if self._own_client:
            self.client.close()

    def _entries_for_tier(self, tier: str) -> list[dict[str, Any]]:
        tiers = self.cfg.get("tiers", {})
        return list(tiers.get(tier, []))

    def complete(
        self,
        *,
        task: str,
        tier: str,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
        use_cache: bool = True,
    ) -> tuple[T | None, str]:
        """Returns (validated_model_or_None, used_model_label). Never raises on bad JSON."""
        cache_key = _make_cache_key(task, tier, user_prompt, schema.__name__)
        if use_cache:
            cached = self.db.get_cache(cache_key)
            if cached is not None:
                try:
                    return schema.model_validate(cached), "cache"
                except ValidationError:
                    pass

        entries = self._entries_for_tier(tier)
        for entry in entries:
            provider = str(entry.get("provider", ""))
            model = str(entry.get("model", ""))
            daily_cap = int(entry.get("daily_request_cap", 100))
            if not provider or not model:
                continue

            has_key, _ = provider_has_credentials(provider)
            if not has_key:
                continue
            if self.db.is_in_cooldown(provider, model):
                continue
            if self.db.count_llm_calls_today(provider, model) >= daily_cap:
                continue

            # Retry once on malformed JSON with explicit validation hint
            prompt_for_attempt = user_prompt
            for attempt in range(2):
                t0 = time.monotonic()
                res = call_provider(
                    provider=provider,
                    model=model,
                    system_prompt=system_prompt,
                    user_prompt=prompt_for_attempt,
                    client=self.client,
                )
                latency_ms = int((time.monotonic() - t0) * 1000)

                if not res.ok:
                    self.db.log_llm_call(
                        provider=provider,
                        model=model,
                        task=task,
                        ok=False,
                        latency_ms=latency_ms,
                        error=res.error,
                    )
                    if res.status_code == 429:
                        cd = (
                            self.quota_cooldown
                            if res.is_quota_exhausted
                            else (res.retry_after_seconds or self.default_cooldown)
                        )
                        self.db.set_cooldown(provider, model, cd, reason=res.error)
                    elif res.status_code in (401, 403, 404):
                        self.db.set_cooldown(provider, model, self.quota_cooldown, reason=res.error)
                    break  # fail over to next provider in tier

                try:
                    cleaned = _strip_json_fences(res.text)
                    raw_obj = json.loads(cleaned)
                    validated = schema.model_validate(raw_obj)
                    self.db.log_llm_call(
                        provider=provider,
                        model=model,
                        task=task,
                        tokens_in=res.tokens_in,
                        tokens_out=res.tokens_out,
                        ok=True,
                        latency_ms=latency_ms,
                    )
                    if use_cache:
                        self.db.set_cache(
                            cache_key, task, f"{provider}:{model}", validated.model_dump()
                        )
                    return validated, f"{provider}:{model}"
                except (json.JSONDecodeError, ValidationError) as exc:
                    self.db.log_llm_call(
                        provider=provider,
                        model=model,
                        task=task,
                        tokens_in=res.tokens_in,
                        tokens_out=res.tokens_out,
                        ok=False,
                        latency_ms=latency_ms,
                        error=f"schema_error:{type(exc).__name__}",
                    )
                    if attempt == 0:
                        prompt_for_attempt = (
                            f"{user_prompt}\n\n"
                            "IMPORTANT: Your previous output failed strict JSON schema validation. "
                            f"Return ONLY a valid JSON object matching schema {schema.__name__}."
                        )
                        continue
                    break

        return None, ""

    def classify_prompt_injection_guard(self, text: str) -> tuple[bool | None, str]:
        """Calls Groq Prompt Guard 2 if configured. Returns (is_injection, label)."""
        entries = self._entries_for_tier("prompt_guard")
        for entry in entries:
            provider = str(entry.get("provider", ""))
            model = str(entry.get("model", ""))
            daily_cap = int(entry.get("daily_request_cap", 90))
            has_key, _ = provider_has_credentials(provider)
            if not has_key or self.db.is_in_cooldown(provider, model):
                continue
            if self.db.count_llm_calls_today(provider, model) >= daily_cap:
                continue
            t0 = time.monotonic()
            res = call_provider(
                provider=provider,
                model=model,
                system_prompt="",
                user_prompt=text[:1800],
                client=self.client,
            )
            latency_ms = int((time.monotonic() - t0) * 1000)
            if not res.ok:
                self.db.log_llm_call(
                    provider=provider,
                    model=model,
                    task="prompt_guard",
                    ok=False,
                    latency_ms=latency_ms,
                    error=res.error,
                )
                if res.status_code == 429:
                    self.db.set_cooldown(provider, model, self.default_cooldown, reason=res.error)
                continue
            self.db.log_llm_call(
                provider=provider,
                model=model,
                task="prompt_guard",
                tokens_in=res.tokens_in,
                tokens_out=res.tokens_out,
                ok=True,
                latency_ms=latency_ms,
            )
            verdict_text = res.text.strip().upper()
            label = f"{provider}:{model}:{verdict_text[:32]}"
            return _guard_verdict_is_flagged(verdict_text), label
        return None, "unavailable"

    def provider_status(self) -> list[dict[str, Any]]:
        """Diagnostic status table for `scout doctor` (never prints secret values)."""
        seen: set[tuple[str, str]] = set()
        rows: list[dict[str, Any]] = []
        for tier_name, entries in (self.cfg.get("tiers") or {}).items():
            for e in entries:
                prov = str(e.get("provider", ""))
                mod = str(e.get("model", ""))
                if (prov, mod) in seen:
                    continue
                seen.add((prov, mod))
                has_key, env_var = provider_has_credentials(prov)
                rows.append(
                    {
                        "tier": tier_name,
                        "provider": prov,
                        "model": mod,
                        "env_var": env_var,
                        "configured": has_key,
                        "in_cooldown": self.db.is_in_cooldown(prov, mod),
                        "calls_today": self.db.count_llm_calls_today(prov, mod),
                        "daily_cap": int(e.get("daily_request_cap", 100)),
                    }
                )
        return rows
