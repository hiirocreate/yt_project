"use client";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { api, Spinner } from "./ui";

/** 動画カードの「⋯」メニュー: 今すぐ開始 / 途中で止める / 削除 */
export function VideoMenu({ id, status }: { id: string; status: string }) {
  const r = useRouter(); const [open, setOpen] = useState(false); const [busy, setBusy] = useState(false); const [msg, setMsg] = useState(""); const box = useRef<HTMLDivElement>(null);
  useEffect(() => { if (!open) return; const f = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); }; document.addEventListener("click", f); return () => document.removeEventListener("click", f); }, [open]);
  const run = async (action: string, ask?: string) => { if (ask && !confirm(ask)) return; setOpen(false); setBusy(true); setMsg(""); const x = await api(`/api/projects/${id}/action`, "POST", { action }); setBusy(false); if (!x.ok) setMsg(x.data?.message ?? "実行できませんでした"); r.refresh(); };
  const items: [string, string, string | undefined, boolean][] = [
    ...(["planned", "scripting", "assets", "voice", "render", "qc", "upload", "failed"].includes(status) ? [["kick", "▶ 今すぐ処理を開始", undefined, false] as [string, string, string | undefined, boolean]] : []),
    ...(!["cancelled", "published", "ready"].includes(status) ? [["cancel", "⏹ 途中で止める", "この動画の制作を中止します。よろしいですか？", false] as [string, string, string | undefined, boolean]] : []),
    ...(status !== "published" ? [["delete", "🗑 削除", "この動画を削除します（元に戻せません。Drive上のファイルは残ります）。よろしいですか？", true] as [string, string, string | undefined, boolean]] : [])];
  if (!items.length) return null;
  return <div ref={box} className="relative">
    <button type="button" aria-label="操作メニュー" aria-expanded={open} disabled={busy} className="btn !min-h-9 !px-3 !py-1" onClick={() => setOpen((o) => !o)}>{busy ? <Spinner /> : "⋯"}</button>
    {open && <ul role="menu" className="absolute right-0 top-full mt-1 z-30 w-48 card p-1 shadow-xl">{items.map(([a, label, ask, danger]) => <li key={a}><button role="menuitem" type="button" className={`w-full text-left rounded-lg px-3 py-2.5 text-sm hover:bg-slate-700/60 ${danger ? "text-rose-300" : ""}`} onClick={() => run(a, ask)}>{label}</button></li>)}</ul>}
    {msg && <div role="alert" className="absolute right-0 top-full mt-1 z-20 w-56 card p-2 text-xs text-amber-300">{msg}</div>}</div>;
}
