import pytest
from fastapi.testclient import TestClient

from productivity_assistant.api.app import create_app
from productivity_assistant.config import Settings
from productivity_assistant.db import make_engine, make_session_factory
from productivity_assistant.seed import seed_database, seed_notes


@pytest.fixture
def settings(tmp_path) -> Settings:
    notes = tmp_path / "notes"
    seed_notes(notes)
    s = Settings(_env_file=None, database_url=f"sqlite:///{tmp_path / 't.db'}",
                 notes_dir=str(notes), demo_mode=True)  # fmt: skip
    from productivity_assistant.db import Base

    engine = make_engine(s.database_url)
    Base.metadata.create_all(engine)
    seed_database(make_session_factory(engine))
    return s


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c
