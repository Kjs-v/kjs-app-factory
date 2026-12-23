// Words and formats in one place. All times are shown in India time.
const ZONE = "Asia/Kolkata";
const f = (o: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat("en-IN", { timeZone: ZONE, ...o });
const TIME = f({ hour: "2-digit", minute: "2-digit", hour12: false });
const DAY = f({ day: "numeric", month: "short", weekday: "short" });
const FULL = f({ day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });

export const time = (v?: string | null) => (v ? TIME.format(new Date(v)) : "–");
export const when = (v: string) => FULL.format(new Date(v));
export const day = (v: string) => DAY.format(new Date(`${v}T12:00:00+05:30`));
export const hours = (m: number) => `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, "0")}m`;
export const today = () => new Intl.DateTimeFormat("en-CA", { timeZone: ZONE }).format(new Date());
export const monthName = (m: string) => new Intl.DateTimeFormat("en-IN", { timeZone: ZONE, month: "long", year: "numeric" }).format(new Date(`${m.slice(0, 7)}-15T12:00:00Z`));
export const shiftMonth = (m: string, by: number) => {
  const [y = 2026, n = 1] = m.split("-").map(Number);
  return new Date(Date.UTC(y, n - 1 + by, 15)).toISOString().slice(0, 7);
};
/** India date and time from form fields to one exact moment. */
export const moment = (date: string, clock: string) => `${date}T${clock}:00+05:30`;

export type Tone = "in" | "wait" | "stop" | "calm" | "plain";
export const STATUS: Record<string, [string, Tone]> = {
  not_in: ["Not in yet", "plain"], working: ["Working", "in"], inside: ["In now", "in"], present: ["Present", "in"], half_day: ["Half day", "calm"],
  absent: ["Absent", "stop"], holiday: ["Holiday", "calm"], weekly_off: ["Weekly off", "calm"], punch_missing: ["Punch missing", "wait"],
  needs_review: ["Needs review", "wait"], pending: ["Waiting", "wait"], approved: ["Approved", "in"], rejected: ["Rejected", "stop"], cancelled: ["Cancelled", "plain"],
  on_leave: ["On leave", "calm"], half_leave: ["Half day leave", "calm"],
  none: ["No face photo", "plain"], active: ["Active", "in"], invited: ["Not signed in yet", "calm"], left: ["Left", "plain"],
  waiting: ["Waiting", "wait"], accepted: ["Accepted", "in"], ok: ["OK", "in"], ready: ["Ready", "in"], running: ["Being made", "calm"], failed: ["Failed", "stop"], expired: ["Expired", "plain"],
};
export const FLAG: Record<string, string> = {
  outside_site: "Outside the site", weak_gps: "Weak GPS", no_location: "No location", fake_location: "Fake location app", no_site: "No work site that day",
  no_selfie: "No selfie", selfie_needed: "No selfie", bad_photo: "Unreadable photo", face_mismatch: "Face doesn't match", face_no_face: "No face in the selfie", face_too_small: "Face too small in the selfie",
  face_many_faces: "More than one face", face_not_enrolled: "No face photo on file", face_unapproved: "Face photo not approved yet", face_unavailable: "Face check was not working", photo_lost: "Selfie could not be saved",
  clock_wrong: "Phone clock is wrong", clock_changed: "Phone clock was changed", offline: "Made without network", very_late: "Sent more than 7 days later", refused_before: "Refused at first, but the phone did not get the answer",
  turn_needed: "Second selfie missing or unclear", not_turned: "Head was not turned", locked_month: "Month was locked", inside: "In now", by_supervisor: "Punched by supervisor", corrected: "Corrected", worked_on_holiday: "Worked on a holiday",
  worked_on_weekly_off: "Worked on a weekly off", punch_rejected: "Punch rejected",
  unpaid_leave: "Unpaid", leave_not_counted: "Leave day was not taken from the balance", punched_on_leave: "Came to work on a leave day",
};
export const label = (key: string) => FLAG[key] ?? STATUS[key]?.[0] ?? key.replaceAll("_", " ");
