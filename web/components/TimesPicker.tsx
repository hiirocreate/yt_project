"use client";
import { useState } from "react";
import { Icon } from "./Icon";

const ALL = Array.from({ length: 48 }, (_, i) => `${String(Math.floor(i / 2)).padStart(2, "0")}:${i % 2 ? "30" : "00"}`);

/** 投稿時刻を選ぶ(手入力しない)。選んだ時刻はチップで並び、×で外せる。30分刻み・日本時間。 */
export function TimesPicker({ label, hint, value, onChange, max = 8 }: { label: string; hint?: string; value: string[]; onChange: (v: string[]) => void; max?: number }) {
  const cur = [...new Set((value ?? []).filter((t) => /^\d{2}:\d{2}$/.test(t)))].sort();
  const left = ALL.filter((t) => !cur.includes(t)); const [pick, setPick] = useState("");
  const add = (t: string) => { if (t && !cur.includes(t) && cur.length < max) onChange([...cur, t].sort()); setPick(""); };
  return <div role="group" aria-label={label}><span className="lbl">{label}</span>
    <div className="flex flex-wrap gap-1.5 mb-1.5">{cur.length === 0 && <span className="text-xs text-amber-300">時刻を1つ以上選んでください</span>}
      {cur.map((t) => <span key={t} className="chip !pr-1 tabular-nums">{t}<button type="button" aria-label={`${t}を外す`} className="grid place-items-center w-6 h-6 rounded-full hover:bg-white/10" onClick={() => onChange(cur.filter((x) => x !== t))}><Icon name="x" className="w-3.5 h-3.5" /></button></span>)}</div>
    {cur.length < max && <select className="inp" value={pick} aria-label={`${label}を追加`} onChange={(e) => add(e.target.value)}><option value="">＋ 時刻を追加</option>{left.map((t) => <option key={t} value={t}>{t}</option>)}</select>}
    {hint && <span className="text-xs text-slate-500">{hint}</span>}</div>;
}
