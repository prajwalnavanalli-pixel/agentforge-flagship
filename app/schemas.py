from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


RunStatus = Literal["running", "awaiting_approval", "completed", "rejected", "blocked", "failed"]


class WorkflowRequest(BaseModel):
    objective: str = Field(min_length=4, max_length=2000)
    context: str = Field(default="", max_length=5000)
    requested_action: str | None = Field(
        default=None,
        description="Optional action hint such as 'export_report', 'suspend_account', or 'none'.",
    )
    use_hybrid_rag: bool = True
    use_sql_analytics: bool = True
    max_steps: int = Field(default=6, ge=1, le=12)


class ApprovalDecision(BaseModel):
    approved: bool
    reviewer: str = Field(default="human_reviewer", min_length=2, max_length=120)
    comment: str = Field(default="", max_length=1000)


class Citation(BaseModel):
    source: str
    section: str
    chunk_id: str
    score: float
    bm25_rank: int
    tfidf_rank: int
    excerpt: str


class TraceSpan(BaseModel):
    span_id: str
    run_id: str
    step_index: int
    agent: str
    event: str
    status: Literal["ok", "warning", "blocked", "interrupted", "error"]
    latency_ms: float
    input_summary: str
    output_summary: str
    tool_name: str | None = None
    timestamp: str


class GuardrailResult(BaseModel):
    allowed: bool
    risk_score: float = Field(ge=0.0, le=1.0)
    category: str
    findings: list[str] = Field(default_factory=list)
    redacted_text: str


class PendingApproval(BaseModel):
    action_type: str
    reason: str
    payload_preview: dict[str, Any]


class WorkflowResponse(BaseModel):
    run_id: str
    status: RunStatus
    execution_mode: str
    objective: str
    plan: list[str]
    agents_invoked: list[str]
    tools_used: list[str]
    citations: list[Citation] = Field(default_factory=list)
    sql_results: list[dict[str, Any]] = Field(default_factory=list)
    sql_executed: str | None = None
    calculations: dict[str, Any] = Field(default_factory=dict)
    verification: dict[str, Any] = Field(default_factory=dict)
    guardrail_summary: dict[str, Any] = Field(default_factory=dict)
    pending_approval: PendingApproval | None = None
    final_report: str
    total_latency_ms: float
    estimated_cost_usd: float
    created_at: str
    updated_at: str
    spans: list[TraceSpan] = Field(default_factory=list)


class RagSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    top_k: int = Field(default=3, ge=1, le=10)
    mode: Literal["hybrid", "bm25", "tfidf"] = "hybrid"


class SqlQueryRequest(BaseModel):
    sql: str = Field(min_length=6, max_length=2000)
    max_rows: int = Field(default=50, ge=1, le=200)
