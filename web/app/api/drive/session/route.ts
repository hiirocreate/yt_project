import { z } from "zod";
import { deny, requireAdmin } from "@/lib/auth";
import { createUploadSession, ensurePath, rootFolder } from "@/lib/drive";

const MIME = ["image/png", "image/jpeg", "image/webp", "video/mp4", "audio/mpeg", "audio/wav", "audio/x-wav", "font/ttf", "font/otf", "application/pdf"];
const MAX = 500 * 1024 * 1024;
/** ブラウザからDriveへ直接アップロードするための再開可能セッションを作成(MIME/サイズ/保存先を検証)。 */
export async function POST(req: Request) {
  const a = await requireAdmin(); if (!a) return deny();
  const p = z.object({ name: z.string().min(1).max(200).regex(/^[^/\\]+$/), mime: z.string().refine((m) => MIME.includes(m)), size: z.number().int().positive().max(MAX), path: z.string().max(200).regex(/^[A-Za-z0-9_\-/]+$/) }).safeParse(await req.json().catch(() => null));
  if (!p.success || p.data.path.includes("..")) return Response.json({ message: "ファイル形式またはサイズが対応していません" }, { status: 400 });
  const root = await rootFolder(); if (!root) return Response.json({ message: "Googleドライブが未接続です（設定 → Google接続）" }, { status: 409 });
  const parent = await ensurePath(root, p.data.path); const origin = new URL(req.url).origin;
  return Response.json({ uploadUrl: await createUploadSession(p.data.name, parent, p.data.mime, p.data.size, origin) });
}
