"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";

/** 汎用: fetchして画面更新。エラーは平易な文で表示。 */
export function ActionButton({ url, method = "POST", body, label, danger }: { url: string; method?: string; body?: unknown; label: string; danger?: boolean }) {
  const r = useRouter(); const [err, setErr] = useState("");
  return <><button onClick={async () => { const x = await fetch(url, { method, headers: { "content-type": "application/json" }, body: body ? JSON.stringify(body) : undefined }); x.ok ? r.refresh() : setErr("実行できませんでした。もう一度お試しください。"); }}
    className={`rounded px-3 py-1 text-sm ${danger ? "bg-zinc-800 text-red-400" : "bg-zinc-700"}`}>{label}</button>{err && <span className="text-xs text-red-400 ml-2">{err}</span>}</>;
}
export function AddGenre() {
  const r = useRouter(); const [name, setName] = useState("");
  return <form className="flex gap-2" onSubmit={async (e) => { e.preventDefault(); if (!name) return; await fetch("/api/genres", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ name }) }); setName(""); r.refresh(); }}>
    <input value={name} onChange={(e) => setName(e.target.value)} placeholder="新しいジャンル名" className="rounded bg-zinc-900 border border-zinc-700 px-3 py-1.5" /><button className="rounded bg-red-600 px-4">追加</button></form>;
}
