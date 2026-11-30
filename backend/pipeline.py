"""Query pipeline: guardrails -> conversation memory -> agent/RAG -> output policy -> persistence.

Stages:
  1. injection guard          (block obvious prompt-injection attempts)
  2. PII redaction            (Presidio, or regex fallback) — the redacted text is
                              what gets sent to the LLM *and* what gets stored
  3. load chat history        (per-session memory, like the DynamoDB history in
                              both AWS reference repos)
  4. agent or classic RAG     (tool routing per the AWS agents article)
  5. output policy enforcer
  6. persist turn + sources   (so the UI can show citations and collect feedback)
"""
import time
from typing import AsyncIterator

import store
from agent import AgentContext, run_agent, run_rag
from config import settings
from guardrails import GuardrailViolation, inject_guard, output_enforce, pii_strip
from llm import get_llm
from metrics import metrics
import retrieval


async def _fallback_answer(query: str, ctx: AgentContext) -> dict:
    """When the LLM is unavailable, return the best passages rather than a fake answer."""
    try:
        chunks = retrieval.retrieve(query, workspace=ctx.workspace, doc_ids=ctx.doc_ids)
    except Exception:
        chunks = []
    for c in chunks:
        ctx.sources.setdefault(c.id, c.to_source())
    if not chunks:
        answer = "The language model is currently unavailable and no relevant passages were found."
    else:
        bullets = "\n".join(f"- [Source: {c.citation}] {c.text[:240]}…" for c in chunks[:3])
        answer = ("The language model is currently unavailable. These are the most relevant passages "
                  f"from your documents:\n\n{bullets}")
    return {"type": "final", "answer": answer, "sources": list(ctx.sources.values()),
            "tools_used": ["search_financial_documents"], "degraded": True}


async def stream_query_pipeline(query: str, session_id: str | None = None, workspace: str = "default",
                                mode: str = "agent", doc_ids: list[str] | None = None,
                                stream: bool = False) -> AsyncIterator[dict]:
    start = time.time()
    metrics.inc("total_queries")
    session_id = store.ensure_session(session_id, workspace=workspace, title=query)
    yield {"type": "session", "session_id": session_id}

    try:
        try:
            safe_query = pii_strip(inject_guard(query))
        except GuardrailViolation as e:
            answer = str(e)
            store.add_message(session_id, "user", "[blocked query]")
            msg_id = store.add_message(session_id, "assistant", answer, {"blocked": True})
            yield {"type": "final", "answer": answer, "sources": [], "tools_used": [], "blocked": True,
                   "message_id": msg_id, "session_id": session_id}
            return

        history = store.get_history(session_id, limit=settings.history_turns * 2)
        ctx = AgentContext(workspace=workspace, doc_ids=doc_ids or None)

        final: dict | None = None
        try:
            llm = get_llm()
            runner = run_agent if mode == "agent" else run_rag
            async for event in runner(llm, safe_query, history, ctx, stream=stream):
                if event["type"] == "final":
                    final = event
                else:
                    yield event
        except Exception as e:
            print("LLM pipeline failed, returning retrieval-only fallback:", e)
            metrics.inc("llm_failures")
            final = await _fallback_answer(safe_query, ctx)

        answer, blocked = output_enforce(final.get("answer") or "")
        if blocked:
            final["sources"] = []
        store.add_message(session_id, "user", safe_query)
        msg_id = store.add_message(session_id, "assistant", answer, {
            "sources": final.get("sources", []),
            "tools_used": final.get("tools_used", []),
            "standalone_question": final.get("standalone_question"),
        })
        yield {**final, "answer": answer, "blocked": blocked, "message_id": msg_id, "session_id": session_id,
               "redacted_query": safe_query if safe_query != query else None}
    finally:
        metrics.add_latency((time.time() - start) * 1000)


async def run_query_pipeline(query: str, session_id: str | None = None, workspace: str = "default",
                             mode: str = "agent", doc_ids: list[str] | None = None) -> dict:
    start = time.time()
    final: dict = {}
    async for event in stream_query_pipeline(query, session_id, workspace, mode, doc_ids, stream=False):
        if event["type"] == "final":
            final = event
    final.pop("type", None)
    final["latency_ms"] = round((time.time() - start) * 1000)
    return final
