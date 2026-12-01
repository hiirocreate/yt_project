"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "./ui";

export function CreateForm({ genres }: { genres: { id: string; name: string }[] }) {
  const router = useRouter();
  const [sel, setSel] = useState<string[]>(genres.slice(0, 1).map((g) => g.id)); const [n, setN] = useState(1); const [msg, setMsg] = useState(""); const [busy, setBusy] = useState(false);
  const toggle = (id: string) => setSel((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));
  return <div className="space-y-5 max-w-lg">
    <fieldset><legend className="lbl">ジャンル（複数選べます）</legend><div className="flex flex-wrap gap-2">{genres.map((g) => <button type="button" key={g.id} onClick={() => toggle(g.id)} aria-pressed={sel.includes(g.id)} className={`btn ${sel.includes(g.id) ? "btn-acc" : ""}`}>{g.name}</button>)}</div></fieldset>
    <div><span className="lbl">各ジャンルの本数</span><div className="flex items-center gap-3"><button className="btn w-12" onClick={() => setN(Math.max(1, n - 1))} aria-label="減らす">−</button><span className="text-2xl w-8 text-center">{n}</span><button className="btn w-12" onClick={() => setN(Math.min(5, n + 1))} aria-label="増やす">＋</button></div></div>
    <button disabled={!sel.length || busy} className="btn btn-acc w-full text-lg py-4 disabled:opacity-50" onClick={async () => {
      setBusy(true); setMsg(""); const r = await api("/api/create", "POST", { genre_ids: sel, count: n }); setBusy(false);
      if (r.ok) setTimeout(() => router.push("/videos"), 1200);
      setMsg(r.ok ? `制作を開始しました（${r.data.queued}本）。${r.data.started === false ? "※自動起動に失敗したため、最大1時間以内に自動で処理が始まります（Vercelの GITHUB_DISPATCH_TOKEN を確認してください）。" : ""}「動画一覧」へ移動します…` : r.data?.message ?? "開始できませんでした。AI予算・Drive容量・自動処理の一時停止を確認してください。"); }}>{busy ? "開始中…" : "作る"}</button>
    {msg && <p role="status" className="text-sm text-emerald-300">{msg}</p>}</div>;
}
