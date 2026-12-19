from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator


class DurableMemoryStore:
    """SQLite-backed state checkpointing, trace spans, and audit log store."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS workflow_runs (
                    run_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    execution_mode TEXT NOT NULL,
                    objective TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS trace_spans (
                    span_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    step_index INTEGER NOT NULL,
                    agent TEXT NOT NULL,
                    event TEXT NOT NULL,
                    status TEXT NOT NULL,
                    latency_ms REAL NOT NULL,
                    input_summary TEXT NOT NULL,
                    output_summary TEXT NOT NULL,
                    tool_name TEXT,
                    timestamp TEXT NOT NULL,
                    FOREIGN KEY (run_id) REFERENCES workflow_runs(run_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS approval_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    action_type TEXT NOT NULL,
                    approved INTEGER NOT NULL,
                    reviewer TEXT NOT NULL,
                    comment TEXT NOT NULL,
                    decided_at TEXT NOT NULL,
                    FOREIGN KEY (run_id) REFERENCES workflow_runs(run_id) ON DELETE CASCADE
                );
                """
            )

    def save_run(self, state: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO workflow_runs (run_id, status, execution_mode, objective, state_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                    status = excluded.status,
                    state_json = excluded.state_json,
                    updated_at = excluded.updated_at
                """,
                (
                    state["run_id"],
                    state["status"],
                    state["execution_mode"],
                    state["objective"],
                    json.dumps(state),
                    state["created_at"],
                    state["updated_at"],
                ),
            )

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT state_json FROM workflow_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            if row is None:
                return None
            return json.loads(row["state_json"])

    def list_runs(self, status: str | None = None, limit: int = 30) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT state_json FROM workflow_runs WHERE status = ? ORDER BY updated_at DESC LIMIT ?",
                    (status, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT state_json FROM workflow_runs ORDER BY updated_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [json.loads(r["state_json"]) for r in rows]

    def save_span(self, span: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO trace_spans
                (span_id, run_id, step_index, agent, event, status, latency_ms, input_summary, output_summary, tool_name, timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    span["span_id"],
                    span["run_id"],
                    span["step_index"],
                    span["agent"],
                    span["event"],
                    span["status"],
                    span["latency_ms"],
                    span["input_summary"],
                    span["output_summary"],
                    span.get("tool_name"),
                    span["timestamp"],
                ),
            )

    def get_spans(self, run_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM trace_spans WHERE run_id = ? ORDER BY step_index ASC, timestamp ASC",
                (run_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def list_recent_spans(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM trace_spans ORDER BY timestamp DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def record_approval(
        self,
        run_id: str,
        action_type: str,
        approved: bool,
        reviewer: str,
        comment: str,
        decided_at: str,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO approval_audit (run_id, action_type, approved, reviewer, comment, decided_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (run_id, action_type, int(approved), reviewer, comment, decided_at),
            )

    def metrics_summary(self) -> dict[str, Any]:
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM workflow_runs").fetchone()[0]
            by_status_rows = conn.execute(
                "SELECT status, COUNT(*) as c FROM workflow_runs GROUP BY status"
            ).fetchall()
            span_count = conn.execute("SELECT COUNT(*) FROM trace_spans").fetchone()[0]
            avg_latency = conn.execute(
                "SELECT COALESCE(AVG(latency_ms), 0.0) FROM trace_spans"
            ).fetchone()[0]
            tool_rows = conn.execute(
                "SELECT tool_name, COUNT(*) as c FROM trace_spans WHERE tool_name IS NOT NULL GROUP BY tool_name"
            ).fetchall()
            return {
                "total_runs": int(total),
                "runs_by_status": {r["status"]: int(r["c"]) for r in by_status_rows},
                "total_spans": int(span_count),
                "avg_span_latency_ms": round(float(avg_latency), 2),
                "tool_calls": {r["tool_name"]: int(r["c"]) for r in tool_rows},
            }
