"""Helpers for embedding scraped, untrusted text inside <UNTRUSTED_DATA> prompt blocks."""

from __future__ import annotations

import re

# Any opening/closing UNTRUSTED_DATA tag, tolerant of whitespace, case and slashes, so scraped
# text cannot close the data block early and smuggle "instructions" outside it.
_FENCE_TAG_RE = re.compile(r"<\s*/?\s*untrusted[_\s-]*data\b[^>]*>", re.I)


def neutralize_untrusted(text: str) -> str:
    """Defangs fence tags inside untrusted text so it stays within its data block."""
    return _FENCE_TAG_RE.sub("[fence-tag-removed]", text or "")


def untrusted_attr(value: object) -> str:
    """Makes a value safe to place inside a double-quoted pseudo-XML attribute."""
    text = neutralize_untrusted(str(value))
    return (
        text.replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("\n", " ")
        .replace("\r", " ")
    )
