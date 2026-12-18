"""Fault-isolated discovery runner + safe read-only GitHub repo inspection (zero execution)."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from scout.config import ScoutConfig
from scout.memory.db import ScoutDB
from scout.sources.base import Candidate, extract_github_slug, github_headers
from scout.sources.bluesky import fetch_bluesky
from scout.sources.directories import fetch_directories
from scout.sources.doc_watcher import fetch_doc_changes
from scout.sources.github_releases import fetch_github_releases
from scout.sources.github_search import fetch_github_search
from scout.sources.github_trending import fetch_github_trending
from scout.sources.hn import fetch_hn
from scout.sources.inbox import fetch_inbox
from scout.sources.x import fetch_x

logger = logging.getLogger(__name__)

_SCRIPT_EXTS = (".sh", ".bash", ".ps1", ".bat", ".cmd", ".py", ".js", ".ts")
_MAX_TEXT_CHARS = 12000
# SKILL.md is copied verbatim into the library, so it must never be silently truncated.
_MAX_SKILL_CHARS = 100_000


def _is_skill_md(path: str) -> bool:
    low = path.lower()
    return low == "skill.md" or low.endswith("/skill.md")


def enrich_github_candidate(cand: Candidate, *, client: httpx.Client) -> Candidate:
    """Safely fetches repo metadata, commit SHA, SKILL.md, README, and scripts (no exec)."""
    slug = cand.metadata.get("full_name") or extract_github_slug(cand.url)
    if not slug:
        return cand
    cand.metadata.setdefault("full_name", slug)
    cand.metadata.setdefault("owner", slug.split("/")[0])
    headers = github_headers()

    # 1. Repo metadata (if not already populated by github_search)
    if "stars" not in cand.signals or not cand.metadata.get("default_branch"):
        r = client.get(f"https://api.github.com/repos/{slug}", headers=headers)
        if r.status_code == 200:
            it = r.json()
            cand.signals["stars"] = float(it.get("stargazers_count") or 0)
            cand.metadata["default_branch"] = str(it.get("default_branch") or "main")
            cand.metadata["archived"] = bool(it.get("archived", False))
            cand.metadata["fork"] = bool(it.get("fork", False))
            cand.metadata["license"] = (it.get("license") or {}).get("spdx_id") or ""
            cand.metadata["created_at"] = str(it.get("created_at") or "")
            cand.metadata["pushed_at"] = str(it.get("pushed_at") or "")
            if it.get("description") and not cand.text:
                cand.text = str(it["description"])

    branch = str(cand.metadata.get("default_branch") or "main")

    # 2. Pin exact HEAD commit SHA on default branch
    c_resp = client.get(f"https://api.github.com/repos/{slug}/commits/{branch}", headers=headers)
    commit_sha = ""
    if c_resp.status_code == 200:
        commit_sha = str(c_resp.json().get("sha") or "")
    cand.metadata["commit_sha"] = commit_sha

    # 3. Inspect repo tree for SKILL.md files and bundled scripts (read-only API)
    ref = commit_sha or branch
    t_resp = client.get(
        f"https://api.github.com/repos/{slug}/git/trees/{ref}",
        params={"recursive": "1"},
        headers=headers,
    )
    skill_paths: list[str] = []
    script_paths: list[str] = []
    readme_path = "README.md"
    if t_resp.status_code == 200:
        for node in t_resp.json().get("tree", []):
            if node.get("type") != "blob":
                continue
            p = str(node.get("path") or "")
            low = p.lower()
            if _is_skill_md(p):
                skill_paths.append(p)
            elif low == "readme.md":
                readme_path = p
            elif low.endswith(_SCRIPT_EXTS) and len(script_paths) < 6:
                script_paths.append(p)

    cand.metadata["skill_paths"] = skill_paths[:5]
    cand.metadata["has_skill_md"] = bool(skill_paths)
    if skill_paths:
        cand.kind_hint = "skill"

    # 4. Fetch raw README, first SKILL.md, and up to 3 small scripts as text for static vetting
    fetched_files: dict[str, str] = {}
    truncated: list[str] = []
    raw_base = f"https://raw.githubusercontent.com/{slug}/{ref}"
    for path in ([readme_path] + skill_paths[:2] + script_paths[:3]):
        r_raw = client.get(f"{raw_base}/{path}", headers={"User-Agent": "agent-scout/0.1"})
        if r_raw.status_code == 200 and r_raw.text:
            cap = _MAX_SKILL_CHARS if _is_skill_md(path) else _MAX_TEXT_CHARS
            if len(r_raw.text) > cap:
                truncated.append(path)
            fetched_files[path] = r_raw.text[:cap]

    cand.metadata["fetched_files"] = fetched_files
    cand.metadata["truncated_files"] = truncated
    if readme_path in fetched_files:
        cand.text = fetched_files[readme_path][:6000]
    elif skill_paths and skill_paths[0] in fetched_files:
        cand.text = fetched_files[skill_paths[0]][:6000]
    return cand


def run_discover(
    cfg: ScoutConfig,
    db: ScoutDB,
    *,
    client: httpx.Client | None = None,
    enrich: bool = True,
) -> dict[str, Any]:
    """Runs all enabled source adapters with fault isolation and idempotent SQLite ingestion."""
    own_client = client is None
    cli = client or httpx.Client(timeout=20.0)
    src = cfg.sources
    adapters: list[tuple[str, Any]] = [
        ("inbox", lambda: fetch_inbox(src.get("inbox", {}), client=cli)),
        ("github_search", lambda: fetch_github_search(src.get("github_queries", []), client=cli)),
        (
            "github_trending",
            lambda: fetch_github_trending(src.get("github_trending_urls", []), client=cli),
        ),
        (
            "github_releases",
            lambda: fetch_github_releases(src.get("github_release_repos", []), client=cli),
        ),
        ("hn", lambda: fetch_hn(src.get("hn_queries", []), client=cli)),
        ("bluesky", lambda: fetch_bluesky(src.get("bluesky_queries", []), client=cli)),
        ("directories", lambda: fetch_directories(src.get("directories", []), client=cli)),
        ("doc_watcher", lambda: fetch_doc_changes(src.get("doc_urls", []), db=db, client=cli)),
        ("x", lambda: fetch_x(src.get("x", {}), client=cli)),
    ]

    all_cands: list[Candidate] = []
    adapter_stats: dict[str, Any] = {}
    try:
        for name, fn in adapters:
            try:
                found = fn()
                all_cands.extend(found)
                adapter_stats[name] = {"ok": True, "count": len(found)}
            except Exception as exc:
                logger.warning("Adapter %s failed and was skipped: %s", name, exc)
                adapter_stats[name] = {"ok": False, "error": type(exc).__name__}

        new_count = 0
        dup_count = 0
        enriched_count = 0
        max_enrich = int(src.get("max_enrich_per_run", 20))

        for cand in all_cands:
            if "stars" in cand.signals:
                # Heuristics and vetting read stars from metadata, not the signals table.
                cand.metadata["stars"] = cand.signals["stars"]
            item_id, is_new = db.upsert_item(
                url=cand.url,
                source=cand.source,
                title=cand.title,
                kind=cand.kind_hint,
                summary=cand.text[:600],
                metadata=cand.metadata,
            )
            for metric, val in cand.signals.items():
                db.add_signal(item_id, cand.source, metric, val)

            if is_new:
                new_count += 1
                if enrich and enriched_count < max_enrich and extract_github_slug(cand.url):
                    try:
                        enrich_github_candidate(cand, client=cli)
                        if "stars" in cand.signals:
                            cand.metadata["stars"] = cand.signals["stars"]
                        db.update_item(
                            item_id,
                            kind=cand.kind_hint,
                            summary=cand.text[:600],
                            commit_sha=str(cand.metadata.get("commit_sha") or ""),
                            metadata_patch=cand.metadata,
                        )
                        if "stars" in cand.signals:
                            db.add_signal(item_id, cand.source, "stars", cand.signals["stars"])
                        enriched_count += 1
                    except Exception as exc:
                        logger.warning("Enrich failed for %s: %s", cand.url, exc)
            else:
                dup_count += 1

        return {
            "total_fetched": len(all_cands),
            "new_items": new_count,
            "duplicates_skipped": dup_count,
            "enriched": enriched_count,
            "adapters": adapter_stats,
        }
    finally:
        if own_client:
            cli.close()
