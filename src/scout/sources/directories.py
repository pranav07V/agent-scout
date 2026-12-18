"""Curated skill directory & awesome-list markdown parser."""

from __future__ import annotations

import re
from typing import Any

import httpx

from scout.sources.base import Candidate, extract_github_slug

_MD_LINK_RE = re.compile(r"\[([^\]]{2,100})\]\((https?://[^)\s]+)\)")


def fetch_directories(
    directories: list[dict[str, Any]],
    *,
    client: httpx.Client,
    limit_per_dir: int = 20,
) -> list[Candidate]:
    out: list[Candidate] = []
    seen: set[str] = set()
    for entry in directories:
        url = str(entry.get("url") or "").strip()
        kind_hint = str(entry.get("kind_hint") or "skill")
        if not url:
            continue
        resp = client.get(url, headers={"User-Agent": "agent-scout/0.1"})
        if resp.status_code != 200:
            continue
        count = 0
        for label, link in _MD_LINK_RE.findall(resp.text):
            slug = extract_github_slug(link)
            if not slug or slug.lower() in seen:
                continue
            seen.add(slug.lower())
            out.append(
                Candidate(
                    url=f"https://github.com/{slug}",
                    title=label.strip() or slug,
                    text=f"Listed in {entry.get('name', 'directory')}: {label.strip()}",
                    source="directories",
                    kind_hint=kind_hint,
                    signals={"directory_listed": 1.0},
                    metadata={
                        "full_name": slug,
                        "owner": slug.split("/")[0],
                        "default_branch": "main",
                    },
                )
            )
            count += 1
            if count >= limit_per_dir:
                break
    return out
