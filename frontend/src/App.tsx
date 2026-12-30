import { useCallback, useEffect, useState } from "react";
import { api, getApiKey, setApiKey } from "./api";
import { usePolling } from "./hooks/usePolling";
import { Activity } from "./pages/Activity";
import { Assistant } from "./pages/Assistant";
import { Calendar } from "./pages/Calendar";
import { Tasks } from "./pages/Tasks";
import { Today } from "./pages/Today";
import type { AppConfig } from "./types";
import { parseRoute } from "./utils";

const NAV: [string, string, string][] = [
  ["today", "#/", "Daily brief"],
  ["assistant", "#/assistant", "Assistant"],
  ["tasks", "#/tasks", "Tasks"],
  ["calendar", "#/calendar", "Calendar"],
  ["activity", "#/activity", "Activity"],
];

export default function App() {
  const [route, setRoute] = useState(() => parseRoute(window.location.hash));
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [needsKey, setNeedsKey] = useState(false);
  const [key, setKey] = useState(getApiKey());

  useEffect(() => {
    const on = () => setRoute(parseRoute(window.location.hash));
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const load = useCallback(() => {
    api.config().then((c) => { setConfig(c); setNeedsKey(false); }).catch((e: { status?: number }) => setNeedsKey(e.status === 401));
  }, []);
  useEffect(load, [load]);
  const { data: pending } = usePolling(() => api.proposals(), 8000, [needsKey], !needsKey);

  return (
    <div className="shell">
      <aside className="sidebar">
        <a className="brand" href="#/"><span className="logo">✦</span> Productivity</a>
        <nav aria-label="Main">
          {NAV.map(([name, href, label]) => (
            <a key={name} href={href} className={route.name === name ? "nav active" : "nav"}>
              {label}
              {name === "activity" && !!pending?.length && <span className="count" title="Pending approvals">{pending.length}</span>}
            </a>
          ))}
        </nav>
        <details className="settings">
          <summary>Settings</summary>
          <label htmlFor="apikey">API key</label>
          <input id="apikey" type="password" value={key} placeholder={config?.auth_required ? "required" : "optional"} onChange={(e) => setKey(e.target.value)} />
          <button className="btn small" onClick={() => { setApiKey(key); load(); }}>Save</button>
          {config && <p className="muted small">Calendar: {config.calendar_backend}</p>}
        </details>
      </aside>
      <main className="main" key={route.name}>
        {needsKey ? <p className="error">This server requires an API key. Enter it under Settings.</p> : (
          route.name === "assistant" ? <Assistant /> :
          route.name === "tasks" ? <Tasks /> :
          route.name === "calendar" ? <Calendar /> :
          route.name === "activity" ? <Activity /> : <Today />
        )}
      </main>
    </div>
  );
}
