"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, Field } from "./ui";
export function ReconcileForm({ adj }: { adj: number }) {
  const r = useRouter(); const [v, setV] = useState(""); const [msg, setMsg] = useState("");
  return <form className="card p-3 space-y-2" onSubmit={async (e) => { e.preventDefault(); const x = await api("/api/budget/reconcile", "POST", { billed_usd: Number(v) }); setMsg(x.ok ? `反映しました（記録との差 $${Number(x.data.adjustment).toFixed(2)} を以後の予算判定に加算）` : x.data?.message ?? "反映できませんでした"); if (x.ok) r.refresh(); }}>
    <p className="text-sm text-slate-300">Google Cloudコンソールの「お支払い」に表示される今月のGemini APIの請求額(USD)を入力すると、システムの記録との差が予算に反映されます。推定値だけで管理しないための手順です（週1回程度を推奨）。</p>
    <Field label="今月のGemini API請求額 (USD)"><input className="inp" inputMode="decimal" value={v} onChange={(e) => setV(e.target.value)} required /></Field><button className="btn btn-acc">反映</button>{adj > 0 && <span className="text-xs text-amber-300 ml-3">現在の調整額: +${adj.toFixed(2)}</span>}{msg && <p role="status" className="text-sm text-emerald-300">{msg}</p>}</form>;
}
