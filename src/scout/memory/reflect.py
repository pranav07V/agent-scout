"""Feedback ingestion from GitHub PRs, weekly LLM reflection, and library cap/retirement."""

from __future__ import annotations

import os
import shutil
from datetime import UTC, datetime, timedelta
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
    try:
        headers = github_headers()
        for it in pending:
            pr_num = it.get("pr_number")
            if not pr_num:
                continue
            r = cli.get(
                f"https://api.github.com/repos/{repo_slug}/pulls/{pr_num}", headers=headers
            )
            if r.status_code != 200:
                continue
            pr = r.json()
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
        return {"checked": len(pending), "merged": merged_cnt, "closed": closed_cnt}
    finally:
        if own_client:
            cli.close()


def enforce_library_hygiene(cfg: ScoutConfig, db: ScoutDB) -> dict[str, Any]:
    """Enforces active skill cap (30) and retires stale unused skills to library/retired/."""
    hygiene = cfg.rubric.get("hygiene", {})
    max_active = int(hygiene.get("max_active_skills", 30))
    unused_days = int(hygiene.get("retire_after_unused_days", 30))

    skills_dir = cfg.library_dir / "skills"
    retired_dir = cfg.library_dir / "retired"
    if not skills_dir.is_dir():
        return {"active_count": 0, "retired": []}

    active = sorted(p for p in skills_dir.iterdir() if p.is_dir())
    retired: list[str] = []
    cutoff = (datetime.now(UTC) - timedelta(days=unused_days)).isoformat()

    # Check last usage timestamp per skill
    usage_rows = db.conn.execute(
        "SELECT skill_name, MAX(ts) AS last_ts FROM usage GROUP BY skill_name"
    ).fetchall()
    last_used = {str(r["skill_name"]): str(r["last_ts"]) for r in usage_rows}

    if len(active) > max_active:
        # Retire oldest/least-used skills above cap
        scored = sorted(active, key=lambda p: last_used.get(p.name, ""))
        overflow = scored[: len(active) - max_active]
        retired_dir.mkdir(parents=True, exist_ok=True)
        for p in overflow:
            if last_used.get(p.name, "") < cutoff or len(active) - len(retired) > max_active:
                dst = retired_dir / p.name
                if dst.exists():
                    shutil.rmtree(dst)
                shutil.move(str(p), str(dst))
                retired.append(p.name)

    return {"active_count": len(active) - len(retired), "retired": retired}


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
        hygiene = enforce_library_hygiene(cfg, db)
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
    hygiene = enforce_library_hygiene(cfg, db)
    if proposal is None:
        return {"status": "llm_unavailable", "metrics": metrics, "hygiene": hygiene}

    retired = set(proposal.retire_lessons)
    updated_lessons = [item for item in current_lessons if item not in retired]
    for nl in proposal.new_lessons:
        if nl not in updated_lessons:
            updated_lessons.append(nl)
            db.upsert_lesson(nl)

    if apply_local:
        write_lessons_md(cfg.lessons_path, updated_lessons)
        if proposal.source_weight_adjustments:
            rubric_path = cfg.repo_root / "config" / "rubric.yaml"
            rubric = dict(cfg.rubric)
            weights = dict(rubric.get("source_weights") or {})
            for src, val in proposal.source_weight_adjustments.items():
                weights[src] = round(min(1.6, max(0.5, float(val))), 2)
            rubric["source_weights"] = weights
            rubric_path.write_text(yaml.safe_dump(rubric, sort_keys=False), encoding="utf-8")

    return {
        "status": "ok",
        "model": used_model,
        "proposal": proposal.model_dump(),
        "applied_local": apply_local,
        "metrics": metrics,
        "hygiene": hygiene,
    }
