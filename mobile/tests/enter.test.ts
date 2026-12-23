import { ApiError, call, setTokens } from "@/core/api";
import { enter } from "@/features/session/enter";

const mockNotes = new Map<string, string>();
jest.mock("@/core/api", () => ({ ApiError: class extends Error { status; code; constructor(mockStatus: number, mockCode: string) { super(mockCode); this.status = mockStatus; this.code = mockCode; } }, call: jest.fn(), setTokens: jest.fn(async () => {}) }));
jest.mock("@/core/store", () => ({ store: { get: async (k: string) => mockNotes.get(k) ?? null, set: async (k: string, v: string | null) => { if (v === null) mockNotes.delete(k); else mockNotes.set(k, v); } } }));
const server = call as jest.Mock;
const body = { employee_code: "E1", code: "ABC" };
const tokens = { access_token: "a", refresh_token: "r", expires_in: 900 };
const answers = (me: () => object) => server.mockImplementation(async (_: string, path: string) => (path === "/me" ? me() : tokens));

beforeEach(() => { mockNotes.clear(); mockNotes.set("me", JSON.stringify({ id: "before" })); server.mockReset(); (setTokens as jest.Mock).mockClear(); });

test("signs in and keeps the profile", async () => {
  answers(() => ({ id: "e1" }));
  expect(await enter(body)).toEqual({ me: { id: "e1" }, problem: null });
  expect(JSON.parse(mockNotes.get("me")!)).toEqual({ id: "e1" });
});
test.each([0, 500, 503])("no profile (%i) after a good code: signed in, and nobody else's profile is left", async (status) => {
  answers(() => { throw new ApiError(status, "x"); });
  expect(await enter(body)).toMatchObject({ me: null, problem: { status } });
  expect(setTokens).toHaveBeenCalledWith(tokens);
  expect(mockNotes.has("me")).toBe(false);
});
test("signed out meanwhile is a failed sign-in", async () => {
  answers(() => { throw new ApiError(401, "signed_out"); });
  await expect(enter(body)).rejects.toMatchObject({ status: 401 });
});
test("a wrong code signs nobody in", async () => {
  server.mockRejectedValue(new ApiError(401, "wrong_code"));
  await expect(enter(body)).rejects.toMatchObject({ code: "wrong_code" });
  expect(setTokens).not.toHaveBeenCalled();
});
