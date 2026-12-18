"""Optional X (Twitter) adapter — disabled by default. Use PC-agent bridge -> inbox instead."""

from __future__ import annotations

from typing import Any

import httpx

from scout.sources.base import Candidate


def fetch_x(x_cfg: dict[str, Any], *, client: httpx.Client) -> list[Candidate]:
    _ = client
    if not x_cfg.get("enabled", False):
        return []
    return []
