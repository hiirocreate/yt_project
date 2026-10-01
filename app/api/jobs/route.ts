import { NextResponse } from "next/server";
import { getDb } from "@/lib/db";
/** 失敗ジョブの再実行。 */
export async function POST(req: Request) {
  const { id } = (await req.json().catch(() => ({}))) as { id?: string }; if (!id) return NextResponse.json({ error: "invalid" }, { status: 400 });
  const db = getDb(); const j = await db.get("video_jobs", id); if (!j) return NextResponse.json({ error: "not_found" }, { status: 404 });
  await db.update("video_jobs", id, { status: "PENDING", attempts: 0, run_after: new Date().toISOString(), error_what: null, error_cause: null, error_action: null }); return NextResponse.json({ ok: true });
}
