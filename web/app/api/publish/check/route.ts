import { deny, requireAdmin } from "@/lib/auth";
import { dispatch } from "@/lib/github";
import { randomUUID } from "node:crypto";
/** 「TikTokアプリで投稿した」後に状態確認を即実行。投稿済みにするのはTikTok側がPUBLISH_COMPLETEを返した時だけ。 */
export async function POST(req: Request) {
  const a = await requireAdmin(); if (!a) return deny(); const { id } = (await req.json().catch(() => ({}))) as { id?: string }; if (!id) return Response.json({ message: "入力が正しくありません" }, { status: 400 });
  const { data: pj } = await a.sb.from("publishing_jobs").select("id,project_id").eq("id", id).eq("platform", "tiktok").maybeSingle(); if (!pj) return Response.json({ message: "対象が見つかりません" }, { status: 404 });
  await a.sb.from("video_jobs").insert({ kind: "tiktok_status", project_id: pj.project_id, payload: { publishing_job_id: pj.id, n: 0 }, idempotency_key: `tiktok_status:${pj.id}:m${randomUUID().slice(0, 6)}` });
  await dispatch("publish-scheduler.yml"); return Response.json({ ok: true });
}
