from fastmcp import FastMCP  # user the FastMCP v2.0 implementation which is faster https://gofastmcp.com/getting-started/installation
import pandas as pd
from dotenv import load_dotenv
from logging_config import StreamingSafeRequestLoggingMiddleware, log_tool
from auth import TokenAuthMiddleware

# Load environment variables from a .env file if present
load_dotenv()

mcp = FastMCP(
    name="RAG LC MCP",
    instructions="MCP server providing RAG document retrieval tools"
)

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

app = mcp.http_app(path="/mcp")
app.add_middleware(StreamingSafeRequestLoggingMiddleware)
app.add_middleware(TokenAuthMiddleware)