"use client";
import { useEffect, useState } from "react";
import { supabaseBrowser } from "@/lib/supabase/client";
import { DEFAULT_SPEAKERS, findVoice, voiceCredit, type Speaker } from "@/lib/voices";
import { api, Spinner } from "./ui";

/** VOICEVOXの声をモデル名＋スタイルで選ぶ（内部では話者IDを保存）。クレジット表記も自動入力。 */
export function VoicePicker({ value, onChange }: { value: number; onChange: (id: number, credit: string) => void }) {
  const [list, setList] = useState<Speaker[]>(DEFAULT_SPEAKERS); const [synced, setSynced] = useState<string | null>(null); const [busy, setBusy] = useState(false); const [msg, setMsg] = useState("");
  useEffect(() => { supabaseBrowser().from("system_settings").select("value").eq("key", "voicevox_speakers").maybeSingle().then(({ data }) => { const v = data?.value as { list?: Speaker[]; synced_at?: string } | undefined; const ok = (v?.list ?? []).filter((sp) => sp?.name && Array.isArray(sp.styles) && sp.styles.some((st) => typeof st?.id === "number")).map((sp) => ({ ...sp, styles: sp.styles.filter((st) => typeof st?.id === "number") }));
    if (ok.length) { setList(ok); setSynced(v?.synced_at ?? null); } }); }, []);
  const safe = list.length ? list : DEFAULT_SPEAKERS; const cur = findVoice(safe, value) ?? { speaker: safe[0], style: safe[0].styles[0] };
  const pick = (sp: Speaker, id: number) => onChange(id, voiceCredit(sp.name));
  return <div className="space-y-2">
    <div className="grid grid-cols-2 gap-2">
      <label className="block"><span className="lbl">声（モデル）</span><select className="inp" value={cur.speaker.name} onChange={(e) => { const sp = safe.find((x) => x.name === e.target.value); if (!sp) return; pick(sp, sp.styles[0].id); }}>{safe.map((sp) => <option key={sp.name} value={sp.name}>{sp.name}</option>)}</select></label>
      <label className="block"><span className="lbl">スタイル</span><select className="inp" value={cur.style.id} onChange={(e) => pick(cur.speaker, +e.target.value)}>{cur.speaker.styles.map((st) => <option key={st.id} value={st.id}>{st.name}</option>)}</select></label></div>
    <div className="flex flex-wrap items-center gap-2 text-xs text-slate-400"><span>クレジット: {voiceCredit(cur.speaker.name)}{synced ? ` ・ 一覧更新 ${new Date(synced).toLocaleDateString("ja-JP")}` : " ・ 標準の一覧"}</span>
      <button type="button" className="underline disabled:opacity-50 inline-flex items-center gap-1" disabled={busy} onClick={async () => { setBusy(true); const x = await api("/api/voices/sync", "POST"); setBusy(false); setMsg(x.ok ? "取得を開始しました（2〜3分後に再読み込み）" : x.data?.message ?? "開始できませんでした"); }}>{busy && <Spinner className="h-3 w-3" />}最新の声一覧を取得</button>{msg && <span role="status">{msg}</span>}</div>
    <p className="text-xs text-slate-500">各声の利用規約（クレジット表記など）を確認してください。</p></div>;
}
