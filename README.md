# Finance RAG

An agentic RAG assistant for financial documents (FastAPI + Qdrant + Gemini, Next.js UI).

Its design borrows from three AWS references:

* **[RAG + LangChain agents](https://aws.amazon.com/blogs/machine-learning/simplify-access-to-internal-information-using-retrieval-augmented-generation-and-langchain-agents/)**: an LLM agent sends each question to the right tool instead of always stuffing retrieved text into the prompt. It uses conversation memory to rewrite follow-up questions into standalone search queries.
* **[aws-genai-llm-chatbot](https://github.com/aws-samples/aws-genai-llm-chatbot)**: hybrid (semantic + keyword) search, *workspaces* (separate knowledge bases), configurable chunking, a document registry, persistent sessions, streaming and feedback.
* **[bedrock-claude-chat](https://github.com/aws-samples/bedrock-claude-chat)**: persistent conversation history, source citations, agent tools (incl. web search), streaming responses.

## Architecture

```
query ─► injection guard ─► PII redaction ─► load session history
      ─► Agent (Gemini tool-calling loop)            or   Classic RAG
           ├─ search_financial_documents (hybrid)          condense question ─► hybrid retrieve ─► answer
           ├─ calculator (safe AST eval)
           ├─ list_documents
           └─ web_search (Tavily, optional)
      ─► output policy ─► persist turn + sources ─► JSON or SSE stream
```

| Module | Responsibility |
|---|---|
| `backend/config.py` | All tunables via env vars (see `.env.example`) |
| `backend/rag.py` | PDF/TXT/MD extraction, page-aware chunking with contextual headers, idempotent ingest, delete |
| `backend/retrieval.py` | Dense (Qdrant) + BM25 keyword search fused with Reciprocal Rank Fusion, workspace/doc filters |
| `backend/agent.py` | Tools, agent loop (streaming-capable), classic RAG with question condensing |
| `backend/guardrails.py` | Prompt-injection screen, PII redaction (Presidio or regex fallback), output policy |
| `backend/store.py` | SQLite: sessions, messages (with sources), feedback, document registry |
| `backend/pipeline.py` | Orchestration + graceful fallback to retrieved passages when the LLM is unavailable |

## API

| Method | Path | Purpose |
|---|---|---|
| POST | `/ingest` (multipart `file`, `workspace`) | Ingest PDF/TXT/MD (deduplicated by content hash) |
| GET / DELETE | `/documents`, `/documents/{doc_id}` | List / remove documents |
| GET | `/workspaces` | List knowledge-base workspaces |
| POST | `/query` | `{query, session_id?, workspace?, mode: "agent"\|"rag", doc_ids?}` → answer, sources, tools used |
| POST | `/query/stream` | Same, as Server-Sent Events (`session`, `tool_start`, `tool_end`, `token`, `final`) |
| GET / DELETE | `/sessions`, `/sessions/{id}` | Conversation history |
| POST | `/feedback` | `{message_id, session_id, rating: 1\|-1}` |
| GET | `/metrics`, `/health` | Ops dashboard |

## Running

```bash
cd backend && cp .env.example .env   # add GOOGLE_API_KEY (and optionally TAVILY_API_KEY)
pip install -r requirements.txt
python -m spacy download en_core_web_lg   # optional, for Presidio PII detection
uvicorn main:app --reload
```

```bash
cd frontend && npm install && npm run dev   # NEXT_PUBLIC_API_URL defaults to http://localhost:8000
```

Or run Qdrant and the backend with `docker compose up`.

> **Embedding changes:** if you change `EMBEDDING_MODEL`/`EMBEDDING_DIM` or the chunking settings, use a new `QDRANT_COLLECTION` (or delete the old one) and re-ingest.

## Tests

```bash
cd backend && python -m pytest -q
```

The tests run fully offline. They use hashing embeddings, an in-memory Qdrant and a scripted fake LLM to check ingestion, hybrid retrieval, tool routing, memory, question condensing, guardrails, streaming and the LLM-down fallback.
