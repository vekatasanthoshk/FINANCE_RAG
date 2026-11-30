import json
from typing import Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from config import settings
import pipeline
import rag
import store
from metrics import metrics

app = FastAPI(title="Financial RAG API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials="*" not in settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=4000)
    session_id: str | None = None
    workspace: str = "default"
    # "agent": tool-routing agent (default). "rag": classic condense -> retrieve -> answer.
    mode: Literal["agent", "rag"] = "agent"
    # Optionally restrict retrieval to specific documents.
    doc_ids: list[str] | None = None


class FeedbackRequest(BaseModel):
    message_id: str
    session_id: str
    rating: Literal[1, -1]
    comment: str | None = Field(default=None, max_length=2000)


@app.get("/health")
async def health_check():
    return {"status": "ok", "llm_configured": bool(settings.google_api_key),
            "web_search_configured": bool(settings.tavily_api_key)}


@app.get("/metrics")
async def get_metrics():
    return {"status": "ok", **metrics.snapshot(), **store.feedback_summary(),
            "documents": len(store.list_documents())}


# --- Documents / workspaces ---------------------------------------------------

@app.post("/ingest")
async def ingest_document(file: UploadFile = File(...), workspace: str = Form("default")):
    filename = file.filename or "upload"
    if not filename.lower().endswith(rag.SUPPORTED_EXTENSIONS):
        raise HTTPException(status_code=400, detail=f"Supported file types: {', '.join(rag.SUPPORTED_EXTENSIONS)}")
    content = await file.read()
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.max_upload_mb} MB limit")
    try:
        result = rag.ingest_file(filename, content, workspace=workspace)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {e}")
    msg = (f"Document {filename} was already ingested." if result.get("duplicate")
           else f"Document {filename} ingested successfully.")
    return {"status": "success", "message": msg, "chunks_stored": result["chunks"], **result}


@app.get("/documents")
async def list_documents(workspace: str | None = None):
    return {"documents": store.list_documents(workspace)}


@app.delete("/documents/{doc_id}")
async def delete_document(doc_id: str):
    if not rag.delete_document(doc_id):
        raise HTTPException(status_code=404, detail="Document not found")
    return {"status": "deleted", "doc_id": doc_id}


@app.get("/workspaces")
async def list_workspaces():
    return {"workspaces": store.list_workspaces()}


# --- Chat ---------------------------------------------------------------------

@app.post("/query")
async def query_document(req: QueryRequest):
    result = await pipeline.run_query_pipeline(req.query, req.session_id, req.workspace, req.mode, req.doc_ids)
    # `response` kept for backwards compatibility with the original frontend.
    return {"response": result.get("answer", ""), **result}


@app.post("/query/stream")
async def query_stream(req: QueryRequest):
    """Server-Sent Events: session, tool_start/tool_end, token..., final."""

    async def event_source():
        try:
            async for event in pipeline.stream_query_pipeline(
                req.query, req.session_id, req.workspace, req.mode, req.doc_ids, stream=True
            ):
                yield f"data: {json.dumps(event, default=str)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

    return StreamingResponse(event_source(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/sessions")
async def list_sessions():
    return {"sessions": store.list_sessions()}


@app.get("/sessions/{session_id}")
async def get_session(session_id: str):
    return {"session_id": session_id, "messages": store.get_history(session_id)}


@app.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    if not store.delete_session(session_id):
        raise HTTPException(status_code=404, detail="Session not found")
    return {"status": "deleted", "session_id": session_id}


@app.post("/feedback")
async def submit_feedback(req: FeedbackRequest):
    store.add_feedback(req.message_id, req.session_id, req.rating, req.comment)
    return {"status": "ok"}
