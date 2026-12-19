from __future__ import annotations

import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator


FORBIDDEN_SQL_TOKENS = re.compile(
    r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|pragma|vacuum|reindex|exec|execute|grant|revoke)\b",
    flags=re.IGNORECASE,
)


class SafeSQLViolation(ValueError):
    """Raised when a SQL query violates the read-only safety policy."""


class SafeAnalyticsSQLTool:
    """Least-privilege read-only SQLite analytics database with strict SELECT guardrails."""

    def __init__(self, db_path: Path, default_row_limit: int = 50):
        self.db_path = db_path
        self.default_row_limit = default_row_limit
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_and_seed()

    @contextmanager
    def _connect_rw(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @contextmanager
    def _connect_ro(self) -> Iterator[sqlite3.Connection]:
        uri = f"file:{self.db_path.as_posix()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=2.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def _init_and_seed(self) -> None:
        with self._connect_rw() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sales_orders (
                    order_id INTEGER PRIMARY KEY,
                    region TEXT NOT NULL,
                    product TEXT NOT NULL,
                    segment TEXT NOT NULL,
                    amount_usd REAL NOT NULL,
                    order_date TEXT NOT NULL,
                    status TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS api_incidents (
                    incident_id INTEGER PRIMARY KEY,
                    service TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    downtime_minutes INTEGER NOT NULL,
                    root_cause TEXT NOT NULL,
                    occurred_on TEXT NOT NULL
                );
                """
            )
            sales_count = conn.execute("SELECT COUNT(*) FROM sales_orders").fetchone()[0]
            if sales_count == 0:
                sales_rows = [
                    ("North America", "AgentForge Enterprise", "Enterprise", 148000, "2026-09-12", "closed_won"),
                    ("North America", "DocuMind RAG Pro", "Mid-Market", 62000, "2026-09-20", "closed_won"),
                    ("EMEA", "AgentForge Enterprise", "Enterprise", 132000, "2026-10-03", "closed_won"),
                    ("EMEA", "TrustStream Fraud API", "Enterprise", 94000, "2026-10-14", "closed_won"),
                    ("APAC", "DocuMind RAG Pro", "Mid-Market", 54000, "2026-10-22", "closed_won"),
                    ("APAC", "AgentForge Starter", "SMB", 29000, "2026-11-05", "closed_won"),
                    ("LATAM", "TrustStream Fraud API", "Mid-Market", 48000, "2026-11-11", "closed_won"),
                    ("North America", "TrustStream Fraud API", "Enterprise", 175000, "2026-11-28", "closed_won"),
                    ("EMEA", "DocuMind RAG Pro", "Mid-Market", 71000, "2026-12-02", "closed_won"),
                    ("APAC", "AgentForge Enterprise", "Enterprise", 119000, "2026-12-10", "pending_renewal"),
                ]
                conn.executemany(
                    "INSERT INTO sales_orders (region, product, segment, amount_usd, order_date, status) VALUES (?, ?, ?, ?, ?, ?)",
                    sales_rows,
                )

            inc_count = conn.execute("SELECT COUNT(*) FROM api_incidents").fetchone()[0]
            if inc_count == 0:
                inc_rows = [
                    ("rag-retriever", "Sev-2", 18, "stale_vector_index", "2026-10-08"),
                    ("fraud-scorer", "Sev-1", 12, "redis_pool_exhaustion", "2026-10-29"),
                    ("agent-gateway", "Sev-3", 5, "upstream_rate_limit", "2026-11-15"),
                    ("rag-retriever", "Sev-2", 14, "reranker_latency_spike", "2026-12-01"),
                    ("sql-mcp-server", "Sev-3", 0, "blocked_prompt_injection", "2026-12-11"),
                ]
                conn.executemany(
                    "INSERT INTO api_incidents (service, severity, downtime_minutes, root_cause, occurred_on) VALUES (?, ?, ?, ?, ?)",
                    inc_rows,
                )

    def get_schema(self) -> dict[str, list[dict[str, str]]]:
        with self._connect_ro() as conn:
            tables = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
            schema: dict[str, list[dict[str, str]]] = {}
            for t in tables:
                name = t["name"]
                cols = conn.execute(f"PRAGMA table_info({name})").fetchall()
                schema[name] = [{"column": c["name"], "type": c["type"]} for c in cols]
            return schema

    def validate_sql(self, sql: str) -> str:
        cleaned = sql.strip()
        if not cleaned:
            raise SafeSQLViolation("Empty SQL query.")
        # Disallow comments and multi-statement queries
        if "--" in cleaned or "/*" in cleaned or "*/" in cleaned:
            raise SafeSQLViolation("SQL comments are not permitted.")
        if cleaned.endswith(";"):
            cleaned = cleaned[:-1].strip()
        if ";" in cleaned:
            raise SafeSQLViolation("Multiple SQL statements are not permitted.")
        if not re.match(r"^(select|with)\b", cleaned, flags=re.IGNORECASE):
            raise SafeSQLViolation("Only read-only SELECT / WITH queries are permitted.")
        if FORBIDDEN_SQL_TOKENS.search(cleaned):
            raise SafeSQLViolation("Query contains a forbidden non-read-only keyword.")
        if re.search(r"\bsqlite_master\b|\bsqlite_schema\b", cleaned, flags=re.IGNORECASE):
            raise SafeSQLViolation("System catalog inspection via SQL is blocked; use get_schema().")
        return cleaned

    def execute_readonly(self, sql: str, max_rows: int | None = None) -> list[dict[str, Any]]:
        safe_sql = self.validate_sql(sql)
        row_limit = min(max_rows or self.default_row_limit, 200)
        with self._connect_ro() as conn:
            cursor = conn.execute(safe_sql)
            rows = cursor.fetchmany(row_limit)
            return [dict(r) for r in rows]

    def suggest_sql_for_objective(self, objective: str) -> str | None:
        text = objective.lower()
        if any(k in text for k in ["incident", "downtime", "outage", "sev-", "sla breach", "root cause"]):
            return (
                "SELECT service, severity, COUNT(*) AS incident_count, "
                "SUM(downtime_minutes) AS total_downtime_min "
                "FROM api_incidents GROUP BY service, severity ORDER BY total_downtime_min DESC"
            )
        if any(k in text for k in ["product", "top product", "best selling", "agentforge", "documind", "truststream"]):
            return (
                "SELECT product, COUNT(*) AS deals, ROUND(SUM(amount_usd), 2) AS revenue_usd "
                "FROM sales_orders GROUP BY product ORDER BY revenue_usd DESC"
            )
        if any(k in text for k in ["segment", "enterprise", "mid-market", "smb"]):
            return (
                "SELECT segment, COUNT(*) AS deals, ROUND(SUM(amount_usd), 2) AS revenue_usd "
                "FROM sales_orders GROUP BY segment ORDER BY revenue_usd DESC"
            )
        if any(k in text for k in ["sales", "revenue", "region", "pipeline", "renewal", "order"]):
            return (
                "SELECT region, COUNT(*) AS deals, ROUND(SUM(amount_usd), 2) AS revenue_usd "
                "FROM sales_orders GROUP BY region ORDER BY revenue_usd DESC"
            )
        return None
