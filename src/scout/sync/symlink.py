"""Windows-safe Directory Junction & POSIX symlink syncer (dry-run by default)."""

from __future__ import annotations

import os
import re
import stat
from pathlib import Path
from typing import Any

from scout.config import ScoutConfig
from scout.sync.targets import SyncTarget, load_sync_targets

_SAFE_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,47}$")


def is_link_or_junction(path: Path) -> bool:
    """Returns True if path is a POSIX symlink or a Windows NTFS Directory Junction."""
    if path.is_symlink():
        return True
    if os.name == "nt" and path.exists():
        try:
            st = os.stat(path, follow_symlinks=False)
            attrs = getattr(st, "st_file_attributes", 0)
            return bool(attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))
        except OSError:
            return False
    return False


def create_dir_link(src: Path, dst: Path) -> None:
    """Creates an NTFS Directory Junction on Windows (no Admin needed) or symlink on POSIX."""
    if os.name == "nt":
        import _winapi  # type: ignore[import-not-found]

        _winapi.CreateJunction(str(src.resolve()), str(dst))
    else:
        os.symlink(str(src.resolve()), str(dst), target_is_directory=True)


def remove_dir_link(dst: Path) -> None:
    """Safely removes ONLY a symlink or Windows junction without deleting target contents."""
    if not is_link_or_junction(dst):
        raise ValueError(f"Refusing to remove non-link directory: {dst}")
    if os.name == "nt" and not dst.is_symlink():
        os.rmdir(dst)
    else:
        dst.unlink()


def sync_skills(
    cfg: ScoutConfig,
    *,
    apply: bool = False,
    targets_override: list[SyncTarget] | None = None,
) -> dict[str, Any]:
    """
    Syncs library/skills/<slug> into configured agent skill directories.

    Defaults to dry-run (`apply=False`). Never overwrites a non-link directory and never
    deletes anything it did not link.
    """
    skills_root = (cfg.library_dir / "skills").resolve()
    targets = [t for t in (targets_override or load_sync_targets(cfg.targets)) if t.enabled]

    available_skills: list[Path] = []
    if skills_root.is_dir():
        for p in sorted(skills_root.iterdir()):
            if p.is_dir() and _SAFE_SLUG_RE.fullmatch(p.name) and (p / "SKILL.md").is_file():
                available_skills.append(p)

    actions: list[dict[str, str]] = []
    skipped: list[dict[str, str]] = []

    for target in targets:
        if apply:
            target.path.mkdir(parents=True, exist_ok=True)

        # Link active skills
        for skill_dir in available_skills:
            dst = target.path / skill_dir.name
            if dst.exists() or dst.is_symlink():
                if not is_link_or_junction(dst):
                    skipped.append(
                        {
                            "target": target.name,
                            "skill": skill_dir.name,
                            "reason": "existing_non_link_preserved",
                        }
                    )
                    continue
                # Check if already pointing to the right source
                try:
                    if dst.resolve() == skill_dir.resolve():
                        actions.append(
                            {"target": target.name, "skill": skill_dir.name, "action": "up_to_date"}
                        )
                        continue
                except OSError:
                    pass
                actions.append({"target": target.name, "skill": skill_dir.name, "action": "relink"})
                if apply:
                    remove_dir_link(dst)
                    create_dir_link(skill_dir, dst)
            else:
                actions.append({"target": target.name, "skill": skill_dir.name, "action": "link"})
                if apply:
                    create_dir_link(skill_dir, dst)

        # Prune stale links that point inside this repo's library/ but were retired/removed
        if target.path.is_dir():
            for existing in sorted(target.path.iterdir()):
                if not is_link_or_junction(existing):
                    continue
                try:
                    resolved = existing.resolve()
                except OSError:
                    resolved = None
                if resolved is None or (
                    str(cfg.library_dir.resolve()) in str(resolved)
                    and not (skills_root / existing.name / "SKILL.md").is_file()
                ):
                    actions.append(
                        {"target": target.name, "skill": existing.name, "action": "prune_stale"}
                    )
                    if apply:
                        remove_dir_link(existing)

    return {
        "mode": "apply" if apply else "dry_run",
        "skills_found": [p.name for p in available_skills],
        "targets": [{"name": t.name, "path": str(t.path)} for t in targets],
        "actions": actions,
        "skipped": skipped,
    }
