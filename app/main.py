from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from app.config import ROOT_DIR, get_settings
from app.llm import LLMProviderAdapter
from app.memory import DurableMemoryStore
from app.orchestrator import AgentForgeOrchestrator
from app.rag import HybridRAGIndex
from app.schemas import (
    ApprovalDecision,
    RagSearchRequest,
    SqlQueryRequest,
    WorkflowRequest,
    WorkflowResponse,
)
from app.sql_tool import SafeAnalyticsSQLTool, SafeSQLViolation


STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app() -> FastAPI:
    settings = get_settings()
    memory = DurableMemoryStore(settings.resolved_db_path)
    rag = HybridRAGIndex(settings.resolved_kb_dir)
    sql_tool = SafeAnalyticsSQLTool(settings.resolved_analytics_db_path, default_row_limit=settings.sql_row_limit)
    llm = LLMProviderAdapter(settings)
    orchestrator = AgentForgeOrchestrator(settings=settings, memory=memory, rag=rag, sql_tool=sql_tool, llm=llm)

    app = FastAPI(
        title="AgentForge Flagship",
        description="Multi-Agent Research & Operations Platform with MCP Servers, Hybrid RAG, Safe SQL, HITL Checkpoints, Guardrails & Eval CI",
        version="2.0.0",
    )

    app.state.settings = settings
    app.state.memory = memory
    app.state.rag = rag
    app.state.sql_tool = sql_tool
    app.state.orchestrator = orchestrator

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/health")
    def health():
        return {
            "status": "ok",
            "version": "2.0.0",
            "execution_mode": llm.active_mode,
            "kb_chunks": len(rag.chunks),
            "mcp_servers": ["documind_mcp", "analytics_sql_mcp"],
            "tables": list(sql_tool.get_schema().keys()),
        }

    @app.post("/api/workflows", response_model=WorkflowResponse)
    def start_workflow(payload: WorkflowRequest):
        return orchestrator.run_workflow(payload)

    @app.get("/api/workflows")
    def list_workflows(status: str | None = Query(default=None), limit: int = Query(default=25, ge=1, le=100)):
        runs = memory.list_runs(status=status, limit=limit)
        return {"runs": runs, "count": len(runs)}

    @app.get("/api/workflows/{run_id}", response_model=WorkflowResponse)
    def get_workflow(run_id: str):
        run = orchestrator.get_run(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Workflow run not found.")
        return run

    @app.post("/api/workflows/{run_id}/approve", response_model=WorkflowResponse)
    def approve_workflow(run_id: str, decision: ApprovalDecision):
        try:
            return orchestrator.resume_approval(run_id, decision)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/api/traces")
    def recent_traces(limit: int = Query(default=50, ge=1, le=200)):
        return {"spans": memory.list_recent_spans(limit=limit)}

    @app.post("/api/mcp/documind/search")
    def mcp_documind_search(payload: RagSearchRequest):
        results = rag.search(payload.query, top_k=payload.top_k, mode=payload.mode)
        return {
            "tool": "documind_hybrid_search",
            "mode": payload.mode,
            "count": len(results),
            "citations": [c.model_dump() for c in results],
        }

    @app.get("/api/mcp/sql/schema")
    def mcp_sql_schema():
        return {"tool": "analytics_get_schema", "schema": sql_tool.get_schema()}

    @app.post("/api/mcp/sql/query")
    def mcp_sql_query(payload: SqlQueryRequest):
        try:
            rows = sql_tool.execute_readonly(payload.sql, max_rows=payload.max_rows)
            return {"tool": "analytics_sql_query", "row_count": len(rows), "rows": rows}
        except SafeSQLViolation as exc:
            raise HTTPException(status_code=400, detail=f"SQL guardrail blocked query: {exc}") from exc

    @app.get("/api/eval/latest")
    def latest_eval_report():
        report_path = ROOT_DIR / "eval" / "latest_report.json"
        if not report_path.exists():
            return {"available": False, "message": "Run `python -m eval.run_eval` to generate metrics."}
        return {"available": True, **json.loads(report_path.read_text(encoding="utf-8"))}

    @app.get("/api/stats")
    def stats():
        return memory.metrics_summary()

    @app.get("/metrics", response_class=PlainTextResponse)
    def prometheus_metrics():
        summary = memory.metrics_summary()
        lines = [
            "# HELP agentforge_runs_total Total workflow runs stored.",
            "# TYPE agentforge_runs_total counter",
            f"agentforge_runs_total {summary['total_runs']}",
            "# HELP agentforge_spans_total Total agent/tool trace spans recorded.",
            "# TYPE agentforge_spans_total counter",
            f"agentforge_spans_total {summary['total_spans']}",
            "# HELP agentforge_span_latency_ms_avg Average span latency in milliseconds.",
            "# TYPE agentforge_span_latency_ms_avg gauge",
            f"agentforge_span_latency_ms_avg {summary['avg_span_latency_ms']}",
        ]
        for status, count in summary["runs_by_status"].items():
            lines.append(f'agentforge_runs_by_status{{status="{status}"}} {count}')
        for tool, count in summary["tool_calls"].items():
            lines.append(f'agentforge_tool_calls_total{{tool="{tool}"}} {count}')
        return "\n".join(lines) + "\n"

    return app


app = create_app()
