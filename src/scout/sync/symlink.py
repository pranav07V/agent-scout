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
    """Returns True if path is a POSIX symlink or a Windows NTFS Directory Junction.

    Uses ``lstat`` so that *dangling* links/junctions (whose target was moved or retired)
    are still detected; ``Path.exists()`` follows the link and would report False.
    """
    try:
        st = os.lstat(path)
    except OSError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    return bool(attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def _link_target(path: Path) -> Path | None:
    """Best-effort absolute target of a link/junction, even when it dangles."""
    try:
        return Path(os.path.realpath(path))
    except (OSError, ValueError):
        return None


def _is_within(child: Path | None, parent: Path) -> bool:
    """Case-insensitive on Windows, path-segment-aware containment check (no substrings)."""
    if child is None:
        return False
    c = os.path.normcase(os.path.abspath(child))
    p = os.path.normcase(os.path.abspath(parent)).rstrip("\\/")
    return c == p or c.startswith(p + os.sep)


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
    if os.name == "nt":
        # rmdir removes junctions and directory symlinks (even dangling) without following.
        try:
            os.rmdir(dst)
        except NotADirectoryError:
            os.unlink(dst)
    else:
        os.unlink(dst)


def sync_skills(
    cfg: ScoutConfig,
    *,
    apply: bool = False,
    targets_override: list[SyncTarget] | None = None,
) -> dict[str, Any]:
    """
    Syncs library/skills/<slug> into configured agent skill directories.

    Defaults to dry-run (`apply=False`). Never overwrites a non-link directory, never replaces
    a link that points outside this repo's library/, and never deletes anything it did not link.
    """
    library_root = Path(os.path.realpath(cfg.library_dir))
    skills_root = Path(os.path.realpath(cfg.library_dir / "skills"))
    if targets_override is not None:
        all_targets = targets_override
    else:
        all_targets = load_sync_targets(cfg.targets)
    targets = [t for t in all_targets if t.enabled]

    available_skills: list[Path] = []
    if skills_root.is_dir():
        for p in sorted(skills_root.iterdir()):
            if p.is_dir() and _SAFE_SLUG_RE.fullmatch(p.name) and (p / "SKILL.md").is_file():
                available_skills.append(p)

    active_names = {p.name for p in available_skills}
    actions: list[dict[str, str]] = []
    skipped: list[dict[str, str]] = []
    errors: list[dict[str, str]] = []

    def _record_error(target: SyncTarget, skill: str, exc: OSError) -> None:
        errors.append({"target": target.name, "skill": skill, "error": f"{type(exc).__name__}"})

    for target in targets:
        if _is_within(Path(os.path.realpath(target.path)), library_root):
            skipped.append(
                {"target": target.name, "skill": "*", "reason": "target_inside_library_refused"}
            )
            continue
        if apply:
            try:
                target.path.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                _record_error(target, "*", exc)
                continue

        # Link active skills
        for skill_dir in available_skills:
            dst = target.path / skill_dir.name
            is_link = is_link_or_junction(dst)
            if not is_link and (dst.exists() or os.path.lexists(dst)):
                skipped.append(
                    {
                        "target": target.name,
                        "skill": skill_dir.name,
                        "reason": "existing_non_link_preserved",
                    }
                )
                continue
            try:
                if is_link:
                    current = _link_target(dst)
                    if current is not None and os.path.normcase(str(current)) == os.path.normcase(
                        str(skill_dir)
                    ):
                        actions.append(
                            {"target": target.name, "skill": skill_dir.name, "action": "up_to_date"}
                        )
                        continue
                    if not _is_within(current, library_root):
                        # A link the user (or another tool) made that points elsewhere: not ours.
                        skipped.append(
                            {
                                "target": target.name,
                                "skill": skill_dir.name,
                                "reason": "existing_foreign_link_preserved",
                            }
                        )
                        continue
                    actions.append(
                        {"target": target.name, "skill": skill_dir.name, "action": "relink"}
                    )
                    if apply:
                        remove_dir_link(dst)
                        create_dir_link(skill_dir, dst)
                else:
                    actions.append(
                        {"target": target.name, "skill": skill_dir.name, "action": "link"}
                    )
                    if apply:
                        create_dir_link(skill_dir, dst)
            except OSError as exc:
                _record_error(target, skill_dir.name, exc)

        # Prune stale links that point inside this repo's library/ but were retired/removed.
        # Links pointing anywhere else (or unresolvable) are never touched.
        if target.path.is_dir():
            for existing in sorted(target.path.iterdir()):
                if existing.name in active_names or not is_link_or_junction(existing):
                    continue
                resolved = _link_target(existing)
                if not _is_within(resolved, library_root):
                    continue
                actions.append(
                    {"target": target.name, "skill": existing.name, "action": "prune_stale"}
                )
                if apply:
                    try:
                        remove_dir_link(existing)
                    except OSError as exc:
                        _record_error(target, existing.name, exc)

    return {
        "mode": "apply" if apply else "dry_run",
        "skills_found": [p.name for p in available_skills],
        "targets": [{"name": t.name, "path": str(t.path)} for t in targets],
        "actions": actions,
        "skipped": skipped,
        "errors": errors,
    }
