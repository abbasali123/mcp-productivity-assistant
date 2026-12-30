import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { ProposalCard } from "./components/ProposalCard";
import { addDays, isOverdue, iso, parseRoute } from "./utils";

const proposal = (o = {}) => ({
  id: 7, tool: "tasks.create_task", args: {}, summary: 'Create task "Send deck"', origin: "chat",
  status: "pending", result: null, created_at: "2025-01-01T00:00:00Z", ...o,
});
const briefing = {
  briefing: {
    date: "2025-03-05", headline: "2 meetings and 3 open tasks for Wednesday.",
    meetings: [{ event_id: "1", title: "Q1 Planning", time: "10:00-11:30", attendees: ["Priya"], summary: "Priorities agreed.", action_items: ["Send estimate"] }],
    priorities: [{ rank: 1, title: "Submit expense report", reason: "Overdue", task_id: 1 }],
    suggested_tasks: [], risks: ["1 overdue task(s)"],
  },
  proposals: [proposal()],
};

describe("utils", () => {
  it("handles dates and routes", () => {
    expect(iso(new Date(2025, 0, 5))).toBe("2025-01-05");
    expect(iso(addDays(new Date(2025, 0, 31), 1))).toBe("2025-02-01");
    expect(isOverdue("2025-01-01", "2025-01-02")).toBe(true);
    expect(isOverdue(null, "2025-01-02")).toBe(false);
    expect(parseRoute("#/tasks").name).toBe("tasks");
    expect(parseRoute("#/zzz").name).toBe("today");
  });
});

describe("ProposalCard", () => {
  afterEach(() => vi.unstubAllGlobals());
  it("approves through the API and reports the new status", async () => {
    const fetchMock = vi.fn(async (_url: string) => new Response(JSON.stringify(proposal({ status: "approved" })), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const onChange = vi.fn();
    render(<ProposalCard proposal={proposal()} onChange={onChange} />);
    await userEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect(String(fetchMock.mock.calls[0][0])).toBe("/api/proposals/7/approve");
    expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ status: "approved" }));
  });
  it("shows only a status badge once decided", () => {
    render(<ProposalCard proposal={proposal({ status: "rejected" })} onChange={vi.fn()} />);
    expect(screen.queryByRole("button", { name: "Approve" })).toBeNull();
    expect(screen.getByText("rejected")).toBeInTheDocument();
  });
});

describe("App", () => {
  beforeEach(() => {
    window.location.hash = "";
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      let body: unknown = {};
      if (url.includes("/config")) body = { calendar_backend: "local", auth_required: false, today: "2025-03-04" };
      else if (url.includes("/briefing")) {
        expect(JSON.parse(String(init?.body)).date).toMatch(/^\d{4}-\d{2}-\d{2}$/);
        body = briefing;
      } else if (url.includes("/proposals")) body = [proposal()];
      return new Response(JSON.stringify(body), { status: 200 });
    }));
  });
  afterEach(() => vi.unstubAllGlobals());

  it("prepares a brief and shows meetings, priorities and proposals", async () => {
    render(<App />);
    expect(screen.getByText("Ready when you are")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Prepare brief" }));
    expect(await screen.findByText("Q1 Planning")).toBeInTheDocument();
    expect(screen.getByText("Submit expense report")).toBeInTheDocument();
    expect(screen.getByText('Create task "Send deck"')).toBeInTheDocument();
    expect(await screen.findByTitle("Pending approvals")).toHaveTextContent("1");
  });
});
