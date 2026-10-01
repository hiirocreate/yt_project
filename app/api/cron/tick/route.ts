import { NextResponse } from "next/server";
import { timingSafeEqual } from "node:crypto";

export async function POST(req: Request) {
  const want = process.env.CRON_SECRET ?? "", got = (req.headers.get("authorization") ?? "").replace(/^Bearer /, "");
  const a = Buffer.from(want), b = Buffer.from(got);
  if (!want || a.length !== b.length || !timingSafeEqual(a, b)) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  // TODO: Supabase service-role の JobStore を作り runDue(store, handlers) を呼ぶ。
  return NextResponse.json({ ok: true });
}
