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

const inp = "rounded bg-zinc-900 border border-zinc-700 px-2 py-1 text-sm";
async function send(url: string, body: unknown, method = "POST") { const r = await fetch(url, { method, headers: { "content-type": "application/json" }, body: JSON.stringify(body) }); return r; }

export function RegenMenu({ videoId, sceneIdx }: { videoId: string; sceneIdx?: number }) {
  const r = useRouter(); const [msg, setMsg] = useState("");
  const items = sceneIdx == null ? [["script", "台本"], ["narration", "ナレーション"], ["subtitles", "字幕"], ["title", "タイトル"], ["description", "説明文"]] : [["scene", "このシーン"], ["image", "AI画像"], ["ai_video", "AI動画"]];
  return <span className="inline-flex gap-1 flex-wrap items-center">{items.map(([t, l]) => <button key={t} className="rounded bg-zinc-800 px-2 py-0.5 text-xs" onClick={async () => { const x = await send(`/api/videos/${videoId}/regen`, { target: t, sceneIdx }); setMsg(x.ok ? "再生成を開始しました（完了まで少し待ちます）" : "再生成できませんでした"); r.refresh(); }}>{l}を再生成</button>)}{msg && <span className="text-xs text-zinc-400">{msg}</span>}</span>;
}

type Acc = { id: string; platform: string; name: string; audited: boolean };
type Texts = Record<string, { title: string; description: string; hashtags: string }>;
export function PublishForm({ videoId, accounts, texts, aiFlag, blocked }: { videoId: string; accounts: Acc[]; texts: Texts; aiFlag: boolean; blocked: boolean }) {
  const r = useRouter(); const [sel, setSel] = useState<string[]>([]); const [t, setT] = useState(texts); const [when, setWhen] = useState("");
  const [tt, setTt] = useState<{ nickname: string; privacy: string[]; audited: boolean } | null>(null); const [vis, setVis] = useState(""); const [consent, setConsent] = useState(false); const [msg, setMsg] = useState("");
  const toggle = async (a: Acc) => { setSel((s) => (s.includes(a.id) ? s.filter((x) => x !== a.id) : [...s, a.id]));
    if (a.platform === "tiktok" && !tt) { const x = await fetch(`/api/tiktok?accountId=${a.id}`); if (x.ok) { const j = await x.json(); setTt(j); setVis(j.privacy[0] ?? ""); } else setMsg("TikTokの投稿設定を取得できませんでした。再接続してください。"); } };
  async function go() {
    const items = accounts.filter((a) => sel.includes(a.id)).map((a) => ({ platform: a.platform, accountId: a.id, title: t[a.platform].title, description: t[a.platform].description, hashtags: t[a.platform].hashtags.split(/\s+/).filter(Boolean),
      ...(a.platform === "tiktok" ? { visibility: vis, consent } : {}), ...(when ? { schedule: new Date(when).toISOString() } : {}) }));
    const x = await send("/api/posts", { videoId, items }); setMsg(x.ok ? (when ? "予約しました。" : "投稿を開始しました。") : "投稿できませんでした。入力内容と同意を確認してください。"); if (x.ok) r.refresh();
  }
  return <div className="space-y-4">
    {accounts.length === 0 && <p className="text-sm text-amber-400">接続済みのSNSがありません。「SNS」から接続してください。</p>}
    {accounts.map((a) => <div key={a.id} className="bg-zinc-900 rounded p-3 space-y-2">
      <label className="font-bold"><input type="checkbox" checked={sel.includes(a.id)} onChange={() => toggle(a)} /> {a.platform}（{a.name}）</label>
      {sel.includes(a.id) && <>
        <input className={`${inp} w-full`} value={t[a.platform].title} onChange={(e) => setT({ ...t, [a.platform]: { ...t[a.platform], title: e.target.value } })} />
        <textarea className={`${inp} w-full`} rows={4} value={t[a.platform].description} onChange={(e) => setT({ ...t, [a.platform]: { ...t[a.platform], description: e.target.value } })} />
        <input className={`${inp} w-full`} value={t[a.platform].hashtags} onChange={(e) => setT({ ...t, [a.platform]: { ...t[a.platform], hashtags: e.target.value } })} />
        {a.platform === "tiktok" && tt && <div className="text-sm space-y-1 border-t border-zinc-700 pt-2">
          <p>投稿先アカウント: <b>{tt.nickname}</b></p>
          <label>公開範囲 <select className={inp} value={vis} onChange={(e) => setVis(e.target.value)}>{tt.privacy.map((p) => <option key={p}>{p}</option>)}</select></label>
          {!tt.audited && <p className="text-amber-400">TikTokのAPI審査が未完了のため、非公開(PRIVATE)でのみ投稿できます。</p>}
          <label className="block"><input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} /> 上の投稿先・公開範囲・タイトル・動画の内容で投稿することに同意します</label></div>}
      </>}</div>)}
    <p className="text-sm text-zinc-400">AI生成コンテンツ表示: {aiFlag ? "あり（各SNSのAI表示フラグを自動設定）" : "なし"}</p>
    <label className="block text-sm">予約日時（空欄で今すぐ） <input type="datetime-local" className={inp} value={when} onChange={(e) => setWhen(e.target.value)} /></label>
    <button disabled={blocked || !sel.length} onClick={go} className="rounded bg-red-600 px-6 py-2 font-bold disabled:opacity-40">{when ? "予約する" : "投稿する"}</button>
    {blocked && <p className="text-sm text-red-400">収益化リスクチェックでBLOCKEDのため投稿できません。原因を解消して再生成してください。</p>}{msg && <p className="text-sm">{msg}</p>}</div>;
}

export function UploadForm() {
  const r = useRouter(); const [msg, setMsg] = useState("");
  return <form className="grid grid-cols-2 gap-2 bg-zinc-900 rounded p-3 text-sm" onSubmit={async (e) => { e.preventDefault(); const x = await fetch("/api/assets", { method: "POST", body: new FormData(e.currentTarget) }); setMsg(x.ok ? "追加しました。" : "追加できませんでした。形式(png/jpg/webp/mp4/mp3/wav)とサイズを確認してください。"); if (x.ok) r.refresh(); }}>
    <input type="file" name="file" required className="col-span-2" />
    <select name="kind" className={inp}><option value="image">画像</option><option value="video">動画</option><option value="bgm">BGM</option><option value="sfx">効果音</option></select>
    <input name="category" placeholder="分類（廃墟/病院/学校/地下/森/夜…）" className={inp} />
    <input name="source" placeholder="入手元" className={inp} /><input name="source_url" placeholder="入手元URL" className={inp} />
    <input name="creator" placeholder="作者" className={inp} /><input name="license" placeholder="ライセンス" className={inp} />
    <input name="license_url" placeholder="ライセンスURL" className={inp} />
    <select name="commercial_use" className={inp} defaultValue="needs_review"><option value="needs_review">要確認</option><option value="commercial_ok">商用利用可能</option><option value="commercial_ng">商用利用不可</option></select>
    <label className="col-span-2"><input type="checkbox" name="attribution_required" /> クレジット表記が必要</label>
    <button className="col-span-2 rounded bg-red-600 py-1.5">素材を追加</button>{msg && <p className="col-span-2 text-zinc-300">{msg}</p>}</form>;
}
export function VoiceForm() {
  const r = useRouter(); const [f, setF] = useState({ name: "", provider: "LocalTTS", commercial_use: "needs_review", rights: false }); const [msg, setMsg] = useState("");
  return <form className="flex flex-wrap gap-2 bg-zinc-900 rounded p-3 text-sm items-center" onSubmit={async (e) => { e.preventDefault(); const x = await send("/api/voices", f); setMsg(x.ok ? "追加しました。" : "追加できませんでした。「自分の声」は本人が権利を持つことの確認が必要です。"); if (x.ok) r.refresh(); }}>
    <input className={inp} placeholder="名前（通常/低音/怖い声/女性…）" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required />
    <select className={inp} value={f.provider} onChange={(e) => setF({ ...f, provider: e.target.value })}><option value="UserVoice">自分の声</option><option value="LocalTTS">ローカルTTS</option><option value="FreeTTS">無料TTS</option><option value="ExternalTTS">外部TTS</option></select>
    <select className={inp} value={f.commercial_use} onChange={(e) => setF({ ...f, commercial_use: e.target.value })}><option value="needs_review">要確認</option><option value="commercial_ok">商用利用可能</option><option value="commercial_ng">商用利用不可</option></select>
    {f.provider === "UserVoice" && <label><input type="checkbox" checked={f.rights} onChange={(e) => setF({ ...f, rights: e.target.checked })} /> 本人が権利を持つ声です</label>}
    <button className="rounded bg-red-600 px-3 py-1">追加</button>{msg && <span>{msg}</span>}</form>;
}
export function SourceForm({ genreId, fields = [] }: { genreId: string; fields?: [string, string][] }) {
  const r = useRouter(); const [meta, setMeta] = useState<Record<string, string>>({}); const [f, setF] = useState({ name: "", url: "", source_type: "web", license: "" }); const [msg, setMsg] = useState("");
  return <form className="flex flex-wrap gap-2 text-sm" onSubmit={async (e) => { e.preventDefault(); const x = await send("/api/sources", { ...f, genre_id: genreId, license: f.license || undefined, meta }); setMsg(x.ok ? "追加しました。" : "追加できませんでした。URLを確認してください（社内アドレスは登録できません）。"); if (x.ok) { setF({ name: "", url: "", source_type: "web", license: "" }); r.refresh(); } }}>
    <input className={inp} placeholder="名前" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required /><input className={inp} placeholder="URL" value={f.url} onChange={(e) => setF({ ...f, url: e.target.value })} required />
    <select className={inp} value={f.source_type} onChange={(e) => setF({ ...f, source_type: e.target.value })}>{["web", "wiki", "news", "bbs", "archive"].map((x) => <option key={x}>{x}</option>)}</select>
    <input className={inp} placeholder="ライセンス(例 CC BY-SA 3.0)" value={f.license} onChange={(e) => setF({ ...f, license: e.target.value })} />{fields.map(([k, l]) => <input key={k} className={inp} placeholder={l} value={meta[k] ?? ""} onChange={(e) => setMeta({ ...meta, [k]: e.target.value })} />)}<button className="rounded bg-zinc-700 px-3">追加</button>{msg && <span>{msg}</span>}</form>;
}
export function GenreSettings({ g }: { g: { id: string; videos_per_day: number; post_times: string; subtitle_style: string; script_prompt: string } }) {
  const r = useRouter(); const [f, setF] = useState(g); const [msg, setMsg] = useState("");
  return <form className="space-y-2 text-sm" onSubmit={async (e) => { e.preventDefault(); const x = await send("/api/genres", { id: g.id, videos_per_day: +f.videos_per_day, post_times: f.post_times.split(/[\s,]+/).filter(Boolean), subtitle_style: f.subtitle_style, script_prompt: f.script_prompt }, "PATCH"); setMsg(x.ok ? "保存しました。" : "保存できませんでした。時刻は 12:00 の形式で入力してください。"); if (x.ok) r.refresh(); }}>
    <label className="block">1日の本数 <input type="number" min={0} max={20} className={`${inp} w-20`} value={f.videos_per_day} onChange={(e) => setF({ ...f, videos_per_day: +e.target.value })} /></label>
    <label className="block">投稿時刻（スペース区切り） <input className={inp} value={f.post_times} onChange={(e) => setF({ ...f, post_times: e.target.value })} /></label>
    <label className="block">字幕スタイル <select className={inp} value={f.subtitle_style} onChange={(e) => setF({ ...f, subtitle_style: e.target.value })}>{[["clinical", "無機質"], ["eerie", "不気味"], ["documentary", "ドキュメンタリー風"], ["bbs", "掲示板風"], ["plain", "標準"]].map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
    <label className="block">台本の追加指示 <textarea rows={3} className={`${inp} w-full`} value={f.script_prompt} onChange={(e) => setF({ ...f, script_prompt: e.target.value })} /></label>
    <button className="rounded bg-red-600 px-4 py-1.5">保存</button> {msg}</form>;
}
export function SettingsForm({ init }: { init: { full_auto: boolean; retention_days: number; default_duration: string } }) {
  const r = useRouter(); const [f, setF] = useState(init); const [msg, setMsg] = useState("");
  return <form className="space-y-3 text-sm" onSubmit={async (e) => { e.preventDefault(); const x = await send("/api/settings", { ...f, retention_days: +f.retention_days }); setMsg(x.ok ? "保存しました。" : "保存できませんでした。"); if (x.ok) r.refresh(); }}>
    <label className="block"><input type="checkbox" checked={f.full_auto} onChange={(e) => setF({ ...f, full_auto: e.target.checked })} /> <b>自動運用をONにする</b>（指定時刻にネタ収集→制作→チェック→投稿まで自動）</label>
    <label className="block">既定の尺 <select className={inp} value={f.default_duration} onChange={(e) => setF({ ...f, default_duration: e.target.value })}>{["auto", "70", "90", "120", "150", "180"].map((d) => <option key={d} value={d}>{d === "auto" ? "自動" : `${d}秒`}</option>)}</select></label>
    <label className="block">完成動画の保存期間 <select className={inp} value={f.retention_days} onChange={(e) => setF({ ...f, retention_days: +e.target.value })}><option value={7}>7日</option><option value={30}>30日</option><option value={90}>90日</option><option value={0}>無期限</option></select></label>
    <button className="rounded bg-red-600 px-4 py-1.5">保存</button> {msg}</form>;
}
