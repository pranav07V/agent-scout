"""Zero-key GitHub Releases Atom feed adapter."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import httpx

from scout.sources.base import Candidate

_ATOM_NS = {"atom": "http://www.w3.org/2005/Atom"}


def fetch_github_releases(
    repos: list[str],
    *,
    client: httpx.Client,
    per_repo: int = 2,
) -> list[Candidate]:
    out: list[Candidate] = []
    for full_name in repos:
        resp = client.get(
            f"https://github.com/{full_name}/releases.atom",
            headers={"User-Agent": "agent-scout/0.1"},
        )
        if resp.status_code != 200:
            continue
        try:
            root = ET.fromstring(resp.text)
        except ET.ParseError:
            continue
        entries = root.findall("atom:entry", _ATOM_NS)[:per_repo]
        for entry in entries:
            title_el = entry.find("atom:title", _ATOM_NS)
            link_el = entry.find("atom:link", _ATOM_NS)
            content_el = entry.find("atom:content", _ATOM_NS)
            url = (link_el.attrib.get("href", "") if link_el is not None else "").strip()
            rel_title = (title_el.text or "").strip() if title_el is not None else ""
            body = (content_el.text or "").strip() if content_el is not None else ""
            if not url:
                continue
            out.append(
                Candidate(
                    url=url,
                    title=f"{full_name} release: {rel_title}",
                    text=body[:3000],
                    source="github_releases",
                    kind_hint="repo",
                    signals={"release": 1.0},
                    metadata={"full_name": full_name, "owner": full_name.split("/")[0]},
                )
            )
    return out
