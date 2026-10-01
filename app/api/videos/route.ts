import { NextResponse } from "next/server";
import { z } from "zod";
import { getDb } from "@/lib/db";
import { ensureSeed, enqueueVideos } from "@/lib/services";

const Body = z.object({
  genre: z.string().min(1).max(64), count: z.number().int().min(1).max(10),
  dur: z.union([z.literal("auto"), z.number().int().min(70).max(180)]),
  sns: z.array(z.enum(["youtube", "tiktok", "instagram"])).max(3),
  mode: z.enum(["draft", "review", "auto"]),
});
export async function POST(req: Request) {
  const p = Body.safeParse(await req.json().catch(() => null));
  if (!p.success) return NextResponse.json({ error: "invalid" }, { status: 400 });
  const db = getDb(); await ensureSeed(db);
  try { return NextResponse.json({ queued: await enqueueVideos(db, p.data) }, { status: 202 }); }
  catch { return NextResponse.json({ error: "no_genre" }, { status: 422 }); }
}
