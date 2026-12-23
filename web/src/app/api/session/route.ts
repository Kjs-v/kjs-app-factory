import { NextRequest, NextResponse } from "next/server";
import type { Tokens } from "@api";
import { API, clearTokens, down, from, refuse, renew, sameSite, setTokens, tokensOf } from "@/shared/server";

// Sign in: {employee_code} asks for a code, {employee_code, code} uses it.
export async function POST(req: NextRequest) {
  if (!sameSite(req)) return refuse(403, "wrong_site", "Please open the page again.");
  const { employee_code, code } = (await req.json().catch(() => ({}))) as Record<string, string>;
  try {
    const r = await fetch(`${API}/v1/auth/${code ? "verify" : "start"}`, {
      method: "POST", headers: { "Content-Type": "application/json", ...from(req) }, cache: "no-store",
      body: JSON.stringify(code ? { employee_code, code } : { employee_code }),
    });
    const body = await r.json();
    if (!r.ok || !code) return NextResponse.json(body, { status: r.status });
    const res = NextResponse.json({ ok: true });
    setTokens(res, body as Tokens);
    return res;
  } catch {
    return down();
  }
}

export async function DELETE(req: NextRequest) {
  if (!sameSite(req)) return refuse(403, "wrong_site", "Please open the page again.");
  const { access, refresh } = tokensOf(req);
  const end = async (token: string) => (await fetch(`${API}/v1/auth/logout`, { method: "POST", headers: { Authorization: `Bearer ${token}` } })).ok;
  try {
    // The short token may have run out. Then the long one is used once more, so the session really ends on the server
    if (!(access && (await end(access))) && refresh) {
      const fresh = await renew(refresh);
      if (fresh) await end(fresh.access_token);
    }
  } catch {
    // The server is away: at least this browser forgets the session
  }
  const res = NextResponse.json({ ok: true });
  clearTokens(res);
  return res;
}
