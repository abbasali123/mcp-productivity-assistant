from datetime import date, datetime

import httpx
import pytest

from productivity_assistant.backends import (
    DocStore,
    GoogleCalendar,
    LocalCalendar,
    TaskStore,
    free_slots,
    parse_dt,
)
from productivity_assistant.config import Settings
from productivity_assistant.db import Base, make_engine, make_session_factory
from productivity_assistant.errors import NotFoundError, ValidationError
from productivity_assistant.seed import seed_notes


@pytest.fixture
def sf(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'b.db'}")
    Base.metadata.create_all(engine)
    return make_session_factory(engine)


def test_calendar_create_list_and_validation(sf):
    cal = LocalCalendar(sf)
    cal.create_event("A", parse_dt("2025-03-04T09:00"), parse_dt("2025-03-04T10:00"), ["x"], "", "")
    cal.create_event("B", parse_dt("2025-03-05T09:00"), parse_dt("2025-03-05T10:00"), [], "", "")
    assert [e["title"] for e in cal.list_events(date(2025, 3, 4), date(2025, 3, 4))] == ["A"]
    assert len(cal.list_events(date(2025, 3, 4), date(2025, 3, 5))) == 2
    with pytest.raises(ValidationError):
        cal.create_event(
            "bad", parse_dt("2025-03-04T10:00"), parse_dt("2025-03-04T09:00"), [], "", ""
        )
    with pytest.raises(ValidationError):
        parse_dt("tomorrow-ish")


def test_free_slots():
    events = [
        {"start": "2025-03-04T09:00", "end": "2025-03-04T10:00"},
        {"start": "2025-03-04T10:15", "end": "2025-03-04T12:00"},
    ]
    slots = free_slots(events, date(2025, 3, 4), 30)
    assert slots == [{"start": "2025-03-04T12:00", "end": "2025-03-04T17:00"}]
    assert len(free_slots(events, date(2025, 3, 4), 15)) == 2


def test_tasks_sorted_and_completed(sf):
    t = TaskStore(sf)
    t.create_task("low", None, 4, "", "")
    urgent = t.create_task("urgent", date(2025, 1, 1), 1, "", "")
    assert [x["title"] for x in t.list_tasks()] == ["urgent", "low"]
    assert t.complete_task(urgent["id"])["status"] == "done"
    assert [x["title"] for x in t.list_tasks()] == ["low"]
    assert len(t.list_tasks("all")) == 2
    with pytest.raises(NotFoundError):
        t.complete_task(99)
    with pytest.raises(ValidationError):
        t.create_task("  ", None, 3, "", "")
    with pytest.raises(ValidationError):
        t.create_task("x", None, 9, "", "")


def test_docs_search_read_and_path_safety(tmp_path):
    seed_notes(tmp_path)
    (tmp_path.parent / "secret.md").write_text("top secret")
    docs = DocStore(tmp_path)
    assert docs.search("vendor security review")[0]["name"] == "vendor-security-review-notes.md"
    assert "SOC 2" in docs.read_document("vendor-security-review-notes.md")["content"]
    for bad in ("../secret.md", "/etc/passwd", "sub/x.md", ".hidden"):
        with pytest.raises(ValidationError):
            docs.read_document(bad)
    with pytest.raises(NotFoundError):
        docs.read_document("missing.md")
    with pytest.raises(ValidationError):
        docs.search("a b")


def test_google_calendar_backend_with_mock_transport():
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append((req.method, req.url.path, req.headers["authorization"]))
        if req.method == "GET":
            return httpx.Response(200, json={"items": [{
                "id": "g1", "summary": "Sync", "start": {"dateTime": "2025-03-04T09:00:00-05:00"},
                "end": {"dateTime": "2025-03-04T09:30:00-05:00"}, "attendees": [{"email": "a@x.com"}],
            }]})  # fmt: skip
        return httpx.Response(200, json={"id": "g2", "summary": "New", "start": {"dateTime": "2025-03-04T11:00:00Z"},
                                         "end": {"dateTime": "2025-03-04T12:00:00Z"}})  # fmt: skip

    s = Settings(_env_file=None, calendar_backend="google", google_calendar_token="tok")
    cal = GoogleCalendar(s, httpx.MockTransport(handler))
    ev = cal.list_events(date(2025, 3, 4), date(2025, 3, 4))
    assert (
        ev[0]["title"] == "Sync"
        and ev[0]["start"] == "2025-03-04T09:00"
        and ev[0]["attendees"] == ["a@x.com"]
    )
    created = cal.create_event(
        "New", datetime(2025, 3, 4, 11), datetime(2025, 3, 4, 12), [], "", ""
    )
    assert created["id"] == "g2"
    assert all(h == "Bearer tok" for _, _, h in seen)
    with pytest.raises(ValidationError):
        GoogleCalendar(Settings(_env_file=None, calendar_backend="google"))
