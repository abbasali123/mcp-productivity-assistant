"""Capture README screenshots of the React app.

    export DEMO_MODE=true DATABASE_URL=sqlite:////tmp/assistant-shots.db NOTES_DIR=/tmp/assistant-notes
    assistant seed
    assistant serve &                      # API on :8000
    (cd frontend && npm run dev &)         # UI on :5173
    python scripts/capture_screenshots.py [http://localhost:5173]

Playwright is deliberately not a project dependency: install it somewhere else.
"""

from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5173"
OUT = Path(__file__).resolve().parent.parent / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)
QUESTIONS = [
    "What meetings do I have tomorrow and what are my pending tasks?",
    "Find my notes about vendor security",
    "Add a task: send the budget deck tomorrow",
]


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=2)

        def go(route: str) -> None:
            page.evaluate(f"location.hash = '#/{route}'")

        def shot(name: str, full: bool = True) -> None:
            page.wait_for_timeout(600)
            page.screenshot(path=str(OUT / f"{name}.png"), full_page=full)
            print("saved", name)

        page.goto(f"{BASE}/#/")
        page.get_by_role("button", name="Prepare brief").click()
        page.wait_for_selector(".meeting")
        shot("01-daily-brief")

        go("assistant")
        for i, q in enumerate(QUESTIONS, 1):
            page.get_by_label("Message").fill(q)
            page.get_by_role("button", name="Send", exact=True).click()
            page.wait_for_function(
                "n => document.querySelectorAll('.bubble.bot').length >= n && !document.body.innerText.includes('Working')",
                arg=i,
            )
        shot("02-assistant")

        go("tasks")
        page.wait_for_selector("table.tx tbody tr")
        shot("03-tasks")

        go("calendar")
        page.wait_for_selector(".event")
        shot("04-calendar")

        go("activity")
        page.wait_for_selector(".toolcard")
        page.wait_for_selector("table.tx tbody tr")
        shot("05-activity")
        browser.close()


if __name__ == "__main__":
    main()
