import { NextResponse } from "next/server";
import { z } from "zod";
import { getDb } from "@/lib/db";
import { isSafeUrl } from "@/lib/security/url";

/** ネタ元登録（SSRF検証）。ジャンル固有メタ（SCP番号/Level/発祥/スレURL等）は license 欄と併せて保存。 */
export async function POST(req: Request) {
  const p = z.object({ genre_id: z.string(), name: z.string().min(1).max(100), source_type: z.string().max(30), url: z.string().url(), author: z.string().max(100).optional(), license: z.string().max(100).optional(), license_url: z.string().url().optional(), crawl_interval_min: z.number().int().min(15).max(10080).default(360), meta: z.record(z.string(), z.string().max(300)).optional() }).safeParse(await req.json().catch(() => null));
  if (!p.success || !isSafeUrl(p.data.url)) return NextResponse.json({ error: "invalid" }, { status: 400 });
  return NextResponse.json(await getDb().insert("content_sources", { ...p.data, enabled: true }), { status: 201 });
}
export async function DELETE(req: Request) { const id = new URL(req.url).searchParams.get("id"); if (!id) return NextResponse.json({ error: "invalid" }, { status: 400 }); await getDb().update("content_sources", id, { enabled: false }); return NextResponse.json({ ok: true }); }
