import { deny, requireAdmin } from "@/lib/auth";
import { dispatch } from "@/lib/github";
import { randomUUID } from "node:crypto";

/** モデル化(再生成)を開始: 新しい版を作成してジョブ投入。過去の版・他キャラ・過去動画には影響しない。失敗は2回で停止し通知。 */
export async function POST(req: Request, { params }: { params: Promise<{ id: string }> }) {
  const a = await requireAdmin(); if (!a) return deny(); const { id } = await params; const body = (await req.json().catch(() => ({}))) as { face_box?: number[]; auto_variants?: boolean; regen_variants?: boolean };
  const { count: orig } = await a.sb.from("character_assets").select("id", { head: true, count: "exact" }).eq("character_id", id).eq("kind", "original");
  if (!orig) return Response.json({ message: "先に元イラスト（ChatGPTで生成した画像）を登録してください" }, { status: 409 });
  const { data: last } = await a.sb.from("character_versions").select("version").eq("character_id", id).order("version", { ascending: false }).limit(1).maybeSingle();
  const opts: Record<string, unknown> = Array.isArray(body.face_box) && body.face_box.length === 4 && body.face_box.every((n) => Number.isFinite(n)) ? { face_box: body.face_box.map(Math.round) } : {};
  if (body.auto_variants === false) opts.auto_variants = false;
  if (body.regen_variants === true) opts.regen_variants = true;
  const { data: v, error } = await a.sb.from("character_versions").insert({ character_id: id, version: (last?.version ?? 0) + 1, build_opts: opts }).select("id,version").single(); if (error) return Response.json({ message: "開始できませんでした" }, { status: 500 });
  await a.sb.from("characters").update({ status: "modeling" }).eq("id", id);
  await a.sb.from("video_jobs").insert({ kind: "character_model", payload: { character_id: id, version_id: v.id }, max_attempts: 2, idempotency_key: `character_model:${v.id}:${randomUUID().slice(0, 6)}` });
  await dispatch("character-model.yml"); return Response.json({ version: v.version }, { status: 202 });
}
