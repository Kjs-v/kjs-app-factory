// Only for looking at the app in a browser while developing. Real phones use store.ts.
import type { PunchRow, Store } from "./store.types";

const KEY = "preview.punches";
const all = (): PunchRow[] => JSON.parse(localStorage.getItem(KEY) ?? "[]") as PunchRow[];
const save = (rows: PunchRow[]) => localStorage.setItem(KEY, JSON.stringify(rows));
const change = (id: string, v: Partial<PunchRow>) => save(all().map((r) => (r.id === id ? { ...r, ...v } : r)));

export const store: Store = {
  add: async (p) => save([...all(), { ...p, state: "waiting", code: null, tries: 0, sent_at: null }]),
  waiting: async (e) => all().filter((r) => r.employee_id === e && r.state === "waiting"),
  refused: async (e) => all().filter((r) => r.employee_id === e && r.state === "refused"),
  waitingOfOthers: async (e) => all().filter((r) => r.employee_id !== e && r.state === "waiting").length,
  mark: async (id, state, code) => change(id, { state, code, sent_at: new Date().toISOString() }),
  tried: async (id) => change(id, { tries: (all().find((r) => r.id === id)?.tries ?? 0) + 1 }),
  photoGone: async (id) => change(id, { photo: null, turned: null }),
  photos: async () => all().flatMap((r) => [r.photo, r.turned]).filter((x) => x !== null),
  tidy: async (before) => save(all().filter((r) => r.state === "waiting" || (r.sent_at ?? "") >= before)),
  get: async (k) => localStorage.getItem(`preview.${k}`),
  set: async (k, v) => (v === null ? localStorage.removeItem(`preview.${k}`) : localStorage.setItem(`preview.${k}`, v)),
};
