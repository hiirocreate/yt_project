import { z } from "zod";
import { deny, requireAdmin } from "@/lib/auth";
import { dispatch } from "@/lib/github";
import { randomUUID } from "node:crypto";

/** YouTubeの人間確認待ちを承認して投稿ジョブを再投入 / 失敗・再試行待ちを再実行。承認時にチャンネルのauto_publishは変更しない（今回のみ許可）。 */
export async function POST(req: Request) {
  const a = await requireAdmin(); if (!a) return deny(); const p = z.object({ id: z.string().uuid(), consent: z.boolean().optional(), privacy: z.string().max(40).optional() }).safeParse(await req.json().catch(() => null));
  if (!p.success) return Response.json({ message: "入力が正しくありません" }, { status: 400 });
  const { data: pj } = await a.sb.from("publishing_jobs").select("id,platform,project_id,channel_id,status").eq("id", p.data.id).maybeSingle();
  if (!pj || ["published", "publishing"].includes(pj.status)) return Response.json({ message: "この投稿は再実行できません" }, { status: 409 });
  if (pj.platform === "youtube") await a.sb.from("channels").update({ auto_publish: true }).eq("id", pj.channel_id);
  await a.sb.from("publishing_jobs").update({ status: "queued", error: null }).eq("id", pj.id);
  const kind = pj.platform === "youtube" ? "publish_youtube" : "tiktok_upload";
  await a.sb.from("video_jobs").insert({ kind, project_id: pj.project_id, payload: { publishing_job_id: pj.id, consent: p.data.consent ?? false, privacy: p.data.privacy ?? "SELF_ONLY" }, idempotency_key: `publish:${pj.id}:m${randomUUID().slice(0, 6)}` });
  await dispatch(pj.platform === "youtube" ? "youtube-publish.yml" : "tiktok-upload.yml"); return Response.json({ ok: true });
}
