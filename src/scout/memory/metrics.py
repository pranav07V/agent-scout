"""Observability metrics for `scout metrics` and weekly reflection."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from scout.memory.db import ScoutDB, utc_today


def compute_metrics(db: ScoutDB, *, days: int = 7) -> dict[str, Any]:
    since = (datetime.now(UTC) - timedelta(days=days)).isoformat()

    proposals = db.conn.execute(
        "SELECT COUNT(*) AS c FROM decisions "
        "WHERE stage='propose' AND verdict='pr_opened' AND ts >= ?",
        (since,),
    ).fetchone()["c"]

    fb_rows = db.conn.execute(
        """
        SELECT i.source, f.human_verdict, COUNT(*) AS c
        FROM feedback f
        JOIN items i ON i.id = f.item_id
        WHERE f.ts >= ?
        GROUP BY i.source, f.human_verdict
        """,
        (since,),
    ).fetchall()

    total_merged = 0
    total_closed = 0
    by_source: dict[str, dict[str, int]] = {}
    for r in fb_rows:
        src = str(r["source"])
        verdict = str(r["human_verdict"])
        cnt = int(r["c"])
        bucket = by_source.setdefault(src, {"merged": 0, "closed": 0})
        if verdict == "merged":
            bucket["merged"] += cnt
            total_merged += cnt
        elif verdict == "closed":
            bucket["closed"] += cnt
            total_closed += cnt

    source_precision: dict[str, float] = {}
    for src, b in by_source.items():
        denom = b["merged"] + b["closed"]
        source_precision[src] = round(b["merged"] / denom, 3) if denom else 0.0

    llm_rows = db.conn.execute(
        """
        SELECT provider, model, COUNT(*) AS total, SUM(CASE WHEN ok=0 THEN 1 ELSE 0 END) AS failed
        FROM llm_calls WHERE day = ?
        GROUP BY provider, model
        """,
        (utc_today(),),
    ).fetchall()

    llm_today = [
        {
            "provider": r["provider"],
            "model": r["model"],
            "calls": int(r["total"]),
            "failed": int(r["failed"]),
        }
        for r in llm_rows
    ]
    total_llm = sum(x["calls"] for x in llm_today)
    failed_llm = sum(x["failed"] for x in llm_today)

    total_verdicts = total_merged + total_closed
    return {
        "window_days": days,
        "proposals": int(proposals),
        "merged": total_merged,
        "closed": total_closed,
        "approval_rate": round(total_merged / total_verdicts, 3) if total_verdicts else 0.0,
        "source_precision": source_precision,
        "llm_calls_today": llm_today,
        "llm_failure_rate_today": round(failed_llm / total_llm, 3) if total_llm else 0.0,
    }
