import { deny, requireAdmin } from "@/lib/auth";
/** 承認 = この版を以後の動画制作で使用。承認済みの版は不変（DBトリガで保護）。 */
export async function POST(_: Request, { params }: { params: Promise<{ id: string; vid: string }> }) {
  const a = await requireAdmin(); if (!a) return deny(); const { id, vid } = await params;
  const { data: v } = await a.sb.from("character_versions").select("id,status").eq("id", vid).eq("character_id", id).maybeSingle(); if (!v || !["review"].includes(v.status)) return Response.json({ message: "確認待ちの版ではありません" }, { status: 409 });
  const { count } = await a.sb.from("character_rights").select("id", { head: true, count: "exact" }).eq("character_id", id).eq("kind", "illustration").eq("originality_checked", true);
  if (!count) return Response.json({ message: "承認の前に「権利情報」でイラストの利用条件と、既存キャラ・著名人に似ていないことの確認を登録してください" }, { status: 409 });
  await a.sb.from("character_versions").update({ status: "approved", approved_at: new Date().toISOString() }).eq("id", vid);
  await a.sb.from("characters").update({ status: "approved", current_version_id: vid }).eq("id", id); return Response.json({ ok: true });
}
