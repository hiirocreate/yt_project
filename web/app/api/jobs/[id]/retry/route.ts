import { deny, requireAdmin } from "@/lib/auth";
import { dispatch, WORKFLOW_FOR } from "@/lib/github";
export async function POST(_: Request, { params }: { params: Promise<{ id: string }> }) {
  const a = await requireAdmin(); if (!a) return deny(); const { id } = await params;
  const { data: j } = await a.sb.from("video_jobs").update({ status: "PENDING", attempts: 0, run_after: new Date().toISOString(), error: null }).eq("id", id).in("status", ["FAILED", "HOLD", "RETRYING"]).select("kind").maybeSingle();
  if (!j) return Response.json({ message: "再実行できる状態ではありません" }, { status: 409 }); await dispatch(WORKFLOW_FOR[j.kind] ?? "video-generation.yml"); return Response.json({ ok: true });
}
