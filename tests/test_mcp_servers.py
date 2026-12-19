import json
from mcp_servers import analytics_sql_server, documind_server


def test_documind_mcp_tools():
    docs = json.loads(documind_server.list_knowledge_documents())
    assert docs["total_chunks"] >= 12
    res = json.loads(documind_server.documind_hybrid_search("SLA uptime", top_k=2))
    assert res["citations"]
    assert res["citations"][0]["source"] == "cloud_sla_contract.md"


def test_sql_mcp_tools():
    schema = json.loads(analytics_sql_server.analytics_get_schema())
    assert "sales_orders" in schema["tables"]
    ok = json.loads(analytics_sql_server.analytics_sql_query("SELECT COUNT(*) AS n FROM sales_orders"))
    assert ok["status"] == "ok"
    assert ok["rows"][0]["n"] >= 5

    blocked = json.loads(analytics_sql_server.analytics_sql_query("DROP TABLE sales_orders"))
    assert blocked["status"] == "blocked"
