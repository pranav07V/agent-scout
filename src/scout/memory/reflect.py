"""Feedback ingestion from GitHub PRs, weekly LLM reflection, and library cap/retirement."""

from __future__ import annotations

import os
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import yaml

from scout.config import ScoutConfig
from scout.llm.router import LLMRouter
from scout.llm.schemas import ReflectionProposal
from scout.memory.db import ScoutDB
from scout.memory.lessons import read_lessons_md, write_lessons_md
from scout.memory.metrics import compute_metrics
from scout.sources.base import github_headers


def ingest_pr_feedback(
    cfg: ScoutConfig,
    db: ScoutDB,
    *,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Reads merged/closed PRs for `pr_opened` items and records verdicts & rejection labels."""
    repo_slug = (os.environ.get("SCOUT_REPO") or os.environ.get("GITHUB_REPOSITORY") or "").strip()
    pending = db.list_items_by_status("pr_opened", limit=50)
    if not pending or not repo_slug:
        return {"checked": len(pending), "merged": 0, "closed": 0}

    own_client = client is None
    cli = client or httpx.Client(timeout=20.0)
    merged_cnt = 0
    closed_cnt = 0
    errors = 0
    try:
        headers = github_headers()
        for it in pending:
            pr_num = it.get("pr_number")
            if not pr_num:
                continue
            try:
                r = cli.get(
                    f"https://api.github.com/repos/{repo_slug}/pulls/{pr_num}", headers=headers
                )
                if r.status_code != 200:
                    errors += 1
                    continue
                pr = r.json()
            except (httpx.HTTPError, ValueError):
                errors += 1
                continue
            if not isinstance(pr, dict):
                continue
            if pr.get("state") != "closed":
                continue
            is_merged = bool(pr.get("merged"))
            labels = [str(lb.get("name", "")) for lb in (pr.get("labels") or [])]
            rej_label = next((lb for lb in labels if lb.startswith("reject:")), "")
            verdict = "merged" if is_merged else "closed"
            db.record_feedback(
                it["id"], verdict, pr_number=int(pr_num), rejection_label=rej_label
            )
            db.update_item(it["id"], status="approved" if is_merged else "rejected")
            if is_merged:
                merged_cnt += 1
            else:
                closed_cnt += 1
        return {
            "checked": len(pending),
            "merged": merged_cnt,
            "closed": closed_cnt,
            "errors": errors,
        }
    finally:
        if own_client:
            cli.close()


def _skill_adopted_at(skill_dir: Path) -> str:
    """When a skill entered the library: `.scout-meta.yaml` vetted_at, else folder mtime."""
    meta_path = skill_dir / ".scout-meta.yaml"
    if meta_path.is_file():
        try:
            meta = yaml.safe_load(meta_path.read_text(encoding="utf-8")) or {}
            vetted = str(meta.get("vetted_at") or "") if isinstance(meta, dict) else ""
            if vetted:
                return vetted
        except (yaml.YAMLError, OSError):
            pass
    try:
        return datetime.fromtimestamp(skill_dir.stat().st_mtime, UTC).isoformat()
    except OSError:
        return ""


def enforce_library_hygiene(
    cfg: ScoutConfig, db: ScoutDB, *, apply: bool = True
) -> dict[str, Any]:
    """Enforces the active skill cap by retiring the least-recently-used skills.

    "Recency" is the last recorded usage, falling back to when the skill was adopted, so
    skills with no usage data are not retired in arbitrary (alphabetical) order. With
    `apply=False` it only reports what would be retired.
    """
    hygiene = cfg.rubric.get("hygiene") or {}
    max_active = max(0, int(hygiene.get("max_active_skills", 30)))

    skills_dir = cfg.library_dir / "skills"
    retired_dir = cfg.library_dir / "retired"
    if not skills_dir.is_dir():
        return {"active_count": 0, "retired": [], "applied": apply}

    active = sorted(p for p in skills_dir.iterdir() if p.is_dir())
    if len(active) <= max_active:
        return {"active_count": len(active), "retired": [], "applied": apply}

    usage_rows = db.conn.execute(
        "SELECT skill_name, MAX(ts) AS last_ts FROM usage GROUP BY skill_name"
    ).fetchall()
    last_used = {str(r["skill_name"]): str(r["last_ts"]) for r in usage_rows}

    def recency(p: Path) -> tuple[str, str]:
        return (last_used.get(p.name) or _skill_adopted_at(p), p.name)

    overflow = sorted(active, key=recency)[: len(active) - max_active]
    retired: list[str] = []
    if apply:
        retired_dir.mkdir(parents=True, exist_ok=True)
    for p in overflow:
        if apply:
            dst = retired_dir / p.name
            if dst.exists():
                shutil.rmtree(dst)
            shutil.move(str(p), str(dst))
        retired.append(p.name)

    return {"active_count": len(active) - len(retired), "retired": retired, "applied": apply}


_WEIGHT_LINE_RE = re.compile(r"^(\s+)([A-Za-z0-9_.-]+)\s*:\s*([-+0-9.eE]+)(\s*(?:#.*)?)$")


def update_source_weights_text(text: str, updates: dict[str, float]) -> str:
    """Rewrites only `source_weights:` values in rubric.yaml, preserving comments/layout."""
    lines = text.splitlines()
    start = next(
        (i for i, ln in enumerate(lines) if re.match(r"^source_weights\s*:\s*(#.*)?$", ln)),
        None,
    )
    if start is None:
        block = ["", "source_weights:"] + [f"  {k}: {v}" for k, v in updates.items()]
        return "\n".join(lines + block) + "\n"

    end = start + 1
    indent = "  "
    while end < len(lines) and (not lines[end].strip() or lines[end][:1] in (" ", "\t")):
        end += 1
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1  # keep trailing blank lines outside the block

    remaining = dict(updates)
    for i in range(start + 1, end):
        m = _WEIGHT_LINE_RE.match(lines[i])
        if not m:
            continue
        indent = m.group(1)
        key = m.group(2)
        if key in remaining:
            lines[i] = f"{indent}{key}: {remaining.pop(key)}{m.group(4)}"
    new_lines = [f"{indent}{k}: {v}" for k, v in remaining.items()]
    lines[end:end] = new_lines
    return "\n".join(lines) + "\n"


def run_reflect(
    cfg: ScoutConfig,
    db: ScoutDB,
    router: LLMRouter,
    *,
    local: bool = False,
    apply_local: bool = False,
) -> dict[str, Any]:
    """Generates weekly lessons & source weight updates from human PR verdicts."""
    metrics = compute_metrics(db, days=7)
    current_lessons = read_lessons_md(cfg.lessons_path)
    fb_rows = db.conn.execute(
        """
        SELECT i.title, i.source, i.score, i.risk, f.human_verdict, f.rejection_label, f.note
        FROM feedback f JOIN items i ON i.id = f.item_id
        ORDER BY f.ts DESC LIMIT 30
        """
    ).fetchall()

    if not fb_rows:
        hygiene = enforce_library_hygiene(cfg, db, apply=apply_local)
        return {"status": "no_feedback_yet", "metrics": metrics, "hygiene": hygiene}

    fb_lines = [
        f"- [{r['human_verdict']}] {r['title']} (source={r['source']}, score={r['score']}, "
        f"risk={r['risk']}, label={r['rejection_label'] or 'none'}, note={r['note'] or 'none'})"
        for r in fb_rows
    ]
    system_prompt = (
        "You are Agent Scout's weekly reflection analyst. Compare past triage scores against "
        "actual human PR merge/close verdicts and propose concise lesson updates and bounded "
        "source weight adjustments (0.5 to 1.6).\n"
        "Return strict JSON matching ReflectionProposal: "
        '{"new_lessons": [...], "retire_lessons": [...], '
        '"source_weight_adjustments": {"source": 1.1}, "rationale": "..."}'
    )
    user_prompt = (
        "Current lessons:\n" + "\n".join(f"- {item}" for item in current_lessons) + "\n\n"
        f"Metrics (7d): {metrics}\n\n"
        f"Recent human verdicts:\n" + "\n".join(fb_lines)
    )

    tier = "local" if local else "reasoning"
    proposal, used_model = router.complete(
        task="weekly_reflect",
        tier=tier,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        schema=ReflectionProposal,
        use_cache=False,
    )
    hygiene = enforce_library_hygiene(cfg, db, apply=apply_local)
    if proposal is None:
        return {"status": "llm_unavailable", "metrics": metrics, "hygiene": hygiene}

    def _norm(text: str) -> str:
        return " ".join(text.strip().lstrip("-").split()).lower()

    retired = {_norm(r) for r in proposal.retire_lessons}
    updated_lessons = [item for item in current_lessons if _norm(item) not in retired]
    existing = {_norm(item) for item in updated_lessons}
    for nl in proposal.new_lessons:
        clean = " ".join(nl.split())
        if clean and _norm(clean) not in existing:
            updated_lessons.append(clean)
            existing.add(_norm(clean))

    if apply_local:
        write_lessons_md(cfg.lessons_path, updated_lessons)
        for nl in updated_lessons:
            db.upsert_lesson(nl)
        updates = {
            str(src): round(min(1.6, max(0.5, float(val))), 2)
            for src, val in proposal.source_weight_adjustments.items()
            if re.fullmatch(r"[A-Za-z0-9_.-]+", str(src))
        }
        if updates:
            rubric_path = cfg.repo_root / "config" / "rubric.yaml"
            original = rubric_path.read_text(encoding="utf-8") if rubric_path.is_file() else ""
            rubric_path.write_text(
                update_source_weights_text(original, updates), encoding="utf-8"
            )

    return {
        "status": "ok",
        "model": used_model,
        "proposal": proposal.model_dump(),
        "applied_local": apply_local,
        "metrics": metrics,
        "hygiene": hygiene,
    }
