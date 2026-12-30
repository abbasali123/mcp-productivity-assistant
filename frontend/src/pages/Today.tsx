import { useState } from "react";
import { api } from "../api";
import { ProposalCard } from "../components/ProposalCard";
import type { BriefingOut, Proposal } from "../types";
import { addDays, dayLabel, iso } from "../utils";

export function Today() {
  const [day, setDay] = useState(iso(addDays(new Date(), 1)));
  const [data, setData] = useState<BriefingOut | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function generate() {
    setBusy(true);
    setError("");
    try {
      setData(await api.briefing(day));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }
  const update = (p: Proposal) =>
    setData((d) => (d ? { ...d, proposals: d.proposals.map((x) => (x.id === p.id ? p : x)) } : d));

  const b = data?.briefing;
  return (
    <div className="stack">
      <div className="row between">
        <div>
          <h1>Daily brief</h1>
          <p className="muted">Meetings summarized from your notes, a ranked priority list, and tasks worth adding.</p>
        </div>
        <div className="row">
          <input type="date" aria-label="Brief date" value={day} onChange={(e) => setDay(e.target.value)} />
          <button className="btn primary" disabled={busy} onClick={() => void generate()}>
            {busy ? "Preparing…" : data ? "Refresh brief" : "Prepare brief"}
          </button>
        </div>
      </div>
      {error && <p className="error">{error}</p>}
      {!b && !busy && (
        <div className="card empty">
          <h3>Ready when you are</h3>
          <p className="muted">Pick a day and prepare your brief. The assistant reads your calendar, tasks and notes through MCP servers.</p>
        </div>
      )}
      {b && (
        <>
          <div className="card headline">
            <h2>{dayLabel(b.date)}</h2>
            <p>{b.headline}</p>
            {b.risks.length > 0 && (
              <ul className="risks">{b.risks.map((r) => <li key={r}>{r}</li>)}</ul>
            )}
          </div>
          <div className="two">
            <section className="stack">
              <h3>Meetings</h3>
              {b.meetings.length === 0 && <p className="muted">No meetings.</p>}
              {b.meetings.map((m) => (
                <article key={m.event_id} className="card meeting">
                  <div className="row between"><strong>{m.title}</strong><span className="time">{m.time}</span></div>
                  {m.attendees.length > 0 && <small className="muted">{m.attendees.join(", ")}</small>}
                  <p>{m.summary}</p>
                  {m.action_items.length > 0 && (
                    <ul className="actions">{m.action_items.map((a) => <li key={a}>{a}</li>)}</ul>
                  )}
                </article>
              ))}
            </section>
            <section className="stack">
              <h3>Priorities</h3>
              <ol className="card priorities">
                {b.priorities.map((p) => (
                  <li key={p.rank}><strong>{p.title}</strong><span className="muted">{p.reason}</span></li>
                ))}
              </ol>
              <h3>Suggested tasks <small className="muted">(waiting for your approval)</small></h3>
              {data.proposals.length === 0 && <p className="muted">Nothing new to add.</p>}
              {data.proposals.map((p) => <ProposalCard key={p.id} proposal={p} onChange={update} />)}
            </section>
          </div>
        </>
      )}
    </div>
  );
}
