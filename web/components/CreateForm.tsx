"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "./ui";

export function CreateForm({ genres }: { genres: { id: string; name: string }[] }) {
  const router = useRouter();
  const [sel, setSel] = useState<string[]>(genres.slice(0, 1).map((g) => g.id)); const [n, setN] = useState(1); const [msg, setMsg] = useState(""); const [busy, setBusy] = useState(false); const [fmt, setFmt] = useState<"short" | "long" | "compilation">("short");
  const [cap, setCap] = useState(false);
  const go = async (force: boolean) => {
    setBusy(true); setMsg(""); setCap(false); const r = await api("/api/create", "POST", { genre_ids: sel, count: fmt === "compilation" ? 1 : n, format: fmt, force }); setBusy(false);
    if (r.ok) setTimeout(() => router.push("/videos"), 1200);
    if (!r.ok && r.data?.code === "cap") setCap(true);
    setMsg(r.ok ? `制作を開始しました（${r.data.queued}本）。${r.data.started === false ? "※自動起動に失敗したため、最大1時間以内に自動で処理が始まります（Vercelの GITHUB_DISPATCH_TOKEN を確認してください）。" : ""}「動画一覧」へ移動します…` : r.data?.message ?? "開始できませんでした。AI予算・Drive容量・自動処理の一時停止を確認してください。");
  };
  const toggle = (id: string) => setSel((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));
  return <div className="space-y-5 max-w-lg">
    <fieldset><legend className="lbl">動画の種類</legend><div className="grid grid-cols-3 gap-2">{([["short", "ショート", "縦長・1分前後"], ["long", "通常動画", "横長・8分以上"], ["compilation", "総集編", "ショートをまとめる"]] as const).map(([k, l, d]) =>
      <button type="button" key={k} onClick={() => setFmt(k)} aria-pressed={fmt === k} className={`btn flex-col !items-start !py-2.5 ${fmt === k ? "btn-acc" : ""}`}><b>{l}</b><span className="text-[11px] opacity-80">{d}</span></button>)}</div>
      {fmt === "compilation" && <p className="text-xs text-slate-400 mt-1.5">まだ総集編に入っていないショートを集めて、8分以上になれば作ります（足りない時は作りません）。</p>}</fieldset>
    <fieldset><legend className="lbl">ジャンル（複数選べます）</legend><div className="flex flex-wrap gap-2">{genres.map((g) => <button type="button" key={g.id} onClick={() => toggle(g.id)} aria-pressed={sel.includes(g.id)} className={`btn ${sel.includes(g.id) ? "btn-acc" : ""}`}>{g.name}</button>)}</div></fieldset>
    <div><span className="lbl">各ジャンルの本数</span><div className="flex items-center gap-3"><button className="btn w-12" onClick={() => setN(Math.max(1, n - 1))} aria-label="減らす">−</button><span className="text-2xl w-8 text-center">{n}</span><button className="btn w-12" onClick={() => setN(Math.min(5, n + 1))} aria-label="増やす">＋</button></div></div>
    <button disabled={!sel.length || busy} className="btn btn-acc w-full text-lg py-4 disabled:opacity-50" onClick={() => go(false)}>{busy ? "開始中…" : "作る"}</button>
    {msg && <p role="status" className={`text-sm ${cap ? "text-amber-300" : "text-emerald-300"}`}>{msg}</p>}
    {cap && <button disabled={busy} className="btn w-full border-amber-500/60 text-amber-200" onClick={() => go(true)}>異例で作る（今月の上限を超えて作成）</button>}</div>;
}
