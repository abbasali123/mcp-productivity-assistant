import json
from functools import lru_cache

from sqlalchemy.orm import Session, sessionmaker

from productivity_assistant.config import Settings, get_settings
from productivity_assistant.db import Base, make_engine, make_session_factory


@lru_cache
def settings() -> Settings:
    return get_settings()


@lru_cache
def session_factory() -> sessionmaker[Session]:
    engine = make_engine(settings().database_url)
    Base.metadata.create_all(engine)  # idempotent; servers may start before the API
    return make_session_factory(engine)


def dump(value) -> str:
    return json.dumps(value, default=str)
