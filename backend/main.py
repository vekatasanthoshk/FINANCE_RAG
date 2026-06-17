from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
load_dotenv()

import pipeline
import rag
import PyPDF2
import io

app = FastAPI(title="Financial RAG API")

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # In production, this should be the frontend URL
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class QueryRequest(BaseModel):
    query: str

@app.get("/health")
async def health_check():
    return {"status": "ok"}

@app.get("/metrics")
async def metrics():
    total_queries = pipeline.metrics_data["total_queries"]
    avg_latency = 0
    if total_queries > 0:
        avg_latency = pipeline.metrics_data["total_latency_ms"] / total_queries
        
    return {
        "status": "ok", 
        "total_queries": total_queries,
        "blocked_queries": pipeline.metrics_data["blocked_queries"],
        "pii_redactions": pipeline.metrics_data["pii_redactions"],
        "avg_latency_ms": round(avg_latency)
    }

@app.post("/ingest")
async def ingest_document(file: UploadFile = File(...)):
    if not file.filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")
    
    try:
        content = await file.read()
        pdf_reader = PyPDF2.PdfReader(io.BytesIO(content))
        text = ""
        for page in pdf_reader.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
        
        chunks_count = rag.ingest_text(text, metadata={"filename": file.filename})
        return {"status": "success", "message": f"Document {file.filename} ingested successfully.", "chunks_stored": chunks_count}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/query")
async def query_document(req: QueryRequest):
    result = await pipeline.run_query_pipeline(req.query)
    return {"response": result}
