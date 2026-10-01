import { getDb } from "@/lib/db";

export const dynamic = "force-dynamic";
export default async function Providers() {
  const db = getDb(); const [ps, us] = await Promise.all([db.list("provider_settings"), db.list("provider_usage")]); const m = new Date().toISOString().slice(0, 7);
  const usage = us.filter((u) => u.month === m);
  return <div className="space-y-4"><h1 className="text-xl font-bold">動画生成サービス</h1>
    <p className="text-sm text-zinc-400">初期設定は無料のローカル処理です。有料サービスは自動では使われず、無料枠を超えたら停止します。</p>
    <section><h2 className="font-bold mb-2">今月の外部API使用量（{m}）</h2>{usage.length === 0 && <p className="text-sm text-zinc-500">使用実績はありません。</p>}
      {usage.map((u) => { const s = ps.find((p) => p.name === u.provider && p.kind === u.kind); const lim = s?.monthly_limit == null ? null : Number(s.monthly_limit);
        return <div key={u.id} className="bg-zinc-900 rounded p-3 text-sm flex justify-between mb-1"><span>{String(u.provider)}（{String(u.kind)}）{s?.is_paid ? " 有料" : " 無料"}</span><span>使用 {Number(u.units)} ／ 上限 {lim ?? "なし"} ／ 残り {lim == null ? "-" : Math.max(0, lim - Number(u.units))}</span></div>; })}</section></div>;
}
