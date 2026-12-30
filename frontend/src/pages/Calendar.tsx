import { api } from "../api";
import { usePolling } from "../hooks/usePolling";
import type { CalEvent } from "../types";
import { addDays, dayLabel, hhmm, iso } from "../utils";

export function Calendar() {
  const start = new Date();
  const days = [0, 1, 2].map((n) => iso(addDays(start, n)));
  const { data } = usePolling(() => api.events(days[0], days[2]), 30000, [], false);
  const byDay = (d: string): CalEvent[] => (data ?? []).filter((e) => e.start.startsWith(d));
  return (
    <div className="stack">
      <h1>Calendar</h1>
      <div className="days">
        {days.map((d) => (
          <section key={d} className="card day">
            <h3>{dayLabel(d)}</h3>
            {byDay(d).map((e) => (
              <div key={e.id} className="event">
                <span className="time">{hhmm(e.start)}–{hhmm(e.end)}</span>
                <div><strong>{e.title}</strong><small className="muted">{[e.location, e.attendees.join(", ")].filter(Boolean).join(" · ")}</small></div>
              </div>
            ))}
            {data && !byDay(d).length && <p className="muted">Nothing scheduled.</p>}
          </section>
        ))}
      </div>
    </div>
  );
}
