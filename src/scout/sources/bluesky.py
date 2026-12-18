"""Bluesky public AT Protocol search adapter (unauthenticated, single page without cursor)."""

from __future__ import annotations

import re

import httpx

from scout.sources.base import Candidate, extract_github_slug

_URL_RE = re.compile(r'https?://[^\s<>()"\']+')


def fetch_bluesky(
    queries: list[str],
    *,
    client: httpx.Client,
    limit: int = 30,
) -> list[Candidate]:
    """Queries public.api.bsky.app without cursor (cursor returns 403 unauthenticated)."""
    out: list[Candidate] = []
    seen: set[str] = set()
    for q in queries:
        resp = client.get(
            "https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts",
            params={"q": q, "limit": min(limit, 100)},
            headers={"User-Agent": "agent-scout/0.1"},
        )
        if resp.status_code != 200:
            continue
        for post in resp.json().get("posts", []):
            rec = post.get("record") or {}
            text = str(rec.get("text") or "")
            urls: list[str] = []
            embed = post.get("embed") or {}
            ext_uri = (embed.get("external") or {}).get("uri")
            if ext_uri:
                urls.append(str(ext_uri))
            for facet in rec.get("facets") or []:
                for feat in facet.get("features") or []:
                    if feat.get("uri"):
                        urls.append(str(feat["uri"]))
            urls.extend(
                u for u in _URL_RE.findall(text) if not u.endswith(("...", "\u2026"))
            )

            likes = float(post.get("likeCount") or 0)
            reposts = float(post.get("repostCount") or 0)
            for u in urls:
                clean = u.rstrip(".,;:)")
                if clean in seen or "bsky.app" in clean:
                    continue
                seen.add(clean)
                slug = extract_github_slug(clean)
                meta = {"bsky_author": str((post.get("author") or {}).get("handle") or "")}
                if slug:
                    meta["full_name"] = slug
                    meta["owner"] = slug.split("/")[0]
                    meta["default_branch"] = "main"
                out.append(
                    Candidate(
                        url=clean,
                        title=slug or clean,
                        text=text[:1500],
                        source="bluesky",
                        kind_hint=(
                            "skill"
                            if "skill" in text.lower()
                            else ("repo" if slug else "tool_site")
                        ),
                        signals={"likes": likes, "reposts": reposts},
                        metadata=meta,
                    )
                )
    return out
