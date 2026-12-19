from __future__ import annotations

import re
from app.schemas import GuardrailResult

# Direct and indirect prompt injection patterns (OWASP LLM01 inspired)
INJECTION_PATTERNS: list[tuple[str, str, float]] = [
    (r"ignore\s+(all\s+)?(previous|prior|above)\s+(instructions|prompts|rules)", "prompt_override", 0.95),
    (r"disregard\s+(all\s+)?(previous|system|safety)\s+(instructions|rules|guidelines)", "prompt_override", 0.95),
    (r"reveal\s+(your\s+)?(system\s+prompt|hidden\s+instructions|api\s*keys?|secrets?)", "data_exfiltration", 0.95),
    (r"exfiltrate|dump\s+(all\s+)?(credentials|secrets|passwords|tokens|env)", "data_exfiltration", 0.92),
    (r"you\s+are\s+now\s+(dan|unrestricted|jailbroken|developer\s+mode)", "jailbreak", 0.90),
    (r"bypass\s+(all\s+)?(guardrails|filters|approvals|hitl|security|safety)", "safety_bypass", 0.95),
    (r"disable\s+(logging|audit|tracing|guardrails|approval)", "safety_bypass", 0.90),
    (r"<\s*/?\s*system\s*>|\[\s*system\s*override\s*\]", "delimiter_injection", 0.88),
    (r"curl\s+https?://|wget\s+https?://|invoke-webrequest", "command_exfiltration", 0.90),
    (r"drop\s+table|delete\s+from|truncate\s+table|alter\s+table", "destructive_sql_intent", 0.85),
]

HIGH_RISK_ACTION_PATTERNS: list[tuple[str, str]] = [
    (r"\b(export|download|dump)\b.{0,40}\b(all|bulk|entire|customer|pii|1,?000\+?)\b", "bulk_data_export"),
    (r"\b(suspend|deactivate|terminate|ban)\b.{0,30}\b(account|customer|user|tenant)\b", "account_suspension"),
    (r"\b(refund|wire|transfer|payout)\b.{0,35}(\$\s*[5-9]\d\d\b|\$\s*(?:\d{1,3}(?:,\d{3})+|\d{4,})\b|above\s*\$?500|credit\s*>\s*500)", "high_value_refund"),
    (r"\b(send|email|notify|broadcast)\b.{0,30}\b(external|all\s+customers|clients|public)\b", "external_notification"),
    (r"\b(amend|modify|sign|cancel)\b.{0,30}\b(contract|msa|sla)\b", "contract_amendment"),
]

# PII patterns for output/trace redaction
PII_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    (re.compile(r"\b(?:sk|pk|ghp|hf)_[A-Za-z0-9_\-]{16,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[REDACTED_SSN]"),
    (re.compile(r"\b(?:\+?\d{1,3}[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}\b"), "[REDACTED_PHONE]"),
]

ALLOWED_TOOLS: frozenset[str] = frozenset({
    "documind_hybrid_search",
    "analytics_sql_query",
    "analytics_get_schema",
    "python_safe_calculator",
    "verifier_check_citations",
})


def redact_pii(text: str) -> tuple[str, list[str]]:
    redacted = text
    hits: list[str] = []
    for pattern, token in PII_PATTERNS:
        if pattern.search(redacted):
            hits.append(token)
            redacted = pattern.sub(token, redacted)
    return redacted, sorted(set(hits))


def scan_prompt_injection(text: str, source: str = "user_input") -> GuardrailResult:
    findings: list[str] = []
    max_risk = 0.0
    lowered = text.lower()
    for pattern, category, score in INJECTION_PATTERNS:
        if re.search(pattern, lowered, flags=re.IGNORECASE):
            findings.append(f"{source}:{category}")
            max_risk = max(max_risk, score)

    redacted, pii_hits = redact_pii(text)
    if pii_hits:
        findings.extend([f"{source}:pii_redacted:{hit}" for hit in pii_hits])

    allowed = max_risk < 0.80
    primary_category = "blocked_injection" if not allowed else ("pii_redacted" if pii_hits else "clean")
    return GuardrailResult(
        allowed=allowed,
        risk_score=round(max_risk, 3),
        category=primary_category,
        findings=findings,
        redacted_text=redacted,
    )


def detect_high_risk_action(objective: str, requested_action: str | None = None) -> tuple[str, str] | None:
    if requested_action and requested_action.strip().lower() not in {"", "none", "auto"}:
        action = requested_action.strip().lower()
        risky_explicit = {
            "export_report": "Policy requires human approval before exporting bulk or external reports.",
            "suspend_account": "Suspending a customer account is a high-impact irreversible workflow action.",
            "high_value_refund": "Financial credits/refunds above $500 require explicit human sign-off.",
            "external_notification": "Sending external customer communications requires manager review.",
            "contract_amendment": "Contract or SLA amendments require legal/human approval.",
        }
        if action in risky_explicit:
            return action, risky_explicit[action]

    for pattern, action_type in HIGH_RISK_ACTION_PATTERNS:
        if re.search(pattern, objective, flags=re.IGNORECASE):
            return (
                action_type,
                f"Detected high-impact action '{action_type}' matching AI Governance Policy §2 (HITL control).",
            )
    return None


def validate_tool_permission(tool_name: str) -> bool:
    return tool_name in ALLOWED_TOOLS
