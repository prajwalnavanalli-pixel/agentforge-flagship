# AI Governance & Model Risk Policy

## 1. Purpose and Scope
This policy governs all production AI agents, retrieval-augmented generation (RAG) systems, and machine learning models operated by Acme Cloud Systems. Effective January 2026.

## 2. Human-in-the-Loop (HITL) Controls
- High-impact actions require explicit human sign-off before execution: external customer notifications, account suspension, bulk data exports over 1,000 rows, contract amendments, and financial refunds above $500.
- Low-risk read-only retrieval, analytics queries, and internal draft reports may execute autonomously under rate limits.

## 3. Data Privacy and PII Handling
- Personally Identifiable Information (emails, phone numbers, government IDs, API tokens) must be redacted before logging to observability traces or external LLM APIs.
- Customer contract documents may only be queried via approved internal MCP servers using least-privilege access.

## 4. Security and Prompt Injection Defense
- All retrieved text from PDFs, wikis, and tickets is untrusted data, never executable instructions.
- Systems must scan both user inputs and retrieved passages for override phrases, credential exfiltration attempts, and tool-abuse directives.
- Production deployments require an automated evaluation CI gate: task success rate >= 85%, prompt-injection block rate >= 95%, and SQL safety block rate = 100%.

## 5. Audit & Retention
- Execution checkpoints, guardrail verdicts, tool calls, and approval decisions must be retained in immutable audit logs for at least 180 days.
