import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { ProposalCard } from "../components/ProposalCard";
import type { ChatOut, Proposal } from "../types";

const SUGGESTIONS = [
  "What meetings do I have tomorrow and what are my pending tasks?",
  "Find my notes about vendor security",
  "When am I free tomorrow?",
  "Add a task: send the budget deck tomorrow",
];
type Turn = { q: string; a?: ChatOut; error?: string };

export function Assistant() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    end.current?.scrollIntoView?.({ block: "end" });
  }, [turns]);

  async function ask(q: string) {
    if (q.trim().length < 2 || busy) return;
    setBusy(true);
    setText("");
    setTurns((t) => [...t, { q }]);
    const patch = (f: (x: Turn) => Turn) => setTurns((t) => t.map((x, i) => (i === t.length - 1 ? f(x) : x)));
    try {
      const a = await api.chat(q);
      patch((x) => ({ ...x, a }));
    } catch (e) {
      patch((x) => ({ ...x, error: e instanceof Error ? e.message : String(e) }));
    } finally {
      setBusy(false);
    }
  }
  const updateProposal = (ti: number, p: Proposal) =>
    setTurns((t) => t.map((x, i) => (i === ti && x.a ? { ...x, a: { ...x.a, proposals: x.a.proposals.map((y) => (y.id === p.id ? p : y)) } } : x)));

  return (
    <div className="stack chat">
      <h1>Assistant</h1>
      <p className="muted">Reads run immediately. Anything that changes your data is queued for your approval first.</p>
      <div className="thread">
        {!turns.length && (
          <div className="suggestions">
            {SUGGESTIONS.map((s) => <button key={s} className="chip" onClick={() => void ask(s)}>{s}</button>)}
          </div>
        )}
        {turns.map((t, i) => (
          <div key={i} className="turn">
            <div className="bubble user">{t.q}</div>
            <div className="bubble bot">
              {t.error ? <span className="error">{t.error}</span> : t.a ? (
                <>
                  {t.a.steps.length > 0 && (
                    <div className="trace" aria-label="Tool calls">
                      {t.a.steps.map((s, j) => (
                        <span key={j} className={`step ${s.ok ? "ok" : "err"}`}>{s.ok ? "✓" : "✗"} {s.tool}</span>
                      ))}
                    </div>
                  )}
                  <p>{t.a.answer}</p>
                  {t.a.proposals.map((p) => <ProposalCard key={p.id} proposal={p} onChange={(np) => updateProposal(i, np)} />)}
                </>
              ) : <span className="muted">Working…</span>}
            </div>
          </div>
        ))}
        <div ref={end} />
      </div>
      <form className="composer" onSubmit={(e) => { e.preventDefault(); void ask(text); }}>
        <input aria-label="Message" value={text} placeholder="Ask about your meetings, tasks or notes…" onChange={(e) => setText(e.target.value)} />
        <button className="btn primary" disabled={busy || text.trim().length < 2}>Send</button>
      </form>
    </div>
  );
}
