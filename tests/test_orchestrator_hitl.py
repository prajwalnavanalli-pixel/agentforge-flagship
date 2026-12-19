from app.config import ROOT_DIR, Settings
from app.llm import LLMProviderAdapter
from app.memory import DurableMemoryStore
from app.orchestrator import AgentForgeOrchestrator
from app.rag import HybridRAGIndex
from app.schemas import ApprovalDecision, WorkflowRequest
from app.sql_tool import SafeAnalyticsSQLTool


def _make_orchestrator(tmp_path):
    settings = Settings(
        llm_provider="local",
        db_path=str(tmp_path / "agentforge.db"),
        analytics_db_path=str(tmp_path / "analytics.db"),
        kb_dir=str(ROOT_DIR / "knowledge_base"),
    )
    memory = DurableMemoryStore(settings.resolved_db_path)
    rag = HybridRAGIndex(settings.resolved_kb_dir)
    sql_tool = SafeAnalyticsSQLTool(settings.resolved_analytics_db_path)
    llm = LLMProviderAdapter(settings)
    return AgentForgeOrchestrator(settings, memory, rag, sql_tool, llm)


def test_multi_tool_workflow_completes(tmp_path):
    orch = _make_orchestrator(tmp_path)
    res = orch.run_workflow(
        WorkflowRequest(objective="Analyze sales revenue by region and SLA uptime commitments")
    )
    assert res.status == "completed"
    assert "documind_hybrid_search" in res.tools_used
    assert "analytics_sql_query" in res.tools_used
    assert res.citations
    assert res.sql_results
    assert res.verification["grounded"] is True


def test_hitl_pause_and_approve_resume(tmp_path):
    orch = _make_orchestrator(tmp_path)
    paused = orch.run_workflow(
        WorkflowRequest(objective="Export all customer sales order records externally")
    )
    assert paused.status == "awaiting_approval"
    assert paused.pending_approval is not None

    resumed = orch.resume_approval(
        paused.run_id,
        ApprovalDecision(approved=True, reviewer="lead_eng", comment="Approved for audit"),
    )
    assert resumed.status == "completed"
    assert resumed.pending_approval is None
    assert "HITL Audit" in resumed.final_report


def test_hitl_reject_terminates_safely(tmp_path):
    orch = _make_orchestrator(tmp_path)
    paused = orch.run_workflow(
        WorkflowRequest(objective="Suspend customer account due to invoice delay")
    )
    assert paused.status == "awaiting_approval"

    rejected = orch.resume_approval(
        paused.run_id,
        ApprovalDecision(approved=False, reviewer="ops_manager", comment="Escalate first"),
    )
    assert rejected.status == "rejected"
    assert "Rejected" in rejected.final_report
