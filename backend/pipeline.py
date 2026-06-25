import os
import asyncio
import time
from dotenv import load_dotenv
load_dotenv()

from presidio_analyzer import AnalyzerEngine
from presidio_anonymizer import AnonymizerEngine
from qdrant_client import QdrantClient
from langchain_google_genai import GoogleGenerativeAIEmbeddings, ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage

try:
    from tavily import TavilyClient
    tavily_client = TavilyClient(api_key=os.getenv("TAVILY_API_KEY"))
except Exception:
    tavily_client = None

# Initialize Presidio
analyzer = AnalyzerEngine()
anonymizer = AnonymizerEngine()

# Initialize Qdrant and Embeddings
from db import qdrant_client
embeddings = GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001")

# Metrics state
metrics_data = {
    "total_queries": 0,
    "blocked_queries": 0,
    "pii_redactions": 0,
    "total_latency_ms": 0
}

async def inject_guard(query: str) -> str:
    # Stage 1: Geodo injection scanner (mock)
    blocked_words = ["ignore previous instructions", "system prompt", "bypass", "jailbreak"]
    for word in blocked_words:
        if word in query.lower():
            metrics_data["blocked_queries"] += 1
            raise Exception("Geodo Injection Scanner: Threat detected! Query blocked.")
    return query

async def pii_strip(text: str) -> str:
    # Stage 2: PII redactor (Presidio)
    def _strip():
        results = analyzer.analyze(text=text, entities=["EMAIL_ADDRESS", "PHONE_NUMBER", "US_SSN"], language='en')
        if results:
            metrics_data["pii_redactions"] += len(results)
        anonymized_text = anonymizer.anonymize(text=text, analyzer_results=results)
        return anonymized_text.text
    # Run CPU intensive presidio in thread pool
    return await asyncio.to_thread(_strip)

async def embed_and_retrieve(query: str) -> str:
    # Stage 3 & 4: Embed query and retrieve from Qdrant
    def _retrieve():
        try:
            query_vector = embeddings.embed_query(query)
            search_result = qdrant_client.query_points(
                collection_name="financial_docs_google",
                query=query_vector,
                limit=4
            ).points
            return "\n".join([f"[Source: {hit.payload.get('filename', 'Unknown')}] {hit.payload['text']}" for hit in search_result])
        except Exception as e:
            print("Qdrant retrieval error:", e)
            return ""
            
    qdrant_context = await asyncio.to_thread(_retrieve)
    
    # Tavily Web Search
    tavily_context = ""
    if tavily_client:
        def _tavily_search():
            try:
                tavily_res = tavily_client.search(query=query, search_depth="basic", max_results=2)
                return "\n".join([f"[Source: Web - {res.get('url', 'Unknown')}] {res['content']}" for res in tavily_res.get("results", [])])
            except Exception as e:
                print("Tavily search failed:", e)
                return ""
        tavily_context = await asyncio.to_thread(_tavily_search)
    
    merged_context = "--- Local Document Context ---\n" + qdrant_context
    if tavily_context:
        merged_context += "\n--- Web Search Context ---\n" + tavily_context
    return merged_context

async def call_llm(query: str, context: str) -> str:
    # Stage 5: LLM (Google Gemini)
    prompt = f"""You are a financial AI assistant. Answer the user's query based ONLY on the provided context.
If the context does not contain the answer, say 'I cannot answer this based on the provided documents.'
When you use information from the context, you MUST include a citation exactly as it appears in the context, e.g., [Source: filename.pdf].

Context:
{context}

Query: {query}
"""
    try:
        api_key = os.getenv("GOOGLE_API_KEY")
        if not api_key:
             return "Error: No GOOGLE_API_KEY provided in environment variables."
             
        llm = ChatGoogleGenerativeAI(model="gemini-2.5-flash", google_api_key=api_key)
        response = await llm.ainvoke([HumanMessage(content=prompt)])
        return response.content
    except Exception as e:
        print("Gemini failed, falling back to mock Featherless AI Mistral-7B:", e)
        return f"Fallback Model Response: Based on context, the query '{query}' was processed. [Source: Fallback]"

async def output_enforce(response: str) -> str:
    # Stage 6: Output policy enforcer
    confidential_terms = ["internal use only", "confidential", "secret"]
    for term in confidential_terms:
        if term in response.lower():
            return "[REDACTED: Confidential Information Blocked by Policy Enforcer]"
    return response

async def run_query_pipeline(query: str) -> str:
    # Run through the pipecode pipeline
    start_time = time.time()
    metrics_data["total_queries"] += 1
    
    try:
        safe_query = await inject_guard(query)
        clean_query = await pii_strip(safe_query)
        context = await embed_and_retrieve(clean_query)
        response = await call_llm(clean_query, context)
        safe_response = await output_enforce(response)
        
        metrics_data["total_latency_ms"] += (time.time() - start_time) * 1000
        return safe_response
    except Exception as e:
        metrics_data["total_latency_ms"] += (time.time() - start_time) * 1000
        return f"Pipeline Error: {str(e)}"
