"""SHA-256 doc/changelog watcher (ported & upgraded from skill_forge)."""

from __future__ import annotations

import hashlib
import re
from typing import Any

import httpx

from scout.memory.db import ScoutDB
from scout.sources.base import Candidate

_SCRIPT_STYLE_RE = re.compile(r"<(script|style)\b[^>]*>.*?</\1\s*>", re.S | re.I)
_TAG_RE = re.compile(r"<[^>]+>")


def _clean_html(raw: str) -> str:
    txt = _SCRIPT_STYLE_RE.sub(" ", raw)
    txt = _TAG_RE.sub(" ", txt)
    return re.sub(r"\s+", " ", txt).strip()


def fetch_doc_changes(
    doc_urls: list[dict[str, Any]],
    *,
    db: ScoutDB,
    client: httpx.Client,
) -> list[Candidate]:
    """Emits a Candidate only when a watched doc URL changes SHA-256 after initial baseline."""
    changed: list[Candidate] = []
    for entry in doc_urls:
        url = str(entry.get("url") or "").strip()
        name = str(entry.get("name") or url).strip()
        if not url:
            continue
        resp = client.get(url, headers={"User-Agent": "agent-scout/0.1"}, follow_redirects=True)
        if resp.status_code != 200:
            continue
        clean = _clean_html(resp.text)
        digest = hashlib.sha256(clean.encode("utf-8")).hexdigest()
        prev = db.get_doc_hash(url)
        if prev != digest:
            db.set_doc_hash(url, name, digest)
            if prev is not None:
                changed.append(
                    Candidate(
                        url=url,
                        title=f"Doc update: {name}",
                        text=clean[:4000],
                        source="doc_watcher",
                        kind_hint="tool_site",
                        signals={"doc_changed": 1.0},
                        metadata={"doc_name": name, "digest": digest},
                    )
                )
    return changed
