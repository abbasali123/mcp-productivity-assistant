"""Wires settings, database, model and MCP hub into the service."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from productivity_assistant.config import Settings, configure_environment, get_settings
from productivity_assistant.db import Base, make_engine, make_session_factory
from productivity_assistant.hub import McpHub
from productivity_assistant.llm import get_llm
from productivity_assistant.service import AssistantService


@asynccontextmanager
async def open_service(
    settings: Settings | None = None, llm=None
) -> AsyncIterator[AssistantService]:
    settings = settings or get_settings()
    configure_environment(settings)
    engine = make_engine(settings.database_url)
    if settings.auto_create_tables:
        Base.metadata.create_all(engine)
    sf = make_session_factory(engine)
    async with McpHub(settings, sf) as hub:
        yield AssistantService(settings, sf, llm or get_llm(settings), hub)
