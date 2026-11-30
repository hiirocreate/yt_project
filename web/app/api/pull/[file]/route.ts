import { createHmac, timingSafeEqual } from "node:crypto";
import { supabaseAdmin } from "@/lib/supabase/admin";
import { driveStream } from "@/lib/drive";

// TikTok PULL_FROM_URL 用: 自社ドメイン上の有効期限付き署名URL。Driveの共有URLは渡さない。完成動画(final)のみ。
export async function GET(req: Request, { params }: { params: Promise<{ file: string }> }) {
  const id = (await params).file.replace(/\.mp4$/, ""); const u = new URL(req.url); const exp = Number(u.searchParams.get("exp")); const sig = u.searchParams.get("sig") ?? "";
  const secret = process.env.PULL_URL_SECRET; if (!secret || !exp || exp * 1000 < Date.now() || exp * 1000 > Date.now() + 6 * 3600e3) return new Response("expired", { status: 403 });
  const want = createHmac("sha256", secret).update(`${id}.${exp}`).digest("hex"); const a = Buffer.from(want), b = Buffer.from(sig);
  if (a.length !== b.length || !timingSafeEqual(a, b)) return new Response("forbidden", { status: 403 });
  const { count } = await supabaseAdmin().from("generated_files").select("id", { head: true, count: "exact" }).eq("drive_file_id", id).eq("kind", "final"); if (!count) return new Response("not found", { status: 404 });
  const r = await driveStream(id, req.headers.get("range")); const h = new Headers({ "Content-Type": "video/mp4", "Cache-Control": "no-store" });
  for (const k of ["content-length", "content-range", "accept-ranges"]) { const v = r.headers.get(k); if (v) h.set(k, v); } return new Response(r.body, { status: r.status, headers: h });
}
