import { NextResponse } from "next/server";
import { z } from "zod";
import { getDb } from "@/lib/db";
import { requestRegen, duplicateVideo } from "@/lib/regen";

export async function POST(req: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const p = z.object({ target: z.enum(["script", "narration", "scene", "image", "ai_video", "subtitles", "title", "description", "duplicate"]), sceneIdx: z.number().int().min(0).optional(), prompt: z.string().max(1000).optional() }).safeParse(await req.json().catch(() => null));
  if (!p.success) return NextResponse.json({ error: "invalid" }, { status: 400 });
  try {
    if (p.data.target === "duplicate") return NextResponse.json({ id: (await duplicateVideo(getDb(), id)).id }, { status: 201 });
    await requestRegen(getDb(), { dataDir: process.env.DATA_DIR ?? "./data", makeDeps: async () => { throw new Error("worker only"); } }, id, p.data.target, p.data);
    return NextResponse.json({ ok: true }, { status: 202 });
  } catch { return NextResponse.json({ error: "failed" }, { status: 422 }); }
}
