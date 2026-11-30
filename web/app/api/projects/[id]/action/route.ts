import { z } from "zod";
import { deny, requireAdmin } from "@/lib/auth";
import { dispatch } from "@/lib/github";
import { randomUUID } from "node:crypto";

const Body = z.object({ action: z.enum(["regenerate", "rerender", "hold_publish"]) });
/** 動画管理: 再生成(台本から) / 再編集(編集からやり直し・新バージョン) / 投稿保留。 */
export async function POST(req: Request, { params }: { params: Promise<{ id: string }> }) {
  const a = await requireAdmin(); if (!a) return deny(); const { id } = await params; const b = Body.safeParse(await req.json().catch(() => null)); if (!b.success) return Response.json({ message: "入力が正しくありません" }, { status: 400 });
  const { data: p } = await a.sb.from("video_projects").select("id,status,version").eq("id", id).maybeSingle(); if (!p) return Response.json({ message: "見つかりません" }, { status: 404 });
  const tag = randomUUID().slice(0, 6);
  if (b.data.action === "hold_publish") {
    await a.sb.from("publishing_jobs").update({ status: "needs_human" }).eq("project_id", id).in("status", ["queued", "retry", "api_transfer_wait"]);
    await a.sb.from("video_jobs").update({ status: "CANCELLED" }).eq("project_id", id).in("kind", ["publish_youtube", "tiktok_upload"]).in("status", ["PENDING", "RETRYING"]); return Response.json({ ok: true });
  }
  if (["scripting", "assets", "voice", "render", "qc", "upload"].includes(p.status)) return Response.json({ message: "制作中のため、完了してから再実行してください" }, { status: 409 });
  const kind = b.data.action === "regenerate" ? "script" : "render"; const ver = p.version + 1;
  await a.sb.from("video_projects").update({ version: ver, status: kind === "script" ? "scripting" : "render", stage: kind === "script" ? "scripting" : "render", hold_reason: null, hold_detail: null }).eq("id", id);
  await a.sb.from("video_jobs").insert({ kind, project_id: id, payload: { manual: b.data.action }, idempotency_key: `${kind}:${id}:v${ver}:m${tag}` });
  await dispatch(kind === "script" ? "script-generation.yml" : "video-rendering.yml"); return Response.json({ ok: true });
}
