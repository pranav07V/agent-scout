"""Target path resolution for Claude Code, Google Antigravity, and Codex CLI."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class SyncTarget:
    name: str
    path: Path
    enabled: bool = True


def load_sync_targets(targets_cfg: dict[str, Any]) -> list[SyncTarget]:
    raw = targets_cfg.get("targets", {})
    out: list[SyncTarget] = []
    for name, entry in raw.items():
        if not isinstance(entry, dict):
            continue
        raw_path = str(entry.get("path") or "").strip()
        if not raw_path:
            continue
        out.append(
            SyncTarget(
                name=str(name),
                path=Path(raw_path).expanduser().resolve(),
                enabled=bool(entry.get("enabled", True)),
            )
        )
    return out
