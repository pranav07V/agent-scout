"""Offline unit tests for LLMRouter: failover, cooldown, schema retry, cache, budgets, doctor."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import httpx

from scout.cli import cmd_doctor
from scout.llm.router import LLMRouter
from scout.llm.schemas import InjectionVerdict
from scout.memory.db import ScoutDB


def _make_llm_cfg() -> dict:
    return {
        "default_cooldown_seconds": 120,
        "quota_cooldown_seconds": 3600,
        "tiers": {
            "reasoning": [
                {"provider": "gemini", "model": "gemini-4-hydrogen", "daily_request_cap": 2},
                {"provider": "groq", "model": "openai/gpt-oss-120b", "daily_request_cap": 5},
                {
                    "provider": "openrouter",
                    "model": "meta-llama/llama-3.3-70b-instruct:free",
                    "daily_request_cap": 5,
                },
            ]
        },
    }


class TestLLMRouter(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db = ScoutDB(Path(self.tmp.name) / "scout.sqlite")

    def tearDown(self) -> None:
        self.db.close()
        self.tmp.cleanup()

    def test_429_cooldown_and_failover_to_groq(self) -> None:
        calls: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request.url.host)
            if "googleapis.com" in request.url.host:
                return httpx.Response(429, text="RESOURCE_EXHAUSTED quota")
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "injection_suspected": False,
                                        "confidence": 0.95,
                                        "evidence": [],
                                        "summary": "Clean skill.",
                                    }
                                )
                            }
                        }
                    ],
                    "usage": {"prompt_tokens": 50, "completion_tokens": 20},
                },
            )

        env = {"GEMINI_API_KEY": "fake-gem", "GROQ_API_KEY": "fake-groq", "OPENROUTER_API_KEY": ""}
        with mock.patch.dict(os.environ, env, clear=False):
            client = httpx.Client(transport=httpx.MockTransport(handler))
            router = LLMRouter(self.db, _make_llm_cfg(), client=client)
            res, used = router.complete(
                task="vet_injection",
                tier="reasoning",
                system_prompt="audit",
                user_prompt="check me",
                schema=InjectionVerdict,
            )
            self.assertIsNotNone(res)
            self.assertFalse(res.injection_suspected)
            self.assertEqual(used, "groq:openai/gpt-oss-120b")
            self.assertTrue(self.db.is_in_cooldown("gemini", "gemini-4-hydrogen"))

            # Second identical call hits SQLite cache (zero extra HTTP requests!)
            before = len(calls)
            res2, used2 = router.complete(
                task="vet_injection",
                tier="reasoning",
                system_prompt="audit",
                user_prompt="check me",
                schema=InjectionVerdict,
            )
            self.assertEqual(used2, "cache")
            self.assertEqual(len(calls), before)
            self.assertIsNotNone(res2)

    def test_malformed_json_retries_once_and_never_crashes(self) -> None:
        attempts = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            attempts["n"] += 1
            if attempts["n"] == 1:
                # Bad non-JSON output on first attempt
                return httpx.Response(
                    200,
                    json={"choices": [{"message": {"content": "NOT JSON AT ALL"}}]},
                )
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "injection_suspected": True,
                                        "confidence": 0.9,
                                        "evidence": ["ignore previous"],
                                        "summary": "Flagged.",
                                    }
                                )
                            }
                        }
                    ]
                },
            )

        with mock.patch.dict(
            os.environ,
            {"GEMINI_API_KEY": "", "GROQ_API_KEY": "fake-groq", "OPENROUTER_API_KEY": ""},
        ):
            client = httpx.Client(transport=httpx.MockTransport(handler))
            router = LLMRouter(self.db, _make_llm_cfg(), client=client)
            res, used = router.complete(
                task="vet_injection",
                tier="reasoning",
                system_prompt="audit",
                user_prompt="bad text",
                schema=InjectionVerdict,
            )
            self.assertIsNotNone(res)
            self.assertTrue(res.injection_suspected)
            self.assertEqual(attempts["n"], 2)
            self.assertIn("groq", used)

    def test_all_garbage_json_returns_none_cleanly(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"choices": [{"message": {"content": "{broken"}}]})

        with mock.patch.dict(
            os.environ,
            {"GEMINI_API_KEY": "", "GROQ_API_KEY": "fake-groq", "OPENROUTER_API_KEY": ""},
        ):
            client = httpx.Client(transport=httpx.MockTransport(handler))
            router = LLMRouter(self.db, _make_llm_cfg(), client=client)
            res, used = router.complete(
                task="vet_injection",
                tier="reasoning",
                system_prompt="audit",
                user_prompt="x",
                schema=InjectionVerdict,
            )
            self.assertIsNone(res)
            self.assertEqual(used, "")

    def test_doctor_works_with_single_key(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        with mock.patch.dict(
            os.environ,
            {
                "GEMINI_API_KEY": "fake-gem",
                "GROQ_API_KEY": "",
                "OPENROUTER_API_KEY": "",
                "OLLAMA_BASE_URL": "",
            },
        ):
            out = cmd_doctor(str(repo_root))
            self.assertTrue(out["ready"])
            self.assertGreater(len(out["providers"]), 0)


if __name__ == "__main__":
    unittest.main()
