import { NextResponse } from "next/server";
import { authorizeUrl, newState, newVerifier, OAUTH } from "@/lib/oauth/providers";

export async function GET(req: Request) {
  const u = new URL(req.url); const p = u.searchParams.get("platform") ?? "";
  if (!OAUTH[p]) return NextResponse.json({ error: "unknown platform" }, { status: 400 });
  const state = newState(), verifier = newVerifier();
  const res = NextResponse.redirect(authorizeUrl(p, `${u.origin}/api/oauth/callback`, state, verifier));
  const o = { httpOnly: true, secure: true, sameSite: "lax" as const, path: "/api/oauth", maxAge: 600 }; // CSRF: stateはCookieと突合
  res.cookies.set("oauth_state", `${p}.${state}`, o); res.cookies.set("oauth_verifier", verifier, o);
  return res;
}
