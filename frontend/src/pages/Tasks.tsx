import { useState } from "react";
import { api } from "../api";
import { usePolling } from "../hooks/usePolling";
import { PRIORITY_LABEL, isOverdue, iso } from "../utils";

export function Tasks() {
  const { data, refresh } = usePolling(() => api.tasks("open"), 20000, [], false);
  const [title, setTitle] = useState("");
  const [priority, setPriority] = useState(3);
  const [due, setDue] = useState("");
  const [error, setError] = useState("");
  const today = iso(new Date());

  async function add(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      await api.addTask({ title: title.trim(), priority, ...(due ? { due } : {}) });
      setTitle("");
      setDue("");
      void refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }
  return (
    <div className="stack">
      <h1>Tasks</h1>
      <form className="card row addform" onSubmit={add}>
        <input aria-label="New task" placeholder="Add a task…" value={title} onChange={(e) => setTitle(e.target.value)} />
        <select aria-label="Priority" value={priority} onChange={(e) => setPriority(Number(e.target.value))}>
          {[1, 2, 3, 4].map((p) => <option key={p} value={p}>{PRIORITY_LABEL[p]}</option>)}
        </select>
        <input type="date" aria-label="Due date" value={due} onChange={(e) => setDue(e.target.value)} />
        <button className="btn primary" disabled={!title.trim()}>Add</button>
      </form>
      {error && <p className="error">{error}</p>}
      <div className="card">
        <table className="tx">
          <thead><tr><th /><th>Task</th><th>Project</th><th>Priority</th><th>Due</th></tr></thead>
          <tbody>
            {(data ?? []).map((t) => (
              <tr key={t.id}>
                <td><input type="checkbox" aria-label={`Complete ${t.title}`} onChange={async () => { await api.completeTask(t.id); void refresh(); }} /></td>
                <td>{t.title}</td>
                <td className="muted">{t.project || "—"}</td>
                <td><span className={`badge p${t.priority}`}>{PRIORITY_LABEL[t.priority]}</span></td>
                <td className={isOverdue(t.due, today) ? "overdue" : ""}>{t.due ?? "—"}{isOverdue(t.due, today) && " (overdue)"}</td>
              </tr>
            ))}
            {data && !data.length && <tr><td colSpan={5} className="muted">All caught up.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}
