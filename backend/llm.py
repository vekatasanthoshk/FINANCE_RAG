"""Model factories (LLM + embeddings), created lazily and cached.

Previously each module built its own embeddings client at import time, which
crashed the whole API when GOOGLE_API_KEY was missing. Building them lazily
lets the service start (health, docs listing, etc.) and fail only the call
that actually needs a model.
"""
import hashlib
import math
import re
from functools import lru_cache

from langchain_core.embeddings import Embeddings

from config import settings


class HashingEmbeddings(Embeddings):
    """Deterministic bag-of-words hashing embeddings.

    No network, no API key — good enough for tests and offline UI work, and
    lexically similar texts get similar vectors so retrieval still behaves.
    """

    def __init__(self, dim: int):
        self.dim = dim

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for token in re.findall(r"[a-z0-9]+", text.lower()):
            h = int(hashlib.md5(token.encode()).hexdigest(), 16)
            vec[h % self.dim] += 1.0 if (h >> 1) % 2 else -1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


@lru_cache(maxsize=1)
def get_embeddings() -> Embeddings:
    if settings.embeddings_provider == "fake":
        return HashingEmbeddings(settings.embedding_dim)
    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    return GoogleGenerativeAIEmbeddings(model=settings.embedding_model, google_api_key=settings.google_api_key)


@lru_cache(maxsize=1)
def get_llm():
    if not settings.google_api_key:
        raise RuntimeError("GOOGLE_API_KEY is not set; the LLM is unavailable.")
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=settings.llm_model,
        temperature=settings.llm_temperature,
        google_api_key=settings.google_api_key,
    )
