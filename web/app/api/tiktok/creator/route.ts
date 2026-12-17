import { deny, requireAdmin } from "@/lib/auth";
import { decryptJson, encryptJson } from "@/lib/crypto";
import { supabaseAdmin } from "@/lib/supabase/admin";

/** TikTokの直接投稿画面用: 投稿先アカウントの名前・アイコン・選べる公開範囲・コメント等の可否(TikTokの「creator_info」)。毎回投稿前に取得する(TikTokの要件)。 */
export async function GET(req: Request) {
  const a = await requireAdmin(); if (!a) return deny(); const id = new URL(req.url).searchParams.get("id");
  if (!id) return Response.json({ message: "入力が正しくありません" }, { status: 400 });
  const sb = supabaseAdmin();
  const { data: pj } = await sb.from("publishing_jobs").select("channel_id,platform").eq("id", id).maybeSingle();
  if (!pj || pj.platform !== "tiktok") return Response.json({ message: "対象が見つかりません" }, { status: 404 });
  const { data: ch } = await sb.from("channels").select("id,token_enc").eq("id", pj.channel_id).maybeSingle();
  if (!ch?.token_enc) return Response.json({ message: "TikTokが接続されていません（設定から接続してください）" }, { status: 409 });
  const creds = decryptJson<{ refresh_token: string }>(ch.token_enc);
  const tr = await fetch("https://open.tiktokapis.com/v2/oauth/token/", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ client_key: process.env.TIKTOK_CLIENT_KEY!, client_secret: process.env.TIKTOK_CLIENT_SECRET!, grant_type: "refresh_token", refresh_token: creds.refresh_token }) });
  const t = (await tr.json().catch(() => ({}))) as { access_token?: string; refresh_token?: string; scope?: string; error?: string };
  if (!t.access_token) return Response.json({ message: "TikTokの認証が切れています。設定からTikTokを接続し直してください" }, { status: 401 });
  if (t.refresh_token && t.refresh_token !== creds.refresh_token) await sb.from("channels").update({ token_enc: encryptJson({ ...creds, refresh_token: t.refresh_token }) }).eq("id", ch.id);
  if (t.scope && !t.scope.split(",").includes("video.publish"))
    return Response.json({ message: "直接投稿の許可(video.publish)がありません。TikTok Developersで「Direct Post」を有効にしてから、設定でTikTokを接続し直してください", code: "no_scope" }, { status: 403 });
  const r = await fetch("https://open.tiktokapis.com/v2/post/publish/creator_info/query/", { method: "POST", headers: { Authorization: `Bearer ${t.access_token}`, "Content-Type": "application/json; charset=UTF-8" } });
  const j = (await r.json().catch(() => ({}))) as { data?: Record<string, any>; error?: { code?: string; message?: string } };
  if (!r.ok || !j.data) return Response.json({ message: j.error?.code === "spam_risk_too_many_posts" ? "今日はこれ以上投稿できません(TikTokの1日の上限)" : `TikTokの情報を取得できませんでした（${j.error?.code ?? r.status}）` }, { status: 502 });
  const d = j.data;
  return Response.json({ nickname: d.creator_nickname, username: d.creator_username, avatar: d.creator_avatar_url, privacy: d.privacy_level_options ?? [], commentOff: !!d.comment_disabled,
    duetOff: !!d.duet_disabled, stitchOff: !!d.stitch_disabled, maxSec: d.max_video_post_duration_sec ?? null });
}
