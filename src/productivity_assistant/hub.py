"""MCP client hub: connects to the calendar / tasks / docs servers over stdio and calls their tools.

Every call is written to the `tool_calls` audit table. Write tools are listed in WRITE_TOOLS;
the agent never runs them directly (see service.py: they become proposals a human approves).
"""

from __future__ import annotations

import json
import sys
import time
from contextlib import AsyncExitStack
from dataclasses import dataclass
from typing import Any

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from sqlalchemy.orm import Session, sessionmaker

from productivity_assistant.config import Settings
from productivity_assistant.db import ToolCallRow
from productivity_assistant.errors import AssistantError, NotFoundError

SERVERS = {
    "calendar": "productivity_assistant.mcp_servers.calendar",
    "tasks": "productivity_assistant.mcp_servers.tasks",
    "docs": "productivity_assistant.mcp_servers.docs",
}
WRITE_TOOLS = {"calendar.create_event", "tasks.create_task", "tasks.complete_task"}
CALL_TIMEOUT_S = 30


class ToolError(AssistantError):
    """A tool ran but reported an error (bad arguments, not found, ...)."""


@dataclass
class ToolInfo:
    name: str  # qualified: server.tool
    server: str
    description: str
    schema: dict
    write: bool

    def brief(self) -> str:
        props = ", ".join(
            f"{k}{'' if k in self.schema.get('required', []) else '?'}: {v.get('type', 'any')}"
            for k, v in self.schema.get("properties", {}).items()
        )
        flag = " [WRITE: needs human approval]" if self.write else ""
        return f"{self.name}({props}){flag} - {self.description.splitlines()[0] if self.description else ''}"


class McpHub:
    def __init__(
        self, settings: Settings, session_factory: sessionmaker[Session] | None = None
    ) -> None:
        self._settings = settings
        self._sf = session_factory
        self._stack = AsyncExitStack()
        self._sessions: dict[str, ClientSession] = {}
        self.tools: dict[str, ToolInfo] = {}

    async def __aenter__(self) -> McpHub:
        try:
            for server, module in SERVERS.items():
                params = StdioServerParameters(
                    command=sys.executable, args=["-m", module], env=self._settings.server_env()
                )
                read, write = await self._stack.enter_async_context(stdio_client(params))
                session = await self._stack.enter_async_context(ClientSession(read, write))
                await session.initialize()
                self._sessions[server] = session
                for t in (await session.list_tools()).tools:
                    qn = f"{server}.{t.name}"
                    self.tools[qn] = ToolInfo(
                        qn, server, t.description or "", t.inputSchema or {}, qn in WRITE_TOOLS
                    )
        except BaseException:
            await self._stack.aclose()
            raise
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self._stack.aclose()

    def catalog(self) -> str:
        return "\n".join(t.brief() for t in self.tools.values())

    async def call(self, qualified: str, args: dict[str, Any], origin: str = "chat") -> Any:
        info = self.tools.get(qualified)
        if info is None:
            raise NotFoundError(f"Unknown tool '{qualified}'.")
        server, tool = qualified.split(".", 1)
        started = time.perf_counter()
        ok, text = True, ""
        try:
            with anyio.fail_after(CALL_TIMEOUT_S):
                result = await self._sessions[server].call_tool(tool, args)
            text = "".join(getattr(c, "text", "") for c in result.content)
            if result.isError:
                ok = False
                raise ToolError(text or f"{qualified} failed")
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return text
        except TimeoutError:
            ok, text = False, "timed out"
            raise ToolError(f"{qualified} timed out after {CALL_TIMEOUT_S}s") from None
        except ToolError:
            raise
        except Exception as exc:
            ok, text = False, str(exc)
            raise ToolError(f"{qualified} failed: {exc}") from None
        finally:
            self._log(
                qualified, args, ok, int((time.perf_counter() - started) * 1000), text, origin
            )

    def _log(self, tool: str, args: dict, ok: bool, ms: int, text: str, origin: str) -> None:
        if not self._sf:
            return
        with self._sf() as s:
            s.add(ToolCallRow(tool=tool, args=args, ok=ok, duration_ms=ms,
                              preview=" ".join(text.split())[:300], origin=origin))  # fmt: skip
            s.commit()
