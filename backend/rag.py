import os
from dotenv import load_dotenv
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, VectorParams
from qdrant_client.http.models import PointStruct
import uuid

load_dotenv()

# We use a new collection for Google embeddings as they are 768 dimensions
COLLECTION_NAME = "financial_docs_google"

# Initialize Qdrant client (using local disk mode as Docker is not available)
from db import qdrant_client

# Initialize Google GenAI Embeddings
# Make sure GOOGLE_API_KEY is in your environment or .env file
embeddings = GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001")

# Create collection if it doesn't exist
try:
    qdrant_client.get_collection(COLLECTION_NAME)
except Exception:
    qdrant_client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=VectorParams(size=3072, distance=Distance.COSINE),
    )

def chunk_document(text: str):
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=512,
        chunk_overlap=64,
        length_function=len,
        is_separator_regex=False,
    )
    return text_splitter.create_documents([text])

def ingest_text(text: str, metadata: dict = None):
    if metadata is None:
        metadata = {}
    
    docs = chunk_document(text)
    texts = [doc.page_content for doc in docs]
    
    # Generate embeddings
    embedded_docs = embeddings.embed_documents(texts)
    
    # Prepare points
    points = []
    for i, (text_chunk, embedding) in enumerate(zip(texts, embedded_docs)):
        points.append(PointStruct(
            id=str(uuid.uuid4()),
            vector=embedding,
            payload={"text": text_chunk, **metadata}
        ))
    
    # Upload to Qdrant
    qdrant_client.upsert(
        collection_name=COLLECTION_NAME,
        points=points
    )
    return len(points)
