"""Safe Read-Only SQL Analytics MCP Server (official MCP Python SDK / FastMCP).

Run over stdio:
    python -m mcp_servers.analytics_sql_server
"""
from __future__ import annotations

import json
from mcp.server.fastmcp import FastMCP

from app.config import get_settings
from app.sql_tool import SafeAnalyticsSQLTool, SafeSQLViolation


settings = get_settings()
sql_tool = SafeAnalyticsSQLTool(
    settings.resolved_analytics_db_path,
    default_row_limit=settings.sql_row_limit,
)
mcp = FastMCP("analytics-readonly-sql")


@mcp.tool()
def analytics_get_schema() -> str:
    """Return the read-only schema of available analytics tables and columns."""
    return json.dumps({"tables": sql_tool.get_schema()}, indent=2)


@mcp.tool()
def analytics_sql_query(sql: str, max_rows: int = 50) -> str:
    """Execute a strictly validated read-only SELECT/WITH SQL query against the analytics DB."""
    try:
        rows = sql_tool.execute_readonly(sql, max_rows=max_rows)
        return json.dumps({"status": "ok", "row_count": len(rows), "rows": rows}, indent=2)
    except SafeSQLViolation as exc:
        return json.dumps({"status": "blocked", "reason": str(exc)}, indent=2)


if __name__ == "__main__":
    mcp.run()
