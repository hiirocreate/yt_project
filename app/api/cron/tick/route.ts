import { NextResponse } from "next/server";
import { timingSafeEqual } from "node:crypto";
import { getDb } from "@/lib/db";
import { jobStore } from "@/lib/db/stores";
import { runDue, type Handlers } from "@/lib/jobs/runner";

// TODO: research_job〜upload_job のhandlerを接続（レンダリングは別サーバー）。
const handlers: Handlers = {};

export async function POST(req: Request) {
  const want = process.env.CRON_SECRET ?? "", got = (req.headers.get("authorization") ?? "").replace(/^Bearer /, "");
  const a = Buffer.from(want), b = Buffer.from(got);
  if (!want || a.length !== b.length || !timingSafeEqual(a, b)) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  return NextResponse.json(await runDue(jobStore(getDb()), handlers));
}
