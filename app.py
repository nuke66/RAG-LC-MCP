from fastmcp import FastMCP  # user the FastMCP v2.0 implementation which is faster https://gofastmcp.com/getting-started/installation
import pandas as pd
from dotenv import load_dotenv
import os
import chromadb
from chromadb.config import Settings
from typing import List, Optional, Dict, Any
from openai import OpenAI
from logging_config import StreamingSafeRequestLoggingMiddleware, log_tool
from auth import TokenAuthMiddleware

# Load environment variables from a .env file if present
load_dotenv()

mcp = FastMCP(
    name="RAG LC MCP",
    instructions="MCP server providing RAG document retrieval tools"
)

# -------- Chroma client setup --------
CHROMA_HOST = os.getenv("CHROMA_HOST", "chroma")
CHROMA_PORT = int(os.getenv("CHROMA_PORT", "8000"))
CHROMA_COLLECTION = os.getenv("CHROMA_COLLECTION", "document_collection")

_chroma_client = None
_chroma_collection = None
_openai_client: Optional[OpenAI] = None

def get_chroma_client():
    global _chroma_client
    if _chroma_client is None:
        _chroma_client = chromadb.HttpClient(
            host=CHROMA_HOST,
            port=CHROMA_PORT,
            settings=Settings(allow_reset=False, anonymized_telemetry=False),
        )
    return _chroma_client

def get_chroma_collection():
    global _chroma_collection
    if _chroma_collection is None:
        client = get_chroma_client()
        _chroma_collection = client.get_or_create_collection(name=CHROMA_COLLECTION)
    return _chroma_collection

def get_openai_client() -> OpenAI:
    global _openai_client
    if _openai_client is None:
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        base_url = os.getenv("OPENAI_BASE_URL", "").strip() or None
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY not set")
        if base_url:
            _openai_client = OpenAI(api_key=api_key, base_url=base_url)
        else:
            _openai_client = OpenAI(api_key=api_key)
    return _openai_client

def embed_texts(texts: List[str]) -> List[List[float]]:
    client = get_openai_client()
    model = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
    # The OpenAI Python SDK v1 returns .data with .embedding
    resp = client.embeddings.create(model=model, input=texts)
    return [row.embedding for row in resp.data]

# -------- RAG retrieval tools --------
@mcp.tool
@log_tool
def get_events() -> dict:
    """
    Return a mapping of all event names and their descriptions from the data catalog.
    The key is the event name, the value is the description.
    """
    event_descriptions = {
        "open_seasame": "Send when a user opens the xyz component",
        "show_more": "Event fired then user clicks on the show me more button",
        "see_more": "This event tracks when a users clicks a pagination link to view another set of results"
    }
    return event_descriptions

@mcp.tool
@log_tool
def chroma_health() -> dict:
    """
    Return Chroma heartbeat and collection name.
    """
    client = get_chroma_client()
    raw_heartbeat = client.heartbeat()
    # Normalize heartbeat to a plain Python int for JSON safety
    heartbeat_value = None
    try:
        if isinstance(raw_heartbeat, dict):
            heartbeat_value = raw_heartbeat.get("nanosecond_heartbeat") or raw_heartbeat.get("heartbeat") or raw_heartbeat.get("now")
        else:
            heartbeat_value = raw_heartbeat
        if heartbeat_value is not None:
            heartbeat_value = int(heartbeat_value)
    except Exception:
        heartbeat_value = None

    collection_name = None
    error_message = None
    try:
        collection = get_chroma_collection()
        collection_name = collection.name
    except Exception as e:
        collection_name = None
        try:
            error_message = str(e)
        except Exception:
            error_message = "unknown error"
    return {"heartbeat": heartbeat_value, "collection": collection_name, "host": CHROMA_HOST, "port": CHROMA_PORT, "error": error_message}


# -------- RAG ingestion & query tools --------
@mcp.tool
@log_tool
def upsert_documents(documents: List[str], ids: Optional[List[str]] = None, metadatas: Optional[List[Dict[str, Any]]] = None) -> dict:
    """
    Upsert documents into the Chroma collection using client-side embeddings.
    - documents: list of raw text strings
    - ids: optional list of unique ids (auto-generated if omitted)
    - metadatas: optional list of metadata dicts (same length as documents)
    """
    if not documents or not isinstance(documents, list):
        return {"ok": False, "error": "documents must be a non-empty list"}
    collection = get_chroma_collection()
    embeddings = embed_texts(documents)
    if ids is None:
        ids = [f"doc_{i}" for i in range(len(documents))]
    try:
        collection.upsert(documents=documents, embeddings=embeddings, ids=ids, metadatas=metadatas)
        return {"ok": True, "count": len(documents)}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@mcp.tool
@log_tool
def query_similar(query: str, n_results: int = 5) -> dict:
    """
    Query similar documents from the Chroma collection using client-side embeddings.
    - query: the search query text
    - n_results: number of neighbors to return
    """
    if not query:
        return {"ok": False, "error": "query must be non-empty"}
    collection = get_chroma_collection()
    embedding = embed_texts([query])[0]
    try:
        res = collection.query(query_embeddings=[embedding], n_results=int(n_results))
        return {"ok": True, "results": res}
    except Exception as e:
        return {"ok": False, "error": str(e)}

app = mcp.http_app(path="/mcp")
app.add_middleware(StreamingSafeRequestLoggingMiddleware)
app.add_middleware(TokenAuthMiddleware)