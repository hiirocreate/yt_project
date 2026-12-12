import { NextResponse } from "next/server";
import { requireAdmin } from "@/lib/auth";
import { encryptJson } from "@/lib/crypto";
import { supabaseAdmin } from "@/lib/supabase/admin";

export async function GET(req: Request) {
  const u = new URL(req.url); const back = (q: string) => NextResponse.redirect(`${u.origin}/settings?${q}`);
  const a = await requireAdmin(); if (!a) return back("error=login");
  const jar = (req.headers.get("cookie") ?? "").split("; ").find((c) => c.startsWith("oauth_g="))?.slice(8) ?? ""; const [state, purpose, genre] = jar.split(".");
  if (!state || state !== u.searchParams.get("state")) return back("error=state"); const code = u.searchParams.get("code"); if (!code) return back("error=denied");
  const tr = await fetch("https://oauth2.googleapis.com/token", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ code, client_id: process.env.GOOGLE_CLIENT_ID!, client_secret: process.env.GOOGLE_CLIENT_SECRET!, redirect_uri: `${u.origin}/api/oauth/google/callback`, grant_type: "authorization_code" }) });
  if (!tr.ok) return back("error=exchange"); const t = (await tr.json()) as { access_token: string; refresh_token?: string; expires_in: number };
  if (!t.refresh_token) return back("error=norefresh");        // 以前の許可が残っていると返らない → Googleアカウントのアクセス権を取り消して再接続
  const sb = supabaseAdmin(); const enc = encryptJson({ refresh_token: t.refresh_token });
  if (purpose === "drive") {
    await sb.from("system_settings").upsert({ key: "drive_auth", value: { token_enc: enc, at: new Date().toISOString() } });
    const { data: cur } = await sb.from("system_settings").select("value").eq("key", "drive").maybeSingle();
    if (!(cur?.value as { root_id?: string } | undefined)?.root_id) {          // ルートフォルダ「ShortVideoFactory」をアプリが作成
      const f = await (await fetch("https://www.googleapis.com/drive/v3/files", { method: "POST", headers: { Authorization: `Bearer ${t.access_token}`, "Content-Type": "application/json" }, body: JSON.stringify({ name: "ShortVideoFactory", mimeType: "application/vnd.google-apps.folder" }) })).json() as { id: string };
      await sb.from("system_settings").upsert({ key: "drive", value: { root_id: f.id } });
    }
    return back("connected=drive");
  }
  const ch = (await (await fetch("https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true", { headers: { Authorization: `Bearer ${t.access_token}` } })).json()) as { items?: { id: string; snippet: { title: string; customUrl?: string } }[] };
  const c = ch.items?.[0]; if (!c) return back("error=nochannel");
  const { data: ex } = await sb.from("channels").select("id").eq("platform", "youtube").eq("external_id", c.id).maybeSingle();
  const row = { genre_id: genre || null, platform: "youtube", display_name: c.snippet.title, external_id: c.id, status: "connected", token_enc: enc, auto_publish: true, archived_at: null, growth_note: null };
  const handle = c.snippet.customUrl ? c.snippet.customUrl.replace(/^@?/, "@") : null;      // 相互紹介用: @ハンドルとチャンネルURL
  const full = { ...row, handle, profile_url: handle ? `https://www.youtube.com/${handle}` : `https://www.youtube.com/channel/${c.id}` };
  const save = (r: Record<string, unknown>) => (ex ? sb.from("channels").update(r).eq("id", ex.id) : sb.from("channels").insert(r));
  const { error } = await save(full); if (error) await save(row);                         // 0008のSQLがまだでも連携はできる
  return back("connected=youtube");
}
