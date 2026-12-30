"""CLI: `assistant serve | seed | brief [DATE] | ask QUESTION | check`."""

from __future__ import annotations

import argparse
import asyncio
from datetime import date, timedelta

from productivity_assistant.config import get_settings


async def _ask(message: str) -> None:
    from productivity_assistant.factory import open_service

    async with open_service() as svc:
        out = await svc.chat(message)
        for st in out.steps:
            print(f"  [{'ok' if st.ok else 'err'}] {st.tool}")
        print(out.answer)
        for p in out.proposals:
            print(
                f"  proposal #{p.id}: {p.summary} (approve in the UI or `assistant approve {p.id}`)"
            )


async def _brief(day: date) -> None:
    from productivity_assistant.factory import open_service

    async with open_service() as svc:
        out = await svc.briefing(day)
        b = out.briefing
        print(f"# {b.date}: {b.headline}\n")
        for m in b.meetings:
            print(f"- {m.time} {m.title}: {m.summary}")
        print("\nPriorities:")
        for p in b.priorities:
            print(f"  {p.rank}. {p.title} ({p.reason})")
        for r in b.risks:
            print(f"  ! {r}")
        for p in out.proposals:
            print(f"  proposal #{p.id}: {p.summary}")


async def _approve(pid: int) -> None:
    from productivity_assistant.factory import open_service

    async with open_service() as svc:
        print((await svc.decide(pid, True)).result)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="assistant", description="MCP productivity assistant")
    sub = p.add_subparsers(dest="cmd", required=True)
    sv = sub.add_parser("serve")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8000)
    sd = sub.add_parser("seed", help="load sample calendar, tasks and notes")
    sd.add_argument("--force", action="store_true")
    b = sub.add_parser("brief", help="daily brief (default: tomorrow)")
    b.add_argument("date", nargs="?")
    sub.add_parser("ask").add_argument("question")
    sub.add_parser("approve").add_argument("proposal_id", type=int)
    sub.add_parser("check")
    args = p.parse_args(argv)

    if args.cmd == "serve":
        import uvicorn

        uvicorn.run(
            "productivity_assistant.api.app:app_factory",
            factory=True,
            host=args.host,
            port=args.port,
        )
    elif args.cmd == "check":
        s = get_settings()
        print(
            f"model: {s.llm_provider}:{s.llm_model}  demo: {s.demo_mode}  calendar: {s.calendar_backend}"
        )
        missing = s.missing_credentials()
        print("missing: " + ", ".join(missing) if missing else "configuration OK")
        return 1 if missing else 0
    elif args.cmd == "seed":
        from productivity_assistant.db import Base, make_engine, make_session_factory
        from productivity_assistant.seed import seed_database, seed_notes

        s = get_settings()
        engine = make_engine(s.database_url)
        Base.metadata.create_all(engine)
        seed_notes(s.notes_dir)
        print(
            "seeded"
            if seed_database(make_session_factory(engine), force=args.force)
            else "already has data (use --force)"
        )
    elif args.cmd == "ask":
        asyncio.run(_ask(args.question))
    elif args.cmd == "brief":
        asyncio.run(
            _brief(date.fromisoformat(args.date) if args.date else date.today() + timedelta(days=1))
        )
    elif args.cmd == "approve":
        asyncio.run(_approve(args.proposal_id))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
