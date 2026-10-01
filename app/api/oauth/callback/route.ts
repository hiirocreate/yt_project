import { NextResponse } from "next/server";
import { getDb } from "@/lib/db";
import { encrypt } from "@/lib/security/crypto";
import { exchange } from "@/lib/oauth/providers";

export async function GET(req: Request) {
  const u = new URL(req.url); const jar = req.headers.get("cookie") ?? "";
  const get = (k: string) => jar.split("; ").find((c) => c.startsWith(`${k}=`))?.slice(k.length + 1);
  const [platform, state] = (get("oauth_state") ?? "").split(".");
  const back = (q: string) => NextResponse.redirect(`${u.origin}/accounts?${q}`);
  if (!platform || !state || state !== u.searchParams.get("state")) return back("error=state");
  const code = u.searchParams.get("code"); if (!code) return back("error=denied");
  try {
    const t = await exchange(platform, code, `${u.origin}/api/oauth/callback`, get("oauth_verifier"));
    await getDb().insert("social_accounts", { platform, display_name: `${platform} アカウント`, post_mode: "review", post_times: [], status: "connected", api_audit_status: "unaudited",
      access_token_enc: encrypt(t.access), refresh_token_enc: t.refresh ? encrypt(t.refresh) : null, token_expires_at: t.expiresAt ?? null });
    const res = back("connected=1"); res.cookies.delete("oauth_state"); res.cookies.delete("oauth_verifier"); return res;
  } catch { return back("error=exchange"); }
}
