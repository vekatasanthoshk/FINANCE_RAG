"""Run the whole backend offline: fake embeddings, in-memory Qdrant, temp SQLite."""
import os
import sys
import tempfile

os.environ["EMBEDDINGS_PROVIDER"] = "fake"
os.environ["EMBEDDING_DIM"] = "256"
os.environ["QDRANT_PATH"] = ":memory:"
os.environ.pop("QDRANT_URL", None)
os.environ["SQLITE_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["GOOGLE_API_KEY"] = ""
os.environ["TAVILY_API_KEY"] = ""

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
