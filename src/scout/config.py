"""Typed YAML configuration loader for Agent Scout."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


def load_yaml(path: Path, default: dict[str, Any] | None = None) -> dict[str, Any]:
    if not path.is_file():
        return dict(default or {})
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return dict(data) if isinstance(data, dict) else dict(default or {})


@dataclass(frozen=True)
class ScoutConfig:
    repo_root: Path
    sources: dict[str, Any]
    targets: dict[str, Any]
    rubric: dict[str, Any]
    allowlist: dict[str, Any]

    @property
    def db_path(self) -> Path:
        return self.repo_root / "memory" / "scout.sqlite"

    @property
    def lessons_path(self) -> Path:
        return self.repo_root / "memory" / "lessons.md"

    @property
    def library_dir(self) -> Path:
        return self.repo_root / "library"

    @classmethod
    def load(cls, repo_root: str | Path = ".") -> ScoutConfig:
        root = Path(repo_root).resolve()
        cfg_dir = root / "config"
        return cls(
            repo_root=root,
            sources=load_yaml(cfg_dir / "sources.yaml"),
            targets=load_yaml(cfg_dir / "targets.yaml"),
            rubric=load_yaml(cfg_dir / "rubric.yaml"),
            allowlist=load_yaml(cfg_dir / "allowlist.yaml"),
        )
