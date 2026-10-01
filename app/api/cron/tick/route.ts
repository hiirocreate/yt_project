import { NextResponse } from "next/server";
import { timingSafeEqual } from "node:crypto";
import { getDb } from "@/lib/db";
import { jobStore } from "@/lib/db/stores";
import { runDue } from "@/lib/jobs/runner";
import { makeHandlers } from "@/lib/jobs/handlers";
import { defaultDeps } from "@/lib/jobs/deps";
import { periodic } from "@/lib/scheduler";

export const maxDuration = 300;
export async function POST(req: Request) {
  const want = process.env.CRON_SECRET ?? "", got = (req.headers.get("authorization") ?? "").replace(/^Bearer /, "");
  const a = Buffer.from(want), b = Buffer.from(got);
  if (!want || a.length !== b.length || !timingSafeEqual(a, b)) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const db = getDb();
  // 注意: 動画レンダリングはWorkerではなくこのAPIを実行する「ワーカーサーバー」(FFmpegのある環境)で行う。
  const sched = await periodic(db);
  const jobs = await runDue(jobStore(db), makeHandlers(db, { dataDir: process.env.DATA_DIR ?? "./data", makeDeps: defaultDeps, whisper: { bin: process.env.WHISPER_BIN, model: process.env.WHISPER_MODEL } }), 3);
  return NextResponse.json({ ...jobs, ...sched });
}
