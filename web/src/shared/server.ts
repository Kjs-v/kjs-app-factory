import "server-only";
import { NextRequest, NextResponse } from "next/server";
import type { Tokens } from "@api";

// The browser never sees a token: they stay in cookies that page scripts can't read.
export const API = process.env.API_URL ?? "http://127.0.0.1:8000";
const SECURE = process.env.NODE_ENV === "production" && process.env.INSECURE_COOKIES !== "1";
const ACCESS = "kjs_access";
const REFRESH = "kjs_refresh";

export function setTokens(res: NextResponse, t: Tokens) {
  const base = { httpOnly: true, secure: SECURE, sameSite: "strict", path: "/" } as const;
  res.cookies.set(ACCESS, t.access_token, { ...base, maxAge: t.expires_in - 30 });
  res.cookies.set(REFRESH, t.refresh_token, { ...base, maxAge: 30 * 86400 });
}
export function clearTokens(res: NextResponse) {
  res.cookies.delete(ACCESS);
  res.cookies.delete(REFRESH);
}
export const tokensOf = (req: NextRequest) => ({ access: req.cookies.get(ACCESS)?.value, refresh: req.cookies.get(REFRESH)?.value });

/** Another website must not be able to act with our cookies. */
export function sameSite(req: NextRequest): boolean {
  if (req.method === "GET" || req.method === "HEAD") return true;
  const origin = req.headers.get("origin");
  if (!origin) return false;
  try {
    return new URL(origin).host === (req.headers.get("x-forwarded-host") ?? req.headers.get("host"));
  } catch {
    return false;
  }
}

export const refuse = (status: number, code: string, message: string) => NextResponse.json({ code, message }, { status });
export const down = () => refuse(503, "server_down", "The server can't be reached. Please try again in a minute.");

/** The address nginx wrote. Passed on unchanged, so the API counts the same number of proxies for web and phone. */
export function from(req: NextRequest): Record<string, string> {
  const chain = req.headers.get("x-forwarded-for");
  return chain ? { "X-Forwarded-For": chain } : {};
}

export async function renew(refresh: string): Promise<Tokens | null> {
  const r = await fetch(`${API}/v1/auth/refresh`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ refresh_token: refresh }), cache: "no-store",
  });
  if (r.status >= 500) throw new Error("server down"); // not the same as signed out
  return r.ok ? ((await r.json()) as Tokens) : null;
}
