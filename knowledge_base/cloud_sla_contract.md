# Enterprise Cloud SLA Contract (MSA-2026-04)

## 1. Uptime Commitment
- Tier-1 production APIs carry a 99.95% monthly uptime SLA measured across regional load balancers.
- Scheduled maintenance windows occur Sundays 02:00-04:00 UTC with 72 hours advance notice and are excluded from downtime calculations.

## 2. Latency Objectives
- Synchronous RAG and fraud-scoring API endpoints target p95 latency under 250 ms for cached queries and under 1,800 ms for multi-step retrieval.
- Streaming analytics pipelines must keep end-to-end event lag below 5 seconds at peak load.

## 3. Service Credits
- Monthly uptime 99.50% to 99.94%: 10% credit on affected monthly service fees.
- Monthly uptime 99.00% to 99.49%: 25% credit.
- Monthly uptime below 99.00%: 50% credit and executive remediation review within 5 business days.

## 4. Termination and Renewal
- Annual contracts auto-renew unless either party submits written notice at least 60 days prior to renewal date.
- Early termination requires settling remaining quarterly commitments plus a 15% administrative wind-down fee unless triggered by three consecutive SLA breaches.

## 5. Support Response Times
- Severity 1 (Production Down): 15 minutes initial response, 24x7 escalation bridge.
- Severity 2 (Degraded Core Feature): 1 hour initial response.
- Severity 3 (Minor Defect / Question): 8 business hours response.
