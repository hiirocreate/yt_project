import type { SupabaseClient } from "@supabase/supabase-js";
import { trashFiles } from "@/lib/drive";

/** 動画(プロジェクト)の削除。投稿済みは履歴保護のため不可。未着手の工程を取り消し、この動画のDriveのファイルはゴミ箱へ(共通素材は残す)。 */
export async function deleteProject(sb: SupabaseClient, id: string): Promise<{ ok: true } | { ok: false; status: number; message: string }> {
  const { data: p } = await sb.from("video_projects").select("id,status,drive_folder_id").eq("id", id).maybeSingle(); if (!p) return { ok: false, status: 404, message: "見つかりません" };
  const { count } = await sb.from("publishing_jobs").select("id", { count: "exact", head: true }).eq("project_id", id).eq("status", "published");
  if (p.status === "published" || (count ?? 0) > 0) return { ok: false, status: 409, message: "投稿済みの動画は削除できません（履歴保護）。" };
  await sb.from("video_jobs").update({ status: "CANCELLED" }).eq("project_id", id).in("status", ["PENDING", "RETRYING", "HOLD"]);
  const { data: gf } = await sb.from("generated_files").select("drive_file_id").eq("project_id", id);
  await trashFiles([p.drive_folder_id, ...(gf ?? []).map((x) => x.drive_file_id)]);
  const { error } = await sb.from("video_projects").delete().eq("id", id); if (error) return { ok: false, status: 500, message: "削除できませんでした" };
  return { ok: true };
}
