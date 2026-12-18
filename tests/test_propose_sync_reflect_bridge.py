"""Tests for propose, Telegram risk gating, Windows/POSIX sync, reflect, and PC bridge."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import httpx

from scout.config import ScoutConfig
from scout.llm.router import LLMRouter
from scout.memory.db import ScoutDB
from scout.memory.reflect import run_reflect
from scout.pipeline.propose import build_library_files, send_telegram_pr_alert
from scout.sync.symlink import is_link_or_junction, sync_skills
from scout.sync.targets import SyncTarget

# Allow importing standalone bridge/scout_bridge.py
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "bridge"))
import scout_bridge  # noqa: E402


class TestProposeSyncReflectBridge(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = ScoutDB(self.root / "memory" / "scout.sqlite")
        self.base_cfg = ScoutConfig.load(Path(__file__).resolve().parent.parent)
        self.cfg = ScoutConfig(
            repo_root=self.root,
            sources=self.base_cfg.sources,
            targets=self.base_cfg.targets,
            rubric=self.base_cfg.rubric,
            allowlist=self.base_cfg.allowlist,
        )

    def tearDown(self) -> None:
        self.db.close()
        self.tmp.cleanup()

    def test_curation_first_preserves_human_skill_md_and_pins_sha(self) -> None:
        router = LLMRouter(self.db, self.cfg.rubric.get("llm", {}))
        try:
            item = {
                "id": "i1",
                "kind": "skill",
                "url": "https://github.com/erkamyaman/unslop-anything",
                "title": "erkamyaman/unslop-anything",
                "risk": "low",
                "commit_sha": "abc123def456",
                "metadata_json": json.dumps(
                    {
                        "skill_paths": ["SKILL.md"],
                        "fetched_files": {"SKILL.md": "---\nname: unslop\n---\n# Real Human Skill"},
                        "trust_tier": "standard",
                    }
                ),
            }
            slug, files = build_library_files(item, router)
            self.assertEqual(slug, "unslop-anything")
            self.assertIn("library/skills/unslop-anything/SKILL.md", files)
            self.assertIn("library/skills/unslop-anything/.scout-meta.yaml", files)
            meta_txt = files["library/skills/unslop-anything/.scout-meta.yaml"]
            self.assertIn("bot_written: false", meta_txt)
            self.assertIn("abc123def456", files["library/skills/unslop-anything/.scout-meta.yaml"])
        finally:
            router.close()

    def test_telegram_alert_omits_merge_button_for_medium_risk(self) -> None:
        sent_payloads: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            sent_payloads.append(json.loads(request.content.decode("utf-8")))
            return httpx.Response(200, json={"ok": True})

        client = httpx.Client(transport=httpx.MockTransport(handler))
        with mock.patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "tok", "TELEGRAM_CHAT_ID": "123"}):
            send_telegram_pr_alert(
                slug="safe-skill",
                item={"risk": "low", "score": 8.5, "summary": "Low risk"},
                pr_number=10,
                pr_url="https://github.com/u/r/pull/10",
                client=client,
            )
            send_telegram_pr_alert(
                slug="med-skill",
                item={"risk": "medium", "score": 7.5, "summary": "Medium risk"},
                pr_number=11,
                pr_url="https://github.com/u/r/pull/11",
                client=client,
            )

        low_buttons = sent_payloads[0]["reply_markup"]["inline_keyboard"][0]
        med_buttons = sent_payloads[1]["reply_markup"]["inline_keyboard"][0]
        self.assertTrue(any("scout_merge:10" == b.get("callback_data") for b in low_buttons))
        self.assertFalse(any("scout_merge" in str(b.get("callback_data", "")) for b in med_buttons))

    def test_sync_preserves_user_dir_and_links_approved_skill(self) -> None:
        # Create approved skill in library/skills/
        sk = self.root / "library" / "skills" / "unslop-anything"
        sk.mkdir(parents=True)
        (sk / "SKILL.md").write_text("---\nname: unslop-anything\n---\n", encoding="utf-8")

        # Create a conflicting manual skill directory in target (must NOT be overwritten!)
        manual_sk = self.root / "library" / "skills" / "my-manual-skill"
        manual_sk.mkdir(parents=True)
        (manual_sk / "SKILL.md").write_text("---\nname: my-manual-skill\n---\n", encoding="utf-8")

        target_dir = self.root / "fake_claude_skills"
        (target_dir / "my-manual-skill").mkdir(parents=True)
        (target_dir / "my-manual-skill" / "SKILL.md").write_text("USER OWNED", encoding="utf-8")

        target = SyncTarget(name="claude_code", path=target_dir, enabled=True)

        # Dry-run creates nothing
        dry = sync_skills(self.cfg, apply=False, targets_override=[target])
        self.assertEqual(dry["mode"], "dry_run")
        self.assertFalse((target_dir / "unslop-anything").exists())

        # Apply creates link and preserves user-owned directory
        applied = sync_skills(self.cfg, apply=True, targets_override=[target])
        self.assertEqual(applied["mode"], "apply")
        self.assertTrue(is_link_or_junction(target_dir / "unslop-anything"))
        self.assertEqual((target_dir / "my-manual-skill" / "SKILL.md").read_text(), "USER OWNED")
        self.assertEqual(len(applied["skipped"]), 1)

    def test_reflect_updates_lessons_and_rubric(self) -> None:
        (self.root / "config").mkdir(parents=True, exist_ok=True)
        (self.root / "config" / "rubric.yaml").write_text(
            "source_weights:\n  hn: 1.0\n", encoding="utf-8"
        )
        iid, _ = self.db.upsert_item(
            url="https://github.com/a/b", source="hn", title="a/b", kind="skill"
        )
        self.db.record_feedback(iid, "merged", pr_number=1)

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "new_lessons": [
                                            "HN Show HN skill repos have high approval."
                                        ],
                                        "retire_lessons": [],
                                        "source_weight_adjustments": {"hn": 1.25},
                                        "rationale": "100% merge rate from HN this week.",
                                    }
                                )
                            }
                        }
                    ]
                },
            )

        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "", "GROQ_API_KEY": "fake-groq"}):
            client = httpx.Client(transport=httpx.MockTransport(handler))
            router = LLMRouter(self.db, self.cfg.rubric.get("llm", {}), client=client)
            res = run_reflect(self.cfg, self.db, router, apply_local=True)
            self.assertEqual(res["status"], "ok")
            self.assertIn("HN Show HN", self.cfg.lessons_path.read_text(encoding="utf-8"))

    def test_pc_bridge_filters_and_scrubs_private_data(self) -> None:
        vault_items = [
            {
                "id": "v02",
                "title": "Unslop Anything by @liambraus",
                "category": "tool_demo",
                "summary": "An AI skill compatible with Claude Code and Codex.",
                "key_takeaways": ["33 design rules"],
                "post_url": "https://x.com/liambraus/status/2133169812402733429",
                "resource_urls": ["https://github.com/erkamyaman/unslop-anything"],
                "screenshot_path": "artifacts/x_captures/2026-12-17/2133169812402733429.jpg",
            },
            {
                "id": "v99",
                "title": "Personal gym note",
                "category": "learning_guide",
                "summary": "Nothing related to skills.",
                "resource_urls": [],
            },
        ]

        captured: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            captured.append(json.loads(request.content.decode("utf-8")))
            return httpx.Response(204)

        client = httpx.Client(transport=httpx.MockTransport(handler))
        res = scout_bridge.forward_to_scout(
            vault_items,
            mode="dispatch",
            repo_slug="alice/agent-scout",
            token="github_pat_fake",
            client=client,
        )
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["forwarded"], 1)
        self.assertEqual(res["skipped"], 1)
        sent_str = json.dumps(captured[0])
        self.assertIn("erkamyaman/unslop-anything", sent_str)
        # Strict privacy verification: zero X handles, zero screenshot paths, zero x.com links
        self.assertNotIn("@liambraus", sent_str)
        self.assertNotIn("screenshot_path", sent_str)
        self.assertNotIn("x_captures", sent_str)
        self.assertNotIn("x.com", sent_str)


if __name__ == "__main__":
    unittest.main()
