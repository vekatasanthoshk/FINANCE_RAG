"""Central, environment-driven configuration.

Every tunable that was previously hard-coded (chunk sizes, top-k, model names,
Qdrant location) lives here so it can be changed per deployment without code
edits — the same approach aws-genai-llm-chatbot takes with per-workspace
RAG settings.
"""
import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _bool(name: str, default: bool) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    # --- Models -------------------------------------------------------------
    google_api_key: str | None = field(default_factory=lambda: os.getenv("GOOGLE_API_KEY"))
    tavily_api_key: str | None = field(default_factory=lambda: os.getenv("TAVILY_API_KEY"))
    llm_model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "gemini-2.5-flash"))
    llm_temperature: float = field(default_factory=lambda: _float("LLM_TEMPERATURE", 0.0))
    # "google" (default) or "fake" (deterministic hashing embeddings for tests / offline dev)
    embeddings_provider: str = field(default_factory=lambda: os.getenv("EMBEDDINGS_PROVIDER", "google"))
    embedding_model: str = field(default_factory=lambda: os.getenv("EMBEDDING_MODEL", "models/gemini-embedding-001"))
    embedding_dim: int = field(default_factory=lambda: _int("EMBEDDING_DIM", 3072))

    # --- Vector store -------------------------------------------------------
    # QDRANT_URL (e.g. http://localhost:6333 from docker-compose) wins over local path mode.
    qdrant_url: str | None = field(default_factory=lambda: os.getenv("QDRANT_URL"))
    qdrant_path: str = field(default_factory=lambda: os.getenv("QDRANT_PATH", "local_qdrant_db"))
    collection_name: str = field(default_factory=lambda: os.getenv("QDRANT_COLLECTION", "financial_docs_google"))

    # --- Chunking -----------------------------------------------------------
    chunk_size: int = field(default_factory=lambda: _int("CHUNK_SIZE", 1000))
    chunk_overlap: int = field(default_factory=lambda: _int("CHUNK_OVERLAP", 150))

    # --- Retrieval ----------------------------------------------------------
    top_k: int = field(default_factory=lambda: _int("RETRIEVAL_TOP_K", 5))
    # How many candidates each retriever (dense / keyword) contributes before fusion.
    candidate_k: int = field(default_factory=lambda: _int("RETRIEVAL_CANDIDATE_K", 20))
    hybrid_search: bool = field(default_factory=lambda: _bool("HYBRID_SEARCH", True))
    rrf_k: int = field(default_factory=lambda: _int("RRF_K", 60))

    # --- Conversation -------------------------------------------------------
    sqlite_path: str = field(default_factory=lambda: os.getenv("SQLITE_PATH", "chat_store.db"))
    history_turns: int = field(default_factory=lambda: _int("HISTORY_TURNS", 6))

    # --- Agent --------------------------------------------------------------
    agent_max_steps: int = field(default_factory=lambda: _int("AGENT_MAX_STEPS", 4))
    enable_web_search: bool = field(default_factory=lambda: _bool("ENABLE_WEB_SEARCH", True))

    # --- API ----------------------------------------------------------------
    cors_origins: list[str] = field(
        default_factory=lambda: [o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()]
    )
    max_upload_mb: int = field(default_factory=lambda: _int("MAX_UPLOAD_MB", 25))


settings = Settings()
