import { z } from "zod";
import { deny, requireAdmin } from "@/lib/auth";
import { dispatch } from "@/lib/github";
import { randomUUID } from "node:crypto";

export async function POST(req: Request) {
  const a = await requireAdmin(); if (!a) return deny();
  const p = z.object({ genre_ids: z.array(z.string().uuid()).min(1).max(10), count: z.number().int().min(1).max(5) }).safeParse(await req.json().catch(() => null));
  if (!p.success) return Response.json({ message: "入力が正しくありません" }, { status: 400 });
  const { data: auto } = await a.sb.from("system_settings").select("value").eq("key", "automation").maybeSingle();
  if ((auto?.value as { paused?: boolean } | undefined)?.paused) return Response.json({ message: "自動処理が一時停止中です。設定から再開してください。" }, { status: 409 });
  const rows = p.data.genre_ids.flatMap((g) => Array.from({ length: p.data.count }, () => ({ kind: "plan", payload: { genre_id: g }, idempotency_key: `plan:manual:${randomUUID()}` })));
  const { error } = await a.sb.from("video_jobs").insert(rows); if (error) return Response.json({ message: "登録できませんでした" }, { status: 500 });
  await dispatch("daily-planning.yml"); return Response.json({ queued: rows.length }, { status: 202 });
}
