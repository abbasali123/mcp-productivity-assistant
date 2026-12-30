"""FastAPI app. Everything is under /api (nginx / Vite proxy)."""

from __future__ import annotations

import hmac
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import date, timedelta

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from productivity_assistant import __version__
from productivity_assistant.config import Settings, get_settings
from productivity_assistant.errors import (
    AssistantError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from productivity_assistant.factory import open_service
from productivity_assistant.schemas import (
    BriefingIn,
    BriefingOut,
    ChatIn,
    ChatOut,
    ProposalOut,
    TaskIn,
    ToolCallOut,
    ToolDescription,
)
from productivity_assistant.service import AssistantService


def create_app(settings: Settings | None = None, llm=None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            app.state.service = await stack.enter_async_context(open_service(settings, llm))
            yield

    app = FastAPI(title="MCP Productivity Assistant", version=__version__, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
        allow_methods=["GET", "POST"],
        allow_headers=["X-API-Key", "Content-Type"],
    )

    @app.exception_handler(AssistantError)
    async def _err(_: Request, exc: AssistantError) -> JSONResponse:
        code = {NotFoundError: 404, ConflictError: 409, ValidationError: 422}.get(type(exc), 400)
        return JSONResponse({"detail": str(exc)}, status_code=code)

    def svc(request: Request) -> AssistantService:
        return request.app.state.service

    def auth(x_api_key: str | None = Header(default=None)) -> None:
        if settings.api_key is None:
            return
        if not x_api_key or not hmac.compare_digest(x_api_key, settings.api_key.get_secret_value()):
            raise HTTPException(401, "Invalid or missing API key")

    @app.get("/health")
    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__}

    api = APIRouter(prefix="/api", dependencies=[Depends(auth)])

    @api.get("/config")
    def config() -> dict:
        return {"calendar_backend": settings.calendar_backend, "auth_required": settings.api_key is not None,
                "today": date.today().isoformat()}  # fmt: skip

    @api.get("/tools", response_model=list[ToolDescription])
    def tools(s: AssistantService = Depends(svc)):
        return s.tools()

    @api.post("/chat", response_model=ChatOut)
    async def chat(body: ChatIn, s: AssistantService = Depends(svc)):
        return await s.chat(body.message)

    @api.post("/briefing", response_model=BriefingOut)
    async def briefing(body: BriefingIn, s: AssistantService = Depends(svc)):
        return await s.briefing(body.date)

    @api.get("/proposals", response_model=list[ProposalOut])
    def proposals(status: str | None = "pending", s: AssistantService = Depends(svc)):
        return s.list_proposals(status or None)

    @api.post("/proposals/{pid}/approve", response_model=ProposalOut)
    async def approve(pid: int, s: AssistantService = Depends(svc)):
        return await s.decide(pid, True)

    @api.post("/proposals/{pid}/reject", response_model=ProposalOut)
    async def reject(pid: int, s: AssistantService = Depends(svc)):
        return await s.decide(pid, False)

    @api.get("/tasks")
    async def tasks(status: str = "open", s: AssistantService = Depends(svc)):
        return await s.tasks(status)

    @api.post("/tasks", status_code=201)
    async def create_task(body: TaskIn, s: AssistantService = Depends(svc)):
        return await s.create_task(body)

    @api.post("/tasks/{task_id}/complete")
    async def complete_task(task_id: int, s: AssistantService = Depends(svc)):
        return await s.complete_task(task_id)

    @api.get("/events")
    async def events(
        start: date | None = None, end: date | None = None, s: AssistantService = Depends(svc)
    ):
        start = start or date.today()
        return await s.events(start, end or start + timedelta(days=1))

    @api.get("/activity", response_model=list[ToolCallOut])
    def activity(limit: int = Query(100, ge=1, le=500), s: AssistantService = Depends(svc)):
        return s.tool_calls(limit)

    app.include_router(api)
    return app


def app_factory() -> FastAPI:
    return create_app()
