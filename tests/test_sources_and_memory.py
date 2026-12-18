"""Offline tests for all source adapters, idempotent discovery, fault isolation, and dedupe."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import httpx

from scout.config import ScoutConfig
from scout.memory.db import ScoutDB
from scout.pipeline.dedupe import compute_heuristic_score
from scout.sources.bluesky import fetch_bluesky
from scout.sources.discovery import run_discover
from scout.sources.doc_watcher import fetch_doc_changes
from scout.sources.inbox import parse_dispatch_payload


class TestSourcesAndMemory(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db = ScoutDB(Path(self.tmp.name) / "scout.sqlite")
        self.repo_root = Path(__file__).resolve().parent.parent
        self.cfg = ScoutConfig.load(self.repo_root)

    def tearDown(self) -> None:
        self.db.close()
        self.tmp.cleanup()

    def test_bluesky_never_sends_cursor_param(self) -> None:
        seen_params: list[dict[str, str]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen_params.append(dict(request.url.params))
            return httpx.Response(
                200,
                json={
                    "posts": [
                        {
                            "author": {"handle": "builder.bsky.social"},
                            "likeCount": 42,
                            "repostCount": 7,
                            "record": {
                                "text": (
                                    "Check out this SKILL.md pack "
                                    "https://github.com/acme/great-skill"
                                )
                            },
                        }
                    ]
                },
            )

        client = httpx.Client(transport=httpx.MockTransport(handler))
        cands = fetch_bluesky(["SKILL.md"], client=client)
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0].url, "https://github.com/acme/great-skill")
        self.assertNotIn("cursor", seen_params[0])

    def test_doc_watcher_only_emits_on_change_after_baseline(self) -> None:
        version = {"v": 1}

        def handler(request: httpx.Request) -> httpx.Response:
            body = f"<html><body>Docs version {version['v']}</body></html>"
            return httpx.Response(200, text=body)

        client = httpx.Client(transport=httpx.MockTransport(handler))
        docs = [{"name": "Antigravity Docs", "url": "https://antigravity.google/docs/skills/"}]

        # Run 1: baseline saved, 0 change events
        first = fetch_doc_changes(docs, db=self.db, client=client)
        self.assertEqual(len(first), 0)

        # Run 2: unchanged -> 0 events
        second = fetch_doc_changes(docs, db=self.db, client=client)
        self.assertEqual(len(second), 0)

        # Run 3: changed -> 1 event
        version["v"] = 2
        third = fetch_doc_changes(docs, db=self.db, client=client)
        self.assertEqual(len(third), 1)
        self.assertEqual(third[0].source, "doc_watcher")

    def test_dispatch_payload_parsing(self) -> None:
        payload = json.dumps(
            {
                "items": [
                    {
                        "url": "https://github.com/erkamyaman/unslop-anything",
                        "title": "Unslop Anything",
                        "kind_hint": "skill",
                        "summary": "AI skill to strip generic UI slop.",
                    }
                ]
            }
        )
        cands = parse_dispatch_payload(payload)
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0].source, "pc_signal")
        self.assertEqual(cands[0].metadata["full_name"], "erkamyaman/unslop-anything")

    def test_discover_is_idempotent_and_fault_isolated(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            u = str(request.url)
            if "hn.algolia.com" in u:
                # Simulate a broken HN adapter; others must still run!
                raise httpx.ConnectError("simulated outage")
            if "api.github.com/search/repositories" in u:
                return httpx.Response(
                    200,
                    json={
                        "items": [
                            {
                                "full_name": "acme/claude-refactor-skill",
                                "html_url": "https://github.com/acme/claude-refactor-skill",
                                "description": "Focused Claude Code skill",
                                "stargazers_count": 120,
                                "created_at": "2026-08-01T00:00:00Z",
                                "pushed_at": "2026-12-17T00:00:00Z",
                                "default_branch": "main",
                                "topics": ["agent-skills"],
                            }
                        ]
                    },
                )
            if "github.com/trending" in u:
                return httpx.Response(
                    200, text='<h2><a href="/acme/trending-mcp">acme/trending-mcp</a></h2>'
                )
            return httpx.Response(404)

        client = httpx.Client(transport=httpx.MockTransport(handler))
        with mock.patch.dict(os.environ, {"SCOUT_DISPATCH_PAYLOAD": "", "SCOUT_REPO": ""}):
            r1 = run_discover(self.cfg, self.db, client=client, enrich=False)
            self.assertFalse(r1["adapters"]["hn"]["ok"])
            self.assertTrue(r1["adapters"]["github_search"]["ok"])
            self.assertGreaterEqual(r1["new_items"], 2)

            # Second run must add 0 new duplicates
            r2 = run_discover(self.cfg, self.db, client=client, enrich=False)
            self.assertEqual(r2["new_items"], 0)
            self.assertGreaterEqual(r2["duplicates_skipped"], 2)

    def test_megarepo_without_skill_md_is_filtered(self) -> None:
        item_mega = {
            "id": "m1",
            "source": "github_search",
            "title": "huggingface/transformers",
            "metadata_json": json.dumps({"stars": 150000, "has_skill_md": False}),
        }
        keep, _, reason = compute_heuristic_score(item_mega, self.cfg)
        self.assertFalse(keep)
        self.assertEqual(reason, "megarepo_without_skill_md")

        item_skill = {
            "id": "s1",
            "source": "github_search",
            "title": "erkamyaman/unslop-anything",
            "metadata_json": json.dumps({"stars": 180, "has_skill_md": True}),
        }
        keep2, score2, _ = compute_heuristic_score(item_skill, self.cfg)
        self.assertTrue(keep2)
        self.assertGreater(score2, 3.0)


if __name__ == "__main__":
    unittest.main()
