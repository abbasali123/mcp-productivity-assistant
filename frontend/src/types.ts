export interface Task { id: number; title: string; notes: string; due: string | null; priority: number; status: string; project: string }
export interface CalEvent { id: string; title: string; start: string; end: string; attendees: string[]; location: string; description: string }
export interface Proposal { id: number; tool: string; args: Record<string, unknown>; summary: string; origin: string; status: string; result: string | null; created_at: string }
export interface MeetingSummary { event_id: string; title: string; time: string; attendees: string[]; summary: string; action_items: string[] }
export interface Priority { rank: number; title: string; reason: string; task_id: number | null }
export interface Briefing { date: string; headline: string; meetings: MeetingSummary[]; priorities: Priority[]; suggested_tasks: unknown[]; risks: string[] }
export interface BriefingOut { briefing: Briefing; proposals: Proposal[] }
export interface ToolStep { tool: string; args: Record<string, unknown>; ok: boolean; result: string }
export interface ChatOut { answer: string; steps: ToolStep[]; proposals: Proposal[] }
export interface ToolCall { id: number; at: string; tool: string; args: Record<string, unknown>; ok: boolean; duration_ms: number; preview: string; origin: string }
export interface ToolDesc { name: string; server: string; description: string; write: boolean }
export interface AppConfig { calendar_backend: string; auth_required: boolean; today: string }
