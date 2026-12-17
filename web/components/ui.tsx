"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { badge } from "@/lib/labels";

export async function api(url: string, method: string, body?: unknown): Promise<{ ok: boolean; data: any }> {
  try { const r = await fetch(url, { method, headers: { "content-type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) }); return { ok: r.ok, data: await r.json().catch(() => ({})) }; }
  catch { return { ok: false, data: { error: "network" } }; }
}
const friendly = (d: any) => d?.message || (d?.error === "network" ? "通信できませんでした。電波の良い場所でもう一度お試しください。" : "実行できませんでした。もう一度お試しください。");

export function Spinner({ className = "" }: { className?: string }) { return <svg aria-hidden className={`animate-spin h-4 w-4 ${className}`} viewBox="0 0 24 24" fill="none"><circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="3" opacity=".25" /><path d="M22 12a10 10 0 0 0-10-10" stroke="currentColor" strokeWidth="3" strokeLinecap="round" /></svg>; }
export function Busy({ on, children }: { on: boolean; children: ReactNode }) { return <>{on && <Spinner />}{on ? "処理中…" : children}</>; }

export function Badge({ s, label }: { s: string; label?: string }) { return <span className={`inline-block shrink-0 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs ${badge(s)}`}>{label ?? s}</span>; }

/** 押すとAPIを呼び、成功したら画面を更新。失敗は平易な文で表示。 */
export function ActionButton({ url, method = "POST", body, label, done, danger, acc, confirm: ask, to, wide }: { to?: string; wide?: boolean; url: string; method?: string; body?: unknown; label: ReactNode; done?: string; danger?: boolean; acc?: boolean; confirm?: string }) {
  const r = useRouter(); const [busy, setBusy] = useState(false); const [msg, setMsg] = useState("");
  return <span className={`${wide ? "flex w-full" : "inline-flex"} flex-col gap-1`}>
    <button disabled={busy} className={`btn ${danger ? "btn-danger" : acc ? "btn-acc" : ""} ${wide ? "w-full !justify-start text-left !py-3" : ""} disabled:opacity-50`} onClick={async () => {
      if (ask && !confirm(ask)) return; setBusy(true); setMsg(""); const x = await api(url, method, body); setBusy(false);
      if (x.ok) { setMsg(done ?? ""); if (to) r.push(to); else r.refresh(); } else setMsg(friendly(x.data)); }}><Busy on={busy}>{label}</Busy></button>
    {msg && <span role="status" className={`text-xs ${msg === done ? "text-emerald-300" : "text-amber-300"}`}>{msg}</span>}</span>;
}

export function Section({ title, children, right }: { title: string; children: ReactNode; right?: ReactNode }) {
  return <section className="mb-6"><div className="flex items-center justify-between mb-2"><h2 className="font-bold">{title}</h2>{right}</div>{children}</section>;
}
export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) { return <label className="block"><span className="lbl">{label}</span>{children}{hint && <span className="text-xs text-slate-500">{hint}</span>}</label>; }

export function Bar({ value, max, warn = 0.8 }: { value: number; max: number; warn?: number }) {
  const p = max > 0 ? Math.min(value / max, 1) : 0; return <div className="h-2.5 rounded-full bg-slate-800 overflow-hidden" role="progressbar" aria-valuenow={Math.round(p * 100)} aria-valuemin={0} aria-valuemax={100}><div className={`h-full ${p >= 1 ? "bg-rose-500" : p >= warn ? "bg-amber-400" : "bg-emerald-400"}`} style={{ width: `${p * 100}%` }} /></div>;
}

/** 長い設定画面の保存バー: 画面の下に固定し、どこまでスクロールしてもすぐ保存できる。スマホでは右下のメニューボタンを避ける。 */
export function StickySave({ children }: { children: ReactNode }) {
  return <div className="sticky bottom-0 z-20 -mx-4 md:mx-0 mt-4 px-4 pr-24 md:pr-4 pt-2.5 bg-[var(--bg)]/90 backdrop-blur border-t border-[var(--line)] flex flex-wrap items-center gap-x-3 gap-y-1.5" style={{ paddingBottom: "calc(env(safe-area-inset-bottom) + .625rem)" }}>{children}</div>;
}

/** 長いフォームの目次: 見出し(h3)を拾って、上部に固定したチップで各セクションへ移動できるようにする。 */
export function SectionNav({ root }: { root: string }) {
  const [hs, setHs] = useState<{ t: string; el: HTMLElement }[]>([]);
  useEffect(() => { const box = document.querySelector(root); if (!box) return; setHs([...box.querySelectorAll<HTMLElement>("h3")].map((el) => ({ t: el.textContent?.replace(/（.*?）/g, "").trim() ?? "", el })).filter((x) => x.t)); }, [root]);
  if (hs.length < 4) return null;
  return <nav aria-label="セクション" className="sticky top-0 z-20 -mx-4 md:mx-0 px-4 md:px-0 py-2 bg-[var(--bg)]/90 backdrop-blur flex gap-1.5 overflow-x-auto">
    {hs.map((h, i) => <button key={i} type="button" className="chip shrink-0 whitespace-nowrap" onClick={() => h.el.closest(".card")?.scrollIntoView({ behavior: "smooth", block: "start" })}>{h.t}</button>)}</nav>;
}
