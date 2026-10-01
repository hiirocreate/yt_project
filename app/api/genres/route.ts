import { NextResponse } from "next/server";
import { z } from "zod";
import { getDb } from "@/lib/db";
import { addGenre, removeGenre } from "@/lib/services";

export async function POST(req: Request) {
  const p = z.object({ name: z.string().min(1).max(40), description: z.string().max(200).optional() }).safeParse(await req.json().catch(() => null));
  if (!p.success) return NextResponse.json({ error: "invalid" }, { status: 400 });
  return NextResponse.json(await addGenre(getDb(), p.data.name, p.data.description), { status: 201 });
}
export async function PATCH(req: Request) {
  const p = z.object({ id: z.string(), enabled: z.boolean().optional(), videos_per_day: z.number().int().min(0).max(20).optional(), post_times: z.array(z.string().regex(/^\d{2}:\d{2}$/)).max(12).optional(), subtitle_style: z.enum(["clinical", "eerie", "documentary", "bbs", "plain"]).optional(), script_prompt: z.string().max(2000).optional() }).safeParse(await req.json().catch(() => null));
  if (!p.success) return NextResponse.json({ error: "invalid" }, { status: 400 });
  const { id, ...patch } = p.data; return NextResponse.json(await getDb().update("genres", id, patch));
}
export async function DELETE(req: Request) {
  const id = new URL(req.url).searchParams.get("id"); if (!id) return NextResponse.json({ error: "invalid" }, { status: 400 });
  await removeGenre(getDb(), id); return NextResponse.json({ ok: true });
}
