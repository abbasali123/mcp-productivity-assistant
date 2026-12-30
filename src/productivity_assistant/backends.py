"""The real logic behind the MCP servers: calendar (local or Google), tasks and documents."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from productivity_assistant.config import Settings
from productivity_assistant.db import EventRow, TaskRow, utcnow
from productivity_assistant.errors import NotFoundError, ValidationError


def _event_dict(e: EventRow) -> dict:
    return {
        "id": str(e.id), "title": e.title, "start": e.start.isoformat(timespec="minutes"),
        "end": e.end.isoformat(timespec="minutes"), "attendees": e.attendees or [],
        "location": e.location, "description": e.description,
    }  # fmt: skip


def parse_dt(value: str) -> datetime:
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        raise ValidationError(
            f"Invalid datetime '{value}'; use ISO format like 2025-03-04T09:30"
        ) from None
    return dt.replace(tzinfo=None)


def parse_day(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValidationError(f"Invalid date '{value}'; use YYYY-MM-DD") from None


# ---------------------------------------------------------------- calendar
class LocalCalendar:
    def __init__(self, sf: sessionmaker[Session]) -> None:
        self._sf = sf

    def list_events(self, start: date, end: date) -> list[dict]:
        lo, hi = datetime.combine(start, time.min), datetime.combine(end, time.max)
        with self._sf() as s:
            rows = s.scalars(
                select(EventRow)
                .where(EventRow.start >= lo, EventRow.start <= hi)
                .order_by(EventRow.start)
            )
            return [_event_dict(r) for r in rows]

    def create_event(self, title: str, start: datetime, end: datetime, attendees: list[str],
                     location: str, description: str) -> dict:  # fmt: skip
        if end <= start:
            raise ValidationError("Event end must be after its start.")
        with self._sf() as s:
            row = EventRow(title=title, start=start, end=end, attendees=attendees,
                           location=location, description=description)  # fmt: skip
            s.add(row)
            s.commit()
            return _event_dict(row)


class GoogleCalendar:
    """Google Calendar REST API (events.list / events.insert) with an OAuth access token.

    Times are treated as the calendar's local time (offsets are dropped), matching the local backend.
    """

    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None) -> None:
        if not settings.google_calendar_token:
            raise ValidationError("GOOGLE_CALENDAR_TOKEN is required when CALENDAR_BACKEND=google.")
        self._cid = settings.google_calendar_id
        self._client = httpx.Client(
            base_url=settings.google_calendar_api_url.rstrip("/"),
            headers={
                "Authorization": f"Bearer {settings.google_calendar_token.get_secret_value()}"
            },
            timeout=20,
            transport=transport,
        )

    @staticmethod
    def _to_dict(item: dict) -> dict:
        def when(x: dict) -> str:
            raw = x.get("dateTime") or (x.get("date", "") + "T00:00")
            return parse_dt(raw).isoformat(timespec="minutes")

        return {
            "id": item.get("id", ""), "title": item.get("summary", "(no title)"),
            "start": when(item.get("start", {})), "end": when(item.get("end", {})),
            "attendees": [a.get("email", "") for a in item.get("attendees", [])],
            "location": item.get("location", ""), "description": item.get("description", ""),
        }  # fmt: skip

    def list_events(self, start: date, end: date) -> list[dict]:
        r = self._client.get(
            f"/calendars/{self._cid}/events",
            params={
                "timeMin": datetime.combine(start, time.min, tzinfo=UTC).isoformat(),
                "timeMax": datetime.combine(end + timedelta(days=1), time.min, tzinfo=UTC).isoformat(),
                "singleEvents": "true", "orderBy": "startTime", "maxResults": 100,
            },
        )  # fmt: skip
        if r.status_code >= 400:
            raise ValidationError(f"Google Calendar returned HTTP {r.status_code}.")
        return [self._to_dict(i) for i in r.json().get("items", [])]

    def create_event(self, title: str, start: datetime, end: datetime, attendees: list[str],
                     location: str, description: str) -> dict:  # fmt: skip
        if end <= start:
            raise ValidationError("Event end must be after its start.")
        body = {
            "summary": title, "location": location, "description": description,
            "start": {"dateTime": start.isoformat()}, "end": {"dateTime": end.isoformat()},
            "attendees": [{"email": a} for a in attendees],
        }  # fmt: skip
        r = self._client.post(f"/calendars/{self._cid}/events", json=body)
        if r.status_code >= 400:
            raise ValidationError(f"Google Calendar returned HTTP {r.status_code}.")
        return self._to_dict(r.json())


def free_slots(
    events: list[dict], day: date, minutes: int, start_h: int = 9, end_h: int = 17
) -> list[dict]:
    """Gaps of at least `minutes` inside working hours, given that day's events."""
    cursor = datetime.combine(day, time(start_h))
    close = datetime.combine(day, time(end_h))
    busy = sorted((parse_dt(e["start"]), parse_dt(e["end"])) for e in events)
    out = []
    for s, e in busy:
        if s - cursor >= timedelta(minutes=minutes):
            out.append(
                {
                    "start": cursor.isoformat(timespec="minutes"),
                    "end": s.isoformat(timespec="minutes"),
                }
            )
        cursor = max(cursor, e)
    if close - cursor >= timedelta(minutes=minutes):
        out.append(
            {
                "start": cursor.isoformat(timespec="minutes"),
                "end": close.isoformat(timespec="minutes"),
            }
        )
    return out


def make_calendar(settings: Settings, sf: sessionmaker[Session]):
    return GoogleCalendar(settings) if settings.calendar_backend == "google" else LocalCalendar(sf)


# ---------------------------------------------------------------- tasks
def _task_dict(t: TaskRow) -> dict:
    return {
        "id": t.id, "title": t.title, "notes": t.notes, "due": t.due.isoformat() if t.due else None,
        "priority": t.priority, "status": t.status, "project": t.project,
    }  # fmt: skip


class TaskStore:
    def __init__(self, sf: sessionmaker[Session]) -> None:
        self._sf = sf

    def list_tasks(self, status: str = "open", due_before: date | None = None) -> list[dict]:
        if status not in ("open", "done", "all"):
            raise ValidationError("status must be open, done or all")
        with self._sf() as s:
            stmt = select(TaskRow)
            if status != "all":
                stmt = stmt.where(TaskRow.status == status)
            if due_before:
                stmt = stmt.where(TaskRow.due.is_not(None), TaskRow.due <= due_before)
            rows = s.scalars(
                stmt.order_by(TaskRow.priority, TaskRow.due.is_(None), TaskRow.due, TaskRow.id)
            )
            return [_task_dict(r) for r in rows]

    def create_task(
        self, title: str, due: date | None, priority: int, notes: str, project: str
    ) -> dict:
        if not title.strip():
            raise ValidationError("Task title is required.")
        if priority not in (1, 2, 3, 4):
            raise ValidationError("priority must be 1 (urgent) to 4 (low)")
        with self._sf() as s:
            row = TaskRow(
                title=title.strip()[:300], due=due, priority=priority, notes=notes, project=project
            )
            s.add(row)
            s.commit()
            return _task_dict(row)

    def complete_task(self, task_id: int) -> dict:
        with self._sf() as s:
            row = s.get(TaskRow, task_id)
            if row is None:
                raise NotFoundError(f"Task {task_id} not found.")
            row.status, row.completed_at = "done", utcnow()
            s.commit()
            return _task_dict(row)


# ---------------------------------------------------------------- documents
class DocStore:
    """Read-only access to a folder of .md/.txt notes. Documents are addressed by file name only."""

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root).resolve()

    def _files(self) -> list[Path]:
        if not self._root.is_dir():
            return []
        return sorted(
            p for p in self._root.iterdir() if p.is_file() and p.suffix in (".md", ".txt")
        )

    def list_documents(self) -> list[dict]:
        return [{"name": p.name, "size": p.stat().st_size} for p in self._files()]

    def read_document(self, name: str, max_chars: int = 12000) -> dict:
        if "/" in name or "\\" in name or name.startswith("."):
            raise ValidationError("Use a document name from list_documents, not a path.")
        path = (self._root / name).resolve()
        if path.parent != self._root or not path.is_file() or path.suffix not in (".md", ".txt"):
            raise NotFoundError(f"Document '{name}' not found.")
        text = path.read_text(encoding="utf-8", errors="replace")
        return {"name": name, "content": text[:max_chars], "truncated": len(text) > max_chars}

    def search(self, query: str, limit: int = 5) -> list[dict]:
        tokens = {t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) > 2}
        if not tokens:
            raise ValidationError("Search query is empty.")
        scored = []
        for p in self._files():
            text = p.read_text(encoding="utf-8", errors="replace")
            words = re.findall(r"[a-z0-9]+", text.lower())
            title = set(re.findall(r"[a-z0-9]+", p.stem.lower()))
            score = sum(words.count(t) for t in tokens) + 5 * len(tokens & title)
            if score:
                idx = min((text.lower().find(t) for t in tokens if t in text.lower()), default=0)
                snippet = " ".join(text[max(0, idx - 60) : idx + 200].split())
                scored.append({"name": p.name, "score": score, "snippet": snippet})
        return sorted(scored, key=lambda d: -d["score"])[:limit]
