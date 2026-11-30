import { deny, requireAdmin } from "@/lib/auth";
import { dispatch, WORKFLOW_FOR } from "@/lib/github";
import { randomUUID } from "node:crypto";
const STAGE_KIND: Record<string, string> = { scripting: "script", assets: "assets", voice: "voice", render: "render", qc: "qc", upload: "drive_upload" };

/** 保留した工程から再開（成功済み工程はやり直さない）。 */
export async function POST(_: Request, { params }: { params: Promise<{ id: string }> }) {
  const a = await requireAdmin(); if (!a) return deny(); const { id } = await params;
  const { data: p } = await a.sb.from("video_projects").select("id,status,stage,version").eq("id", id).maybeSingle();
  if (!p || p.status !== "hold") return Response.json({ message: "確認待ちの動画ではありません" }, { status: 409 });
  const stage = p.stage ?? "scripting"; const kind = STAGE_KIND[stage] ?? "script";
  await a.sb.from("video_projects").update({ status: stage, hold_reason: null, hold_detail: null }).eq("id", id);
  await a.sb.from("video_jobs").insert({ kind, project_id: id, payload: { resumed: true }, idempotency_key: `${kind}:${id}:v${p.version}:r${randomUUID().slice(0, 6)}` });
  await dispatch(WORKFLOW_FOR[kind]); return Response.json({ ok: true });
}
