import { NextResponse } from "next/server";
import { requireAdmin } from "@/lib/auth";
import { encryptJson } from "@/lib/crypto";
import { supabaseAdmin } from "@/lib/supabase/admin";

export async function GET(req: Request) {
  const u = new URL(req.url); const back = (q: string) => NextResponse.redirect(`${u.origin}/settings?${q}`);
  const a = await requireAdmin(); if (!a) return back("error=login");
  const jar = (req.headers.get("cookie") ?? "").split("; ").find((c) => c.startsWith("oauth_t="))?.slice(8) ?? ""; const [state, genre] = jar.split(".");
  const why = (x: unknown) => encodeURIComponent(String(x ?? "").slice(0, 200));            // TikTokが返した理由を画面に出す(秘密情報は含まない)
  if (!process.env.TIKTOK_CLIENT_KEY || !process.env.TIKTOK_CLIENT_SECRET) return back("error=tiktok_nokey");
  if (!state || state !== u.searchParams.get("state")) return back("error=state"); const code = u.searchParams.get("code");
  if (!code) return back(`error=denied&detail=${why([u.searchParams.get("error"), u.searchParams.get("error_description")].filter(Boolean).join(": "))}`);
  const tr = await fetch("https://open.tiktokapis.com/v2/oauth/token/", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ client_key: process.env.TIKTOK_CLIENT_KEY!, client_secret: process.env.TIKTOK_CLIENT_SECRET!, code, grant_type: "authorization_code", redirect_uri: `${u.origin}/api/oauth/tiktok/callback` }) });
  const t = (await tr.json().catch(() => ({}))) as { access_token?: string; refresh_token?: string; open_id?: string; error?: string; error_description?: string; log_id?: string };
  if (!t.refresh_token) return back(`error=exchange&detail=${why([`HTTP ${tr.status}`, t.error, t.error_description].filter(Boolean).join(" / "))}`);
  const info = (await (await fetch("https://open.tiktokapis.com/v2/user/info/?fields=display_name,open_id", { headers: { Authorization: `Bearer ${t.access_token}` } })).json().catch(() => ({}))) as { data?: { user?: { display_name?: string } } };
  const sb = supabaseAdmin(); const row = { genre_id: genre || null, platform: "tiktok", display_name: info.data?.user?.display_name ?? "TikTok", external_id: t.open_id ?? null, status: "connected", token_enc: encryptJson({ refresh_token: t.refresh_token }), tiktok_mode: "inbox", archived_at: null };
  const { data: ex } = t.open_id ? await sb.from("channels").select("id").eq("platform", "tiktok").eq("external_id", t.open_id).maybeSingle() : { data: null };
  if (ex) await sb.from("channels").update(row).eq("id", ex.id); else await sb.from("channels").insert(row); return back("connected=tiktok");
}
