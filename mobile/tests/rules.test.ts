import { fits } from "@/core/clock";
import { pick, weeks } from "@/core/calendar";
import { check, distance } from "@/core/geo";
import { TE } from "@/core/words.te";
import { formats, indiaDay, indiaTime, inMoment, moment, moveMonth, say, type Word } from "@/core/words";
import { state } from "@/features/punch/last";

jest.mock("@/features/punch/queue", () => ({ onQueueChange: () => () => {}, tell: () => {} }));
jest.mock("expo-device", () => ({}));
jest.mock("@/core/store", () => ({ store: {} }));

const site = { lat: 26.8467, lng: 80.9462, radius_m: 100, gps_tolerance_m: 30, max_accuracy_m: 100 };
const at = (metres: number, accuracy_m: number | null = 10, fake = false) => ({ lat: site.lat + metres / 111_195, lng: site.lng, accuracy_m, fake });

test("distance", () => expect(distance(26.8467, 80.9462, 26.4499, 80.3319)).toBeGreaterThan(74_000));
test.each([
  [at(0), null], [at(99), null], [at(108), null], [at(125, 25), null], [at(140, 25), "outside_site"], [at(500, 60), "outside_site"], [at(500, 900), "weak_gps"], [at(10, 300), "weak_gps"], [at(10, null), "weak_gps"], [at(0, 5, true), "fake_location"], [null, "no_location"],
])("inside or not %#", (place, problem) => expect(check(site, place).problem).toBe(problem));

test("India time on any phone", () => {
  expect(indiaTime("2026-12-22T19:00:00Z")).toBe("00:30");
  expect(indiaDay(new Date("2026-12-22T19:00:00Z"))).toBe("2026-12-23");
  expect(moment("2026-12-22", "09:00")).toBe("2026-12-22T03:30:00.000Z");
  expect(moment("2026-12-31", "06:00", 1)).toBe("2027-01-01T00:30:00.000Z");
  expect([moveMonth("2026-12", 1), moveMonth("2026-01", -1), moveMonth("2026-03", -1)]).toEqual(["2027-01", "2025-12", "2026-02"]);
});
test("words", () => {
  expect(say("hi", "waiting_n", { n: 3 })).toContain("3");
  expect(formats("te").hours(125)).toBe("2 గం 05 ని");
});
test("every language keeps the names and numbers of a sentence", () => {
  const slots = (s: string) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1] ?? "").sort();
  const seen: Record<string, string[]> = {};
  const values = new Proxy({}, { get: (_, k) => `{${String(k)}}` });
  for (const k of Object.keys(TE) as Word[]) for (const l of ["en", "hi", "te"] as const) seen[`${k}.${l}`] = slots(say(l, k, values));
  for (const k of Object.keys(TE)) expect([k, seen[`${k}.hi`], seen[`${k}.te`]]).toEqual([k, seen[`${k}.en`], seen[`${k}.en`]]);
});
test("in or out", () => {
  const now = Date.parse("2026-12-22T12:00:00Z");
  const last = (kind: "in" | "out", v: string) => ({ employee: "e", kind, at: v });
  expect(state(undefined, null, now).inside).toBe(false);
  expect(state(undefined, last("in", "2026-12-22T04:00:00Z"), now).inside).toBe(true);
  expect(state(undefined, last("in", "2026-12-21T04:00:00Z"), now).inside).toBe(false);
  const day = { punches: [{ kind: "in", at: "2026-12-22T04:00:00Z", state: "ok" }, { kind: "out", at: "2026-12-22T09:00:00Z", state: "rejected" }] } as never;
  expect(state(day, null, now).inside).toBe(true);
  expect(state(day, last("out", "2026-12-22T11:00:00Z"), now).inside).toBe(false);
});
const min = 60_000;
test.each([
  ["normal", 10 * min, 10 * min, true],
  ["the phone slept: its uptime stood still", 480 * min, 5 * min, true],
  ["the clock was set back", -90 * min, 10 * min, false],
  ["set back a little, but the phone was awake longer", 5 * min, 60 * min, false],
  ["the phone was restarted", 60 * min, -500 * min, true],
])("clock: %s", (_, wall, up, ok) => expect(fits({ at: 1e12, up: 1000 * min }, { at: 1e12 + wall, up: 1000 * min + up })).toBe(ok));

test("calendar", () => {
  expect(weeks("2026-12")[0]).toEqual([null, "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05", "2026-12-06"]);
  expect(weeks("2028-02").flat().filter(Boolean)).toHaveLength(29);
  const one = pick(null, "2026-12-30");
  expect(one).toEqual({ start: "2026-12-30", end: "2026-12-30" });
  const two = pick(one, "2027-01-02");
  expect(two).toEqual({ start: "2026-12-30", end: "2027-01-02" });
  expect(pick(two, "2027-01-05")).toEqual({ start: "2027-01-05", end: "2027-01-05" });
  expect(pick(one, "2026-12-29")).toEqual({ start: "2026-12-29", end: "2026-12-29" });
});
test.each([
  ["09:10", "09:00", "2026-12-22T03:40:00.000Z"], ["05:00", "09:00", "2026-12-21T23:30:00.000Z"], ["00:20", "21:00", "2026-12-22T18:50:00.000Z"], ["20:55", "21:00", "2026-12-22T15:25:00.000Z"], ["00:20", "09:00", "2026-12-22T18:50:00.000Z"], ["00:30", "05:00", "2026-12-21T19:00:00.000Z"],
])("time in %s for a shift at %s", (time, shift, expected) => expect(inMoment("2026-12-22", time, shift)).toBe(expected));
