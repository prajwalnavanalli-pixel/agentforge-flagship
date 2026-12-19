# Incident Response Runbook

## 1. Triage Checklist
- Confirm blast radius across API gateways, inference workers, and PostgreSQL/Redis stores.
- Assign an Incident Commander (IC), Communications Lead, and Technical Lead within 10 minutes for Sev-1 events.
- Check recent deployments, feature-store schema changes, and drift alerts in Prometheus/Grafana.

## 2. AI System Specific Incidents
- **Hallucination Spike**: Inspect Langfuse/trace logs for low retrieval scores (Recall@3 drop) or stale document chunks; fall back to extractive citation-only mode.
- **Prompt Injection Incident**: Immediately revoke the affected MCP tool scope, quarantine the poisoned document ID, rotate API keys if exposure is suspected, and add the payload to the golden red-team eval suite.
- **Latency Surge**: Enable response caching, reduce reranker candidate depth from 20 to 8, and throttle non-critical background batch jobs.

## 3. Containment and Recovery
- Roll back to the previous verified model/prompt version via the model registry if offline eval gates regress.
- Do not run destructive SQL (`DROP`, `DELETE`, `UPDATE`) during triage without dual-control approval.

## 4. Postmortem Standards
- Publish a blameless postmortem within 48 hours including timeline, root cause, affected SLO budget, and tracked remediation items with owners.
