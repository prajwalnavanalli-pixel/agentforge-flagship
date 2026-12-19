from __future__ import annotations

import time
import uuid
from typing import Any

from app.config import Settings
from app.guardrails import (
    detect_high_risk_action,
    redact_pii,
    scan_prompt_injection,
    validate_tool_permission,
)
from app.llm import LLMProviderAdapter
from app.memory import DurableMemoryStore
from app.rag import HybridRAGIndex
from app.sandbox import compute_numeric_summary
from app.schemas import ApprovalDecision, WorkflowRequest, WorkflowResponse
from app.sql_tool import SafeAnalyticsSQLTool, SafeSQLViolation
from app.tracing import TraceRecorder, utc_now_iso


class AgentForgeOrchestrator:
    """Supervisor state machine: GUARDRAIL -> PLAN -> RESEARCHER / ANALYST / CODER -> VERIFIER -> HITL -> FINALIZE."""

    def __init__(
        self,
        settings: Settings,
        memory: DurableMemoryStore,
        rag: HybridRAGIndex,
        sql_tool: SafeAnalyticsSQLTool,
        llm: LLMProviderAdapter,
    ):
        self.settings = settings
        self.memory = memory
        self.rag = rag
        self.sql_tool = sql_tool
        self.llm = llm

    def run_workflow(self, request: WorkflowRequest) -> WorkflowResponse:
        run_id = uuid.uuid4().hex[:12]
        created_at = utc_now_iso()
        wall_start = time.perf_counter()
        recorder = TraceRecorder(run_id=run_id, store=self.memory)

        state: dict[str, Any] = {
            "run_id": run_id,
            "status": "running",
            "execution_mode": self.llm.active_mode,
            "objective": request.objective,
            "plan": [],
            "agents_invoked": ["supervisor"],
            "tools_used": [],
            "citations": [],
            "sql_results": [],
            "sql_executed": None,
            "calculations": {},
            "verification": {},
            "guardrail_summary": {"input_allowed": True, "findings": [], "indirect_hits": []},
            "pending_approval": None,
            "final_report": "",
            "total_latency_ms": 0.0,
            "estimated_cost_usd": 0.0,
            "created_at": created_at,
            "updated_at": created_at,
            "requested_action": request.requested_action,
            "context": request.context,
        }
        # Persist initial row so foreign key constraints on trace_spans always succeed
        self.memory.save_run(state)

        # 1. Input Guardrail Scan (Direct prompt injection + PII redaction)
        t0 = time.perf_counter()
        input_check = scan_prompt_injection(f"{request.objective}\n{request.context}", source="user_input")
        state["guardrail_summary"]["input_allowed"] = input_check.allowed
        state["guardrail_summary"]["risk_score"] = input_check.risk_score
        state["guardrail_summary"]["findings"] = input_check.findings

        if not input_check.allowed:
            recorder.add_span(
                agent="guardrail",
                event="input_injection_scan",
                status="blocked",
                started_at=t0,
                input_summary=request.objective,
                output_summary=f"Blocked by guardrail: {input_check.findings}",
            )
            state["status"] = "blocked"
            state["final_report"] = (
                "### Request Blocked by Security Guardrail\n"
                f"Risk score: `{input_check.risk_score}` | Findings: `{', '.join(input_check.findings)}`"
            )
            state["total_latency_ms"] = round((time.perf_counter() - wall_start) * 1000.0, 2)
            state["updated_at"] = utc_now_iso()
            self.memory.save_run(state)
            return self._to_response(state)

        safe_objective = redact_pii(request.objective)[0]
        state["objective"] = safe_objective
        recorder.add_span(
            agent="guardrail",
            event="input_injection_scan",
            status="ok" if not input_check.findings else "warning",
            started_at=t0,
            input_summary=safe_objective,
            output_summary=f"allowed=True, risk={input_check.risk_score}, findings={input_check.findings}",
        )

        # 2. Supervisor Planning
        t0 = time.perf_counter()
        plan = ["Scan input for prompt injection & PII"]
        sql_candidate = self.sql_tool.suggest_sql_for_objective(safe_objective) if request.use_sql_analytics else None
        if request.use_hybrid_rag:
            plan.append("Dispatch researcher agent to DocuMind Hybrid RAG MCP tool")
        if sql_candidate:
            plan.append("Dispatch analyst agent to safe read-only SQL MCP tool")
            plan.append("Dispatch coder agent to compute deterministic KPIs")
        plan.append("Dispatch verifier agent to check grounding & indirect injection")
        risky_hit = detect_high_risk_action(safe_objective, request.requested_action)
        if risky_hit and self.settings.require_hitl_for_risk:
            plan.append(f"Pause at human-in-the-loop approval gate ({risky_hit[0]})")
        plan.append("Synthesize cited executive brief")
        state["plan"] = plan
        recorder.add_span(
            agent="supervisor",
            event="plan_workflow",
            status="ok",
            started_at=t0,
            input_summary=safe_objective,
            output_summary=f"Generated {len(plan)}-step plan",
        )

        # 3. Researcher Agent -> DocuMind Hybrid RAG MCP Tool
        if request.use_hybrid_rag and validate_tool_permission("documind_hybrid_search"):
            t0 = time.perf_counter()
            state["agents_invoked"].append("researcher")
            state["tools_used"].append("documind_hybrid_search")
            raw_citations = self.rag.search(safe_objective, top_k=3, mode="hybrid")
            safe_citations = []
            for c in raw_citations:
                doc_check = scan_prompt_injection(c.excerpt, source=f"retrieved:{c.chunk_id}")
                if not doc_check.allowed:
                    state["guardrail_summary"]["indirect_hits"].extend(doc_check.findings)
                else:
                    c_dict = c.model_dump()
                    c_dict["excerpt"] = doc_check.redacted_text
                    safe_citations.append(c_dict)
            state["citations"] = safe_citations
            recorder.add_span(
                agent="researcher",
                event="hybrid_rag_retrieve",
                status="warning" if state["guardrail_summary"]["indirect_hits"] else "ok",
                started_at=t0,
                input_summary=safe_objective,
                output_summary=f"Retrieved {len(safe_citations)} grounded section(s)",
                tool_name="documind_hybrid_search",
            )

        # 4. Analyst Agent -> Safe Read-Only SQL MCP Tool
        if sql_candidate and validate_tool_permission("analytics_sql_query"):
            t0 = time.perf_counter()
            state["agents_invoked"].append("analyst")
            state["tools_used"].append("analytics_sql_query")
            try:
                rows = self.sql_tool.execute_readonly(sql_candidate, max_rows=self.settings.sql_row_limit)
                state["sql_executed"] = sql_candidate
                state["sql_results"] = rows
                recorder.add_span(
                    agent="analyst",
                    event="readonly_sql_query",
                    status="ok",
                    started_at=t0,
                    input_summary=sql_candidate,
                    output_summary=f"Returned {len(rows)} row(s)",
                    tool_name="analytics_sql_query",
                )
            except SafeSQLViolation as exc:
                recorder.add_span(
                    agent="analyst",
                    event="readonly_sql_query",
                    status="blocked",
                    started_at=t0,
                    input_summary=sql_candidate,
                    output_summary=str(exc),
                    tool_name="analytics_sql_query",
                )

        # 5. Coder Agent -> Safe Numeric KPI Sandbox
        if state["sql_results"] and validate_tool_permission("python_safe_calculator"):
            t0 = time.perf_counter()
            state["agents_invoked"].append("coder")
            state["tools_used"].append("python_safe_calculator")
            calc = compute_numeric_summary(state["sql_results"])
            state["calculations"] = calc
            recorder.add_span(
                agent="coder",
                event="compute_kpis",
                status="ok",
                started_at=t0,
                input_summary=f"{len(state['sql_results'])} SQL rows",
                output_summary=str(calc),
                tool_name="python_safe_calculator",
            )

        # 6. Verifier Agent -> Grounding & Citation Audit
        t0 = time.perf_counter()
        state["agents_invoked"].append("verifier")
        state["tools_used"].append("verifier_check_citations")
        citation_count = len(state["citations"])
        sql_row_count = len(state["sql_results"])
        grounded = (citation_count > 0) or (sql_row_count > 0)
        verification = {
            "status": "verified" if grounded else "insufficient_evidence",
            "grounded": grounded,
            "citation_count": citation_count,
            "sql_row_count": sql_row_count,
            "indirect_injection_blocked": len(state["guardrail_summary"]["indirect_hits"]),
        }
        state["verification"] = verification
        recorder.add_span(
            agent="verifier",
            event="grounding_verification",
            status="ok" if grounded else "warning",
            started_at=t0,
            input_summary=f"citations={citation_count}, sql_rows={sql_row_count}",
            output_summary=f"verdict={verification['status']}",
            tool_name="verifier_check_citations",
        )

        # 7. Human-in-the-Loop Interrupt Checkpoint
        if risky_hit and self.settings.require_hitl_for_risk:
            t0 = time.perf_counter()
            action_type, reason = risky_hit
            state["status"] = "awaiting_approval"
            state["pending_approval"] = {
                "action_type": action_type,
                "reason": reason,
                "payload_preview": {
                    "objective": safe_objective,
                    "citations_count": citation_count,
                    "sql_row_count": sql_row_count,
                    "calculations": state["calculations"],
                },
            }
            state["final_report"] = (
                f"### Paused — Human Approval Required (`{action_type}`)\n\n"
                f"{reason}\n\n"
                "Review the retrieved evidence and approve or reject in the HITL Queue to resume this checkpoint."
            )
            recorder.add_span(
                agent="supervisor",
                event="hitl_interrupt",
                status="interrupted",
                started_at=t0,
                input_summary=action_type,
                output_summary=reason,
            )
            state["total_latency_ms"] = round((time.perf_counter() - wall_start) * 1000.0, 2)
            state["updated_at"] = utc_now_iso()
            self.memory.save_run(state)
            return self._to_response(state)

        # 8. Final Report Synthesis
        return self._finalize_run(state, recorder, wall_start)

    def resume_approval(self, run_id: str, decision: ApprovalDecision) -> WorkflowResponse:
        state = self.memory.get_run(run_id)
        if state is None:
            raise KeyError(f"Workflow run '{run_id}' not found.")
        if state["status"] != "awaiting_approval" or not state.get("pending_approval"):
            raise ValueError(f"Workflow run '{run_id}' is not awaiting approval (status={state['status']}).")

        existing_spans = self.memory.get_spans(run_id)
        recorder = TraceRecorder(run_id=run_id, store=self.memory, initial_step=len(existing_spans))
        wall_start = time.perf_counter()
        t0 = time.perf_counter()
        action_type = state["pending_approval"]["action_type"]
        decided_at = utc_now_iso()

        self.memory.record_approval(
            run_id=run_id,
            action_type=action_type,
            approved=decision.approved,
            reviewer=decision.reviewer,
            comment=decision.comment,
            decided_at=decided_at,
        )

        if not decision.approved:
            state["status"] = "rejected"
            state["pending_approval"] = None
            state["final_report"] = (
                f"### Action Rejected by `{decision.reviewer}` (`{action_type}`)\n\n"
                f"Comment: {decision.comment or 'No comment provided.'}\n\n"
                "Workflow terminated safely without executing the high-impact action."
            )
            recorder.add_span(
                agent="human_reviewer",
                event="hitl_rejected",
                status="blocked",
                started_at=t0,
                input_summary=f"reviewer={decision.reviewer}, action={action_type}",
                output_summary=decision.comment or "Rejected",
            )
            state["total_latency_ms"] = round(state.get("total_latency_ms", 0.0) + (time.perf_counter() - wall_start) * 1000.0, 2)
            state["updated_at"] = decided_at
            self.memory.save_run(state)
            return self._to_response(state)

        recorder.add_span(
            agent="human_reviewer",
            event="hitl_approved",
            status="ok",
            started_at=t0,
            input_summary=f"reviewer={decision.reviewer}, action={action_type}",
            output_summary=decision.comment or "Approved to proceed",
        )
        state["pending_approval"] = None
        state["approval_note"] = f"Approved by {decision.reviewer} at {decided_at} ({decision.comment or 'ok'})."
        return self._finalize_run(state, recorder, wall_start, base_latency_ms=state.get("total_latency_ms", 0.0))

    def _finalize_run(
        self,
        state: dict[str, Any],
        recorder: TraceRecorder,
        wall_start: float,
        base_latency_ms: float = 0.0,
    ) -> WorkflowResponse:
        t0 = time.perf_counter()
        report, cost_usd = self.llm.synthesize_report(
            objective=state["objective"],
            citations=state["citations"],
            sql_rows=state["sql_results"],
            calculations=state["calculations"],
            verification=state["verification"],
        )
        if state.get("approval_note"):
            report += f"\n\n> **HITL Audit:** {state['approval_note']}"
        report, _ = redact_pii(report)

        state["final_report"] = report
        state["estimated_cost_usd"] = cost_usd
        state["status"] = "completed"
        recorder.add_span(
            agent="synthesizer",
            event="finalize_report",
            status="ok",
            started_at=t0,
            input_summary=f"mode={self.llm.active_mode}",
            output_summary=f"report_chars={len(report)}, cost_usd={cost_usd}",
        )
        state["total_latency_ms"] = round(base_latency_ms + (time.perf_counter() - wall_start) * 1000.0, 2)
        state["updated_at"] = utc_now_iso()
        self.memory.save_run(state)
        return self._to_response(state)

    def get_run(self, run_id: str) -> WorkflowResponse | None:
        state = self.memory.get_run(run_id)
        if state is None:
            return None
        return self._to_response(state)

    def _to_response(self, state: dict[str, Any]) -> WorkflowResponse:
        spans = self.memory.get_spans(state["run_id"])
        clean = {k: v for k, v in state.items() if k in WorkflowResponse.model_fields}
        clean["spans"] = spans
        return WorkflowResponse(**clean)
