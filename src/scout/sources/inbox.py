"""High-priority Inbox adapter: GitHub Issue `inbox` comments + repository_dispatch payload."""

from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from scout.sources.base import Candidate, extract_github_slug, github_headers

_URL_RE = re.compile(r'https?://[^\s<>()"\']+')
_VALID_KIND_HINTS = frozenset(("skill", "mcp", "tool_site", "repo"))
# On a public repo anyone can comment on the inbox issue. Only people with write/triage
# access may inject high-priority leads (which skip archived/fork/megarepo filters).
_DEFAULT_TRUSTED_ASSOCIATIONS = ("OWNER", "MEMBER", "COLLABORATOR")


def parse_dispatch_payload(raw_json: str) -> list[Candidate]:
    """Parses JSON payload sent by local PC agent via GitHub repository_dispatch."""
    if not (raw_json or "").strip():
        return []
    try:
        data = json.loads(raw_json)
    except json.JSONDecodeError:
        return []
    items = data.get("items", []) if isinstance(data, dict) else []
    out: list[Candidate] = []
    for it in items:
        if not isinstance(it, dict):
            continue
        url = str(it.get("url") or "").strip()
        if not url:
            continue
        slug = extract_github_slug(url)
        meta: dict[str, Any] = {"priority": "high", "from_pc_bridge": True}
        if slug:
            meta["full_name"] = slug
            meta["owner"] = slug.split("/")[0]
            meta["default_branch"] = "main"
        if not url.lower().startswith(("http://", "https://")):
            continue
        kind_hint = str(it.get("kind_hint") or "").strip().lower()
        if kind_hint not in _VALID_KIND_HINTS:
            kind_hint = "repo" if slug else "tool_site"
        out.append(
            Candidate(
                url=url,
                title=str(it.get("title") or slug or url)[:200],
                text=str(it.get("summary") or it.get("reason") or "")[:1500],
                source="pc_signal",
                kind_hint=kind_hint,
                signals={"inbox_priority": 1.0},
                metadata=meta,
            )
        )
    return out


def fetch_inbox(
    inbox_cfg: dict[str, Any],
    *,
    client: httpx.Client,
    repo_slug: str | None = None,
) -> list[Candidate]:
    if not inbox_cfg.get("enabled", True):
        return []
    out: list[Candidate] = []
    out.extend(parse_dispatch_payload(os.environ.get("SCOUT_DISPATCH_PAYLOAD", "")))

    repo = (
        repo_slug or os.environ.get("SCOUT_REPO") or os.environ.get("GITHUB_REPOSITORY") or ""
    ).strip()
    if not repo or "/" not in repo:
        return out

    label = str(inbox_cfg.get("issue_label") or "inbox")
    trusted = {
        str(a).upper()
        for a in (inbox_cfg.get("trusted_associations") or _DEFAULT_TRUSTED_ASSOCIATIONS)
    }
    lookback_days = int(inbox_cfg.get("comment_lookback_days", 21))
    since = (datetime.now(UTC) - timedelta(days=lookback_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    resp = client.get(
        f"https://api.github.com/repos/{repo}/issues",
        params={"state": "open", "labels": label, "per_page": 10},
        headers=github_headers(),
    )
    if resp.status_code != 200:
        return out

    seen: set[str] = {c.url for c in out}
    for issue in resp.json():
        if "pull_request" in issue:
            continue
        issue_num = issue.get("number")
        texts: list[str] = []
        if str(issue.get("author_association") or "").upper() in trusted:
            texts.append(f"{issue.get('title') or ''}\n{issue.get('body') or ''}")
        if issue_num:
            # Comments come back oldest-first; `since` keeps a long-lived pinned inbox issue
            # from hiding new links behind its first page of old comments.
            c_resp = client.get(
                f"https://api.github.com/repos/{repo}/issues/{issue_num}/comments",
                params={"per_page": 100, "since": since},
                headers=github_headers(),
            )
            if c_resp.status_code == 200:
                texts.extend(
                    str(cm.get("body") or "")
                    for cm in c_resp.json()
                    if str(cm.get("author_association") or "").upper() in trusted
                )

        for blob in texts:
            for url in _URL_RE.findall(blob):
                clean = url.rstrip(".,;:)")
                if clean in seen:
                    continue
                seen.add(clean)
                slug = extract_github_slug(clean)
                meta: dict[str, Any] = {"priority": "high", "inbox_issue": issue_num}
                if slug:
                    meta["full_name"] = slug
                    meta["owner"] = slug.split("/")[0]
                    meta["default_branch"] = "main"
                out.append(
                    Candidate(
                        url=clean,
                        title=slug or clean,
                        text=blob[:1500],
                        source="inbox",
                        kind_hint="repo" if slug else "tool_site",
                        signals={"inbox_priority": 1.0},
                        metadata=meta,
                    )
                )
    return out
