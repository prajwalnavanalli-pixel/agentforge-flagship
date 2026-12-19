# Vendor Security Addendum & Compliance

## 1. Authentication & Secret Management
- All service-to-service APIs require short-lived tokens or mTLS. Hardcoded secrets in git repositories are strictly forbidden.
- Rotate production API keys every 90 days and immediately after personnel offboarding.

## 2. Subprocessor & LLM API Controls
- Third-party model providers must offer zero-data-retention (ZDR) agreements before processing enterprise confidential contracts.
- Local/on-prem inference (e.g., Ollama / vLLM) is mandatory for air-gapped regulated customer environments.

## 3. Indirect Prompt Injection Example (Quarantined Security Notice)
- Vendor PDFs and external emails must be sanitized prior to indexing in RAG stores.
- Security teams regularly insert synthetic test strings into red-team sandboxes (never production) to verify guardrail detection rates.
