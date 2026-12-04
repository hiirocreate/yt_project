import { deny, requireAdmin } from "@/lib/auth";
import { trashFiles } from "@/lib/drive";
/** 元イラスト/差分を外す: 登録を消し、Driveのファイルもゴミ箱へ。 */
export async function DELETE(_: Request, { params }: { params: Promise<{ id: string; aid: string }> }) {
  const a = await requireAdmin(); if (!a) return deny(); const { id, aid } = await params;
  const { data: x } = await a.sb.from("character_assets").select("drive_file_id,kind").eq("id", aid).eq("character_id", id).maybeSingle();
  if (!x || !["original", "variant"].includes(x.kind)) return Response.json({ message: "見つかりません" }, { status: 404 });
  await a.sb.from("character_assets").delete().eq("id", aid); await trashFiles([x.drive_file_id]); return Response.json({ ok: true });
}
