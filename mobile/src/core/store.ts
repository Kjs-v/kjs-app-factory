// What stays on the phone: waiting punches and the last known profile. SQLite, so it survives a crash or a flat battery.
import * as SQLite from "expo-sqlite";
import type { PunchRow, Store } from "./store.types";

let opened: Promise<SQLite.SQLiteDatabase> | null = null;

// Only add steps at the end. Never change an old one: phones in use have already done it.
const STEPS = [
  `CREATE TABLE punches (id TEXT PRIMARY KEY NOT NULL, employee_id TEXT NOT NULL, kind TEXT NOT NULL, captured_at TEXT NOT NULL, body TEXT NOT NULL,
     photo TEXT, state TEXT NOT NULL, code TEXT, tries INTEGER NOT NULL DEFAULT 0, sent_at TEXT);
   CREATE INDEX ix_punches_state ON punches (employee_id, state, captured_at);
   CREATE TABLE notes (key TEXT PRIMARY KEY NOT NULL, value TEXT NOT NULL);`,
  "ALTER TABLE punches ADD COLUMN turned TEXT;",
];

async function open(): Promise<SQLite.SQLiteDatabase> {
  const db = await SQLite.openDatabaseAsync("people.db");
  await db.execAsync("PRAGMA journal_mode = WAL; PRAGMA synchronous = FULL;");
  const row = await db.getFirstAsync<{ user_version: number }>("PRAGMA user_version");
  for (let i = row?.user_version ?? 0; i < STEPS.length; i++)
    await db.withExclusiveTransactionAsync(async (tx) => {
      await tx.execAsync(STEPS[i]!);
      await tx.execAsync(`PRAGMA user_version = ${i + 1}`);
    });
  return db;
}
const db = () => (opened ??= open().catch((e) => { opened = null; throw e; }));

export const store: Store = {
  async add(p) {
    await (await db()).runAsync("INSERT INTO punches (id, employee_id, kind, captured_at, body, photo, turned, state) VALUES (?, ?, ?, ?, ?, ?, ?, 'waiting')",
      [p.id, p.employee_id, p.kind, p.captured_at, p.body, p.photo, p.turned]);
  },
  async waiting(employeeId) {
    return (await db()).getAllAsync<PunchRow>("SELECT * FROM punches WHERE employee_id = ? AND state = 'waiting' ORDER BY captured_at LIMIT 200", [employeeId]);
  },
  async refused(employeeId) {
    return (await db()).getAllAsync<PunchRow>("SELECT * FROM punches WHERE employee_id = ? AND state = 'refused' ORDER BY captured_at LIMIT 20", [employeeId]);
  },
  async waitingOfOthers(employeeId) {
    const row = await (await db()).getFirstAsync<{ n: number }>("SELECT count(*) AS n FROM punches WHERE employee_id <> ? AND state = 'waiting'", [employeeId]);
    return row?.n ?? 0;
  },
  async mark(id, state, code) {
    await (await db()).runAsync("UPDATE punches SET state = ?, code = ?, sent_at = ? WHERE id = ?", [state, code, new Date().toISOString(), id]);
  },
  async tried(id) {
    await (await db()).runAsync("UPDATE punches SET tries = tries + 1 WHERE id = ?", [id]);
  },
  async photoGone(id) {
    await (await db()).runAsync("UPDATE punches SET photo = NULL, turned = NULL WHERE id = ?", [id]);
  },
  async photos() {
    const rows = await (await db()).getAllAsync<{ photo: string | null; turned: string | null }>("SELECT photo, turned FROM punches WHERE photo IS NOT NULL OR turned IS NOT NULL");
    return rows.flatMap((r) => [r.photo, r.turned]).filter((x) => x !== null);
  },
  async tidy(before) {
    // Answered punches stay 30 days, so they can be sent again if the server ever has to be restored
    await (await db()).runAsync("DELETE FROM punches WHERE state <> 'waiting' AND sent_at < ?", [before]);
  },
  async get(key) {
    return (await (await db()).getFirstAsync<{ value: string }>("SELECT value FROM notes WHERE key = ?", [key]))?.value ?? null;
  },
  async set(key, value) {
    if (value === null) await (await db()).runAsync("DELETE FROM notes WHERE key = ?", [key]);
    else await (await db()).runAsync("INSERT INTO notes (key, value) VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET value = excluded.value", [key, value]);
  },
};
