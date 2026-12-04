import { deny, requireAdmin } from "@/lib/auth";
import { trashFiles } from "@/lib/drive";
export async function POST(_: Request, { params }: { params: Promise<{ id: string; vid: string }> }) {
  const a = await requireAdmin(); if (!a) return deny(); const { id, vid } = await params;
  const { data: v } = await a.sb.from("character_versions").update({ status: "rejected" }).eq("id", vid).eq("character_id", id).eq("status", "review").select("preview_drive_file_id").maybeSingle();
  if (v) { const { data: fs } = await a.sb.from("character_assets").select("drive_file_id").eq("version_id", vid); await trashFiles([v.preview_drive_file_id, ...(fs ?? []).map((x) => x.drive_file_id)]); }   // 却下した版のパーツはDriveからも削除
  const { data: c } = await a.sb.from("characters").select("current_version_id").eq("id", id).maybeSingle(); if (!c?.current_version_id) await a.sb.from("characters").update({ status: "draft" }).eq("id", id); return Response.json({ ok: true });
}
