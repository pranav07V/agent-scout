"""
Standalone drop-in bridge for your local Windows PC Agent -> Public `agent-scout` repo.

Zero dependency on agent-scout's codebase. Copy this file into your local PC agent.
1. Filters local X/LinkedIn/YouTube discoveries to only agent skills, MCP servers, or AI tools.
2. Scrubs ALL private context (screenshots, X handles, local paths, personal notes).
3. Sends scrubbed public URLs via GitHub API to agent-scout's `inbox` Issue OR fires
   `repository_dispatch` (`event_type: "pc_signal"`) for instant vetting.

Required env vars on your local PC:
  SCOUT_REPO=your-username/agent-scout
  SCOUT_INBOX_TOKEN=github_pat_...  (fine-grained PAT scoped ONLY to agent-scout Issues/Contents)
"""

from __future__ import annotations

import ipaddress
import os
import re
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx

_SKILL_TOOL_KEYWORDS = (
    "skill.md",
    "agent skill",
    "claude code",
    "antigravity",
    "codex",
    "mcp server",
    "model context protocol",
    "ai skill",
    "cli tool",
    "agent harness",
    "agentskills",
)

# Hosts whose links are personal context (your feed), never public resources.
_BLOCKED_HOSTS = frozenset(("x.com", "twitter.com", "t.co", "localhost"))


def _public_url(raw: str) -> str | None:
    """Returns a scrubbed public http(s) URL, or None if it is private/unsupported.

    Drops userinfo, query string and fragment (which may carry personal tokens or tracking),
    and rejects X/Twitter links, localhost and private/loopback IP addresses.
    """
    try:
        parts = urlsplit(raw.strip())
        host = (parts.hostname or "").lower().rstrip(".")
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not host:
        return None
    if host in _BLOCKED_HOSTS or any(host.endswith("." + b) for b in _BLOCKED_HOSTS):
        return None
    if host.endswith((".local", ".internal", ".lan")):
        return None
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            return None
    except ValueError:
        pass
    netloc = host if parts.port is None else f"{host}:{parts.port}"
    return urlunsplit((parts.scheme, netloc, parts.path, "", ""))


_PRIVATE_FIELDS = frozenset(
    ("screenshot_path", "post_url", "author_handle", "local_path", "private_note", "cookie")
)


def should_forward_to_scout(item: dict[str, Any]) -> tuple[bool, str]:
    """Deterministic local relevance gate before crossing from private PC to public Scout."""
    category = str(item.get("category") or "").lower()
    urls = [str(u).strip() for u in (item.get("resource_urls") or []) if str(u).strip()]
    if not urls and item.get("url"):
        urls = [str(item["url"]).strip()]
    if not urls:
        return False, "no_public_resource_url"

    blob = " ".join(
        [
            str(item.get("title") or ""),
            str(item.get("summary") or ""),
            " ".join(str(k) for k in (item.get("key_takeaways") or [])),
        ]
    ).lower()

    has_github = any("github.com/" in u.lower() for u in urls)
    keyword_hit = any(kw in blob for kw in _SKILL_TOOL_KEYWORDS)

    if category in ("agent_workflow", "tool_demo", "ai_website") and (has_github or keyword_hit):
        if "mcp" in blob:
            kind = "mcp"
        elif "skill" in blob:
            kind = "skill"
        else:
            kind = "repo" if has_github else "tool_site"
        return True, kind
    if has_github and keyword_hit:
        return True, "skill" if "skill" in blob else "repo"
    return False, "not_skill_or_agent_tool"


def scrub_for_public_scout(item: dict[str, Any], kind_hint: str) -> list[dict[str, str]]:
    """Privacy firewall: emits ONLY scrubbed public URL, title, kind_hint, and 1-line summary."""
    urls = [str(u).strip() for u in (item.get("resource_urls") or []) if str(u).strip()]
    if not urls and item.get("url"):
        urls = [str(item["url"]).strip()]

    title = re.sub(r"@\w+", "", str(item.get("title") or "")).strip()[:160]
    summary = re.sub(r"@\w+", "", str(item.get("summary") or "")).strip()[:280]

    scrubbed: list[dict[str, str]] = []
    for raw_url in urls[:3]:
        u = _public_url(raw_url)
        if u is None:
            continue
        scrubbed.append(
            {
                "url": u,
                "title": title or u,
                "kind_hint": kind_hint,
                "summary": summary,
                "source": "pc_signal",
            }
        )
    return scrubbed


def forward_to_scout(
    items: list[dict[str, Any]],
    *,
    mode: str = "issue",  # "issue" (pinned inbox issue) or "dispatch" (instant repository_dispatch)
    inbox_issue_number: int = 1,
    repo_slug: str | None = None,
    token: str | None = None,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Filters, scrubs, and forwards qualifying PC-agent discoveries to public agent-scout."""
    repo = (repo_slug or os.environ.get("SCOUT_REPO") or "").strip()
    pat = (token or os.environ.get("SCOUT_INBOX_TOKEN") or "").strip()

    payload_items: list[dict[str, str]] = []
    skipped = 0
    for raw in items:
        ok, kind_hint = should_forward_to_scout(raw)
        if not ok:
            skipped += 1
            continue
        payload_items.extend(scrub_for_public_scout(raw, kind_hint))

    if not payload_items:
        return {"forwarded": 0, "skipped": skipped, "status": "nothing_to_forward"}
    if not repo or not pat:
        return {
            "forwarded": 0,
            "skipped": skipped,
            "status": "missing_SCOUT_REPO_or_SCOUT_INBOX_TOKEN",
            "preview": payload_items,
        }

    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {pat}",
        "User-Agent": "pc-agent-scout-bridge/0.1",
    }
    own_client = client is None
    cli = client or httpx.Client(timeout=20.0)
    try:
        return _send(cli, mode, repo, headers, payload_items, inbox_issue_number, skipped)
    except httpx.HTTPError as exc:
        return {
            "forwarded": 0,
            "skipped": skipped,
            "status": f"http_error:{type(exc).__name__}",
            "mode": mode,
        }
    finally:
        if own_client:
            cli.close()


def _send(
    cli: httpx.Client,
    mode: str,
    repo: str,
    headers: dict[str, str],
    payload_items: list[dict[str, str]],
    inbox_issue_number: int,
    skipped: int,
) -> dict[str, Any]:
    sent = payload_items[:10] if mode == "dispatch" else payload_items
    if mode == "dispatch":
        # GitHub repository_dispatch allows max 10 top-level properties in client_payload;
        # nesting all candidates under a single "items" key stays well within that limit.
        resp = cli.post(
            f"https://api.github.com/repos/{repo}/dispatches",
            headers=headers,
            json={"event_type": "pc_signal", "client_payload": {"items": sent}},
        )
        ok_http = resp.status_code in (200, 201, 204)
    else:
        lines = [
            f"- {it['url']} — **{it['title']}** ({it['kind_hint']}): {it['summary']}"
            for it in payload_items
        ]
        body = "### PC Agent Signal\n" + "\n".join(lines)
        resp = cli.post(
            f"https://api.github.com/repos/{repo}/issues/{inbox_issue_number}/comments",
            headers=headers,
            json={"body": body},
        )
        ok_http = resp.status_code in (200, 201)
    return {
        "forwarded": len(sent) if ok_http else 0,
        "skipped": skipped,
        "status": "ok" if ok_http else f"http_{resp.status_code}",
        "mode": mode,
    }
