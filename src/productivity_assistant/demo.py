"""Offline stand-in model: deterministic decisions and briefings, no API key needed.

It plans tool calls from keywords and writes answers from the tool results, so the real
MCP servers, graphs, approval flow and UI all run. It is not a model of LLM quality.
"""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from typing import Any

from productivity_assistant.schemas import (
    AgentDecision,
    Briefing,
    MeetingSummary,
    Priority,
    SuggestedTask,
)


def _text(messages: Any) -> str:
    if isinstance(messages, str):
        return messages
    return "\n".join(str(getattr(m, "content", m)) for m in messages)


def _tag(text: str, tag: str) -> str:
    end = text.rfind(f"</{tag}>")
    start = text.rfind(f"<{tag}>", 0, end if end >= 0 else None)
    return "" if start < 0 or end < 0 else text[start + len(tag) + 2 : end].strip("\n")


def _call(tool: str, **args: Any) -> AgentDecision:
    return AgentDecision(action="tool", tool=tool, args_json=json.dumps(args))


def _target_day(q: str, today: date) -> date:
    m = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", q)
    if m:
        return date.fromisoformat(m.group(1))
    if "tomorrow" in q:
        return today + timedelta(days=1)
    if "yesterday" in q:
        return today - timedelta(days=1)
    return today


class _Structured:
    def __init__(self, schema: type) -> None:
        self.schema = schema

    def invoke(self, messages: Any, *_: Any, **__: Any) -> Any:
        text = _text(messages)
        return self._briefing(text) if self.schema is Briefing else self._decide(text)

    # ---------------------------------------------------------------- chat
    def _decide(self, text: str) -> AgentDecision:
        q = _tag(text, "question").lower()
        obs = _tag(text, "observations")
        today = date.fromisoformat(re.search(r"Today is (\d{4}-\d{2}-\d{2})", text).group(1))  # type: ignore[union-attr]
        day = _target_day(q, today)
        done = lambda tool: f"{tool}(" in obs  # noqa: E731

        add = re.search(r"(?:add (?:a )?task|create (?:a )?task|remind me to)\s*:?\s*(.+)", q)
        if add and not done("tasks.create_task"):
            title = re.split(r"\s+(?:by|due|tomorrow|today)\b", add.group(1))[0].strip(" .")
            args: dict[str, Any] = {"title": title[:1].upper() + title[1:], "priority": 2}
            if re.search(r"\b(by|due)?\s*tomorrow\b", add.group(1)):
                args["due"] = (today + timedelta(days=1)).isoformat()
            return _call("tasks.create_task", **args)
        sched = re.search(
            r"(?:schedule|book|set up)\s+(?:a\s+)?(.+?)\s+(?:on|for|at|tomorrow|today)\b", q
        )
        if (
            sched
            and not done("calendar.create_event")
            and re.search(r"\b\d{1,2}(:\d\d)?\s*(am|pm)\b", q)
        ):
            t = re.search(r"(\d{1,2})(?::(\d\d))?\s*(am|pm)", q)
            hour = int(t.group(1)) % 12 + (12 if t.group(3) == "pm" else 0)  # type: ignore[union-attr]
            start = f"{day.isoformat()}T{hour:02d}:{t.group(2) or '00'}"  # type: ignore[union-attr]
            end_h = hour + 1
            return _call(
                "calendar.create_event",
                title=sched.group(1).title(),
                start=start,
                end=f"{day.isoformat()}T{end_h:02d}:{t.group(2) or '00'}",
            )  # type: ignore[union-attr]

        want_events = re.search(r"meeting|calendar|schedule|agenda|event|busy", q) or "brief" in q
        want_tasks = (
            re.search(r"task|todo|to-do|pending|priorit|overdue", q) or "brief" in q
        ) and not add
        want_free = re.search(r"free (time|slot)|available|open slot", q)
        want_docs = re.search(r"notes?|document|doc\b|search|find .* (about|on)", q)
        if want_events and not done("calendar.list_events"):
            return _call("calendar.list_events", start_date=day.isoformat())
        if want_free and not done("calendar.find_free_slots"):
            return _call("calendar.find_free_slots", date=day.isoformat(), duration_minutes=30)
        if want_tasks and not done("tasks.list_tasks"):
            return _call("tasks.list_tasks", status="open")
        if want_docs and not done("docs.search_documents"):
            topic = re.search(r"(?:about|on|for|regarding)\s+(.+?)(?:\?|$)", q)
            return _call("docs.search_documents", query=(topic.group(1) if topic else q)[:80])
        return AgentDecision(action="final", answer=self._compose(obs, day))

    @staticmethod
    def _compose(obs: str, day: date) -> str:
        parts: list[str] = []
        for line in obs.splitlines():
            m = re.match(r"(\S+?)\((.*?)\) => (.*)", line)
            if not m:
                continue
            tool, result = m.group(1), m.group(3)
            if result.startswith("QUEUED"):
                parts.append(f"I queued this for your approval: {result.removeprefix('QUEUED: ')}")
                continue
            try:
                data = json.loads(result)
            except json.JSONDecodeError:
                parts.append(f"{tool}: {result[:160]}")
                continue
            if tool == "calendar.list_events":
                if not data:
                    parts.append(f"You have no meetings on {day.isoformat()}.")
                else:
                    items = "; ".join(f"{e['start'][11:16]} {e['title']}" for e in data)
                    parts.append(f"On {day.isoformat()} you have {len(data)} meeting(s): {items}.")
            elif tool == "calendar.find_free_slots":
                slots = ", ".join(f"{s['start'][11:16]}-{s['end'][11:16]}" for s in data) or "none"
                parts.append(f"Free slots on {day.isoformat()}: {slots}.")
            elif tool == "tasks.list_tasks":
                top = "; ".join(
                    f"{t['title']} (P{t['priority']}{', due ' + t['due'] if t['due'] else ''})"
                    for t in data[:5]
                )
                parts.append(f"You have {len(data)} open task(s). Top: {top or 'none'}.")
            elif tool == "docs.search_documents":
                parts.append(
                    "Matching notes: " + (", ".join(d["name"] for d in data) or "none found") + "."
                )
        return " ".join(parts) or "I could not find anything relevant."

    # ---------------------------------------------------------------- briefing
    def _briefing(self, text: str) -> Briefing:
        facts = json.loads(_tag(text, "facts"))
        day = date.fromisoformat(facts["date"])
        meetings, suggested = [], []
        for e in facts["events"]:
            notes = e.get("notes") or ""
            summ = re.search(r"##\s*Summary\s*\n+(.+?)(?:\n##|\Z)", notes, re.S)
            summary = (
                " ".join(summ.group(1).split()) if summ else "No notes found for this meeting."
            )
            items = (
                re.findall(r"^[-*]\s*(.+)$", notes.split("Action items", 1)[-1], re.M)
                if "Action items" in notes
                else []
            )
            mine = [re.sub(r"\(me\)\s*", "", i).strip() for i in items if "(me)" in i]
            meetings.append(MeetingSummary(
                event_id=str(e["id"]), title=e["title"], time=f"{e['start'][11:16]}-{e['end'][11:16]}",
                attendees=e.get("attendees", []), summary=summary[:300], action_items=mine,
            ))  # fmt: skip
            existing = {t["title"].lower() for t in facts["tasks"]}
            for item in mine:
                if item.lower() not in existing:
                    suggested.append(SuggestedTask(title=item, due=day + timedelta(days=2), priority=2,
                                                   reason=f"Action item from {e['title']}"))  # fmt: skip
        pri = []
        for i, t in enumerate(facts["tasks"][:5], 1):
            reason = (
                "Overdue"
                if t["overdue"]
                else ("Due on the day" if t["due_on_day"] else f"Priority {t['priority']}")
            )
            pri.append(Priority(rank=i, title=t["title"], reason=reason, task_id=t["id"]))
        risks = (
            [f"{sum(t['overdue'] for t in facts['tasks'])} overdue task(s)"]
            if any(t["overdue"] for t in facts["tasks"])
            else []
        )
        if len(facts["events"]) >= 3:
            risks.append(f"{len(facts['events'])} meetings leave little focus time")
        n = len(facts["events"])
        headline = f"{n} meeting{'s' if n != 1 else ''} and {len(facts['tasks'])} open task{'s' if len(facts['tasks']) != 1 else ''} for {day.strftime('%A')}."
        return Briefing(date=day, headline=headline, meetings=meetings, priorities=pri,
                        suggested_tasks=suggested, risks=risks)  # fmt: skip


class DemoLLM:
    def with_structured_output(self, schema: type, **_: Any) -> _Structured:
        return _Structured(schema)
