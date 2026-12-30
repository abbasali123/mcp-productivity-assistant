export const iso = (d: Date): string =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const addDays = (d: Date, n: number): Date => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
export const dayLabel = (isoDay: string): string => {
  const [y, m, d] = isoDay.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("en-US", { weekday: "long", month: "short", day: "numeric" });
};
export const hhmm = (s: string): string => s.slice(11, 16);
export const PRIORITY_LABEL: Record<number, string> = { 1: "Urgent", 2: "High", 3: "Normal", 4: "Low" };
export const isOverdue = (due: string | null, today: string): boolean => !!due && due < today;

export type Route = { name: "today" | "assistant" | "tasks" | "calendar" | "activity" };
export function parseRoute(hash: string): Route {
  const n = hash.replace(/^#\/?/, "");
  return { name: (["assistant", "tasks", "calendar", "activity"].includes(n) ? n : "today") as Route["name"] };
}
