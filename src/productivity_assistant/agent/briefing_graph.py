"""LangGraph daily-briefing workflow:  gather (via MCP) -> synthesize (LLM) -> validate.

Tasks are ranked in code first (overdue, due, priority); the model may explain and reorder
lightly but can only reference real task ids, which `validate` enforces.
"""

from __future__ import annotations

from datetime import date, timedelta
from functools import partial
from typing import Any, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from productivity_assistant import prompts
from productivity_assistant.hub import McpHub, ToolError
from productivity_assistant.schemas import Briefing, Priority


class BriefState(TypedDict, total=False):
    day: date
    facts: dict
    briefing: Briefing


class BriefDeps(TypedDict):
    llm: Any
    hub: McpHub


def rank_tasks(tasks: list[dict], day: date) -> list[dict]:
    out = []
    for t in tasks:
        due = date.fromisoformat(t["due"]) if t.get("due") else None
        overdue = bool(due and due < day)
        due_on_day = bool(due and due <= day + timedelta(days=1))
        score = (
            (100 if overdue else 0)
            + (40 if due_on_day and not overdue else 0)
            + (5 - t["priority"]) * 10
        )
        out.append({**t, "overdue": overdue, "due_on_day": due_on_day, "score": score})
    return sorted(out, key=lambda t: -t["score"])


async def gather(state: BriefState, d: BriefDeps) -> dict:
    day = state["day"]
    events = await d["hub"].call(
        "calendar.list_events", {"start_date": day.isoformat()}, origin="briefing"
    )
    tasks = await d["hub"].call("tasks.list_tasks", {"status": "open"}, origin="briefing")
    enriched = []
    for e in events:
        notes_name, notes = None, ""
        try:
            hits = await d["hub"].call(
                "docs.search_documents", {"query": e["title"], "limit": 1}, origin="briefing"
            )
            if hits:
                doc = await d["hub"].call(
                    "docs.read_document", {"name": hits[0]["name"]}, origin="briefing"
                )
                notes_name, notes = doc["name"], doc["content"][:3000]
        except ToolError:
            pass  # notes are optional; a search failure must not break the brief
        enriched.append({**e, "notes_name": notes_name, "notes": notes})
    return {"facts": {"date": day.isoformat(), "events": enriched, "tasks": rank_tasks(tasks, day)}}


async def synthesize(state: BriefState, d: BriefDeps) -> dict:
    system, user = prompts.briefing(state["day"], state["facts"])
    chain = d["llm"].with_structured_output(Briefing)
    msgs = [SystemMessage(content=system), HumanMessage(content=user)]
    brief = await chain.ainvoke(msgs) if hasattr(chain, "ainvoke") else chain.invoke(msgs)
    return {"briefing": brief}


def validate(state: BriefState) -> dict:
    """Never trust model output: keep only real events/tasks, renumber ranks, cap lists."""
    brief, facts = state["briefing"], state["facts"]
    task_ids = {t["id"] for t in facts["tasks"]}
    event_ids = {str(e["id"]) for e in facts["events"]}
    brief.date = state["day"]
    brief.meetings = [m for m in brief.meetings if m.event_id in event_ids]
    kept: list[Priority] = [
        p for p in brief.priorities if p.task_id in task_ids or p.task_id is None
    ][:5]
    for i, p in enumerate(kept, 1):
        p.rank = i
    brief.priorities = kept
    brief.suggested_tasks = brief.suggested_tasks[:8]
    return {"briefing": brief}


def build_briefing_graph(deps: BriefDeps):
    g = StateGraph(BriefState)
    g.add_node("gather", partial(gather, d=deps))
    g.add_node("synthesize", partial(synthesize, d=deps))
    g.add_node("validate", validate)
    g.add_edge(START, "gather")
    g.add_edge("gather", "synthesize")
    g.add_edge("synthesize", "validate")
    g.add_edge("validate", END)
    return g.compile()
