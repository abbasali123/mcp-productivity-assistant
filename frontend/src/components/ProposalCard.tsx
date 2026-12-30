import { useState } from "react";
import { api } from "../api";
import type { Proposal } from "../types";

interface Props { proposal: Proposal; onChange: (p: Proposal) => void }

export function ProposalCard({ proposal: p, onChange }: Props) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  async function decide(approve: boolean) {
    setBusy(true);
    setErr("");
    try {
      onChange(await (approve ? api.approve(p.id) : api.reject(p.id)));
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className={`proposal ${p.status}`}>
      <div>
        <span className="tool">{p.tool}</span>
        <p>{p.summary}</p>
        {p.status === "failed" && <p className="error">{p.result}</p>}
        {err && <p className="error">{err}</p>}
      </div>
      {p.status === "pending" ? (
        <div className="row">
          <button className="btn primary small" disabled={busy} onClick={() => void decide(true)}>Approve</button>
          <button className="btn small" disabled={busy} onClick={() => void decide(false)}>Reject</button>
        </div>
      ) : (
        <span className={`badge ${p.status === "approved" ? "good" : p.status === "failed" ? "bad" : "muted"}`}>{p.status}</span>
      )}
    </div>
  );
}
