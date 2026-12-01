import { z } from "zod";
import { deny, requireAdmin } from "@/lib/auth";
import { dispatch } from "@/lib/github";

const Body = z.object({ project_id: z.string().uuid(), platform: z.enum(["youtube", "tiktok"]), op: z.enum(["add", "now", "cancel"]) });
/** 媒体ごとの投稿先の追加(次の空き枠に予約)・今すぐ投稿・予約取り消し。YouTube投稿済みでもTikTokは別に投稿できる。 */
export async function POST(req: Request) {
  const a = await requireAdmin(); if (!a) return deny(); const b = Body.safeParse(await req.json().catch(() => null)); if (!b.success) return Response.json({ message: "入力が正しくありません" }, { status: 400 });
  const { project_id, platform, op } = b.data;
  const { data: p } = await a.sb.from("video_projects").select("id,genre_id,final_drive_file_id").eq("id", project_id).maybeSingle(); if (!p) return Response.json({ message: "見つかりません" }, { status: 404 });
  const { data: pj } = await a.sb.from("publishing_jobs").select("id,status").eq("project_id", project_id).eq("platform", platform).order("created_at", { ascending: false }).limit(1).maybeSingle();
  if (op === "cancel") {
    if (!pj || !["queued", "retry", "needs_human", "failed"].includes(pj.status)) return Response.json({ message: "取り消せる予約がありません" }, { status: 409 });
    await a.sb.from("video_jobs").update({ status: "CANCELLED" }).eq("payload->>publishing_job_id", pj.id).in("status", ["PENDING", "RETRYING", "HOLD"]);
    await a.sb.from("publishing_jobs").update({ status: "unposted", scheduled_at: null, progress: 0 }).eq("id", pj.id); return Response.json({ ok: true });
  }
  if (!p.final_drive_file_id) return Response.json({ message: "動画が完成してから投稿できます" }, { status: 409 });
  if (pj && !["unposted", "failed", "queued", "retry", "needs_human"].includes(pj.status)) return Response.json({ message: "この媒体へは投稿済み、または投稿中です" }, { status: 409 });
  const { data: ch } = await a.sb.from("channels").select("id").eq("genre_id", p.genre_id).eq("platform", platform).is("archived_at", null).in("status", ["connected", "expiring"]).limit(1).maybeSingle();
  if (!ch) return Response.json({ message: `${platform === "youtube" ? "YouTube" : "TikTok"}のアカウントがこのジャンルに接続されていません（設定から接続）` }, { status: 409 });
  const patch = { status: "queued", error: null, progress: 0, scheduled_at: op === "now" ? new Date().toISOString() : null };   // null は次の空き枠をスケジューラが割り当てる
  if (pj) {
    await a.sb.from("video_jobs").update({ status: "CANCELLED" }).eq("payload->>publishing_job_id", pj.id).in("status", ["PENDING", "RETRYING", "HOLD"]);
    const { error } = await a.sb.from("publishing_jobs").update(patch).eq("id", pj.id); if (error) return Response.json({ message: "保存できませんでした（0003_publish_progress.sql を実行済みか確認）" }, { status: 500 });
  } else {
    const { error } = await a.sb.from("publishing_jobs").insert({ ...patch, project_id, channel_id: ch.id, platform, idempotency_key: `${platform}:${ch.id}:${project_id}` }); if (error) return Response.json({ message: "保存できませんでした（0003_publish_progress.sql を実行済みか確認）" }, { status: 500 });
  }
  const started = await dispatch("publish-scheduler.yml");
  return Response.json({ ok: true, started }, { status: 202 });
}
