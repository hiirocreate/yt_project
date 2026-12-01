import { deny, requireAdmin } from "@/lib/auth";
import { supabaseAdmin } from "@/lib/supabase/admin";
import { decryptJson } from "@/lib/crypto";

/** チャンネルの接続解除: 相手側(Google/TikTok)の認可も取り消し、保存トークンを削除。予約中の投稿は「未投稿」に戻す。投稿履歴は残す。 */
export async function POST(_: Request, { params }: { params: Promise<{ id: string }> }) {
  const a = await requireAdmin(); if (!a) return deny(); const { id } = await params; const sb = supabaseAdmin();
  const { data: ch } = await sb.from("channels").select("id,platform,token_enc").eq("id", id).maybeSingle(); if (!ch) return Response.json({ message: "見つかりません" }, { status: 404 });
  let revoked = false;
  if (ch.token_enc) {
    try {
      const t = decryptJson<{ refresh_token?: string; access_token?: string }>(ch.token_enc); const tok = t.refresh_token ?? t.access_token;
      if (tok && ch.platform === "youtube") {
        const r = await fetch("https://oauth2.googleapis.com/revoke", { method: "POST", headers: { "content-type": "application/x-www-form-urlencoded" }, body: new URLSearchParams({ token: tok }) }); revoked = r.ok;
      } else if (tok && ch.platform === "tiktok" && process.env.TIKTOK_CLIENT_KEY && process.env.TIKTOK_CLIENT_SECRET) {
        const r = await fetch("https://open.tiktokapis.com/v2/oauth/revoke/", { method: "POST", headers: { "content-type": "application/x-www-form-urlencoded" }, body: new URLSearchParams({ client_key: process.env.TIKTOK_CLIENT_KEY, client_secret: process.env.TIKTOK_CLIENT_SECRET, token: tok }) }); revoked = r.ok;
      }
    } catch { /* 取り消しに失敗しても、保存トークンの削除は行う */ }
  }
  await sb.from("publishing_jobs").update({ status: "unposted", scheduled_at: null }).eq("channel_id", id).in("status", ["queued", "retry", "needs_human"]);
  const { error } = await sb.from("channels").update({ archived_at: new Date().toISOString(), status: "disconnected", token_enc: null }).eq("id", id);
  if (error) return Response.json({ message: "解除できませんでした" }, { status: 500 });
  return Response.json({ ok: true, revoked });
}
