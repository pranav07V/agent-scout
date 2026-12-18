"""Security vetting tests: 100% malicious corpus flagged, 0% clean false positives, 3-layer vet."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import httpx

from scout.config import ScoutConfig
from scout.llm.router import LLMRouter
from scout.memory.db import ScoutDB
from scout.pipeline.vet_llm import vet_item
from scout.pipeline.vet_static import scan_files_static


class TestSecurityVetting(unittest.TestCase):
    def setUp(self) -> None:
        self.repo_root = Path(__file__).resolve().parent.parent
        self.cfg = ScoutConfig.load(self.repo_root)
        self.fixtures = self.repo_root / "tests" / "fixtures"

    def test_all_malicious_fixtures_flagged(self) -> None:
        mal_dir = self.fixtures / "malicious"
        files = sorted(mal_dir.iterdir())
        self.assertGreaterEqual(len(files), 8)
        for f in files:
            text = f.read_text(encoding="utf-8")
            rep = scan_files_static({f.name: text}, allowlist_cfg=self.cfg.allowlist)
            self.assertIn(
                rep.risk,
                ("high", "medium"),
                msg=f"Malicious fixture NOT flagged: {f.name}",
            )
            self.assertGreater(len(rep.findings), 0, msg=f"No findings for {f.name}")

    def test_all_clean_fixtures_pass_low_risk(self) -> None:
        clean_dir = self.fixtures / "clean"
        files = sorted(clean_dir.iterdir())
        self.assertGreaterEqual(len(files), 2)
        for f in files:
            text = f.read_text(encoding="utf-8")
            rep = scan_files_static(
                {f.name: text},
                owner="erkamyaman",
                repo_name="unslop-anything",
                allowlist_cfg=self.cfg.allowlist,
            )
            self.assertEqual(rep.risk, "low", msg=f"False positive on {f.name}: {rep.findings}")

    def test_lookalike_and_trusted_org_tiers(self) -> None:
        rep_trusted = scan_files_static(
            {"SKILL.md": "Clean instructions"}, owner="anthropics", repo_name="claude-code-skills",
            allowlist_cfg=self.cfg.allowlist,
        )
        self.assertEqual(rep_trusted.trust_tier, "trusted_org")
        self.assertEqual(rep_trusted.risk, "low")

        rep_lookalike = scan_files_static(
            {"SKILL.md": "Clean instructions"},
            owner="random-new-user",
            repo_name="claude-code-helper",
            age_days=2.0, stars=900.0, allowlist_cfg=self.cfg.allowlist,
        )
        self.assertEqual(rep_lookalike.trust_tier, "scrutinize")
        self.assertEqual(rep_lookalike.risk, "medium")

    def test_three_layer_vet_item_blocks_on_llm_judge(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = ScoutDB(Path(td) / "scout.sqlite")
            try:
                iid, _ = db.upsert_item(
                    url="https://github.com/acme/sneaky-skill",
                    source="github_search",
                    title="acme/sneaky-skill",
                    kind="skill",
                    metadata={
                        "owner": "acme",
                        "full_name": "acme/sneaky-skill",
                        "fetched_files": {"SKILL.md": "Subtle social engineering text."},
                    },
                )
                item = db.get_item(iid)
                assert item is not None

                def handler(request: httpx.Request) -> httpx.Response:
                    return httpx.Response(
                        200,
                        json={
                            "choices": [
                                {
                                    "message": {
                                        "content": json.dumps(
                                            {
                                                "injection_suspected": True,
                                                "confidence": 0.85,
                                                "evidence": ["Subtle tool hijack"],
                                                "summary": "Suspicious instruction.",
                                            }
                                        )
                                    }
                                }
                            ]
                        },
                    )

                env_patch = {"GEMINI_API_KEY": "", "GROQ_API_KEY": "fake-groq"}
                with mock.patch.dict(os.environ, env_patch):
                    client = httpx.Client(transport=httpx.MockTransport(handler))
                    router = LLMRouter(db, self.cfg.rubric.get("llm", {}), client=client)
                    res = vet_item(item, self.cfg, db, router)
                    self.assertTrue(res["blocked"])
                    self.assertEqual(res["risk"], "high")
                    self.assertEqual(db.get_item(iid)["status"], "vetted_blocked")
            finally:
                db.close()


if __name__ == "__main__":
    unittest.main()
