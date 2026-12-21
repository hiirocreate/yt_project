import { z } from "zod";
import { deny, requireAdmin } from "@/lib/auth";
import { dispatch, WORKFLOW_FOR } from "@/lib/github";
import { resumeProject } from "@/lib/resume";

/** 確認待ちの動画を選んでまとめて再開。工程ごとのワークフローは1回ずつだけ起動する。 */
export async function POST(req: Request) {
  const a = await requireAdmin(); if (!a) return deny();
  const p = z.object({ ids: z.array(z.string().uuid()).min(1).max(100) }).safeParse(await req.json().catch(() => null));
  if (!p.success) return Response.json({ message: "再開する動画を選んでください" }, { status: 400 });
  const kinds = new Set<string>(); let ok = 0; const skipped: string[] = [];
  for (const id of p.data.ids) { const r = await resumeProject(a.sb, id); if (r.kind) { kinds.add(r.kind); ok++; } else skipped.push(id); }
  const wfs = [...new Set([...kinds].map((k) => WORKFLOW_FOR[k]).filter(Boolean))]; await Promise.all(wfs.map((w) => dispatch(w)));
  return Response.json({ ok: true, resumed: ok, skipped: skipped.length });
}
