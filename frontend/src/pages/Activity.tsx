import { api } from "../api";
import { usePolling } from "../hooks/usePolling";

export function Activity() {
  const { data: calls } = usePolling(() => api.activity(), 5000, [], true);
  const { data: tools } = usePolling(() => api.tools(), 60000, [], false);
  return (
    <div className="stack">
      <h1>Activity</h1>
      <p className="muted">Every MCP tool call the assistant makes is logged here.</p>
      <div className="card">
        <h3>MCP servers and tools</h3>
        <div className="toolgrid">
          {(tools ?? []).map((t) => (
            <div key={t.name} className="toolcard">
              <code>{t.name}</code>
              {t.write ? <span className="badge warn">needs approval</span> : <span className="badge muted">read-only</span>}
              <small className="muted">{t.description.split("\n")[0]}</small>
            </div>
          ))}
        </div>
      </div>
      <div className="card">
        <h3>Recent tool calls</h3>
        <table className="tx">
          <thead><tr><th>Time</th><th>Tool</th><th>Source</th><th>Arguments</th><th className="num">ms</th><th /></tr></thead>
          <tbody>
            {(calls ?? []).map((c) => (
              <tr key={c.id}>
                <td className="nowrap">{new Date(c.at).toLocaleTimeString()}</td>
                <td><code>{c.tool}</code></td>
                <td><span className="badge info">{c.origin}</span></td>
                <td className="args">{JSON.stringify(c.args)}</td>
                <td className="num">{c.duration_ms}</td>
                <td>{c.ok ? "✓" : <span className="error">✗</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
