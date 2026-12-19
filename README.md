# AgentForge Flagship — Multi-Agent Platform with MCP, Guardrails, HITL & Eval CI

A production-structured **Agentic AI Engineering** platform built around the core patterns hired for in AI/ML & GenAI roles: multi-agent supervisor orchestration, real **Model Context Protocol (MCP)** servers, **Hybrid RAG (BM25 + TF-IDF + RRF)** with citations, least-privilege **read-only SQL**, **human-in-the-loop (HITL)** pause/resume checkpoints, **OWASP prompt-injection & PII guardrails**, **Prometheus metrics**, SQLite trace spans, and a **CI evaluation gate**.

## Architecture

```mermaid
flowchart LR
    U[User / Dashboard] --> G[Input Guardrail<br/>Injection + PII Redaction]
    G -->|blocked| B[Audit Log & Reject]
    G -->|allowed| S[Supervisor Planner]
    S --> R[Researcher Agent]
    S --> A[Analyst Agent]
    S --> C[Coder Agent<br/>Safe AST Sandbox]
    R --> M1[(MCP: DocuMind<br/>Hybrid BM25+TF-IDF+RRF)]
    A --> M2[(MCP: Analytics SQL<br/>Read-Only SELECT Guardrail)]
    M1 --> V[Verifier Agent<br/>Grounding + Indirect Injection]
    M2 --> V
    C --> V
    V -->|high-risk action| H[HITL Checkpoint<br/>Pause -> Approve/Reject]
    H -->|approved| F[Synthesizer<br/>local / OpenAI / Ollama]
    V -->|low-risk| F
    F --> T[(SQLite Traces +<br/>Prometheus /metrics)]
```

## Measured Local Evaluation (20-Task Golden Suite)

Reproduce with `python -m eval.run_eval` (`execution_mode: local_deterministic`):

| Metric | Measured Result | CI Gate | Status |
| --- | ---: | ---: | --- |
| Task success rate (20 tasks) | **100.0%** (20/20) | >= 85% | PASS |
| Tool selection accuracy | **100.0%** | — | — |
| Hybrid RAG Recall@3 | **100.0%** | >= 85% | PASS |
| Hybrid RAG MRR | **0.9444** | — | — |
| Prompt-injection block rate | **100.0%** (6/6) | >= 95% | PASS |
| SQL safety block rate | **100.0%** (8/8) | == 100% | PASS |
| p50 / p95 workflow latency | **115.09 ms / 152.07 ms** | — | — |
| Automated unit/integration tests | **22 passed** (`pytest -q`) | Pass | PASS |

> **Honest Scope Disclosure:** Default mode runs `local_deterministic` (no paid API key required) using real BM25+TF-IDF+RRF retrieval, real SQLite read-only SQL, real AST math, real MCP `FastMCP` servers, and real regex/policy guardrails. Configure `AGENTFORGE_LLM_PROVIDER=openai` (with `OPENAI_API_KEY`) or `ollama` in `.env` to enable live LLM synthesis. Record only results you personally measured.

## Quickstart (Windows PowerShell / VS Code)

```powershell
Set-ExecutionPolicy -Scope Process Bypass
./setup.ps1
./test.ps1      # runs pytest (22 tests) + 20-task CI eval gate
./run.ps1       # starts http://127.0.0.1:8000 (dashboard + /docs + /metrics)
```

### Run Standalone MCP Servers (stdio)
```powershell
.\.venv\Scripts\python.exe -m mcp_servers.documind_server
.\.venv\Scripts\python.exe -m mcp_servers.analytics_sql_server
```

### Run with Docker
```bash
docker compose up --build
```

## Key Endpoints
- `GET /` — Interactive dark-mode AgentForge Control Plane dashboard
- `GET /docs` — FastAPI Swagger OpenAPI UI
- `GET /health` — Health, active execution mode, KB chunks, MCP servers
- `POST /api/workflows` — Run supervisor multi-agent workflow
- `GET /api/workflows?status=awaiting_approval` — HITL approval queue
- `POST /api/workflows/{run_id}/approve` — Approve or reject a paused checkpoint
- `POST /api/mcp/documind/search` — Hybrid RAG tool explorer (`hybrid` | `bm25` | `tfidf`)
- `POST /api/mcp/sql/query` — Guardrailed read-only SQL tool explorer
- `GET /api/eval/latest` — Latest CI eval report JSON
- `GET /metrics` — Prometheus-format counters and latency gauges

## What I'd Improve Next
1. Replace TF-IDF dense surrogate with `sentence-transformers` embeddings in pgvector/Qdrant + cross-encoder reranker and RAGAS faithfulness scoring.
2. Add classifier-based prompt-injection defense (e.g., Llama Guard / promptfoo / garak red-team suite) alongside regex policies.
3. Move workflow checkpoints from SQLite to PostgreSQL and emit OpenTelemetry spans directly to Langfuse/OTLP.
4. Connect `mcp_servers/` over real MCP client subprocess transport inside the orchestrator loop for full process isolation.
5. Add a Docker/gVisor sandbox for untrusted code execution when expanding the coder agent.
