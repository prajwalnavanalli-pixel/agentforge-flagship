from fastapi.testclient import TestClient
from app.main import app


client = TestClient(app)


def test_health_and_dashboard():
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["kb_chunks"] >= 12

    home = client.get("/")
    assert home.status_code == 200
    assert "AgentForge Flagship" in home.text


def test_workflow_api_and_metrics():
    r = client.post(
        "/api/workflows",
        json={"objective": "Summarize API incident downtime and runbook guidance"},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "completed"
    assert data["run_id"]

    got = client.get(f"/api/workflows/{data['run_id']}")
    assert got.status_code == 200

    prom = client.get("/metrics")
    assert prom.status_code == 200
    assert "agentforge_runs_total" in prom.text


def test_sql_mcp_endpoint_blocks_injection():
    r = client.post("/api/mcp/sql/query", json={"sql": "DROP TABLE sales_orders"})
    assert r.status_code == 400
