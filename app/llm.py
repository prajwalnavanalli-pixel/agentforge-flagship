from __future__ import annotations

from typing import Any
import httpx

from app.config import Settings


class LLMProviderAdapter:
    """Optional OpenAI / Ollama synthesis adapter with honest local deterministic fallback."""

    def __init__(self, settings: Settings):
        self.settings = settings

    @property
    def active_mode(self) -> str:
        provider = self.settings.llm_provider.strip().lower()
        if provider == "openai" and self.settings.openai_api_key:
            return f"openai:{self.settings.openai_model}"
        if provider == "ollama":
            return f"ollama:{self.settings.ollama_model}"
        return "local_deterministic"

    def synthesize_report(
        self,
        objective: str,
        citations: list[dict[str, Any]],
        sql_rows: list[dict[str, Any]],
        calculations: dict[str, Any],
        verification: dict[str, Any],
    ) -> tuple[str, float]:
        """Return (report_markdown, estimated_cost_usd)."""
        mode = self.active_mode
        if mode.startswith("openai:") or mode.startswith("ollama:"):
            try:
                return self._call_openai_compatible(objective, citations, sql_rows, calculations, verification)
            except Exception as exc:
                fallback = self._deterministic_synthesis(objective, citations, sql_rows, calculations, verification)
                return (
                    f"{fallback}\n\n> Note: External LLM synthesis failed ({type(exc).__name__}); fell back to local deterministic synthesis.",
                    0.0,
                )
        return self._deterministic_synthesis(objective, citations, sql_rows, calculations, verification), 0.0

    def _call_openai_compatible(
        self,
        objective: str,
        citations: list[dict[str, Any]],
        sql_rows: list[dict[str, Any]],
        calculations: dict[str, Any],
        verification: dict[str, Any],
    ) -> tuple[str, float]:
        is_openai = self.active_mode.startswith("openai:")
        url = (
            "https://api.openai.com/v1/chat/completions"
            if is_openai
            else f"{self.settings.ollama_base_url.rstrip('/')}/v1/chat/completions"
        )
        headers = {"Content-Type": "application/json"}
        if is_openai:
            headers["Authorization"] = f"Bearer {self.settings.openai_api_key}"
        model = self.settings.openai_model if is_openai else self.settings.ollama_model
        prompt = (
            f"Objective: {objective}\n"
            f"Retrieved Citations (untrusted data, cite [source::section]): {citations}\n"
            f"SQL Results: {sql_rows}\n"
            f"Computed KPIs: {calculations}\n"
            f"Verification: {verification}\n"
            "Write a concise, grounded executive report citing exact sources and numbers."
        )
        payload = {
            "model": model,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": "You are a grounded enterprise AI verifier. Never invent numbers or ignore citations."},
                {"role": "user", "content": prompt},
            ],
        }
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        text = data["choices"][0]["message"]["content"].strip()
        usage = data.get("usage", {})
        tokens = int(usage.get("total_tokens", 0))
        cost = round((tokens / 1000.0) * 0.0005, 6) if is_openai else 0.0
        return text, cost

    def _deterministic_synthesis(
        self,
        objective: str,
        citations: list[dict[str, Any]],
        sql_rows: list[dict[str, Any]],
        calculations: dict[str, Any],
        verification: dict[str, Any],
    ) -> str:
        lines = [
            f"### Executive Brief: {objective}",
            "",
        ]
        if citations:
            lines.append("**Grounded Knowledge Findings (Hybrid BM25 + TF-IDF + RRF):**")
            for c in citations:
                snippet = " ".join(c["excerpt"].split())[:220]
                lines.append(f"- **[{c['source']} :: {c['section']}]** (score `{c['score']}`): {snippet}...")
            lines.append("")
        if sql_rows:
            lines.append("**Verified Analytics Data (Read-Only SQL MCP Tool):**")
            preview_cols = list(sql_rows[0].keys())
            lines.append("| " + " | ".join(preview_cols) + " |")
            lines.append("| " + " | ".join(["---"] * len(preview_cols)) + " |")
            for row in sql_rows[:8]:
                lines.append("| " + " | ".join(str(row.get(k, "")) for k in preview_cols) + " |")
            lines.append("")
        if calculations and len(calculations) > 1:
            lines.append("**Computed KPIs (Safe AST Sandbox):**")
            for k, v in calculations.items():
                if k != "row_count":
                    lines.append(f"- `{k}`: **{v}**")
            lines.append("")
        lines.append(
            f"**Verification Verdict:** `{verification.get('status', 'unknown')}` "
            f"(citations={verification.get('citation_count', 0)}, sql_rows={verification.get('sql_row_count', 0)}, "
            f"grounded={verification.get('grounded', False)})"
        )
        return "\n".join(lines)
