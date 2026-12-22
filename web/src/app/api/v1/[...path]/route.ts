import { NextRequest, NextResponse } from "next/server";
import type { Tokens } from "@api";
import { API, clearTokens, down, from, refuse, renew, sameSite, setTokens, tokensOf } from "@/shared/server";

const MAX_BODY = 8_000_000;

async function pass(req: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  if (!sameSite(req)) return refuse(403, "wrong_site", "Please open the page again.");
  const { path } = await params;
  if (path[0] === "auth") return refuse(404, "not_found", "Not found.");
  const url = `${API}/v1/${path.map(encodeURIComponent).join("/")}${req.nextUrl.search}`;
  const body = ["GET", "HEAD"].includes(req.method) ? undefined : await req.arrayBuffer();
  if (body && body.byteLength > MAX_BODY) return refuse(413, "too_big", "The file is too large.");
  const type = req.headers.get("content-type");
  const send = (token: string) =>
    fetch(url, { method: req.method, body, cache: "no-store", headers: { Authorization: `Bearer ${token}`, ...(type ? { "Content-Type": type } : {}), ...from(req) } });

  const { access, refresh } = tokensOf(req);
  let fresh: Tokens | null = null;
  try {
    let r = access ? await send(access) : null;
    if ((!r || r.status === 401) && refresh) {
      fresh = await renew(refresh);
      if (fresh) r = await send(fresh.access_token);
    }
    if (!r || r.status === 401) {
      const res = refuse(401, "signed_out", "Please sign in again.");
      clearTokens(res);
      return res;
    }
    const headers = new Headers({ "Cache-Control": "no-store" });
    for (const h of ["content-type", "content-disposition"]) if (r.headers.get(h)) headers.set(h, r.headers.get(h)!);
    const res = new NextResponse(r.status === 204 ? null : r.body, { status: r.status, headers });
    if (fresh) setTokens(res, fresh);
    return res;
  } catch {
    const res = down();
    if (fresh) setTokens(res, fresh); // the old one is used up: don't lose the new one
    return res;
  }
}
export { pass as DELETE, pass as GET, pass as POST, pass as PUT };
