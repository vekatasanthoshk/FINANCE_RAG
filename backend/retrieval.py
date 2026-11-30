"""Hybrid retrieval: dense vectors (Qdrant) + BM25 keyword search, fused with RRF.

aws-genai-llm-chatbot exposes "hybrid search" on its Aurora/OpenSearch engines
because pure semantic search is weak on exact tokens. Financial questions are
full of them — tickers, "EBITDA", "FY2023", "Note 14", specific dollar
figures — so a lexical leg plus Reciprocal Rank Fusion gives a robust boost
without needing a second model.
"""
import math
import re
import threading
from collections import Counter
from dataclasses import dataclass, field

from qdrant_client.http import models as qm

from config import settings
from db import qdrant_client
from llm import get_embeddings

COLLECTION_NAME = settings.collection_name

_STOPWORDS = set(
    "a an and are as at be by for from has have in is it its of on or that the this to was were will with what "
    "which who how did does do our we you your their they i me my".split()
)


def tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9][a-z0-9.\-%$]*", text.lower())
    return [t.strip(".-") for t in tokens if t.strip(".-") and t not in _STOPWORDS]


@dataclass
class RetrievedChunk:
    id: str
    text: str
    filename: str
    page: int | None
    doc_id: str | None
    score: float = 0.0
    dense_rank: int | None = None
    keyword_rank: int | None = None
    extra: dict = field(default_factory=dict)

    @property
    def citation(self) -> str:
        return f"{self.filename} p.{self.page}" if self.page else self.filename

    def to_source(self, snippet_len: int = 300) -> dict:
        return {
            "id": self.id,
            "filename": self.filename,
            "page": self.page,
            "doc_id": self.doc_id,
            "citation": self.citation,
            "score": round(self.score, 4),
            "snippet": self.text[:snippet_len] + ("…" if len(self.text) > snippet_len else ""),
        }


def _chunk_from_payload(pid, payload: dict) -> RetrievedChunk:
    return RetrievedChunk(
        id=str(pid),
        text=payload.get("text", ""),
        filename=payload.get("filename", "Unknown"),
        page=payload.get("page"),
        doc_id=payload.get("doc_id"),
    )


# --- BM25 keyword index (in-memory, per workspace, lazily rebuilt) -------------

class BM25Index:
    def __init__(self, chunks: list[RetrievedChunk], k1: float = 1.5, b: float = 0.75):
        self.chunks = chunks
        self.k1, self.b = k1, b
        self.doc_tokens = [Counter(tokenize(c.text)) for c in chunks]
        self.doc_len = [sum(t.values()) for t in self.doc_tokens]
        self.avgdl = (sum(self.doc_len) / len(self.doc_len)) if self.doc_len else 0.0
        df: Counter = Counter()
        for toks in self.doc_tokens:
            df.update(toks.keys())
        n = len(chunks)
        self.idf = {term: math.log(1 + (n - freq + 0.5) / (freq + 0.5)) for term, freq in df.items()}

    def search(self, query: str, k: int) -> list[tuple[RetrievedChunk, float]]:
        q_terms = tokenize(query)
        if not q_terms or not self.chunks:
            return []
        scores = []
        for i, toks in enumerate(self.doc_tokens):
            s = 0.0
            for term in q_terms:
                tf = toks.get(term)
                if not tf:
                    continue
                denom = tf + self.k1 * (1 - self.b + self.b * self.doc_len[i] / (self.avgdl or 1))
                s += self.idf.get(term, 0.0) * tf * (self.k1 + 1) / denom
            if s > 0:
                scores.append((i, s))
        scores.sort(key=lambda x: x[1], reverse=True)
        return [(self.chunks[i], s) for i, s in scores[:k]]


_keyword_indexes: dict[str, BM25Index] = {}
_index_lock = threading.Lock()


def invalidate_keyword_index(workspace: str | None = None) -> None:
    with _index_lock:
        if workspace is None:
            _keyword_indexes.clear()
        else:
            _keyword_indexes.pop(workspace, None)


def _workspace_filter(workspace: str, doc_ids: list[str] | None = None) -> qm.Filter:
    must = [qm.FieldCondition(key="workspace", match=qm.MatchValue(value=workspace))]
    if doc_ids:
        must.append(qm.FieldCondition(key="doc_id", match=qm.MatchAny(any=doc_ids)))
    return qm.Filter(must=must)


def _get_keyword_index(workspace: str) -> BM25Index:
    with _index_lock:
        idx = _keyword_indexes.get(workspace)
        if idx is not None:
            return idx
        chunks: list[RetrievedChunk] = []
        offset = None
        while True:
            records, offset = qdrant_client.scroll(
                collection_name=COLLECTION_NAME,
                scroll_filter=_workspace_filter(workspace),
                limit=512,
                offset=offset,
                with_payload=True,
                with_vectors=False,
            )
            chunks.extend(_chunk_from_payload(r.id, r.payload or {}) for r in records)
            if offset is None:
                break
        idx = BM25Index(chunks)
        _keyword_indexes[workspace] = idx
        return idx


# --- Retrieval ---------------------------------------------------------------

def dense_search(query: str, workspace: str, k: int, doc_ids: list[str] | None = None) -> list[RetrievedChunk]:
    vector = get_embeddings().embed_query(query)
    hits = qdrant_client.query_points(
        collection_name=COLLECTION_NAME,
        query=vector,
        query_filter=_workspace_filter(workspace, doc_ids),
        limit=k,
        with_payload=True,
    ).points
    out = []
    for h in hits:
        c = _chunk_from_payload(h.id, h.payload or {})
        c.score = float(h.score)
        out.append(c)
    return out


def keyword_search(query: str, workspace: str, k: int, doc_ids: list[str] | None = None) -> list[RetrievedChunk]:
    results = _get_keyword_index(workspace).search(query, k * 3 if doc_ids else k)
    out = []
    for c, s in results:
        if doc_ids and c.doc_id not in doc_ids:
            continue
        out.append(RetrievedChunk(**{**c.__dict__, "score": s}))
    return out[:k]


def reciprocal_rank_fusion(result_lists: dict[str, list[RetrievedChunk]], k: int = 60) -> list[RetrievedChunk]:
    """Fuse ranked lists: score(d) = sum_i 1 / (k + rank_i(d))."""
    fused: dict[str, RetrievedChunk] = {}
    scores: dict[str, float] = {}
    for name, results in result_lists.items():
        for rank, chunk in enumerate(results, start=1):
            if chunk.id not in fused:
                fused[chunk.id] = RetrievedChunk(**{**chunk.__dict__, "extra": dict(chunk.extra)})
            setattr(fused[chunk.id], f"{name}_rank", rank)
            scores[chunk.id] = scores.get(chunk.id, 0.0) + 1.0 / (k + rank)
    ordered = sorted(fused.values(), key=lambda c: scores[c.id], reverse=True)
    for c in ordered:
        c.score = scores[c.id]
    return ordered


def retrieve(query: str, workspace: str = "default", top_k: int | None = None,
             doc_ids: list[str] | None = None) -> list[RetrievedChunk]:
    top_k = top_k or settings.top_k
    cand = max(settings.candidate_k, top_k)
    dense = dense_search(query, workspace, cand, doc_ids)
    if not settings.hybrid_search:
        return dense[:top_k]
    keyword = keyword_search(query, workspace, cand, doc_ids)
    return reciprocal_rank_fusion({"dense": dense, "keyword": keyword}, k=settings.rrf_k)[:top_k]


def format_context(chunks: list[RetrievedChunk]) -> str:
    """Render chunks for the LLM with stable citation labels."""
    if not chunks:
        return "No relevant passages were found in the knowledge base."
    return "\n\n".join(f"[Source: {c.citation}]\n{c.text}" for c in chunks)
