export type PunchState = "waiting" | "sent" | "refused" | "seen"; // refused = the person does not know yet
export type PunchRow = {
  id: string; employee_id: string; kind: "in" | "out"; captured_at: string; body: string; photo: string | null; turned: string | null;
  state: PunchState; code: string | null; tries: number; sent_at: string | null;
};
export type NewPunch = Pick<PunchRow, "id" | "employee_id" | "kind" | "captured_at" | "body" | "photo" | "turned">;
export interface Store {
  add(p: NewPunch): Promise<void>;
  waiting(employeeId: string): Promise<PunchRow[]>;
  /** Refused later, in the background. The home screen shows them until the person has seen them. */
  refused(employeeId: string): Promise<PunchRow[]>;
  waitingOfOthers(employeeId: string): Promise<number>;
  mark(id: string, state: PunchState, code: string | null): Promise<void>;
  tried(id: string): Promise<void>;
  photoGone(id: string): Promise<void>;
  /** The names of all photos that a punch still has. */
  photos(): Promise<string[]>;
  tidy(before: string): Promise<void>;
  get(key: string): Promise<string | null>;
  set(key: string, value: string | null): Promise<void>;
}
