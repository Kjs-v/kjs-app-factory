import Constants from "expo-constants";
import type { Tokens } from "@api";
import { secret } from "./secret";

function address(): string {
  const set = process.env.EXPO_PUBLIC_API_URL;
  if (set) return set.replace(/\/$/, "");
  if (!__DEV__) throw new Error("EXPO_PUBLIC_API_URL is missing in this build");
  // Expo runs on the developer's computer, and so does the API
  const host = Constants.expoConfig?.hostUri?.split(":")[0] ?? "localhost";
  return `http://${host}:8000`;
}
export const API = address();

/** status 0 = the server was not reached. */
export class ApiError extends Error {
  constructor(public status: number, public code: string, message = code) {
    super(message);
  }
}
export const isOffline = (e: unknown) => e instanceof ApiError && (e.status === 0 || e.status >= 500);

let tokens: Tokens | null = null;
let person = 0; // changes with every sign-in and sign-out, not with a renewal
/** Work started for one person must stop when another one signs in on the same phone. */
export const signedInAs = () => person;
let signedOut: () => void = () => {};
export const onSignedOut = (f: () => void) => { signedOut = f; };

export async function loadTokens(): Promise<boolean> {
  const saved = await secret.get("tokens").catch(() => null);
  tokens = saved ? (JSON.parse(saved) as Tokens) : null;
  return tokens !== null;
}
export async function setTokens(t: Tokens | null, renewed = false) {
  if (!renewed) person++;
  tokens = t;
  if (t) await secret.set("tokens", JSON.stringify(t));
  else await secret.remove("tokens");
}

async function raw(method: string, path: string, body: unknown, token: string | null, seconds: number): Promise<Response> {
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), seconds * 1000);
  const form = body instanceof FormData;
  try {
    return await fetch(`${API}/v1${path}`, {
      method, signal: stop.signal, body: form ? body : body === undefined ? undefined : JSON.stringify(body),
      headers: { ...(body !== undefined && !form ? { "Content-Type": "application/json" } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    });
  } catch {
    throw new ApiError(0, "offline");
  } finally {
    clearTimeout(timer);
  }
}

let renewing: Promise<void> | null = null;
/** One renewal at a time, however many requests need it. */
function renew(used: string): Promise<void> {
  if (tokens && tokens.access_token !== used) return Promise.resolve();
  renewing ??= (async () => {
    const [refresh, who] = [tokens?.refresh_token, person];
    if (!refresh) throw new ApiError(401, "signed_out");
    const r = await raw("POST", "/auth/refresh", { refresh_token: refresh }, null, 20);
    const fresh = r.ok ? ((await r.json()) as Tokens) : null;
    if (who !== person) throw new ApiError(401, "signed_out"); // somebody else signed in meanwhile
    if (fresh) return setTokens(fresh, true);
    if (r.status === 401) {
      await setTokens(null); // the waiting punches stay on the phone
      signedOut();
      throw new ApiError(401, "signed_out");
    }
    throw new ApiError(r.status >= 500 ? r.status : 503, "server_error");
  })().finally(() => { renewing = null; });
  return renewing;
}

export async function call<T = void>(method: string, path: string, body?: unknown | (() => Promise<FormData>), seconds = 20): Promise<T> {
  // A form can be read only once, so a retry has to build it again
  const make = async () => (typeof body === "function" ? (body as () => Promise<FormData>)() : body);
  const open = path.startsWith("/auth/") && path !== "/auth/logout";
  const used = open ? null : (tokens?.access_token ?? null);
  const who = person;
  if (!open && !used) throw new ApiError(401, "signed_out");
  let r = await raw(method, path, await make(), used, seconds);
  if (r.status === 401 && used) {
    if (who === person) await renew(used);
    if (who !== person) throw new ApiError(401, "signed_out");
    r = await raw(method, path, await make(), tokens?.access_token ?? null, seconds);
  }
  if (r.status === 204) return undefined as T;
  const data = await r.json().catch(() => null);
  if (r.ok && data !== null) return data as T;
  throw new ApiError(r.ok ? 502 : r.status, data?.code ?? "server_error", data?.message);
}

/** Can the server be reached right now? Asked only when a punch would otherwise be refused on the phone. */
export async function reachable(): Promise<boolean> {
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), 5000);
  try {
    return (await fetch(`${API}/health/live`, { signal: stop.signal })).status < 500;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

/** A private picture as a data address. An <Image> can't send our token by itself on every platform. */
export async function callBytes(path: string): Promise<string> {
  const used = tokens?.access_token ?? null;
  let r = await raw("GET", path, undefined, used, 30);
  if (r.status === 401 && used) {
    await renew(used);
    r = await raw("GET", path, undefined, tokens?.access_token ?? null, 30);
  }
  if (!r.ok) throw new ApiError(r.status, "not_found");
  const bytes = new Uint8Array(await r.arrayBuffer());
  let binary = "";
  for (let i = 0; i < bytes.length; i += 8192) binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
  return `data:image/jpeg;base64,${btoa(binary)}`;
}
