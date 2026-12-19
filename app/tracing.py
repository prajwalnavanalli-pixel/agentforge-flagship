from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from typing import Any

from app.guardrails import redact_pii
from app.memory import DurableMemoryStore


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class TraceRecorder:
    """Lightweight structured span recorder with automatic PII redaction."""

    def __init__(self, run_id: str, store: DurableMemoryStore, initial_step: int = 0):
        self.run_id = run_id
        self.store = store
        self.step_index = initial_step
        self.spans: list[dict[str, Any]] = []

    def add_span(
        self,
        agent: str,
        event: str,
        status: str,
        started_at: float,
        input_summary: str,
        output_summary: str,
        tool_name: str | None = None,
    ) -> dict[str, Any]:
        self.step_index += 1
        latency_ms = round((time.perf_counter() - started_at) * 1000.0, 2)
        safe_in, _ = redact_pii(input_summary[:400])
        safe_out, _ = redact_pii(output_summary[:600])
        span = {
            "span_id": uuid.uuid4().hex[:12],
            "run_id": self.run_id,
            "step_index": self.step_index,
            "agent": agent,
            "event": event,
            "status": status,
            "latency_ms": latency_ms,
            "input_summary": safe_in,
            "output_summary": safe_out,
            "tool_name": tool_name,
            "timestamp": utc_now_iso(),
        }
        self.spans.append(span)
        self.store.save_span(span)
        return span
