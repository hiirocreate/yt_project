import { NextResponse } from "next/server";
import { z } from "zod";
import { getDb } from "@/lib/db";
import { idempotencyKey } from "@/lib/publish/idempotency";
import { canDirectPost } from "@/lib/publish/tiktok";
import { enqueue } from "@/lib/stages";
import { CAPS } from "@/lib/platform";

const Item = z.object({ platform: z.enum(["youtube", "tiktok", "instagram"]), accountId: z.string(), title: z.string().min(1).max(150), description: z.string().max(5000), hashtags: z.array(z.string().max(60)).max(15),
  visibility: z.string().max(40).optional(), schedule: z.string().datetime().optional(), consent: z.boolean().optional() });
/** 投稿前確認で「投稿する」を押した内容を確定（ユーザーの明示同意=confirmed）。投稿は upload_job が実行。 */
export async function POST(req: Request) {
  const p = z.object({ videoId: z.string(), items: z.array(Item).min(1).max(3) }).safeParse(await req.json().catch(() => null));
  if (!p.success) return NextResponse.json({ error: "invalid" }, { status: 400 });
  const db = getDb(); const v = await db.get("videos", p.data.videoId); if (!v) return NextResponse.json({ error: "not_found" }, { status: 404 });
  const comp = (await db.list("compliance_checks", { video_id: v.id })).at(-1);
  if (comp?.overall_status === "BLOCKED") return NextResponse.json({ error: "blocked" }, { status: 422 });
  for (const i of p.data.items) {
    if (i.title.length > CAPS[i.platform].titleMax) return NextResponse.json({ error: "title_too_long" }, { status: 400 });
    if (i.platform === "tiktok" && !canDirectPost({ account: i.accountId, privacy: i.visibility ?? "", title: i.title, videoId: v.id, confirmedByUser: !!i.consent })) return NextResponse.json({ error: "tiktok_consent_required" }, { status: 422 });
    const key = idempotencyKey(i.platform, i.accountId, v.id);
    const row = { video_id: v.id, account_id: i.accountId, platform: i.platform, title: i.title, description: i.description, hashtags: i.hashtags, visibility: i.visibility ?? null, is_aigc: !!v.contains_ai_generated_content, confirmed: true, consent: i.consent ? { at: new Date().toISOString() } : null, scheduled_at: i.schedule ?? null, idempotency_key: key, status: i.schedule ? "scheduled" : "waiting" };
    const ex = (await db.list("posts", { idempotency_key: key }))[0];
    if (ex?.status === "published") continue; // 二重投稿防止
    if (ex) await db.update("posts", ex.id, row); else await db.insert("posts", { ...row, attempts: 0 });
    await enqueue(db, v.id, "upload_job", { platform: i.platform, accountId: i.accountId, mode: "review" }, i.schedule ? new Date(i.schedule) : new Date());
  }
  return NextResponse.json({ ok: true }, { status: 202 });
}
