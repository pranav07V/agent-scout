"""Contract tests between Scout's Telegram alerts/PRs and the Cloudflare callback worker."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tomllib
import unittest
from pathlib import Path
from unittest import mock

import httpx

from scout.pipeline.propose import open_github_pr, send_telegram_pr_alert

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKER_DIR = REPO_ROOT / "telegram-worker"


def _buttons(risk: str) -> list[dict]:
    sent: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"ok": True})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with mock.patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "1"}):
        send_telegram_pr_alert(
            slug="s", item={"risk": risk}, pr_number=9, pr_url="https://x/pull/9", client=client
        )
    return sent[0]["reply_markup"]["inline_keyboard"][0]


class TestTelegramContract(unittest.TestCase):
    def test_alert_buttons_match_worker_callbacks(self) -> None:
        low = _buttons("low")
        self.assertEqual(
            [b.get("callback_data") or b.get("url") for b in low],
            ["scout_merge:9", "https://x/pull/9", "scout_close:9"],
        )
        self.assertEqual(low[1]["text"], "🔍 View Diff")
        medium = _buttons("medium")
        self.assertEqual(
            [b.get("callback_data") or b.get("url") for b in medium],
            ["https://x/pull/9", "scout_close:9"],
        )

    def test_proposal_prs_are_labeled_with_risk(self) -> None:
        requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            path, method = request.url.path, request.method
            if path.endswith("/git/ref/heads/main"):
                return httpx.Response(200, json={"object": {"sha": "abc"}})
            if path.endswith("/git/refs") or (method == "PUT" and "/contents/" in path):
                return httpx.Response(201, json={})
            if method == "GET" and "/contents/" in path:
                return httpx.Response(404, json={})
            if path.endswith("/pulls") and method == "POST":
                return httpx.Response(201, json={"number": 12, "html_url": "https://x/pull/12"})
            if path.endswith("/issues/12/labels"):
                return httpx.Response(200, json=[])
            return httpx.Response(500)

        client = httpx.Client(transport=httpx.MockTransport(handler))
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "t"}):
            pr = open_github_pr(
                repo_slug="me/agent-scout",
                slug="x",
                title="t",
                body="b",
                files={"library/tools/x.md": "hi"},
                client=client,
                labels=["risk:medium"],
            )
        self.assertEqual(pr, {"number": 12, "html_url": "https://x/pull/12"})
        label_req = next(r for r in requests if r.url.path.endswith("/issues/12/labels"))
        self.assertEqual(json.loads(label_req.content), {"labels": ["risk:medium"]})

    def test_wrangler_toml_has_no_secrets(self) -> None:
        raw = (WORKER_DIR / "wrangler.toml").read_text(encoding="utf-8")
        self.assertEqual(
            tomllib.loads(raw),
            {
                "name": "agent-scout-telegram-bot",
                "main": "worker.js",
                "compatibility_date": "2026-12-01",
            },
        )

    def test_worker_and_readme_present(self) -> None:
        worker = (WORKER_DIR / "worker.js").read_text(encoding="utf-8")
        for needle in (
            "X-Telegram-Bot-Api-Secret-Token",
            "ALLOWED_USER_ID",
            '"agent-scout-telegram-bot"',
            "application/vnd.github+json",
        ):
            self.assertIn(needle, worker)
        readme = (WORKER_DIR / "README.md").read_text(encoding="utf-8")
        self.assertIn("setWebhook", readme)
        self.assertIn("Pull requests: Read & write", readme)

    @unittest.skipUnless(shutil.which("node"), "Node.js not installed")
    def test_worker_node_suite(self) -> None:
        proc = subprocess.run(
            ["node", "--test", "test/worker.test.mjs"],
            cwd=WORKER_DIR,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout[-3000:] + proc.stderr[-3000:])


if __name__ == "__main__":
    unittest.main()
