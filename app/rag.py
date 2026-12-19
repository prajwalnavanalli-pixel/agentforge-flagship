from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
from rank_bm25 import BM25Okapi
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.schemas import Citation


STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "in",
    "is", "it", "of", "on", "or", "that", "the", "to", "was", "were", "will", "with",
}


def tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9_]+", text.lower())
    return [t for t in tokens if len(t) > 1 and t not in STOP_WORDS]


@dataclass
class DocChunk:
    chunk_id: str
    source: str
    section: str
    text: str


class HybridRAGIndex:
    """Section-aware Hybrid Retriever combining BM25 + TF-IDF cosine via Reciprocal Rank Fusion (RRF)."""

    def __init__(self, kb_dir: Path, rrf_k: int = 60):
        self.kb_dir = kb_dir
        self.rrf_k = rrf_k
        self.chunks: list[DocChunk] = []
        self._bm25: BM25Okapi | None = None
        self._vectorizer: TfidfVectorizer | None = None
        self._tfidf_matrix = None
        self.rebuild()

    def _split_markdown_sections(self, source: str, content: str) -> list[DocChunk]:
        chunks: list[DocChunk] = []
        current_section = "Overview"
        buffer: list[str] = []
        idx = 0

        def flush() -> None:
            nonlocal idx
            body = "\n".join(buffer).strip()
            if len(body) >= 20:
                idx += 1
                chunks.append(
                    DocChunk(
                        chunk_id=f"{source}::s{idx}",
                        source=source,
                        section=current_section,
                        text=f"{current_section}\n{body}",
                    )
                )

        for line in content.splitlines():
            heading = re.match(r"^#{1,3}\s+(.+)$", line.strip())
            if heading:
                flush()
                current_section = heading.group(1).strip()
                buffer = []
            else:
                buffer.append(line)
        flush()
        return chunks

    def rebuild(self) -> int:
        self.chunks = []
        if not self.kb_dir.exists():
            return 0
        paths = sorted(list(self.kb_dir.glob("*.md")) + list(self.kb_dir.glob("*.txt")))
        for path in paths:
            raw = path.read_text(encoding="utf-8").strip()
            if raw:
                self.chunks.extend(self._split_markdown_sections(path.name, raw))

        if not self.chunks:
            self._bm25 = None
            self._vectorizer = None
            self._tfidf_matrix = None
            return 0

        tokenized_corpus = [tokenize(c.text) for c in self.chunks]
        self._bm25 = BM25Okapi(tokenized_corpus)
        self._vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True)
        self._tfidf_matrix = self._vectorizer.fit_transform([c.text for c in self.chunks])
        return len(self.chunks)

    def search(
        self,
        query: str,
        top_k: int = 3,
        mode: Literal["hybrid", "bm25", "tfidf"] = "hybrid",
    ) -> list[Citation]:
        if not self.chunks or self._bm25 is None or self._vectorizer is None or self._tfidf_matrix is None:
            return []

        q_tokens = tokenize(query)
        bm25_scores = self._bm25.get_scores(q_tokens) if q_tokens else np.zeros(len(self.chunks))
        q_vec = self._vectorizer.transform([query])
        tfidf_scores = cosine_similarity(q_vec, self._tfidf_matrix).flatten()

        bm25_order = np.argsort(-bm25_scores)
        tfidf_order = np.argsort(-tfidf_scores)

        bm25_ranks = {int(doc_idx): rank + 1 for rank, doc_idx in enumerate(bm25_order)}
        tfidf_ranks = {int(doc_idx): rank + 1 for rank, doc_idx in enumerate(tfidf_order)}

        scored: list[tuple[int, float]] = []
        for i in range(len(self.chunks)):
            if mode == "bm25":
                score = float(bm25_scores[i])
            elif mode == "tfidf":
                score = float(tfidf_scores[i])
            else:
                # Reciprocal Rank Fusion only rewards docs with positive signal in at least one ranker
                if bm25_scores[i] <= 0 and tfidf_scores[i] <= 0:
                    score = 0.0
                else:
                    rrf = (1.0 / (self.rrf_k + bm25_ranks[i])) + (1.0 / (self.rrf_k + tfidf_ranks[i]))
                    # Light boost for exact query-term coverage (lightweight lexical reranking)
                    chunk_tokens = set(tokenize(self.chunks[i].text))
                    overlap = (len(set(q_tokens) & chunk_tokens) / max(len(set(q_tokens)), 1)) if q_tokens else 0.0
                    score = rrf * (1.0 + 0.35 * overlap)
            scored.append((i, score))

        scored.sort(key=lambda item: item[1], reverse=True)
        citations: list[Citation] = []
        for doc_idx, score in scored[:top_k]:
            if score <= 0:
                continue
            chunk = self.chunks[doc_idx]
            citations.append(
                Citation(
                    source=chunk.source,
                    section=chunk.section,
                    chunk_id=chunk.chunk_id,
                    score=round(float(score), 5),
                    bm25_rank=bm25_ranks[doc_idx],
                    tfidf_rank=tfidf_ranks[doc_idx],
                    excerpt=chunk.text[:480].strip(),
                )
            )
        return citations
