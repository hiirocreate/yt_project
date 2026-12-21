import { randomUUID } from "node:crypto";
const STAGE_KIND: Record<string, string> = { scripting: "script", assets: "assets", voice: "voice", render: "render", qc: "qc", upload: "drive_upload" };

/** 確認待ち(hold)の動画を、止まった工程から再開する(成功済みの工程はやり直さない)。戻り値: 入れた工程の種類 / エラー文。 */
export async function resumeProject(sb: any, id: string): Promise<{ kind?: string; error?: string }> {
  const { data: p } = await sb.from("video_projects").select("id,status,stage,version").eq("id", id).maybeSingle();
  if (!p || p.status !== "hold") return { error: "確認待ちの動画ではありません" };
  const stage = p.stage ?? "scripting"; const kind = STAGE_KIND[stage] ?? "script";
  await sb.from("video_projects").update({ status: stage, hold_reason: null, hold_detail: null }).eq("id", id);
  await sb.from("video_jobs").insert({ kind, project_id: id, payload: { resumed: true }, idempotency_key: `${kind}:${id}:v${p.version}:r${randomUUID().slice(0, 6)}` });
  return { kind };
}
