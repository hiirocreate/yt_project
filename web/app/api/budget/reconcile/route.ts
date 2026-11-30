import { z } from "zod";
import { deny, requireAdmin } from "@/lib/auth";
/** Google Cloudの請求額(USD)と記録の差を調整額として保存。以後の予算判定は「実請求ベース」になる（推定値だけに頼らない）。 */
export async function POST(req: Request) {
  const a = await requireAdmin(); if (!a) return deny(); const p = z.object({ billed_usd: z.number().min(0).max(1000) }).safeParse(await req.json().catch(() => null));
  if (!p.success) return Response.json({ message: "金額を入力してください" }, { status: 400 });
  const month = new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 7);
  const { data: rows } = await a.sb.from("ai_budget").select("spent_usd").eq("month", month); const recorded = (rows ?? []).reduce((s, r) => s + Number(r.spent_usd), 0);
  const { data: cur } = await a.sb.from("system_settings").select("value").eq("key", "ai_budget").maybeSingle(); const adj = Math.max(p.data.billed_usd - recorded, 0);
  await a.sb.from("system_settings").upsert({ key: "ai_budget", value: { ...(cur?.value as object), billing_adjustment_usd: Math.round(adj * 10000) / 10000 } });
  await a.sb.from("ai_usage_logs").update({ reconciled: true }).eq("month", month); return Response.json({ recorded, adjustment: adj });
}
