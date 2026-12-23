// Was the phone's clock changed? The time since the phone was started can't be set by hand, but it stands still
// while the phone sleeps. So the clock may run ahead of it, and never behind. This finds many changes, not all:
// a punch without network therefore always goes to the supervisor.
import * as Device from "expo-device";
import { store } from "./store";

export type Reading = { at: number; up: number | null };
const SLACK = 60_000;

export async function reading(): Promise<Reading> {
  const up = await Device.getUptimeAsync().catch(() => null);
  return { at: Date.now(), up };
}
export function fits(before: Reading, now: Reading): boolean {
  if (now.at < before.at - SLACK) return false; // the clock went back
  if (before.up === null || now.up === null || now.up < before.up) return true; // started again: can't know
  return now.at - before.at >= now.up - before.up - SLACK;
}
export async function runs(before: Reading | undefined): Promise<boolean> {
  return before ? fits(before, await reading()) : true;
}
/** Remembers a moment when the server confirmed that this phone's clock is right. */
export async function confirm(serverTime: string) {
  const now = await reading();
  await store.set("clock", Math.abs(Date.parse(serverTime) - now.at) < 2 * SLACK ? JSON.stringify(now) : null);
}
export async function jumped(): Promise<boolean> {
  const last = await store.get("clock").catch(() => null);
  return last ? !(await runs(JSON.parse(last) as Reading)) : false;
}
