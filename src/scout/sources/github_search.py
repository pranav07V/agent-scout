"""GitHub REST Search API adapter."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx

from scout.sources.base import Candidate, github_headers


def _days_since(iso_ts: str) -> float:
    if not iso_ts:
        return 365.0
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return max(0.0, (datetime.now(UTC) - dt).total_seconds() / 86400.0)
    except ValueError:
        return 365.0


def fetch_github_search(
    queries: list[str],
    *,
    client: httpx.Client,
    per_page: int = 10,
) -> list[Candidate]:
    out: list[Candidate] = []
    seen: set[str] = set()
    for q in queries:
        resp = client.get(
            "https://api.github.com/search/repositories",
            params={"q": q, "sort": "updated", "order": "desc", "per_page": per_page},
            headers=github_headers(),
        )
        if resp.status_code != 200:
            continue
        for it in resp.json().get("items", []):
            full_name = str(it.get("full_name") or "").strip()
            if not full_name or full_name in seen:
                continue
            seen.add(full_name)
            stars = int(it.get("stargazers_count") or 0)
            age_days = _days_since(str(it.get("created_at") or ""))
            pushed_days = _days_since(str(it.get("pushed_at") or ""))
            topics = [str(t).lower() for t in (it.get("topics") or [])]
            kind_hint = "repo"
            if any("mcp" in t for t in topics) or "mcp" in full_name.lower():
                kind_hint = "mcp"
            elif any("skill" in t for t in topics):
                kind_hint = "skill"
            lic = (it.get("license") or {}).get("spdx_id") or ""
            out.append(
                Candidate(
                    url=str(it.get("html_url") or f"https://github.com/{full_name}"),
                    title=full_name,
                    text=str(it.get("description") or ""),
                    source="github_search",
                    kind_hint=kind_hint,
                    signals={
                        "stars": float(stars),
                        "age_days": age_days,
                        "pushed_days": pushed_days,
                    },
                    metadata={
                        "full_name": full_name,
                        "owner": full_name.split("/")[0],
                        "default_branch": str(it.get("default_branch") or "main"),
                        "pushed_at": str(it.get("pushed_at") or ""),
                        "created_at": str(it.get("created_at") or ""),
                        "license": lic,
                        "archived": bool(it.get("archived", False)),
                        "fork": bool(it.get("fork", False)),
                        "topics": topics,
                    },
                )
            )
    return out
