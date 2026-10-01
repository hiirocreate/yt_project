import { NextResponse } from "next/server";
import { z } from "zod";
import { getDb } from "@/lib/db";
import { addPromptVersion, getActivePrompt } from "@/lib/prompts";

const AXIS: Record<string, string> = { duration: "尺は{v}秒を基準にする", structure: "冒頭構成は「{v}」を優先する", postHour: "投稿は{v}時台を優先する" };
/** 採用=現在設定→提案→採用（仕様90）。採用時のみ新しいプロンプト版を追加。AIが勝手に変更することはない。 */
export async function PATCH(req: Request) {
  const p = z.object({ id: z.string(), decision: z.enum(["adopted", "rejected"]) }).safeParse(await req.json().catch(() => null));
  if (!p.success) return NextResponse.json({ error: "invalid" }, { status: 400 });
  const db = getDb(); const pr = await db.get("improvement_proposals", p.data.id); if (!pr || pr.status !== "proposed") return NextResponse.json({ error: "not_found" }, { status: 404 });
  if (p.data.decision === "adopted" && pr.genre_id) {
    const g = (await db.get("genres", String(pr.genre_id)))!; const cur = await getActivePrompt(db, "script", String(g.id), String(g.script_prompt ?? ""));
    await addPromptVersion(db, "script", String(g.id), [cur, AXIS[String(pr.axis)].replace("{v}", String(pr.suggested_value))].filter(Boolean).join("\n"));
  }
  await db.update("improvement_proposals", pr.id, { status: p.data.decision }); return NextResponse.json({ ok: true });
}
