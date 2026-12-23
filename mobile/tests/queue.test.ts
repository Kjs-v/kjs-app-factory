import { ApiError, call } from "@/core/api";
import { attach, dropCache, dropPhoto, keepPhoto } from "@/core/files";
import { store } from "@/core/store";
import type { PunchRow } from "@/core/store.types";
import { flush, savePunch, sendNow } from "@/features/punch/queue";

let mockRows: PunchRow[] = [];
let mockPerson = 1;
let mockClockRuns = true;
const mockNotes = new Map<string, string>();
jest.mock("expo-crypto", () => ({ randomUUID: () => `id-${Math.random()}` }));
jest.mock("@/core/api", () => ({ ApiError: class extends Error { status; code; constructor(mockStatus: number, mockCode: string) { super(mockCode); this.status = mockStatus; this.code = mockCode; } }, call: jest.fn(), signedInAs: () => mockPerson }));
jest.mock("@/core/clock", () => ({ jumped: async () => false, reading: async () => ({ at: 0, up: 0 }), runs: async () => mockClockRuns }));
jest.mock("@/core/files", () => ({ keepPhoto: jest.fn(async (_: string, id: string) => `${id}.jpg`), dropPhoto: jest.fn(), dropCache: jest.fn(), sweep: jest.fn(), attach: jest.fn(async () => true) }));
jest.mock("@/core/store", () => {
  const change = (id: string, v: object) => { mockRows = mockRows.map((r) => (r.id === id ? { ...r, ...v } : r)); };
  return { store: {
    add: jest.fn(async (p: object) => { mockRows.push({ ...p, state: "waiting", code: null, tries: 0, sent_at: null } as PunchRow); }),
    waiting: async (e: string) => mockRows.filter((r) => r.employee_id === e && r.state === "waiting"),
    refused: async (e: string) => mockRows.filter((r) => r.employee_id === e && r.state === "refused"),
    mark: async (id: string, state: string, code: string | null) => change(id, { state, code }),
    tried: async (id: string) => change(id, { tries: (mockRows.find((r) => r.id === id)?.tries ?? 0) + 1 }),
    photoGone: async (id: string) => change(id, { photo: null, turned: null }),
    get: async (k: string) => mockNotes.get(k) ?? null, set: async (k: string, v: string | null) => { if (v === null) mockNotes.delete(k); else mockNotes.set(k, v); },
  } };
});
const server = call as jest.Mock;
const place = { lat: 26.8, lng: 80.9, accuracy_m: 10, fake: false };
const save = (employeeId = "e1", kind: "in" | "out" = "in") => savePunch({ employeeId, kind, at: new Date(), place, photo: "cache/x.jpg" });
const stored = { result: "stored", code: null, distance_m: 5, punch: { at: "2026-12-22T04:00:00Z", state: "ok" } };
const no = (code: string) => ({ result: "refused", code, distance_m: 900, punch: null });
const states = () => mockRows.map((r) => r.state);

beforeEach(() => { mockRows = []; mockNotes.clear(); server.mockReset(); (dropPhoto as jest.Mock).mockClear(); });

test("a sent punch is marked and its photo is deleted", async () => {
  server.mockResolvedValue(stored);
  expect((await sendNow(await save(), "e1")).state).toBe("sent");
  expect(states()).toEqual(["sent"]);
  expect(dropPhoto).toHaveBeenCalledTimes(1);
});
test("both photos of a punch are kept, sent and deleted together", async () => {
  server.mockImplementation(async (...a: unknown[]) => { await (a[2] as () => Promise<FormData>)(); return stored; });
  const id = await savePunch({ employeeId: "e1", kind: "in", at: new Date(), place, photo: "cache/x.jpg", turned: "cache/y.jpg" });
  expect(keepPhoto).toHaveBeenLastCalledWith("cache/y.jpg", `${id}-turned`);
  await sendNow(id, "e1");
  expect((attach as jest.Mock).mock.calls.slice(-2).map((c) => c[1])).toEqual(["selfie", "turned"]);
  expect((dropPhoto as jest.Mock).mock.calls.map((c) => c[0])).toEqual([`${id}.jpg`, `${id}-turned.jpg`]);
});
test("a full phone leaves no photos behind", async () => {
  (keepPhoto as jest.Mock).mockResolvedValueOnce("a.jpg").mockRejectedValueOnce(new Error("full"));
  await expect(savePunch({ employeeId: "e1", kind: "in", at: new Date(), place, photo: "cache/x.jpg", turned: "cache/y.jpg" })).rejects.toThrow("full");
  expect((dropPhoto as jest.Mock).mock.calls.map((c) => c[0])).toEqual([expect.stringMatching(/^id-[\d.]+\.jpg$/), expect.stringMatching(/-turned\.jpg$/)]);
  expect(dropCache).toHaveBeenLastCalledWith("cache/x.jpg", "cache/y.jpg");
  expect(mockRows).toEqual([]);
});
test("without network everything stays, photo included, and goes later in order", async () => {
  server.mockRejectedValue(new ApiError(0, "offline"));
  expect((await sendNow(await save(), "e1")).state).toBe("waiting");
  await save("e1", "out");
  await flush("e1");
  expect(states()).toEqual(["waiting", "waiting"]);
  expect(dropPhoto).not.toHaveBeenCalled();
  server.mockReset().mockResolvedValue(stored);
  await flush("e1");
  expect(states()).toEqual(["sent", "sent"]);
});
test.each([500, 503, 429, 409, 401])("answer %i keeps the punch", async (status) => {
  server.mockRejectedValue(new ApiError(status, "x"));
  await sendNow(await save(), "e1");
  expect(states()).toEqual(["waiting"]);
});
test("a broken punch doesn't hold back the next one, and is given up after five more tries", async () => {
  await save();
  await save("e1", "out");
  server.mockImplementation(async (...a: unknown[]) => { void a; if (server.mock.calls.length % 2 === 1 || states()[1] === "sent") throw new ApiError(422, "invalid_input"); return stored; });
  await flush("e1");
  expect(states()).toEqual(["waiting", "sent"]);
  for (let i = 0; i < 6; i++) await flush("e1");
  expect(states()).toEqual(["refused", "sent"]);
});
test("refused at once: the punch screen tells it. Refused later: the home screen has to", async () => {
  server.mockResolvedValue(no("outside_site"));
  expect(await sendNow(await save(), "e1")).toEqual({ state: "refused", code: "outside_site", distance: 900 });
  expect(states()).toEqual(["seen"]);
  await save();
  mockNotes.set("last_punch", JSON.stringify({ at: mockRows[1]!.captured_at }));
  await flush("e1");
  expect(states()).toEqual(["seen", "refused"]);
  expect(mockNotes.has("last_punch")).toBe(false);
});
test("two callers share one run, so nothing is sent twice", async () => {
  server.mockResolvedValue(stored);
  await save();
  await Promise.all([flush("e1"), flush("e1"), flush("e1")]);
  expect(server).toHaveBeenCalledTimes(1);
});
/** The first answers are lost. Returns what the phone said about "offline" each time. */
function lose(count: number, answer: object): boolean[] {
  const sent: boolean[] = [];
  server.mockImplementation(async (...a: unknown[]) => {
    const form = (await (a[2] as () => Promise<FormData>)()) as unknown as { _parts?: [string, string][]; get?: (k: string) => string };
    sent.push(JSON.parse(form.get ? form.get("data") : form._parts!.find(([k]) => k === "data")![1]).offline);
    if (sent.length <= count) throw new ApiError(0, "offline");
    return answer;
  });
  return sent;
}
test("a lost refusal is asked for again while the screen waits, and shown", async () => {
  const sent = lose(1, no("outside_site"));
  expect(await sendNow(await save(), "e1")).toEqual({ state: "refused", code: "outside_site", distance: 900 });
  expect(sent).toEqual([false, false]);
  expect(states()).toEqual(["seen"]);
});
test("after the screen said saved, the punch goes as offline", async () => {
  const sent = lose(2, stored);
  expect((await sendNow(await save(), "e1")).state).toBe("waiting");
  await flush("e1");
  expect(sent).toEqual([false, false, true]);
  expect(states()).toEqual(["sent"]);
});
test("a punch made without network is offline from the first try", async () => {
  const sent = lose(1, stored);
  await sendNow(await savePunch({ employeeId: "e1", kind: "in", at: new Date(), place, photo: null, offline: true }), "e1");
  expect(sent).toEqual([true, true]);
});
test("only a punch that waited is sent as offline", async () => {
  const sent = lose(1, stored);
  await save();
  await flush("e1");
  await flush("e1");
  expect(sent).toEqual([false, true]);
});
test("another person's punches are never sent with this sign-in", async () => {
  server.mockResolvedValue(stored);
  await save("e2");
  await flush("e1");
  expect(server).not.toHaveBeenCalled();
});
test("when another person signs in, the run stops and nothing goes out under their name", async () => {
  await save();
  await save("e1", "out");
  server.mockImplementation(async () => { mockPerson = 2; throw new ApiError(401, "signed_out"); });
  const first = flush("e1");
  const second = flush("e2");
  await Promise.all([first, second]);
  expect(server).toHaveBeenCalledTimes(1);
  expect(states()).toEqual(["waiting", "waiting"]);
});
test("a clock that was changed is told to the server", async () => {
  mockClockRuns = false;
  server.mockResolvedValue(stored);
  await sendNow(await save(), "e1");
  const form = (await server.mock.calls[0][2]()) as unknown as { _parts?: [string, string][]; get?: (k: string) => string };
  const data = JSON.parse(form.get ? form.get("data") : form._parts!.find(([k]) => k === "data")![1]);
  expect(data).toMatchObject({ clock_changed: true, employee_id: "e1" });
  expect(data.clock).toBeUndefined();
  mockClockRuns = true;
});
test("a full phone: the error is told and no photo is left behind", async () => {
  (store.add as jest.Mock).mockRejectedValueOnce(new Error("disk full"));
  await expect(save()).rejects.toThrow("disk full");
  expect(dropPhoto).toHaveBeenCalledTimes(1);
  expect(keepPhoto).toHaveBeenCalled();
});
