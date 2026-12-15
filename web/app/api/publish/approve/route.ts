import { z } from "zod";
import { deny, requireAdmin } from "@/lib/auth";
import { dispatch } from "@/lib/github";
import { randomUUID } from "node:crypto";

/** YouTubeの人間確認待ちを承認して投稿ジョブを再投入 / 失敗・再試行待ちを再実行。承認時にチャンネルのauto_publishは変更しない（今回のみ許可）。 */
export async function POST(req: Request) {
  const a = await requireAdmin(); if (!a) return deny(); const p = z.object({ id: z.string().uuid(), consent: z.boolean().optional(), privacy: z.string().max(40).optional(), now: z.boolean().optional() }).safeParse(await req.json().catch(() => null));
  if (!p.success) return Response.json({ message: "入力が正しくありません" }, { status: 400 });
  const { data: pj } = await a.sb.from("publishing_jobs").select("id,platform,project_id,channel_id,status").eq("id", p.data.id).maybeSingle();
  if (!pj || ["published", "publishing"].includes(pj.status)) return Response.json({ message: "この投稿は再実行できません" }, { status: 409 });
  const { data: vp } = await a.sb.from("video_projects").select("status").eq("id", pj.project_id).maybeSingle();
  if (!vp || !["ready", "published"].includes(vp.status)) return Response.json({ message: "この動画は作り直し中です。完成すると自動で予約されます" }, { status: 409 });
  if (pj.platform === "youtube") await a.sb.from("channels").update({ auto_publish: true }).eq("id", pj.channel_id);
  // 予約済みの投稿ジョブを取り消してから即時ジョブを入れる（二重投稿防止。投稿処理側も投稿済みならスキップする）
  await a.sb.from("video_jobs").update({ status: "CANCELLED" }).eq("payload->>publishing_job_id", pj.id).in("status", ["PENDING", "RETRYING", "HOLD"]).in("kind", ["publish_youtube", "tiktok_upload"]);
  await a.sb.from("publishing_jobs").update({ status: "queued", error: null, ...(p.data.now ? { scheduled_at: new Date().toISOString() } : {}) }).eq("id", pj.id);
  const kind = pj.platform === "youtube" ? "publish_youtube" : "tiktok_upload";
  await a.sb.from("video_jobs").insert({ kind, project_id: pj.project_id, payload: { publishing_job_id: pj.id, consent: p.data.consent ?? false, privacy: p.data.privacy ?? "SELF_ONLY" }, idempotency_key: `publish:${pj.id}:m${randomUUID().slice(0, 6)}` });
  await dispatch("publish-scheduler.yml"); return Response.json({ ok: true });
}
