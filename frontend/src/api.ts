import type { AppConfig, BriefingOut, CalEvent, ChatOut, Proposal, Task, ToolCall, ToolDesc } from "./types";

const KEY = "assistant.apiKey";
export const getApiKey = (): string => localStorage.getItem(KEY) ?? "";
export const setApiKey = (v: string): void => {
  if (v) localStorage.setItem(KEY, v);
  else localStorage.removeItem(KEY);
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  const key = getApiKey();
  if (key) headers["X-API-Key"] = key;
  const res = await fetch(`/api${path}`, { ...init, headers: { ...headers, ...init.headers } });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch { /* keep statusText */ }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}
const post = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export const api = {
  config: () => request<AppConfig>("/config"),
  tools: () => request<ToolDesc[]>("/tools"),
  chat: (message: string) => post<ChatOut>("/chat", { message }),
  briefing: (date: string) => post<BriefingOut>("/briefing", { date }),
  proposals: () => request<Proposal[]>("/proposals"),
  approve: (id: number) => post<Proposal>(`/proposals/${id}/approve`),
  reject: (id: number) => post<Proposal>(`/proposals/${id}/reject`),
  tasks: (status = "open") => request<Task[]>(`/tasks?status=${status}`),
  addTask: (t: { title: string; priority: number; due?: string }) => post<Task>("/tasks", t),
  completeTask: (id: number) => post<Task>(`/tasks/${id}/complete`),
  events: (start: string, end: string) => request<CalEvent[]>(`/events?start=${start}&end=${end}`),
  activity: () => request<ToolCall[]>("/activity?limit=60"),
};
