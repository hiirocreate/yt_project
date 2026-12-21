import { deny, requireAdmin } from "@/lib/auth";
import { driveStream } from "@/lib/drive";

// DBに登録済みのDriveファイルのみ配信（任意のファイルIDは読ませない）。端末へ保存せずブラウザ内で再生する。
export async function GET(req: Request, { params }: { params: Promise<{ fileId: string }> }) {
  const a = await requireAdmin(); if (!a) return deny(); const { fileId } = await params;
  const known = await Promise.all([a.sb.from("generated_files").select("id", { head: true, count: "exact" }).eq("drive_file_id", fileId), a.sb.from("assets").select("id", { head: true, count: "exact" }).eq("drive_file_id", fileId),
    a.sb.from("character_assets").select("id", { head: true, count: "exact" }).eq("drive_file_id", fileId), a.sb.from("character_versions").select("id", { head: true, count: "exact" }).eq("preview_drive_file_id", fileId)]);
  const { data: ts } = await a.sb.from("system_settings").select("value").eq("key", "tts_samples").maybeSingle();          // 声の試聴サンプル
  const sample = Object.values((ts?.value ?? {}) as Record<string, { file_id?: string }>).some((v) => v?.file_id === fileId);
  if (!sample && !known.some((k) => (k.count ?? 0) > 0)) return new Response("not found", { status: 404 });
  const r = await driveStream(fileId, req.headers.get("range")); if (!r.ok && r.status !== 206) return new Response("unavailable", { status: 502 });
  const h = new Headers(); for (const k of ["content-type", "content-length", "content-range", "accept-ranges"]) { const v = r.headers.get(k); if (v) h.set(k, v); }
  h.set("Cache-Control", "private, max-age=300"); return new Response(r.body, { status: r.status, headers: h });
}
