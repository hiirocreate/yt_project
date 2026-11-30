"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { supabaseBrowser } from "@/lib/supabase/client";
import { ActionButton, api, Field } from "./ui";
import { Uploader } from "./Uploader";

export function NewCharacter({ genres }: { genres: { id: string; name: string }[] }) {
  const r = useRouter(); const [name, setName] = useState(""); const [sel, setSel] = useState<string[]>([]); const [msg, setMsg] = useState("");
  return <form className="card p-3 space-y-3" onSubmit={async (e) => { e.preventDefault(); const x = await api("/api/characters", "POST", { name, genre_ids: sel }); x.ok ? r.push(`/characters/${x.data.id}`) : setMsg(x.data?.message ?? "登録できませんでした"); }}>
    <Field label="新しいキャラクターの名前"><input className="inp" value={name} onChange={(e) => setName(e.target.value)} required /></Field>
    <div className="flex flex-wrap gap-2">{genres.map((g) => <button type="button" key={g.id} aria-pressed={sel.includes(g.id)} className={`btn ${sel.includes(g.id) ? "btn-acc" : ""}`} onClick={() => setSel((s) => (s.includes(g.id) ? s.filter((x) => x !== g.id) : [...s, g.id]))}>{g.name}</button>)}</div>
    <button className="btn btn-acc">登録して次へ</button>{msg && <p className="text-sm text-amber-300">{msg}</p>}</form>;
}

export const LABELS: [string, string][] = [["base", "基本イラスト（通常・口を閉じた状態）"], ["mouth_open", "口：大きく開いた"], ["mouth_small", "口：小さく開いた"], ["mouth_wide", "口：横に広げた"], ["mouth_round", "口：丸い"], ["mouth_closed", "口：閉じた（任意）"],
  ["eyes_closed", "目を閉じた状態"], ["expr_smile", "表情：笑顔"], ["expr_surprise", "表情：驚き"], ["expr_confused", "表情：困惑"], ["expr_serious", "表情：真剣"], ["expr_sad", "表情：悲しみ"], ["expr_angry", "表情：怒り"],
  ["pose_explain", "ポーズ：解説"], ["pose_point", "ポーズ：指差し"], ["pose_think", "ポーズ：考える"], ["pose_joy", "ポーズ：喜ぶ"], ["pose_trouble", "ポーズ：困る"], ["pose_surprise", "ポーズ：驚く"]];

export const PROMPTS = {
  base: "オリジナルの2Dアニメ調キャラクターを1体作成してください。正面向き、腰から上、背景は透過（無理なら単色の白）、顔のパーツが髪や小物で隠れないこと、腕は体と大きく重ならない、装飾は少なめ。既存のキャラクターや実在の人物に似せないでください。",
  variant: "添付した基本キャラクターと同じデザイン（髪型・目の色・顔の形・衣装・装飾・体格・画角・位置・サイズ）を完全に維持したまま、【口を大きく開けた】状態だけを変えた画像を1枚作成してください。背景は同じ、構図は変更しないでください。",
};

export function OriginalsPanel({ characterId, rows }: { characterId: string; rows: { id: string; label: string | null; name: string; drive_file_id: string; kind: string }[] }) {
  const r = useRouter(); const [label, setLabel] = useState("base"); const [copy, setCopy] = useState("");
  const used = new Set(rows.map((x) => x.label));
  return <div className="space-y-3">
    <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">{rows.map((x) => <figure key={x.id} className="card p-2 text-xs"><img src={`/api/media/${x.drive_file_id}`} alt={x.label ?? x.name} className="w-full h-32 object-contain bg-[repeating-conic-gradient(#222_0_25%,#2c2c2c_0_50%)_50%/16px_16px] rounded" loading="lazy" /><figcaption className="mt-1 truncate">{LABELS.find((l) => l[0] === x.label)?.[1] ?? x.label}</figcaption></figure>)}</div>
    <div className="card p-3 space-y-2"><Field label="登録する画像の種類"><select className="inp" value={label} onChange={(e) => setLabel(e.target.value)}>{LABELS.map(([v, l]) => <option key={v} value={v}>{l}{used.has(v) ? "（登録済み・追加で別ファイル）" : ""}</option>)}</select></Field>
      <Uploader path={`06_Characters/${characterId}`} accept="image/png,image/webp,image/jpeg" label="画像を選んで登録" onDone={async (u) => {
        const sb = supabaseBrowser(); const { data: c } = await sb.from("characters").select("code").eq("id", characterId).single();
        if (u.width && Math.min(u.width, u.height ?? 0) < 640) return "解像度が低すぎます(短辺640px以上)。もう一度生成してください。";
        const { error } = await sb.from("character_assets").insert({ character_id: characterId, kind: label === "base" ? "original" : "variant", name: u.name, label, drive_file_id: u.id, sha256: u.sha256, width: u.width, height: u.height, source: "chatgpt", meta: { code: c?.code } });
        if (error) return "登録できませんでした"; r.refresh(); return "登録しました。"; }} />
      <p className="text-xs text-slate-500">差分（口・目・表情・ポーズ）は、基本イラストと同じデザイン・同じ構図で生成してください。無い場合は自動合成されます（確認・調整が必要）。</p></div>
    <details className="card p-3 text-sm"><summary className="cursor-pointer">ChatGPTに依頼する文章の例（コピーして使えます）</summary>
      {(["base", "variant"] as const).map((k) => <div key={k} className="mt-2"><div className="text-xs text-slate-400">{k === "base" ? "基本イラスト" : "差分（口・表情・ポーズなど）"}</div><p className="text-xs bg-slate-900 rounded p-2 mt-1">{PROMPTS[k]}</p>
        <button className="btn mt-1 text-xs" onClick={async () => { await navigator.clipboard.writeText(PROMPTS[k]); setCopy(k); }}>{copy === k ? "コピーしました" : "コピー"}</button></div>)}</details></div>;
}

export function RightsPanel({ characterId, character, rights }: { characterId: string; character: Record<string, any>; rights: Record<string, any>[] }) {
  const r = useRouter(); const il = rights.find((x) => x.kind === "illustration") ?? {}; const [f, setF] = useState({ holder: il.holder ?? "", license: il.license ?? "", terms_url: il.terms_url ?? "", commercial_ok: il.commercial_ok ?? true, credit_text: il.credit_text ?? "", originality_checked: il.originality_checked ?? false });
  const [v, setV] = useState<Record<string, any>>(character.voice ?? {}); const [per, setPer] = useState(character.personality ?? ""); const [lay, setLay] = useState(character.layout_default ?? "left"); const [msg, setMsg] = useState("");
  return <form className="space-y-3" onSubmit={async (e) => { e.preventDefault(); const sb = supabaseBrowser();
    const a = await sb.from("characters").update({ voice: v, personality: per, layout_default: lay }).eq("id", characterId);
    const b = il.id ? await sb.from("character_rights").update({ ...f, kind: "illustration" }).eq("id", il.id) : await sb.from("character_rights").insert({ ...f, kind: "illustration", character_id: characterId });
    setMsg(a.error || b.error ? "保存できませんでした" : "保存しました"); r.refresh(); }}>
    <div className="card p-3 grid sm:grid-cols-2 gap-3"><h3 className="font-bold sm:col-span-2">イラストの権利</h3><Field label="権利者"><input className="inp" value={f.holder} onChange={(e) => setF({ ...f, holder: e.target.value })} /></Field><Field label="ライセンス/利用条件"><input className="inp" value={f.license} onChange={(e) => setF({ ...f, license: e.target.value })} placeholder="例: 自作(ChatGPT生成・商用利用可の範囲で使用)" /></Field>
      <Field label="規約のURL"><input className="inp" value={f.terms_url} onChange={(e) => setF({ ...f, terms_url: e.target.value })} /></Field><Field label="クレジット表記(概要欄に自動挿入)"><input className="inp" value={f.credit_text} onChange={(e) => setF({ ...f, credit_text: e.target.value })} /></Field>
      <label className="flex items-center gap-2"><input type="checkbox" checked={f.commercial_ok} onChange={(e) => setF({ ...f, commercial_ok: e.target.checked })} /> 商用利用できる</label>
      <label className="flex items-center gap-2"><input type="checkbox" checked={f.originality_checked} onChange={(e) => setF({ ...f, originality_checked: e.target.checked })} /> 既存キャラクター・著名人に似ていないことを確認した</label></div>
    <div className="card p-3 grid grid-cols-2 gap-3"><h3 className="font-bold col-span-2">声（VOICEVOX）とキャラ設定</h3>
      <Field label="話者ID"><input className="inp" type="number" value={v.speaker ?? 3} onChange={(e) => setV({ ...v, speaker: +e.target.value })} /></Field><Field label="クレジット"><input className="inp" value={v.credit ?? ""} placeholder="VOICEVOX:四国めたん" onChange={(e) => setV({ ...v, credit: e.target.value })} /></Field>
      <Field label="話速"><input className="inp" type="number" step="0.05" value={v.speed ?? 1.05} onChange={(e) => setV({ ...v, speed: +e.target.value })} /></Field><Field label="標準レイアウト"><select className="inp" value={lay} onChange={(e) => setLay(e.target.value)}>{[["left", "左"], ["right", "右"], ["bottom", "下部"], ["center", "中央"], ["small", "小さめ"]].map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
      <div className="col-span-2"><Field label="口調・性格（台本に反映）"><textarea className="inp" rows={2} value={per} onChange={(e) => setPer(e.target.value)} /></Field></div></div>
    <button className="btn btn-acc">保存</button>{msg && <span role="status" className="ml-3 text-sm text-emerald-300">{msg}</span>}</form>;
}

export function BuildPanel({ characterId }: { characterId: string }) {
  const [fb, setFb] = useState(["", "", "", ""]);
  return <div className="card p-3 space-y-2"><p className="text-sm">登録した画像から、背景透過・パーツ分離・口形/まぶた/表情/ポーズ・プレビューまで自動で作ります（新しい版として保存され、過去の版や動画には影響しません）。</p>
    <details className="text-sm"><summary className="cursor-pointer text-slate-300">顔の位置を手動で指定する（自動推定がずれる場合）</summary><div className="grid grid-cols-4 gap-2 mt-2">{["x1", "y1", "x2", "y2"].map((l, i) => <Field key={l} label={l}><input className="inp" inputMode="numeric" value={fb[i]} onChange={(e) => setFb(fb.map((x, j) => (j === i ? e.target.value : x)))} /></Field>)}</div><p className="text-xs text-slate-500 mt-1">基本イラストの顔の範囲(ピクセル)。空欄なら自動。</p></details>
    <ActionButton url={`/api/characters/${characterId}/build`} body={fb.every((x) => x !== "" && !isNaN(+x)) ? { face_box: fb.map(Number) } : {}} label="モデルを作る（自動）" done="開始しました。完了まで数分かかります。" acc /></div>;
}
