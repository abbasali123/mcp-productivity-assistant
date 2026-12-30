"""MCP server: documents (read-only). Run with `python -m productivity_assistant.mcp_servers.docs`."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from productivity_assistant.backends import DocStore
from productivity_assistant.mcp_servers._common import dump, settings

mcp = FastMCP("docs")


def store() -> DocStore:
    return DocStore(settings().notes_dir)


@mcp.tool()
def list_documents() -> str:
    """List available notes and documents."""
    return dump(store().list_documents())


@mcp.tool()
def search_documents(query: str, limit: int = 5) -> str:
    """Keyword search across notes; returns the best matching documents with a snippet."""
    return dump(store().search(query, max(1, min(limit, 20))))


@mcp.tool()
def read_document(name: str) -> str:
    """Read one document by file name (as returned by list_documents or search_documents)."""
    return dump(store().read_document(name))


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
