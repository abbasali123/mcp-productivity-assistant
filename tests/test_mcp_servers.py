"""The servers speak real MCP over stdio (each in its own subprocess)."""

import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def test_each_server_lists_and_serves_tools(settings):
    async def call(module, tool, args):
        params = StdioServerParameters(
            command=sys.executable, args=["-m", module], env=settings.server_env()
        )
        async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
            await s.initialize()
            names = {t.name for t in (await s.list_tools()).tools}
            res = await s.call_tool(tool, args)
            return names, res

    names, res = asyncio.run(
        call(
            "productivity_assistant.mcp_servers.docs",
            "search_documents",
            {"query": "retro review slot"},
        )
    )
    assert names == {"list_documents", "search_documents", "read_document"}
    assert json.loads(res.content[0].text)[0]["name"] == "team-retro-notes.md"

    names, res = asyncio.run(
        call("productivity_assistant.mcp_servers.docs", "read_document", {"name": "../x"})
    )
    assert res.isError

    names, res = asyncio.run(call("productivity_assistant.mcp_servers.tasks", "list_tasks", {}))
    assert (
        names == {"list_tasks", "create_task", "complete_task"}
        and len(json.loads(res.content[0].text)) == 8
    )

    names, _ = asyncio.run(
        call(
            "productivity_assistant.mcp_servers.calendar", "find_free_slots", {"date": "2030-01-01"}
        )
    )
    assert names == {"list_events", "find_free_slots", "create_event"}
