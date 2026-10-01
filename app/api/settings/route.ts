import { NextResponse } from "next/server";
import { z } from "zod";
import { getDb } from "@/lib/db";
import { setSetting } from "@/lib/scheduler";

const S = z.object({ full_auto: z.boolean().optional(), retention_days: z.union([z.literal(7), z.literal(30), z.literal(90), z.literal(0)]).optional(), default_duration: z.enum(["auto", "70", "90", "120", "150", "180"]).optional(),
  analytics_windows: z.array(z.enum(["1h", "6h", "24h", "48h", "7d"])).optional() });
export async function POST(req: Request) {
  const p = S.safeParse(await req.json().catch(() => null)); if (!p.success) return NextResponse.json({ error: "invalid" }, { status: 400 });
  for (const [k, v] of Object.entries(p.data)) await setSetting(getDb(), k, Array.isArray(v) ? v.join(",") : String(v));
  return NextResponse.json({ ok: true });
}
