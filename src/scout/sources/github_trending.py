"""Defensive GitHub Trending HTML parser."""

from __future__ import annotations

import re

import httpx

from scout.sources.base import Candidate

_H2_REPO_RE = re.compile(
    r'<h2[^>]*>.*?href="/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)"', re.S | re.I
)


def fetch_github_trending(
    urls: list[str],
    *,
    client: httpx.Client,
    limit: int = 12,
) -> list[Candidate]:
    out: list[Candidate] = []
    seen: set[str] = set()
    for url in urls:
        resp = client.get(url, headers={"User-Agent": "agent-scout/0.1"})
        if resp.status_code != 200:
            continue
        per_url = 0
        for slug in _H2_REPO_RE.findall(resp.text):
            if slug in seen or "/" not in slug:
                continue
            seen.add(slug)
            out.append(
                Candidate(
                    url=f"https://github.com/{slug}",
                    title=slug,
                    text="GitHub Trending repository",
                    source="github_trending",
                    kind_hint="repo",
                    signals={"trending": 1.0},
                    metadata={
                        "full_name": slug,
                        "owner": slug.split("/")[0],
                        "default_branch": "main",
                    },
                )
            )
            per_url += 1
            if per_url >= limit:
                break
    return out
