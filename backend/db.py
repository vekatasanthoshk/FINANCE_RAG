"""Shared Qdrant client.

Uses a Qdrant server when QDRANT_URL is set (see docker-compose.yml), otherwise
falls back to embedded on-disk mode so the app still runs without Docker.
QDRANT_PATH=":memory:" gives an ephemeral store (used by the tests).
"""
from qdrant_client import QdrantClient

from config import settings

if settings.qdrant_url:
    qdrant_client = QdrantClient(url=settings.qdrant_url)
elif settings.qdrant_path == ":memory:":
    qdrant_client = QdrantClient(location=":memory:")
else:
    qdrant_client = QdrantClient(path=settings.qdrant_path)
