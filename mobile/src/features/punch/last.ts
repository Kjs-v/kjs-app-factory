import { useEffect, useState } from "react";
import type { DayDetail } from "@api";
import { store } from "@/core/store";
import { onQueueChange, tell } from "./queue";

export type Last = { employee: string; kind: "in" | "out"; at: string };
export async function setLast(l: Last) {
  await store.set("last_punch", JSON.stringify(l));
  tell(); // the home screen is still open behind this one
}

/** The last punch this phone knows about. Without network it decides what the big button offers. */
export function useLast(employee: string): Last | null {
  const [last, set] = useState<Last | null>(null);
  useEffect(() => {
    const read = () => void store.get("last_punch").then((v) => set(v ? (JSON.parse(v) as Last) : null), () => {});
    read();
    return onQueueChange(read);
  }, []);
  return last?.employee === employee ? last : null;
}
/** In or out? The newest punch that counts decides; a punch older than 16 hours doesn't. */
export function state(day: DayDetail | undefined, last: Last | null, now = Date.now()): { inside: boolean; at: string | null } {
  const known = (day?.punches ?? []).filter((p) => p.state !== "rejected").map((p) => ({ kind: p.kind, at: p.at }));
  if (last && now - Date.parse(last.at) < 16 * 3600_000) known.push(last);
  known.sort((a, b) => Date.parse(a.at) - Date.parse(b.at));
  const newest = known.at(-1);
  return { inside: newest?.kind === "in", at: newest?.at ?? null };
}
