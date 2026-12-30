from datetime import date, timedelta

from fastapi.testclient import TestClient

from productivity_assistant.api.app import create_app
from productivity_assistant.config import Settings


def test_health_and_config(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/api/config").json()["calendar_backend"] == "local"


def test_task_crud_via_mcp(client):
    t = client.post(
        "/api/tasks", json={"title": "Water plants", "priority": 2, "due": "2030-01-01"}
    )
    assert t.status_code == 201 and t.json()["title"] == "Water plants"
    assert client.post(f"/api/tasks/{t.json()['id']}/complete").json()["status"] == "done"
    assert "Water plants" not in [x["title"] for x in client.get("/api/tasks").json()]
    assert "Water plants" in [
        x["title"] for x in client.get("/api/tasks", params={"status": "done"}).json()
    ]
    assert client.post("/api/tasks/9999/complete").status_code == 404
    assert client.post("/api/tasks", json={"title": "x", "priority": 7}).status_code == 422


def test_events(client):
    today = date.today()
    evs = client.get(
        "/api/events",
        params={"start": today.isoformat(), "end": (today + timedelta(days=1)).isoformat()},
    ).json()
    assert len(evs) == 6 and evs[0]["title"] == "Daily Standup"


def test_validation(client):
    assert client.post("/api/chat", json={"message": "x"}).status_code == 422
    assert client.post("/api/briefing", json={"date": "not-a-date"}).status_code == 422
    assert client.get("/api/events", params={"start": "bad"}).status_code == 422


def test_api_key(settings):
    s = Settings(**{**settings.model_dump(), "api_key": "k"})
    with TestClient(create_app(s)) as c:
        assert c.get("/health").status_code == 200
        assert c.get("/api/tools").status_code == 401
        assert c.get("/api/tools", headers={"X-API-Key": "k"}).status_code == 200
