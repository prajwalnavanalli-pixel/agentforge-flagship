from app.config import ROOT_DIR
from app.rag import HybridRAGIndex


def test_hybrid_rag_retrieves_expected_sections():
    index = HybridRAGIndex(ROOT_DIR / "knowledge_base")
    assert len(index.chunks) >= 12

    sla_hits = index.search("monthly uptime SLA service credits", top_k=3, mode="hybrid")
    assert sla_hits
    assert sla_hits[0].source == "cloud_sla_contract.md"

    leave_hits = index.search("vacation days parental leave budget", top_k=3, mode="hybrid")
    assert leave_hits
    assert leave_hits[0].source == "leave_and_expense_policy.md"


def test_rag_modes_bm25_and_tfidf():
    index = HybridRAGIndex(ROOT_DIR / "knowledge_base")
    bm25_hits = index.search("hallucination spike runbook", top_k=2, mode="bm25")
    tfidf_hits = index.search("hallucination spike runbook", top_k=2, mode="tfidf")
    assert bm25_hits[0].source == "incident_response_runbook.md"
    assert tfidf_hits[0].source == "incident_response_runbook.md"
