"""Shared Candidate dataclass and HTTP helpers for source adapters."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any

_GH_REPO_RE = re.compile(r"https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)", re.I)
# First path segments on github.com that are site pages, not repository owners.
_RESERVED_GH_PATHS = frozenset(
    (
        "topics",
        "trending",
        "search",
        "explore",
        "settings",
        "orgs",
        "sponsors",
        "marketplace",
        "features",
        "apps",
        "collections",
        "login",
        "notifications",
        "issues",
        "pulls",
        "about",
        "pricing",
        "enterprise",
        "events",
        "readme",
        "site",
        "security",
        "customer-stories",
        "github-copilot",
    )
)


@dataclass
class Candidate:
    url: str
    title: str
    text: str
    source: str
    kind_hint: str = "repo"  # skill | mcp | tool_site | repo
    signals: dict[str, float] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)


def extract_github_slug(url: str) -> str | None:
    m = _GH_REPO_RE.match((url or "").strip())
    if not m:
        return None
    slug = m.group(1).rstrip("/")
    if slug.endswith(".git"):
        slug = slug[:-4]
    parts = slug.split("/")
    if len(parts) != 2 or parts[0].lower() in _RESERVED_GH_PATHS or parts[1] in (".", ".."):
        return None
    return slug


def github_headers() -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "agent-scout/0.1",
    }
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers
