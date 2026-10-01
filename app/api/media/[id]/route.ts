import { createReadStream, statSync } from "node:fs";
import { resolve, sep } from "node:path";
import { Readable } from "node:stream";
import { getDb } from "@/lib/db";

/** 完成動画のプレビュー配信（Range対応）。DATA_DIR配下のファイルのみ。 */
export async function GET(req: Request, { params }: { params: Promise<{ id: string }> }) {
  const v = await getDb().get("videos", (await params).id);
  const root = resolve(process.env.DATA_DIR ?? "./data") + sep;
  const p = v?.storage_path ? resolve(String(v.storage_path)) : "";
  if (!p.startsWith(root)) return new Response("not found", { status: 404 });
  let size: number; try { size = statSync(p).size; } catch { return new Response("not found", { status: 404 }); }
  const m = /bytes=(\d*)-(\d*)/.exec(req.headers.get("range") ?? "");
  const start = m?.[1] ? +m[1] : 0, end = m?.[2] ? Math.min(+m[2], size - 1) : size - 1;
  const body = Readable.toWeb(createReadStream(p, { start, end })) as ReadableStream;
  return new Response(body, { status: m ? 206 : 200, headers: { "Content-Type": "video/mp4", "Accept-Ranges": "bytes", "Content-Length": String(end - start + 1), ...(m ? { "Content-Range": `bytes ${start}-${end}/${size}` } : {}) } });
}
