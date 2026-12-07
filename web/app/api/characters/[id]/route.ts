import { z } from "zod";
import { deny, requireAdmin } from "@/lib/auth";
import { trashFiles } from "@/lib/drive";

const Patch = z.object({ name: z.string().min(1).max(40).optional(), description: z.string().max(500).optional(), genre_ids: z.array(z.string().uuid()).max(10).optional(), media: z.array(z.enum(["youtube", "tiktok"])).min(1).optional(),
  reading: z.string().max(60).regex(/^[\p{Script=Hiragana}\p{Script=Katakana}ー・\s]*$/u, "読みはひらがな・カタカナで入力してください").optional() });
/** キャラクターの基本情報（名前・説明・使うジャンル/チャンネル）の変更。 */
export async function PATCH(req: Request, { params }: { params: Promise<{ id: string }> }) {
  const a = await requireAdmin(); if (!a) return deny(); const { id } = await params; const p = Patch.safeParse(await req.json().catch(() => null));
  if (!p.success || !Object.keys(p.data).length) return Response.json({ message: p.success ? "入力が正しくありません" : (p.error.issues[0]?.message ?? "入力が正しくありません") }, { status: 400 });
  const { reading, ...rest } = p.data; const patch: Record<string, unknown> = { ...rest };
  if (reading !== undefined) { const { data: c } = await a.sb.from("characters").select("voice").eq("id", id).maybeSingle(); patch.voice = { ...(c?.voice ?? {}), reading: reading.trim() }; }   // 名前の読み(読み上げ用)は voice に保存
  const { error } = await a.sb.from("characters").update(patch).eq("id", id); if (error) return Response.json({ message: "保存できませんでした" }, { status: 500 }); return Response.json({ ok: true });
}
/** 削除: 動画で使用済みのキャラクターは履歴保護のため削除不可（使用停止にする）。Drive上の画像ファイルは残る。 */
export async function DELETE(_: Request, { params }: { params: Promise<{ id: string }> }) {
  const a = await requireAdmin(); if (!a) return deny(); const { id } = await params;
  const { count } = await a.sb.from("video_projects").select("id", { head: true, count: "exact" }).eq("character_id", id);
  if ((count ?? 0) > 0) return Response.json({ message: `このキャラクターは ${count} 本の動画で使われているため削除できません。「使用停止（アーカイブ）」にしてください。` }, { status: 409 });
  const { data: files } = await a.sb.from("character_assets").select("drive_file_id").eq("character_id", id); const { data: vs } = await a.sb.from("character_versions").select("preview_drive_file_id").eq("character_id", id);
  const { data: ch } = await a.sb.from("characters").select("drive_folder_id").eq("id", id).single();
  await trashFiles([ch?.drive_folder_id, ...(files ?? []).map((x) => x.drive_file_id), ...(vs ?? []).map((x) => x.preview_drive_file_id)]);
  const { error } = await a.sb.from("characters").delete().eq("id", id); if (error) return Response.json({ message: "削除できませんでした" }, { status: 500 }); return Response.json({ ok: true });
}
