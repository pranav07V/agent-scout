"""SQLite + FTS5 memory store for Agent Scout."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_TRACKING_PARAMS = frozenset(("ref", "ref_src", "s", "t", "si", "fbclid", "gclid"))


def _is_tracking_param(name: str) -> bool:
    low = name.lower()
    return low.startswith("utm_") or low in _TRACKING_PARAMS


def canonicalize_url(url: str) -> str:
    raw = (url or "").strip()
    if not raw:
        return ""
    parts = urlsplit(raw)
    kept = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not _is_tracking_param(k)
    ]
    raw = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(kept), "")).rstrip("/?&")
    raw = re.sub(r"^https?://(www\.)?github\.com/", "https://github.com/", raw, flags=re.I)
    raw = re.sub(r"\.git$", "", raw, flags=re.I)
    return raw.rstrip("/")


def make_item_id(url: str) -> str:
    norm = canonicalize_url(url).lower()
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def utc_today() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d")


_SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS items (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL DEFAULT 'repo',
    url TEXT NOT NULL UNIQUE,
    source TEXT NOT NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'discovered',
    score REAL NOT NULL DEFAULT 0.0,
    risk TEXT NOT NULL DEFAULT 'unknown',
    commit_sha TEXT NOT NULL DEFAULT '',
    pr_number INTEGER,
    metadata_json TEXT NOT NULL DEFAULT '{}'
);

CREATE VIRTUAL TABLE IF NOT EXISTS items_fts USING fts5(
    item_id UNINDEXED,
    title,
    summary,
    url
);

CREATE TABLE IF NOT EXISTS signals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id TEXT NOT NULL,
    source TEXT NOT NULL,
    metric TEXT NOT NULL,
    value REAL NOT NULL,
    ts TEXT NOT NULL,
    FOREIGN KEY(item_id) REFERENCES items(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id TEXT NOT NULL,
    stage TEXT NOT NULL,
    verdict TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '',
    ts TEXT NOT NULL,
    FOREIGN KEY(item_id) REFERENCES items(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id TEXT NOT NULL,
    pr_number INTEGER,
    human_verdict TEXT NOT NULL,
    rejection_label TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    ts TEXT NOT NULL,
    FOREIGN KEY(item_id) REFERENCES items(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    skill_name TEXT NOT NULL,
    agent TEXT NOT NULL DEFAULT 'unknown',
    ts TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lessons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    text TEXT NOT NULL UNIQUE,
    evidence_ids TEXT NOT NULL DEFAULT '[]',
    active INTEGER NOT NULL DEFAULT 1,
    created TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS llm_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    day TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    task TEXT NOT NULL,
    tokens_in INTEGER NOT NULL DEFAULT 0,
    tokens_out INTEGER NOT NULL DEFAULT 0,
    ok INTEGER NOT NULL DEFAULT 1,
    latency_ms INTEGER NOT NULL DEFAULT 0,
    error TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS llm_cache (
    cache_key TEXT PRIMARY KEY,
    task TEXT NOT NULL,
    model TEXT NOT NULL,
    response_json TEXT NOT NULL,
    created TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS doc_hashes (
    url TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    digest TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS provider_cooldowns (
    provider_model TEXT PRIMARY KEY,
    until_ts TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT ''
);
"""


class ScoutDB:
    """Thin, deterministic SQLite + FTS5 persistence layer."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(_SCHEMA_SQL)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> ScoutDB:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    # -- Items & FTS5 ---------------------------------------------------------

    def upsert_item(
        self,
        *,
        url: str,
        source: str,
        title: str,
        kind: str = "repo",
        summary: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> tuple[str, bool]:
        """Inserts a new item or updates last_seen. Returns (item_id, is_new)."""
        norm_url = canonicalize_url(url)
        item_id = make_item_id(norm_url)
        now = utc_now_iso()
        existing = self.conn.execute(
            "SELECT id, metadata_json FROM items WHERE id = ?", (item_id,)
        ).fetchone()
        if existing is not None:
            merged_meta = json.loads(existing["metadata_json"] or "{}")
            if metadata:
                merged_meta.update(metadata)
            self.conn.execute(
                "UPDATE items SET last_seen = ?, metadata_json = ? WHERE id = ?",
                (now, json.dumps(merged_meta), item_id),
            )
            self.conn.commit()
            return item_id, False

        self.conn.execute(
            """
            INSERT INTO items(id, kind, url, source, title, summary, first_seen, last_seen,
                              status, metadata_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'discovered', ?)
            """,
            (
                item_id,
                kind,
                norm_url,
                source,
                title[:240],
                summary[:800],
                now,
                now,
                json.dumps(metadata or {}),
            ),
        )
        self.conn.execute(
            "INSERT INTO items_fts(item_id, title, summary, url) VALUES (?, ?, ?, ?)",
            (item_id, title[:240], summary[:800], norm_url),
        )
        self.conn.commit()
        return item_id, True

    def add_signal(self, item_id: str, source: str, metric: str, value: float) -> None:
        self.conn.execute(
            "INSERT INTO signals(item_id, source, metric, value, ts) VALUES (?, ?, ?, ?, ?)",
            (item_id, source, metric, float(value), utc_now_iso()),
        )
        self.conn.commit()

    def update_item(
        self,
        item_id: str,
        *,
        kind: str | None = None,
        status: str | None = None,
        score: float | None = None,
        risk: str | None = None,
        summary: str | None = None,
        commit_sha: str | None = None,
        pr_number: int | None = None,
        metadata_patch: dict[str, Any] | None = None,
    ) -> None:
        row = self.conn.execute(
            "SELECT title, summary, url, metadata_json FROM items WHERE id = ?", (item_id,)
        ).fetchone()
        if row is None:
            return
        fields: list[str] = []
        values: list[Any] = []
        for col, val in (
            ("kind", kind),
            ("status", status),
            ("score", score),
            ("risk", risk),
            ("summary", summary[:800] if summary is not None else None),
            ("commit_sha", commit_sha),
            ("pr_number", pr_number),
        ):
            if val is not None:
                fields.append(f"{col} = ?")
                values.append(val)
        if metadata_patch:
            meta = json.loads(row["metadata_json"] or "{}")
            meta.update(metadata_patch)
            fields.append("metadata_json = ?")
            values.append(json.dumps(meta))
        if not fields:
            return
        values.append(item_id)
        self.conn.execute(f"UPDATE items SET {', '.join(fields)} WHERE id = ?", values)
        if summary is not None:
            self.conn.execute("DELETE FROM items_fts WHERE item_id = ?", (item_id,))
            self.conn.execute(
                "INSERT INTO items_fts(item_id, title, summary, url) VALUES (?, ?, ?, ?)",
                (item_id, row["title"], summary[:800], row["url"]),
            )
        self.conn.commit()

    def get_item(self, item_id: str) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        return dict(row) if row else None

    def list_items_by_status(self, status: str, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM items WHERE status = ? ORDER BY score DESC, first_seen DESC LIMIT ?",
            (status, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def search_similar_fts(
        self, query_text: str, *, exclude_id: str | None = None, limit: int = 5
    ) -> list[dict[str, Any]]:
        tokens = [t for t in re.findall(r"[A-Za-z0-9]{3,}", query_text.lower())][:8]
        if not tokens:
            return []
        fts_query = " OR ".join(f'"{t}"' for t in tokens)
        try:
            rows = self.conn.execute(
                """
                SELECT i.id, i.title, i.url, i.status, i.kind, bm25(items_fts) AS rank
                FROM items_fts
                JOIN items i ON i.id = items_fts.item_id
                WHERE items_fts MATCH ?
                ORDER BY rank
                LIMIT ?
                """,
                (fts_query, limit + 1),
            ).fetchall()
        except sqlite3.OperationalError:
            return []
        out = [dict(r) for r in rows if r["id"] != exclude_id]
        return out[:limit]

    # -- Decisions & Feedback -------------------------------------------------

    def record_decision(
        self, item_id: str, stage: str, verdict: str, reason: str = "", model: str = ""
    ) -> None:
        self.conn.execute(
            """
            INSERT INTO decisions(item_id, stage, verdict, reason, model, ts)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (item_id, stage, verdict, reason[:500], model, utc_now_iso()),
        )
        self.conn.commit()

    def record_feedback(
        self,
        item_id: str,
        human_verdict: str,
        *,
        pr_number: int | None = None,
        rejection_label: str = "",
        note: str = "",
    ) -> None:
        self.conn.execute(
            """
            INSERT INTO feedback(item_id, pr_number, human_verdict, rejection_label, note, ts)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (item_id, pr_number, human_verdict, rejection_label, note[:500], utc_now_iso()),
        )
        self.conn.commit()

    def count_prs_opened_today(self) -> int:
        today_prefix = utc_today()
        row = self.conn.execute(
            """
            SELECT COUNT(*) AS c FROM decisions
            WHERE stage = 'propose' AND verdict = 'pr_opened' AND ts LIKE ?
            """,
            (f"{today_prefix}%",),
        ).fetchone()
        return int(row["c"]) if row else 0

    def count_rejections(self, item_id: str) -> int:
        row = self.conn.execute(
            "SELECT COUNT(*) AS c FROM feedback WHERE item_id = ? AND human_verdict = 'closed'",
            (item_id,),
        ).fetchone()
        return int(row["c"]) if row else 0

    # -- LLM Cache, Calls & Cooldowns -----------------------------------------

    def get_cache(self, cache_key: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT response_json FROM llm_cache WHERE cache_key = ?", (cache_key,)
        ).fetchone()
        if row is None:
            return None
        try:
            data = json.loads(row["response_json"])
            return data if isinstance(data, dict) else None
        except json.JSONDecodeError:
            return None

    def set_cache(self, cache_key: str, task: str, model: str, payload: dict[str, Any]) -> None:
        self.conn.execute(
            """
            INSERT OR REPLACE INTO llm_cache(cache_key, task, model, response_json, created)
            VALUES (?, ?, ?, ?, ?)
            """,
            (cache_key, task, model, json.dumps(payload), utc_now_iso()),
        )
        self.conn.commit()

    def log_llm_call(
        self,
        *,
        provider: str,
        model: str,
        task: str,
        tokens_in: int = 0,
        tokens_out: int = 0,
        ok: bool = True,
        latency_ms: int = 0,
        error: str = "",
    ) -> None:
        self.conn.execute(
            """
            INSERT INTO llm_calls(ts, day, provider, model, task, tokens_in, tokens_out,
                                  ok, latency_ms, error)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                utc_now_iso(),
                utc_today(),
                provider,
                model,
                task,
                int(tokens_in),
                int(tokens_out),
                1 if ok else 0,
                int(latency_ms),
                error[:300],
            ),
        )
        self.conn.commit()

    def count_llm_calls_today(self, provider: str, model: str) -> int:
        row = self.conn.execute(
            "SELECT COUNT(*) AS c FROM llm_calls WHERE day = ? AND provider = ? AND model = ?",
            (utc_today(), provider, model),
        ).fetchone()
        return int(row["c"]) if row else 0

    def set_cooldown(self, provider: str, model: str, seconds: int, reason: str = "") -> None:
        key = f"{provider}:{model}"
        until = (datetime.now(UTC) + timedelta(seconds=max(1, seconds))).isoformat()
        self.conn.execute(
            """
            INSERT OR REPLACE INTO provider_cooldowns(provider_model, until_ts, reason)
            VALUES (?, ?, ?)
            """,
            (key, until, reason[:200]),
        )
        self.conn.commit()

    def is_in_cooldown(self, provider: str, model: str) -> bool:
        key = f"{provider}:{model}"
        row = self.conn.execute(
            "SELECT until_ts FROM provider_cooldowns WHERE provider_model = ?", (key,)
        ).fetchone()
        if row is None:
            return False
        try:
            until = datetime.fromisoformat(row["until_ts"])
            if until.tzinfo is None:
                until = until.replace(tzinfo=UTC)
            return datetime.now(UTC) < until
        except ValueError:
            return False

    # -- Doc hashes (for doc_watcher) -----------------------------------------

    def get_doc_hash(self, url: str) -> str | None:
        row = self.conn.execute("SELECT digest FROM doc_hashes WHERE url = ?", (url,)).fetchone()
        return str(row["digest"]) if row else None

    def set_doc_hash(self, url: str, name: str, digest: str) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO doc_hashes(url, name, digest, updated_at) VALUES (?, ?, ?, ?)",
            (url, name, digest, utc_now_iso()),
        )
        self.conn.commit()

    # -- Lessons & Usage ------------------------------------------------------

    def get_active_lessons(self, limit: int = 5) -> list[str]:
        rows = self.conn.execute(
            "SELECT text FROM lessons WHERE active = 1 ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [str(r["text"]) for r in rows]

    def upsert_lesson(self, text: str, evidence_ids: list[str] | None = None) -> None:
        clean = text.strip()
        if not clean:
            return
        self.conn.execute(
            """
            INSERT OR IGNORE INTO lessons(text, evidence_ids, active, created)
            VALUES (?, ?, 1, ?)
            """,
            (clean, json.dumps(evidence_ids or []), utc_now_iso()),
        )
        self.conn.commit()

    def record_usage(self, skill_name: str, agent: str = "unknown") -> None:
        self.conn.execute(
            "INSERT INTO usage(skill_name, agent, ts) VALUES (?, ?, ?)",
            (skill_name, agent, utc_now_iso()),
        )
        self.conn.commit()
