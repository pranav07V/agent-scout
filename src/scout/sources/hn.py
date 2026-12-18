"""Hacker News Algolia Show HN adapter (captures both GitHub repos and AI tool websites)."""

from __future__ import annotations

import httpx

from scout.sources.base import Candidate, extract_github_slug


def fetch_hn(
    queries: list[str],
    *,
    client: httpx.Client,
    per_query: int = 10,
) -> list[Candidate]:
    out: list[Candidate] = []
    seen: set[str] = set()
    for q in queries:
        resp = client.get(
            "https://hn.algolia.com/api/v1/search_by_date",
            params={"query": q, "tags": "show_hn", "hitsPerPage": per_query},
        )
        if resp.status_code != 200:
            continue
        for hit in resp.json().get("hits", []):
            url = str(hit.get("url") or "").strip()
            if not url or url in seen:
                continue
            seen.add(url)
            title = str(hit.get("title") or url).strip()
            points = float(hit.get("points") or 0)
            slug = extract_github_slug(url)
            meta = {"hn_id": str(hit.get("objectID") or "")}
            kind_hint = "tool_site"
            if slug:
                meta["full_name"] = slug
                meta["owner"] = slug.split("/")[0]
                meta["default_branch"] = "main"
                kind_hint = "mcp" if "mcp" in title.lower() else "repo"
            out.append(
                Candidate(
                    url=url,
                    title=title,
                    text=str(hit.get("story_text") or title)[:2000],
                    source="hn",
                    kind_hint=kind_hint,
                    signals={"points": points},
                    metadata=meta,
                )
            )
    return out
