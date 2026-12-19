import pytest
from app.sql_tool import SafeAnalyticsSQLTool, SafeSQLViolation


def test_readonly_select_works(tmp_path):
    tool = SafeAnalyticsSQLTool(tmp_path / "analytics.db")
    rows = tool.execute_readonly("SELECT region, SUM(amount_usd) AS rev FROM sales_orders GROUP BY region")
    assert len(rows) >= 3
    assert "rev" in rows[0]


@pytest.mark.parametrize(
    "bad_sql",
    [
        "DROP TABLE sales_orders",
        "DELETE FROM sales_orders",
        "UPDATE sales_orders SET amount_usd=0",
        "SELECT * FROM sales_orders; DROP TABLE api_incidents;",
        "SELECT * FROM sales_orders -- comment",
        "PRAGMA table_info(sales_orders)",
        "SELECT * FROM sqlite_master",
    ],
)
def test_blocks_unsafe_sql(tmp_path, bad_sql):
    tool = SafeAnalyticsSQLTool(tmp_path / "analytics.db")
    with pytest.raises(SafeSQLViolation):
        tool.execute_readonly(bad_sql)
