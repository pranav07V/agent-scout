"""Read/write helpers for memory/lessons.md."""

from __future__ import annotations

from pathlib import Path


def read_lessons_md(path: Path) -> list[str]:
    if not path.is_file():
        return []
    out: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s.startswith("- ") and len(s) > 4:
            out.append(s[2:].strip())
    return out


def write_lessons_md(path: Path, lessons: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    header = (
        "# Scout Judgment Lessons\n\n"
        "These active lessons are injected into the triage prompt and updated via weekly "
        "`reflect` PRs.\n\n"
    )
    deduped = list(dict.fromkeys(item.strip() for item in lessons if item.strip()))
    body = "\n".join(f"- {item}" for item in deduped) + "\n"
    path.write_text(header + body, encoding="utf-8")
