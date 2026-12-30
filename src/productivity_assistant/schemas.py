"""Pydantic models: LLM structured outputs and API payloads."""

from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field


# ---------------- LLM structured outputs ----------------
class AgentDecision(BaseModel):
    """One step of the assistant: call a tool or give the final answer."""

    action: Literal["tool", "final"]
    tool: str = Field("", description="Qualified tool name, e.g. calendar.list_events")
    args_json: str = Field("{}", description="Tool arguments as a JSON object string")
    answer: str = Field("", description="The final answer when action is 'final'")


class MeetingSummary(BaseModel):
    event_id: str
    title: str
    time: str
    attendees: list[str] = Field(default_factory=list)
    summary: str
    action_items: list[str] = Field(default_factory=list)


class Priority(BaseModel):
    rank: int
    title: str
    reason: str
    task_id: int | None = None


class SuggestedTask(BaseModel):
    title: str
    due: dt.date | None = None
    priority: int = Field(3, ge=1, le=4)
    reason: str = ""


class Briefing(BaseModel):
    """The daily brief for one date."""

    date: dt.date
    headline: str
    meetings: list[MeetingSummary] = Field(default_factory=list)
    priorities: list[Priority] = Field(default_factory=list)
    suggested_tasks: list[SuggestedTask] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)


# ---------------- API payloads ----------------
class ChatIn(BaseModel):
    message: str = Field(min_length=2, max_length=1000)


class BriefingIn(BaseModel):
    date: dt.date | None = None


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    due: dt.date | None = None
    priority: int = Field(3, ge=1, le=4)
    notes: str = ""
    project: str = ""


class ToolStep(BaseModel):
    tool: str
    args: dict
    ok: bool
    result: str = ""


class ProposalOut(BaseModel):
    id: int
    tool: str
    args: dict
    summary: str
    origin: str
    status: str
    result: str | None = None
    created_at: dt.datetime


class ChatOut(BaseModel):
    answer: str
    steps: list[ToolStep]
    proposals: list[ProposalOut]


class BriefingOut(BaseModel):
    briefing: Briefing
    proposals: list[ProposalOut]


class ToolCallOut(BaseModel):
    id: int
    at: dt.datetime
    tool: str
    args: dict
    ok: bool
    duration_ms: int
    preview: str
    origin: str


class ToolDescription(BaseModel):
    name: str
    server: str
    description: str
    write: bool
