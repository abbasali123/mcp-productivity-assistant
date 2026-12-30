"""MCP server: calendar. Run with `python -m productivity_assistant.mcp_servers.calendar`."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from productivity_assistant.backends import free_slots, make_calendar, parse_day, parse_dt
from productivity_assistant.mcp_servers._common import dump, session_factory, settings

mcp = FastMCP("calendar")
_cal = None


def cal():
    global _cal
    if _cal is None:
        _cal = make_calendar(settings(), session_factory())
    return _cal


@mcp.tool()
def list_events(start_date: str, end_date: str = "") -> str:
    """List calendar events from start_date to end_date inclusive (YYYY-MM-DD). end_date defaults to start_date."""
    start = parse_day(start_date)
    return dump(cal().list_events(start, parse_day(end_date) if end_date else start))


@mcp.tool()
def find_free_slots(date: str, duration_minutes: int = 30) -> str:
    """Free gaps of at least duration_minutes between 09:00 and 17:00 on the given date (YYYY-MM-DD)."""
    day = parse_day(date)
    return dump(free_slots(cal().list_events(day, day), day, max(5, min(duration_minutes, 480))))


@mcp.tool()
def create_event(title: str, start: str, end: str, attendees: list[str] | None = None,
                 location: str = "", description: str = "") -> str:  # fmt: skip
    """Create a calendar event. start/end are ISO datetimes like 2025-03-04T09:30."""
    return dump(cal().create_event(title.strip()[:200], parse_dt(start), parse_dt(end),
                                   attendees or [], location[:200], description[:2000]))  # fmt: skip


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
