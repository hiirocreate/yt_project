import { NextResponse } from "next/server";
import { z } from "zod";
import { getDb } from "@/lib/db";

export async function PATCH(req: Request) {
  const p = z.object({ id: z.string(), post_mode: z.enum(["auto", "review", "none"]).optional(), genre_id: z.string().optional(), status: z.enum(["paused", "connected"]).optional(), post_times: z.array(z.string().regex(/^\d{2}:\d{2}$/)).optional() }).safeParse(await req.json().catch(() => null));
  if (!p.success) return NextResponse.json({ error: "invalid" }, { status: 400 });
  const { id, ...patch } = p.data; return NextResponse.json(await getDb().update("social_accounts", id, patch));
}
/** アカウント削除=論理削除＋トークン破棄。投稿履歴/分析は保持。 */
export async function DELETE(req: Request) {
  const id = new URL(req.url).searchParams.get("id"); if (!id) return NextResponse.json({ error: "invalid" }, { status: 400 });
  await getDb().update("social_accounts", id, { deleted_at: new Date().toISOString(), access_token_enc: null, refresh_token_enc: null, status: "disconnected" });
  return NextResponse.json({ ok: true });
}
