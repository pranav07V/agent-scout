"""Free heuristic pre-filter, composite ranking (no megarepo bias), and FTS5 dedupe."""

from __future__ import annotations

import json
import math
from typing import Any

from scout.config import ScoutConfig
from scout.memory.db import ScoutDB


def compute_heuristic_score(item: dict[str, Any], cfg: ScoutConfig) -> tuple[bool, float, str]:
    """Returns (keep, priority_score, drop_reason). Runs at $0 before any LLM call."""
    meta = json.loads(item.get("metadata_json") or "{}")
    source = str(item.get("source") or "unknown")
    is_inbox = source in ("inbox", "pc_signal") or meta.get("priority") == "high"
    heur = cfg.rubric.get("heuristics", {})
    weights = cfg.rubric.get("source_weights", {})

    if not is_inbox:
        if heur.get("block_archived", True) and meta.get("archived"):
            return False, 0.0, "archived_repo"
        if heur.get("block_forks", True) and meta.get("fork"):
            return False, 0.0, "forked_repo"

    stars = float(meta.get("stars") or 0.0)
    has_skill_md = bool(meta.get("has_skill_md", False))
    max_mega = float(heur.get("max_megarepo_stars_without_skill", 40000))
    if not is_inbox and not has_skill_md and stars > max_mega:
        return False, 0.0, "megarepo_without_skill_md"

    # Composite priority: source weight + skill_md boost + log-scaled stars (never raw stars!)
    base_weight = float(weights.get(source, 1.0))
    skill_bonus = 2.5 if has_skill_md else 0.0
    inbox_boost = float(cfg.sources.get("inbox", {}).get("priority_boost", 3.0))
    inbox_bonus = inbox_boost if is_inbox else 0.0
    star_term = min(2.0, math.log10(stars + 1.0) * 0.45) if stars > 0 else 0.3
    return True, round(base_weight + skill_bonus + inbox_bonus + star_term, 3), ""


def filter_and_rank_discovered(
    cfg: ScoutConfig,
    db: ScoutDB,
    *,
    limit: int = 24,
) -> list[dict[str, Any]]:
    """Filters discovered items with free heuristics + FTS5 dedupe and returns ranked candidates."""
    # `needs_retry` items (LLM outage or missing from a batch) are re-queued, up to a cap,
    # so a transient provider failure never strands a candidate forever.
    max_attempts = int(cfg.rubric.get("triage", {}).get("max_triage_attempts", 3))
    discovered = db.list_items_by_status("discovered", limit=100)
    discovered += db.list_items_by_status("needs_retry", limit=50)
    passing: list[tuple[float, dict[str, Any]]] = []

    for item in discovered:
        item_id = item["id"]
        attempts = int(json.loads(item.get("metadata_json") or "{}").get("triage_attempts", 0))
        if item["status"] == "needs_retry" and attempts >= max_attempts:
            db.update_item(item_id, status="dropped_triage_failed")
            db.record_decision(item_id, "triage", "drop", reason=f"gave_up_after_{attempts}")
            continue
        keep, h_score, reason = compute_heuristic_score(item, cfg)
        if not keep:
            db.update_item(item_id, status="dropped_heuristic")
            db.record_decision(item_id, "heuristic", "drop", reason=reason)
            continue

        # Check FTS5 for near-duplicate already approved or proposed
        similar = db.search_similar_fts(
            f"{item['title']} {item['summary'][:200]}", exclude_id=item_id, limit=3
        )
        dup_match = next(
            (
                s
                for s in similar
                if s["status"] in ("approved", "pr_opened")
                and s["title"].lower() == item["title"].lower()
            ),
            None,
        )
        if dup_match is not None:
            db.update_item(item_id, status="dropped_duplicate")
            db.record_decision(
                item_id, "dedupe", "drop", reason=f"duplicate_of:{dup_match['id']}"
            )
            continue

        passing.append((h_score, item))

    passing.sort(key=lambda pair: pair[0], reverse=True)
    return [it for _, it in passing[:limit]]
