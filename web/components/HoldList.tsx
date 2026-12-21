"use client";
import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { ActionButton, api, Spinner } from "./ui";
import { Icon } from "./Icon";

/** ダッシュボードの「確認が必要なもの」: 選んでまとめて再開できる(1件ずつの再開ボタンも残す)。 */
export function HoldList({ holds }: { holds: { id: string; title: string | null; hold_reason: string | null }[] }) {
  const r = useRouter(); const [sel, setSel] = useState<Set<string>>(new Set()); const [busy, setBusy] = useState(false); const [msg, setMsg] = useState<{ ok: boolean; t: string } | null>(null);
  if (!holds.length) return null;
  const all = sel.size === holds.length;
  const toggle = (id: string) => setSel((s) => { const n = new Set(s); n.has(id) ? n.delete(id) : n.add(id); return n; });
  async function go() {
    setBusy(true); setMsg(null); const x = await api("/api/projects/resume-bulk", "POST", { ids: [...sel] }); setBusy(false);
    if (!x.ok) { setMsg({ ok: false, t: x.data?.message ?? "再開できませんでした" }); return; }
    setMsg({ ok: true, t: `${x.data.resumed}件を再開しました${x.data.skipped ? `（${x.data.skipped}件はすでに再開済みなどで対象外）` : ""}` }); setSel(new Set()); r.refresh();
  }
  return <div className="space-y-2">
    <div className="flex flex-wrap items-center gap-2">
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={all} onChange={() => setSel(all ? new Set() : new Set(holds.map((h) => h.id)))} />すべて選択（{holds.length}件）</label>
      <button type="button" className="btn btn-acc inline-flex items-center gap-1.5 disabled:opacity-50" disabled={!sel.size || busy} onClick={go}>{busy ? <Spinner /> : <Icon name="redo" />}選んだ{sel.size}件を再開</button>
    </div>
    {msg && <p role="status" className={`text-sm ${msg.ok ? "text-emerald-300" : "text-rose-300"}`}>{msg.t}</p>}
    <ul className="space-y-2 text-sm">{holds.map((h) => <li key={h.id} className="flex items-start gap-2">
      <input type="checkbox" className="mt-1.5 shrink-0" aria-label={`${h.title ?? "この動画"}を選ぶ`} checked={sel.has(h.id)} onChange={() => toggle(h.id)} />
      <div className="min-w-0 flex-1 flex flex-wrap items-center gap-2 justify-between"><span className="min-w-0"><Link className="underline" href={`/videos/${h.id}`}>{h.title ?? "（無題）"}</Link>: {h.hold_reason}</span>
        <ActionButton url={`/api/projects/${h.id}/resume`} label="解決したので再開" /></div></li>)}</ul>
  </div>;
}
