"use client";
import { useState } from "react";
import { DEFAULT_GENRES } from "@/lib/genres";
import { DURATIONS } from "@/lib/duration";

const SNS = [["youtube", "YouTube"], ["tiktok", "TikTok"], ["instagram", "Instagram"]] as const;
const MODES = [["draft", "下書き"], ["review", "確認後投稿"], ["auto", "自動投稿"]] as const;

export default function Create() {
  const [genre, setGenre] = useState("any"); const [count, setCount] = useState(1);
  const [dur, setDur] = useState<number | "auto">("auto");
  const [sns, setSns] = useState<string[]>(["youtube"]); const [mode, setMode] = useState("review");
  const [msg, setMsg] = useState("");
  const toggle = (s: string) => setSns((v) => (v.includes(s) ? v.filter((x) => x !== s) : [...v, s]));
  async function run() {
    const r = await fetch("/api/videos", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ genre, count, dur, sns, mode }) });
    setMsg(r.ok ? "制作を開始しました。" : "制作を開始できませんでした。設定を確認してもう一度お試しください。");
  }
  const box = "rounded bg-zinc-900 border border-zinc-700 px-3 py-1.5";
  return (
    <div className="space-y-6">
      <h1 className="text-xl font-bold">動画を作る</h1>
      <fieldset><legend className="mb-1">ジャンル</legend><div className="flex flex-wrap gap-3">
        {[...DEFAULT_GENRES.map((g) => [g.slug, g.name] as const), ["any", "おまかせ"] as const].map(([v, l]) =>
          <label key={v}><input type="radio" checked={genre === v} onChange={() => setGenre(v)} /> {l}</label>)}
      </div></fieldset>
      <label className="block">本数 <input type="number" min={1} max={10} value={count} onChange={(e) => setCount(+e.target.value)} className={`${box} w-20`} /></label>
      <label className="block">尺 <select value={dur} onChange={(e) => setDur(e.target.value === "auto" ? "auto" : +e.target.value)} className={box}>
        <option value="auto">自動</option>{DURATIONS.map((d) => <option key={d} value={d}>{d}秒</option>)}</select></label>
      <fieldset><legend className="mb-1">投稿先</legend><div className="flex gap-4">
        {SNS.map(([v, l]) => <label key={v}><input type="checkbox" checked={sns.includes(v)} onChange={() => toggle(v)} /> {l}</label>)}</div></fieldset>
      <fieldset><legend className="mb-1">投稿方法</legend><div className="flex gap-4">
        {MODES.map(([v, l]) => <label key={v}><input type="radio" checked={mode === v} onChange={() => setMode(v)} /> {l}</label>)}</div></fieldset>
      <button onClick={run} className="rounded bg-red-600 px-6 py-3 font-bold">実行</button>
      {msg && <p className="text-sm text-zinc-300">{msg}</p>}
    </div>
  );
}
