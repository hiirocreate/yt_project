import { getDb } from "@/lib/db";

export const dynamic = "force-dynamic";
export default async function Providers() {
  const ps = await getDb().list("provider_settings");
  return <div className="space-y-3"><h1 className="text-xl font-bold">動画生成サービス</h1>
    {ps.length === 0 && <p className="text-sm text-zinc-400">初期設定（無料のローカル処理）で動作します。有料サービスは自動では使われません。</p>}
    {ps.map((p) => <div key={p.id} className="bg-zinc-900 rounded p-3 text-sm flex justify-between"><span>{String(p.name)}（{String(p.kind)}）{p.is_paid ? " 有料" : " 無料"}</span><span>今月 {Number(p.monthly_usage ?? 0)} / {String(p.monthly_limit ?? "上限なし")}</span></div>)}</div>;
}
