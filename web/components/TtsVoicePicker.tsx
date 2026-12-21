"use client";
import { useEffect, useRef, useState } from "react";
import { LANGS, TTS_FEMALE, TTS_VOICES } from "@/lib/lang";
import { api, Spinner } from "./ui";

/** 外国語チャンネル用の声(Gemini TTS): 声(女性/男性で分類)・話し方(英語の演技指示)・試聴。 */
export function TtsVoicePicker({ voice, style, onChange, lang: lang0, showStyle = true }: { voice?: string; style?: string; onChange: (voice: string | undefined, style: string | undefined) => void; lang?: string; showStyle?: boolean }) {
  const [lang, setLang] = useState(lang0 && lang0 !== "ja" ? lang0 : "en"); const [busy, setBusy] = useState(false); const [msg, setMsg] = useState(""); const [src, setSrc] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null); useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);
  useEffect(() => { setSrc(null); }, [voice, style, lang]);
  const group = (female: boolean) => TTS_VOICES.filter(([k]) => TTS_FEMALE.has(k) === female);
  async function preview() {
    setBusy(true); setMsg(""); setSrc(null);
    const r = await api("/api/voices/preview", "POST", { voice: voice || "Kore", lang, style: style ?? "" });
    if (!r.ok) { setBusy(false); setMsg(r.data?.message ?? "試聴を作れませんでした"); return; }
    if (r.data.file_id) { setBusy(false); setSrc(`/api/media/${r.data.file_id}`); return; }
    setMsg(r.data.message ?? "作成中…"); const key = r.data.key as string; let n = 0;
    const poll = async () => {
      const x = await api(`/api/voices/preview?key=${encodeURIComponent(key)}`, "GET");
      if (x.ok && x.data.file_id) { setBusy(false); setMsg(""); setSrc(`/api/media/${x.data.file_id}`); return; }
      if (++n > 60) { setBusy(false); setMsg("まだできていません。少し後でもう一度押してください"); return; }
      timer.current = setTimeout(poll, 6000);
    };
    timer.current = setTimeout(poll, 8000);
  }
  return <div className="grid gap-2">
    <select className="inp" aria-label="外国語の声" value={voice ?? ""} onChange={(e) => onChange(e.target.value || undefined, style)}>
      <option value="">おまかせ（言語ごとの標準の声）</option>
      <optgroup label="女性の声">{group(true).map(([k, d]) => <option key={k} value={k}>{k}（{d}）</option>)}</optgroup>
      <optgroup label="男性の声">{group(false).map(([k, d]) => <option key={k} value={k}>{k}（{d}）</option>)}</optgroup>
    </select>
    {showStyle && <label className="block"><span className="lbl">外国語での話し方（英語で。任意）</span>
      <input className="inp" value={style ?? ""} maxLength={200} onChange={(e) => onChange(voice, e.target.value || undefined)} placeholder="例: shy young girl, soft and slightly nervous voice" />
      <span className="text-xs text-slate-500">声の演技の指示です（読み上げられません）。場面の感情（驚き・悲しみなど）は自動で足されます。</span></label>}
    <div className="flex flex-wrap items-center gap-2">
      <select className="inp w-auto" aria-label="試聴の言語" value={lang} onChange={(e) => setLang(e.target.value)}>{Object.entries(LANGS).filter(([k]) => k !== "ja").map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select>
      <button type="button" className="btn" disabled={busy} onClick={preview}>{busy ? <Spinner /> : null}試聴する</button>
      {msg && <span role="status" className="text-xs text-slate-400">{msg}</span>}
    </div>
    {src && <audio controls autoPlay src={src} className="w-full" />}
  </div>;
}
