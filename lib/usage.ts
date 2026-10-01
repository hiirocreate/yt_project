import type { Db } from "@/lib/db/types";
const month = (d = new Date()) => d.toISOString().slice(0, 7);
/** 外部API使用量の記録（仕様127-128）。 */
export async function recordUsage(db: Db, provider: string, kind: string, units = 1) {
  const ex = (await db.list("provider_usage", { provider, kind, month: month() }))[0];
  if (ex) await db.update("provider_usage", ex.id, { units: Number(ex.units) + units }); else await db.insert("provider_usage", { provider, kind, units, month: month() });
}
export async function overLimit(db: Db, provider: string, kind: string) {
  const s = (await db.list("provider_settings", { name: provider, kind }))[0]; if (!s || s.monthly_limit == null) return false;
  const u = (await db.list("provider_usage", { provider, kind, month: month() }))[0];
  return Number(u?.units ?? 0) >= Number(s.monthly_limit); // 無料枠超過→停止（勝手に有料へ切替えない）
}
