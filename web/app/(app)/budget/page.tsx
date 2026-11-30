import { supabaseServer } from "@/lib/supabase/server";
import { Bar, Section } from "@/components/ui";
import { ReconcileForm } from "@/components/ReconcileForm";
import { fmtDate, yen } from "@/lib/labels";

const CAT: Record<string, string> = { base: "基本生成", regen: "再生成・編集", reserve: "入力・テキスト処理・予備" };
export default async function Budget() {
  const sb = await supabaseServer(); const month = new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 7);
  const [{ data: rows }, { data: cfg }, { data: logs }] = await Promise.all([sb.from("ai_budget").select("*").eq("month", month), sb.from("system_settings").select("value").eq("key", "ai_budget").maybeSingle(),
    sb.from("ai_usage_logs").select("*").eq("month", month).neq("kind", "text").order("created_at", { ascending: false }).limit(50)]);
  const c = (cfg?.value ?? { total: 20 }) as { total: number; billing_adjustment_usd?: number }; const adj = Number(c.billing_adjustment_usd ?? 0);
  const spent = (rows ?? []).reduce((s, r) => s + Number(r.spent_usd), 0) + adj; const reserved = (rows ?? []).reduce((s, r) => s + Number(r.reserved_usd), 0);
  return <div><h1 className="text-xl font-bold mb-4">AI予算（{month}）</h1>
    <div className="card p-4 mb-5"><div className="flex justify-between mb-2"><span className="text-2xl font-bold">${spent.toFixed(2)}</span><span className="text-slate-400">上限 ${c.total}（残り ${(c.total - spent - reserved).toFixed(2)} / {yen(c.total - spent - reserved)}）</span></div><Bar value={spent + reserved} max={c.total} />
      <p className="text-xs text-slate-500 mt-2">生成の前に費用を計算し、上限を超える可能性があれば呼び出しません。残額に応じて生成秒数を自動で短縮します。</p></div>
    <Section title="内訳">{(rows ?? []).map((r) => <div key={r.category} className="card p-3 mb-2"><div className="flex justify-between text-sm mb-1"><span>{CAT[r.category]}</span><span>${Number(r.spent_usd).toFixed(2)} / ${Number(r.limit_usd).toFixed(2)}</span></div><Bar value={Number(r.spent_usd) + Number(r.reserved_usd)} max={Number(r.limit_usd)} /></div>)}</Section>
    <Section title="請求額との照合"><ReconcileForm adj={adj} /></Section>
    <Section title="生成の履歴（動画・編集）"><div className="space-y-2">{(logs ?? []).map((l) => <div key={l.id} className="card p-3 text-sm flex justify-between gap-2"><span className="min-w-0 truncate">{fmtDate(l.created_at)} ・ {({ generate: "新規生成", draft: "ドラフト", regenerate: "再生成", edit: "編集" } as Record<string, string>)[l.kind] ?? l.kind} ・ {l.units}秒 {l.resolution}{l.tokens_out ? ` ・ ${l.tokens_out.toLocaleString()}tok` : ""}</span><span>${Number(l.cost_usd).toFixed(3)}</span></div>)}{(logs ?? []).length === 0 && <p className="text-sm text-slate-400">今月の動画生成はまだありません。</p>}</div></Section></div>;
}
