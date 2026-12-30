"""Application service: chat, daily briefing, approvals and direct user actions."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from productivity_assistant.agent.briefing_graph import build_briefing_graph
from productivity_assistant.agent.chat_graph import build_chat_graph, describe_write
from productivity_assistant.config import Settings
from productivity_assistant.db import ProposalRow, ToolCallRow, utcnow
from productivity_assistant.errors import ConflictError, NotFoundError, ValidationError
from productivity_assistant.hub import WRITE_TOOLS, McpHub, ToolError
from productivity_assistant.schemas import (
    BriefingOut,
    ChatOut,
    ProposalOut,
    TaskIn,
    ToolCallOut,
    ToolDescription,
)


class AssistantService:
    def __init__(
        self, settings: Settings, sf: sessionmaker[Session], llm: Any, hub: McpHub
    ) -> None:
        self._s, self._sf, self._hub = settings, sf, hub
        self._chat = build_chat_graph(
            {
                "llm": llm,
                "hub": hub,
                "propose": self._propose_chat,
                "max_steps": settings.max_agent_steps,
            }
        )
        self._brief = build_briefing_graph({"llm": llm, "hub": hub})

    # ------------------------------------------------------------ assistant
    async def chat(self, message: str, today: date | None = None) -> ChatOut:
        out = await self._chat.ainvoke(
            {
                "question": message,
                "today": today or date.today(),
                "observations": [],
                "steps": [],
                "proposal_ids": [],
            }
        )
        return ChatOut(
            answer=out["answer"],
            steps=out["steps"],
            proposals=self._proposals_by_ids(out.get("proposal_ids", [])),
        )

    async def briefing(self, day: date | None = None) -> BriefingOut:
        day = day or date.today() + timedelta(days=1)
        out = await self._brief.ainvoke({"day": day})
        brief = out["briefing"]
        existing = {
            t["title"].lower()
            for t in await self._hub.call("tasks.list_tasks", {"status": "open"}, origin="briefing")
        }
        ids = []
        with self._sf() as s:
            pending = {
                p.args.get("title", "").lower()
                for p in s.scalars(select(ProposalRow).where(ProposalRow.status == "pending"))
            }
        for t in brief.suggested_tasks:
            if t.title.lower() in existing | pending:
                continue
            args = {"title": t.title, "priority": t.priority, **({"due": t.due.isoformat()} if t.due else {}),
                    "notes": t.reason}  # fmt: skip
            ids.append(
                self._create_proposal(
                    "tasks.create_task", args, describe_write("tasks.create_task", args), "briefing"
                )
            )
        return BriefingOut(briefing=brief, proposals=self._proposals_by_ids(ids))

    # ------------------------------------------------------------ proposals
    def _propose_chat(self, tool: str, args: dict, summary: str) -> int:
        return self._create_proposal(tool, args, summary, "chat")

    def _create_proposal(self, tool: str, args: dict, summary: str, origin: str) -> int:
        if tool not in WRITE_TOOLS:
            raise ValidationError(f"{tool} is not a write tool.")
        with self._sf() as s:
            row = ProposalRow(tool=tool, args=args, summary=summary[:400], origin=origin)
            s.add(row)
            s.commit()
            return row.id

    def list_proposals(self, status: str | None = "pending") -> list[ProposalOut]:
        with self._sf() as s:
            stmt = select(ProposalRow).order_by(ProposalRow.id.desc()).limit(100)
            if status:
                stmt = stmt.where(ProposalRow.status == status)
            return [self._p_out(p) for p in s.scalars(stmt)]

    def _proposals_by_ids(self, ids: list[int]) -> list[ProposalOut]:
        if not ids:
            return []
        with self._sf() as s:
            return [
                self._p_out(p)
                for p in s.scalars(
                    select(ProposalRow).where(ProposalRow.id.in_(ids)).order_by(ProposalRow.id)
                )
            ]

    async def decide(self, proposal_id: int, approve: bool) -> ProposalOut:
        with self._sf() as s:
            row = s.get(ProposalRow, proposal_id)
            if row is None:
                raise NotFoundError(f"Proposal {proposal_id} not found.")
            if row.status != "pending":
                raise ConflictError(f"Proposal is already {row.status}.")
            tool, args = row.tool, dict(row.args)
            row.status = (
                "approved" if approve else "rejected"
            )  # claim it first: no double execution
            row.decided_at = utcnow()
            s.commit()
        result, failed = None, False
        if approve:
            try:
                result = str(await self._hub.call(tool, args, origin="approval"))[:500]
            except ToolError as exc:
                result, failed = str(exc)[:500], True
        with self._sf() as s:
            row = s.get(ProposalRow, proposal_id)
            row.result = result  # type: ignore[union-attr]
            if failed:
                row.status = "failed"  # type: ignore[union-attr]
            s.commit()
            return self._p_out(row)  # type: ignore[arg-type]

    # ------------------------------------------------------------ direct (user) actions and reads
    async def tasks(self, status: str = "open") -> list[dict]:
        return await self._hub.call("tasks.list_tasks", {"status": status}, origin="ui")

    async def create_task(self, body: TaskIn) -> dict:
        args: dict = {
            "title": body.title,
            "priority": body.priority,
            "notes": body.notes,
            "project": body.project,
        }
        if body.due:
            args["due"] = body.due.isoformat()
        return await self._call_user("tasks.create_task", args)

    async def complete_task(self, task_id: int) -> dict:
        return await self._call_user("tasks.complete_task", {"task_id": task_id})

    async def events(self, start: date, end: date) -> list[dict]:
        return await self._hub.call(
            "calendar.list_events",
            {"start_date": start.isoformat(), "end_date": end.isoformat()},
            origin="ui",
        )

    async def _call_user(self, tool: str, args: dict) -> dict:
        try:
            return await self._hub.call(tool, args, origin="ui")
        except ToolError as exc:
            msg = str(exc)
            raise (
                NotFoundError(msg) if "not found" in msg.lower() else ValidationError(msg)
            ) from None

    def tool_calls(self, limit: int = 100) -> list[ToolCallOut]:
        with self._sf() as s:
            rows = s.scalars(select(ToolCallRow).order_by(ToolCallRow.id.desc()).limit(limit))
            return [ToolCallOut(id=r.id, at=r.at, tool=r.tool, args=r.args, ok=r.ok, duration_ms=r.duration_ms,
                                preview=r.preview, origin=r.origin) for r in rows]  # fmt: skip

    def tools(self) -> list[ToolDescription]:
        return [
            ToolDescription(name=t.name, server=t.server, description=t.description, write=t.write)
            for t in self._hub.tools.values()
        ]

    @staticmethod
    def _p_out(p: ProposalRow) -> ProposalOut:
        return ProposalOut(id=p.id, tool=p.tool, args=p.args, summary=p.summary, origin=p.origin,
                           status=p.status, result=p.result, created_at=p.created_at)  # fmt: skip
