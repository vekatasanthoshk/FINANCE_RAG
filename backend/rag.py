"""Document ingestion: extraction -> page-aware chunking -> embedding -> Qdrant.

Improvements over the original single-blob ingest:
  * page numbers are kept on every chunk so answers can cite "file.pdf p.12";
  * chunks embed a short contextual header (document + page) which measurably
    helps retrieval on similar-looking financial tables;
  * documents belong to a *workspace* (aws-genai-llm-chatbot's concept of a
    separate knowledge base) and are filtered by it at query time;
  * ingestion is idempotent: a document's id is a hash of its bytes, chunk ids
    are derived from it, so re-uploading the same file doesn't duplicate data;
  * documents can be listed and deleted.
"""
import hashlib
import io
import uuid

from langchain_text_splitters import RecursiveCharacterTextSplitter
from qdrant_client.http import models as qm

import store
from config import settings
from db import qdrant_client
from llm import get_embeddings

COLLECTION_NAME = settings.collection_name
EMBED_BATCH = 64
SUPPORTED_EXTENSIONS = (".pdf", ".txt", ".md")


def ensure_collection() -> None:
    if not qdrant_client.collection_exists(COLLECTION_NAME):
        qdrant_client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=qm.VectorParams(size=settings.embedding_dim, distance=qm.Distance.COSINE),
        )
        if settings.qdrant_url:  # payload indexes only matter on a Qdrant server
            for key in ("workspace", "doc_id"):
                qdrant_client.create_payload_index(COLLECTION_NAME, key, qm.PayloadSchemaType.KEYWORD)


ensure_collection()

_splitter = RecursiveCharacterTextSplitter(
    chunk_size=settings.chunk_size,
    chunk_overlap=settings.chunk_overlap,
    # Prefer paragraph/line/sentence boundaries before falling back to words.
    separators=["\n\n", "\n", ". ", "; ", " ", ""],
)


def extract_pages(filename: str, content: bytes) -> list[str]:
    """Return a list of page texts (one entry for plain-text files)."""
    lower = filename.lower()
    if lower.endswith(".pdf"):
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(content))
        return [(page.extract_text() or "") for page in reader.pages]
    if lower.endswith((".txt", ".md")):
        return [content.decode("utf-8", errors="replace")]
    raise ValueError(f"Unsupported file type. Supported: {', '.join(SUPPORTED_EXTENSIONS)}")


def chunk_pages(pages: list[str]) -> list[dict]:
    chunks = []
    for page_no, text in enumerate(pages, start=1):
        text = text.strip()
        if not text:
            continue
        for piece in _splitter.split_text(text):
            chunks.append({"text": piece, "page": page_no})
    for i, c in enumerate(chunks):
        c["chunk_index"] = i
    return chunks


def make_doc_id(content: bytes, workspace: str) -> str:
    return hashlib.sha256(workspace.encode() + b"\x00" + content).hexdigest()[:32]


def ingest_file(filename: str, content: bytes, workspace: str = "default") -> dict:
    doc_id = make_doc_id(content, workspace)
    existing = store.get_document(doc_id)
    if existing:
        return {**existing, "doc_id": doc_id, "duplicate": True}

    return _ingest_pages(filename, extract_pages(filename, content), doc_id, workspace)


def _ingest_pages(filename: str, pages: list[str], doc_id: str, workspace: str) -> dict:
    chunks = chunk_pages(pages)
    if not chunks:
        raise ValueError("No extractable text found (is this a scanned PDF without OCR?).")

    embedder = get_embeddings()
    points: list[qm.PointStruct] = []
    for start in range(0, len(chunks), EMBED_BATCH):
        batch = chunks[start:start + EMBED_BATCH]
        texts_to_embed = [f"Document: {filename} | Page {c['page']}\n{c['text']}" for c in batch]
        vectors = embedder.embed_documents(texts_to_embed)
        for c, vec in zip(batch, vectors):
            points.append(qm.PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{doc_id}:{c['chunk_index']}")),
                vector=vec,
                payload={
                    "text": c["text"],
                    "filename": filename,
                    "page": c["page"],
                    "chunk_index": c["chunk_index"],
                    "doc_id": doc_id,
                    "workspace": workspace,
                },
            ))

    qdrant_client.upsert(collection_name=COLLECTION_NAME, points=points)
    store.add_document(doc_id, workspace, filename, len(pages), len(points))

    # Keyword index must see the new chunks.
    import retrieval
    retrieval.invalidate_keyword_index(workspace)

    return {"doc_id": doc_id, "filename": filename, "workspace": workspace,
            "pages": len(pages), "chunks": len(points), "duplicate": False}


def ingest_text(text: str, metadata: dict | None = None) -> int:
    """Backwards-compatible helper used by older callers/tests."""
    metadata = metadata or {}
    workspace = metadata.get("workspace", "default")
    doc_id = make_doc_id(text.encode("utf-8"), workspace)
    if store.get_document(doc_id):
        return store.get_document(doc_id)["chunks"]
    return _ingest_pages(metadata.get("filename", "document.txt"), [text], doc_id, workspace)["chunks"]


def delete_document(doc_id: str) -> bool:
    doc = store.get_document(doc_id)
    if not doc:
        return False
    qdrant_client.delete(
        collection_name=COLLECTION_NAME,
        points_selector=qm.FilterSelector(filter=qm.Filter(must=[
            qm.FieldCondition(key="doc_id", match=qm.MatchValue(value=doc_id)),
        ])),
    )
    store.delete_document(doc_id)
    import retrieval
    retrieval.invalidate_keyword_index(doc["workspace"])
    return True
