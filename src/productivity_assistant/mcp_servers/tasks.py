"""MCP server: tasks. Run with `python -m productivity_assistant.mcp_servers.tasks`."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from productivity_assistant.backends import TaskStore, parse_day
from productivity_assistant.mcp_servers._common import dump, session_factory

mcp = FastMCP("tasks")
_store = None


def store() -> TaskStore:
    global _store
    if _store is None:
        _store = TaskStore(session_factory())
    return _store


@mcp.tool()
def list_tasks(status: str = "open", due_before: str = "") -> str:
    """List tasks sorted by priority (1 = urgent ... 4 = low). status: open, done or all. due_before: optional YYYY-MM-DD."""
    return dump(store().list_tasks(status, parse_day(due_before) if due_before else None))


@mcp.tool()
def create_task(
    title: str, due: str = "", priority: int = 3, notes: str = "", project: str = ""
) -> str:
    """Create a task. due is YYYY-MM-DD (optional); priority 1 (urgent) to 4 (low)."""
    return dump(
        store().create_task(
            title, parse_day(due) if due else None, priority, notes[:2000], project[:80]
        )
    )


@mcp.tool()
def complete_task(task_id: int) -> str:
    """Mark a task as done."""
    return dump(store().complete_task(task_id))


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
