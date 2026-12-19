# Engineering Handbook — Delivery & Quality Standards

## 1. Pull Requests and Code Review
- Every change to `main` requires passing unit tests, type checks, linting, and at least one peer approval.
- Keep pull requests under 400 net lines where feasible; include clear evaluation deltas for ML/prompt changes.

## 2. AI Evaluation Discipline
- Never ship prompt, chunking, embedding, or model upgrades based on "vibe checks" alone.
- Maintain a versioned golden dataset of at least 20-50 realistic tasks including adversarial security cases.
- Track both quality metrics (task success, MRR, Recall@k, citation faithfulness) and operational metrics (p50/p95 latency, cost per 1k requests).

## 3. Release Cadence and On-Call
- Standard releases deploy Tuesday through Thursday with canary traffic ramp (10% -> 50% -> 100%).
- Friday production deploys are prohibited except for Sev-1 security patches approved by Engineering Management.

## 4. Documentation
- Every service repository must contain a reproducible `README.md`, architecture diagram, `.env.example`, Dockerfile, and honest list of known limitations.
