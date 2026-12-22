import type { LeaveRequest } from "@api";
import { day } from "@/shared/words";

export const count = (n: number) => `${n} ${Math.abs(n) === 1 || Math.abs(n) === 0.5 ? "day" : "days"}`;
export const HALF: Record<string, string> = { first: "First half of the day", second: "Second half of the day" };
export const dates = (r: Pick<LeaveRequest, "start_day" | "end_day">) => (r.start_day === r.end_day ? day(r.start_day) : `${day(r.start_day)} to ${day(r.end_day)}`);
export const STATE: Record<string, [string, "wait" | "in" | "stop" | "plain"]> = {
  manager: ["Waits for the supervisor", "wait"], hr: ["Waits for HR", "wait"], approved: ["Approved", "in"], rejected: ["Rejected", "stop"], cancelled: ["Taken back", "plain"],
};
const STEP: Record<string, string> = { manager: "Supervisor", hr: "HR", cancel: "Taking back" };
export const steps = (r: LeaveRequest) => r.steps.map((s) => `${STEP[s.step]}: ${s.decision}${s.by ? ` by ${s.by}` : ""}${s.note ? ` (${s.note})` : ""}`);
/** What HR said about days above the balance. */
export const paidText = (r: LeaveRequest) => (r.paid_days == null ? "" : r.extra_as === "advance" ? "Partly in advance" : r.paid_days < r.days && r.paid ? `${count(r.days - r.paid_days)} unpaid` : "");
