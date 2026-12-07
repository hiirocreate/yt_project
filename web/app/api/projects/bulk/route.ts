import { z } from "zod";
import { deny, requireAdmin } from "@/lib/auth";
import { deleteProject } from "@/lib/projects";

const Body = z.object({ action: z.literal("delete"), ids: z.array(z.string().uuid()).min(1).max(100) });
/** 動画の一括操作(選択削除)。投稿済みなど削除できないものは飛ばして、結果を件数で返す。 */
export async function POST(req: Request) {
  const a = await requireAdmin(); if (!a) return deny(); const b = Body.safeParse(await req.json().catch(() => null));
  if (!b.success) return Response.json({ message: "入力が正しくありません" }, { status: 400 });
  let deleted = 0; const skipped: string[] = [];
  for (const id of b.data.ids) { const r = await deleteProject(a.sb, id); if (r.ok) deleted++; else skipped.push(r.message); }
  return Response.json({ ok: true, deleted, skipped: skipped.length, reasons: [...new Set(skipped)] });
}
