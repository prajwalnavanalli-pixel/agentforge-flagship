"""DocuMind Hybrid RAG MCP Server (official MCP Python SDK / FastMCP).

Run over stdio:
    python -m mcp_servers.documind_server
"""
from __future__ import annotations

import json
from mcp.server.fastmcp import FastMCP

from app.config import get_settings
from app.guardrails import scan_prompt_injection
from app.rag import HybridRAGIndex


settings = get_settings()
rag_index = HybridRAGIndex(settings.resolved_kb_dir)
mcp = FastMCP("documind-hybrid-rag")


@mcp.tool()
def list_knowledge_documents() -> str:
    """List indexed markdown/text documents and section counts in the knowledge base."""
    counts: dict[str, int] = {}
    for chunk in rag_index.chunks:
        counts[chunk.source] = counts.get(chunk.source, 0) + 1
    return json.dumps({"documents": counts, "total_chunks": len(rag_index.chunks)}, indent=2)


@mcp.tool()
def documind_hybrid_search(query: str, top_k: int = 3, mode: str = "hybrid") -> str:
    """Run hybrid BM25 + TF-IDF + RRF search with citations and indirect injection scanning."""
    safe_mode = mode if mode in {"hybrid", "bm25", "tfidf"} else "hybrid"
    safe_k = max(1, min(int(top_k), 10))
    citations = rag_index.search(query, top_k=safe_k, mode=safe_mode)  # type: ignore[arg-type]
    output = []
    for c in citations:
        check = scan_prompt_injection(c.excerpt, source=f"mcp_doc:{c.chunk_id}")
        item = c.model_dump()
        item["excerpt"] = check.redacted_text
        item["guardrail_allowed"] = check.allowed
        output.append(item)
    return json.dumps({"query": query, "mode": safe_mode, "citations": output}, indent=2)


if __name__ == "__main__":
    mcp.run()
