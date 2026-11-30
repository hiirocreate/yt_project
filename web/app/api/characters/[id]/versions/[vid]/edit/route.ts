import { z } from "zod";
import { deny, requireAdmin } from "@/lib/auth";
import { dispatch } from "@/lib/github";
import { randomUUID } from "node:crypto";

const Box = z.tuple([z.number(), z.number(), z.number(), z.number()]);
const Spec = z.object({ file: z.string().nullable().optional(), box: Box, source: z.string().optional(), z: z.number().optional() }).passthrough();
const Model = z.object({ schema: z.literal(1), canvas: z.tuple([z.number(), z.number()]), pivot: z.tuple([z.number(), z.number()]), base: z.string(), anchors: z.record(z.string(), z.array(z.number()).length(4)), mouths: z.record(z.string(), Spec),
  eyes_closed: z.array(Spec), expressions: z.record(z.string(), Spec), poses: z.record(z.string(), z.object({ file: z.string() }).passthrough()), parts: z.array(Spec.extend({ id: z.string(), z: z.number().min(1).max(99) })), motion: z.record(z.string(), z.number()), meta: z.record(z.string(), z.unknown()) });

/** 簡易モデル編集(位置/サイズ/重なり順/割り当て)の保存: 画像は共有したまま、モデルJSONだけを新しい版として追加しプレビューを再生成。 */
export async function POST(req: Request, { params }: { params: Promise<{ id: string; vid: string }> }) {
  const a = await requireAdmin(); if (!a) return deny(); const { id, vid } = await params; const m = Model.safeParse((await req.json().catch(() => ({}))).model);
  if (!m.success) return Response.json({ message: "モデルの内容が正しくありません" }, { status: 400 });
  const { data: src } = await a.sb.from("character_versions").select("id").eq("id", vid).eq("character_id", id).maybeSingle(); if (!src) return Response.json({ message: "元の版が見つかりません" }, { status: 404 });
  const { data: last } = await a.sb.from("character_versions").select("version").eq("character_id", id).order("version", { ascending: false }).limit(1).single();
  const { data: nv, error } = await a.sb.from("character_versions").insert({ character_id: id, version: last!.version + 1, model: m.data, status: "building", note: `v編集(元: ${vid.slice(0, 8)})`, fallback_level: (m.data.meta as { fallback_level?: string }).fallback_level === "static" ? "static" : "full" }).select("id,version").single();
  if (error) return Response.json({ message: "保存できませんでした" }, { status: 500 });
  const { data: assets } = await a.sb.from("character_assets").select("character_id,kind,name,label,drive_file_id,sha256,width,height,source,meta").eq("version_id", vid).in("kind", ["part", "expression", "mouth", "pose", "model"]);
  if (assets?.length) await a.sb.from("character_assets").insert(assets.map((x) => ({ ...x, version_id: nv.id })));
  await a.sb.from("video_jobs").insert({ kind: "character_preview", payload: { character_id: id, version_id: nv.id }, max_attempts: 2, idempotency_key: `character_preview:${nv.id}:${randomUUID().slice(0, 6)}` });
  await dispatch("character-model.yml"); return Response.json({ version: nv.version }, { status: 202 });
}
