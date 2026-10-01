import { NextResponse } from "next/server";
import { mkdir, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { randomUUID } from "node:crypto";
import { getDb } from "@/lib/db";
import { validUpload } from "@/lib/security/url";

const EXT: Record<string, string> = { "image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "video/mp4": "mp4", "audio/mpeg": "mp3", "audio/wav": "wav" };
const CU = ["commercial_ok", "commercial_ng", "needs_review"];
/** 素材/BGM/効果音アップロード。MIME・サイズ検証、ライセンス情報必須（未入力は「要確認」＝自動使用不可）。 */
export async function POST(req: Request) {
  const f = await req.formData().catch(() => null); const file = f?.get("file");
  if (!f || !(file instanceof File) || !validUpload(file.type, file.size)) return NextResponse.json({ error: "invalid_file" }, { status: 400 });
  const kind = String(f.get("kind")); if (!["image", "video", "bgm", "sfx"].includes(kind)) return NextResponse.json({ error: "invalid_kind" }, { status: 400 });
  const cu = CU.includes(String(f.get("commercial_use"))) ? String(f.get("commercial_use")) : "needs_review";
  const dir = join(process.env.DATA_DIR ?? "./data", "library"); await mkdir(dir, { recursive: true });
  const path = join(dir, `${randomUUID()}.${EXT[file.type]}`); await writeFile(path, Buffer.from(await file.arrayBuffer()));
  const db = getDb(); const lic = { license: String(f.get("license") ?? ""), license_url: String(f.get("license_url") ?? ""), commercial_use: cu };
  if (kind === "bgm" || kind === "sfx") await db.insert(kind === "bgm" ? "music" : "sound_effects", { file: path, genre: String(f.get("category") ?? ""), ...lic });
  const a = await db.insert("assets", { kind, category: String(f.get("category") ?? ""), file_path: path, mime: file.type, size_bytes: file.size, ai_generated: false });
  await db.insert("asset_licenses", { asset_id: a.id, source: String(f.get("source") ?? ""), source_url: String(f.get("source_url") ?? ""), creator: String(f.get("creator") ?? ""), ...lic, attribution_required: f.get("attribution_required") === "on" });
  return NextResponse.json({ id: a.id }, { status: 201 });
}
export async function PATCH(req: Request) {
  const b = (await req.json().catch(() => ({}))) as { id?: string; commercial_use?: string };
  if (!b.id || !CU.includes(String(b.commercial_use))) return NextResponse.json({ error: "invalid" }, { status: 400 });
  const l = (await getDb().list("asset_licenses", { asset_id: b.id }))[0]; if (!l) return NextResponse.json({ error: "not_found" }, { status: 404 });
  await getDb().update("asset_licenses", l.id, { commercial_use: b.commercial_use }); return NextResponse.json({ ok: true });
}
