// The only owner of waiting punches. A punch is saved here first; only then the app says that it worked.
import { randomUUID } from "expo-crypto";
import type { PunchAnswer } from "@api";
import { ApiError, call, signedInAs } from "@/core/api";
import { jumped, reading, runs } from "@/core/clock";
import { attach, dropCache, dropPhoto, keepPhoto, sweep } from "@/core/files";
import type { Place } from "@/core/geo";
import { store } from "@/core/store";
import type { PunchRow } from "@/core/store.types";

export type NewPunch = { employeeId: string; kind: "in" | "out"; at: Date; place: Place | null; photo: string | null; turned?: string | null; offline?: boolean };
export type Result = { state: "sent"; answer: PunchAnswer } | { state: "refused"; code: string; distance: number | null } | { state: "waiting" };

const listeners = new Set<() => void>();
export const onQueueChange = (f: () => void) => { listeners.add(f); return () => { listeners.delete(f); }; };
export const tell = () => listeners.forEach((f) => f());

export async function savePunch(p: NewPunch): Promise<string> {
  const id = randomUUID();
  const names = { photo: p.photo ? `${id}.jpg` : null, turned: p.turned ? `${id}-turned.jpg` : null };
  try {
    const photo = p.photo ? await keepPhoto(p.photo, id) : null;
    const turned = p.turned ? await keepPhoto(p.turned, `${id}-turned`) : null;
    const body = JSON.stringify({
      client_event_id: id, offline: p.offline ?? false, employee_id: p.employeeId, clock_changed: await jumped(), clock: await reading(), kind: p.kind, captured_at: p.at.toISOString(), lat: p.place?.lat ?? null, lng: p.place?.lng ?? null,
      accuracy_m: p.place?.accuracy_m ?? null, fake_location: p.place?.fake ?? false,
    });
    await store.add({ id, employee_id: p.employeeId, kind: p.kind, captured_at: p.at.toISOString(), body, photo, turned });
  } catch (e) {
    // Also a half-written file, when the phone is full
    for (const f of [names.photo, names.turned]) if (f) dropPhoto(f);
    throw e;
  } finally {
    dropCache(p.photo, p.turned);
  }
  tell();
  return id;
}

// Punches whose screen still waits for the answer: nobody was told "saved" yet
const onScreen = new Set<string>();

async function send(row: PunchRow): Promise<Result> {
  const build = async () => {
    const form = new FormData();
    // Tried before, and the screen said "saved": the person was told that a supervisor decides, so it must stay that way
    const { clock, ...body } = JSON.parse(row.body);
    form.append("data", JSON.stringify({ ...body, offline: body.offline || (row.tries > 0 && !onScreen.has(row.id)), clock_changed: body.clock_changed || !(await runs(clock)), sent_at: new Date().toISOString() }));
    if (row.photo) await attach(form, "selfie", row.photo);
    if (row.turned) await attach(form, "turned", row.turned);
    return form;
  };
  await store.tried(row.id);
  const answer = await call<PunchAnswer>("POST", "/punches", build, 45);
  // The answer first, then the photo: a crash in between only leaves a small file
  const refused = answer.result === "refused";
  await store.mark(row.id, refused ? "refused" : "sent", answer.code ?? null);
  if (refused && ((await store.get("last_punch")) ?? "").includes(row.captured_at)) await store.set("last_punch", null); // it didn't happen
  for (const f of [row.photo, row.turned]) if (f) dropPhoto(f);
  if (row.photo || row.turned) await store.photoGone(row.id);
  return refused ? { state: "refused", code: answer.code ?? "refused", distance: answer.distance_m ?? null } : { state: "sent", answer };
}

let running: { who: string; job: Promise<Map<string, Result>> } | null = null;
/** Sends everything that waits, oldest first, one at a time. Everybody who calls this shares the same run. */
export async function flush(employeeId: string): Promise<Map<string, Result>> {
  while (running && running.who !== employeeId) await running.job.catch(() => {}); // another person's run ends first
  if (running) return running.job;
  const session = signedInAs();
  const job = (async () => {
    const results = new Map<string, Result>();
    for (const row of await store.waiting(employeeId)) {
      if (signedInAs() !== session) break; // another person signed in on this phone
      try {
        results.set(row.id, await send(row));
        tell();
      } catch (e) {
        // A broken row must not hold back the ones behind it. No network or signed out: stop and try later
        if (e instanceof ApiError && [400, 413, 422].includes(e.status)) {
          if (row.tries >= 5) await store.mark(row.id, "refused", "broken"); // stays on the phone, and the person is told
          continue;
        }
        break;
      }
    }
    return results;
  })().finally(() => { running = null; });
  running = { who: employeeId, job };
  return job;
}

/** Sends one new punch and waits for the answer. If another run was busy, it goes once more. */
export async function sendNow(id: string, employeeId: string): Promise<Result> {
  onScreen.add(id);
  try {
    let r = (await flush(employeeId)).get(id);
    if (!r && (await store.waiting(employeeId)).some((x) => x.id === id)) r = (await flush(employeeId)).get(id);
    if (r?.state === "refused") await seen(id); // the punch screen tells it right away
    return r ?? { state: "waiting" };
  } finally {
    onScreen.delete(id);
  }
}

export const refusedLater = (employeeId: string) => store.refused(employeeId);
export async function seen(id: string, code: string | null = null) {
  await store.mark(id, "seen", code);
  tell();
}

export const waitingCount = async (employeeId: string) => (await store.waiting(employeeId)).length;
export async function tidy() {
  await store.tidy(new Date(Date.now() - 30 * 86400_000).toISOString());
  sweep(new Set(await store.photos()));
}
