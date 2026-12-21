import { deny, requireAdmin } from "@/lib/auth";
import { dispatch, WORKFLOW_FOR } from "@/lib/github";
import { resumeProject } from "@/lib/resume";

/** 保留した工程から再開（成功済み工程はやり直さない）。 */
export async function POST(_: Request, { params }: { params: Promise<{ id: string }> }) {
  const a = await requireAdmin(); if (!a) return deny(); const { id } = await params;
  const r = await resumeProject(a.sb, id); if (r.error) return Response.json({ message: r.error }, { status: 409 });
  await dispatch(WORKFLOW_FOR[r.kind!]); return Response.json({ ok: true });
}
