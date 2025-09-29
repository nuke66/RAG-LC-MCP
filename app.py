from fastmcp import FastMCP  # user the FastMCP v2.0 implementation which is faster https://gofastmcp.com/getting-started/installation
import pandas as pd
from dotenv import load_dotenv
import os
import chromadb
from chromadb.config import Settings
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

app = mcp.http_app(path="/mcp")
app.add_middleware(StreamingSafeRequestLoggingMiddleware)
app.add_middleware(TokenAuthMiddleware)