"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { supabaseBrowser } from "@/lib/supabase/client";
import { Field } from "./ui";
import { Uploader } from "./Uploader";

const KINDS: [string, string, string][] = [["bgm", "BGM", "01_CommonAssets/BGM"], ["thumbnail", "サムネイル素材(背景画像)", "01_CommonAssets/Thumbnails"], ["sfx", "効果音", "01_CommonAssets/SoundEffects"], ["background", "背景", "01_CommonAssets/Backgrounds"], ["transition", "トランジション", "01_CommonAssets/Transitions"], ["overlay", "オーバーレイ", "01_CommonAssets/Overlays"], ["illustration", "イラスト", "01_CommonAssets/Illustrations"], ["motion", "モーショングラフィックス", "01_CommonAssets/MotionGraphics"]];
export function AssetUpload() {
  const r = useRouter(); const [kind, setKind] = useState("bgm"); const [f, setF] = useState({ source: "", source_url: "", creator: "", license_name: "", terms_url: "", credit_text: "", mood: "", commercial: false, youtube: false, tiktok: false, attribution: false, expires: "" });
  const k = KINDS.find((x) => x[0] === kind)!;
  return <div className="card p-3 grid sm:grid-cols-2 gap-3">
    <Field label="種類"><select className="inp" value={kind} onChange={(e) => setKind(e.target.value)}>{KINDS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
    {kind === "thumbnail" ? <Field label="使うサムネの雰囲気" hint="サムネイルの背景に使います(キャラとタイトルは自動で重ねます)。雰囲気が合う動画で優先して使います"><select className="inp" value={f.mood} onChange={(e) => setF({ ...f, mood: e.target.value })}>
      <option value="">どれでも</option><option value="horror">ホラー</option><option value="funny">面白い</option><option value="thread">まとめ風</option><option value="info">雑学・解説</option><option value="emotional">感動</option></select></Field>
      : <Field label="雰囲気(BGM)"><input className="inp" placeholder="calm / upbeat / tense / cinematic" value={f.mood} onChange={(e) => setF({ ...f, mood: e.target.value })} /></Field>}
    <Field label="入手元"><input className="inp" value={f.source} onChange={(e) => setF({ ...f, source: e.target.value })} /></Field><Field label="入手元URL"><input className="inp" value={f.source_url} onChange={(e) => setF({ ...f, source_url: e.target.value })} /></Field>
    <Field label="作者"><input className="inp" value={f.creator} onChange={(e) => setF({ ...f, creator: e.target.value })} /></Field><Field label="ライセンス名"><input className="inp" value={f.license_name} onChange={(e) => setF({ ...f, license_name: e.target.value })} /></Field>
    <Field label="利用規約URL"><input className="inp" value={f.terms_url} onChange={(e) => setF({ ...f, terms_url: e.target.value })} /></Field><Field label="利用期限(任意)"><input className="inp" type="date" value={f.expires} onChange={(e) => setF({ ...f, expires: e.target.value })} /></Field>
    <fieldset className="sm:col-span-2 flex flex-wrap gap-4 text-sm"><legend className="lbl">利用条件を確認して、使える範囲にチェック（未チェックは自動使用されません）</legend>
      {([["commercial", "商用利用OK"], ["youtube", "YouTubeでOK"], ["tiktok", "TikTokでOK"], ["attribution", "クレジット表記が必要"]] as const).map(([key, l]) => <label key={key} className="flex items-center gap-2"><input type="checkbox" checked={(f as any)[key]} onChange={(e) => setF({ ...f, [key]: e.target.checked })} />{l}</label>)}</fieldset>
    {f.attribution && <div className="sm:col-span-2"><Field label="クレジット文(概要欄に自動挿入)"><input className="inp" value={f.credit_text} onChange={(e) => setF({ ...f, credit_text: e.target.value })} /></Field></div>}
    <div className="sm:col-span-2"><Uploader path={k[2]} accept="audio/mpeg,audio/wav,video/mp4,image/png,image/jpeg,image/webp,font/ttf,font/otf" label="ファイルを選んで追加" onDone={async (u) => {
      const sb = supabaseBrowser(); const { data: dup } = await sb.from("assets").select("id,name").eq("sha256", u.sha256).maybeSingle(); if (dup) return `同じファイルが既に登録されています（${dup.name}）。重複登録はしません。`;
      const { data: a, error } = await sb.from("assets").insert({ name: u.name, kind: kind === "thumbnail" ? "background" : kind, tags: kind === "thumbnail" ? ["thumbnail"] : [], drive_file_id: u.id, sha256: u.sha256, mime: u.mime, size_bytes: u.size, source: f.source, source_url: f.source_url, creator: f.creator, mood: f.mood || null }).select("id").single(); if (error) return "登録できませんでした";
      await sb.from("asset_licenses").insert({ asset_id: a.id, license_name: f.license_name || "unknown", terms_url: f.terms_url || null, commercial_ok: f.commercial || null, youtube_ok: f.youtube || null, tiktok_ok: f.tiktok || null, attribution_required: f.attribution, credit_text: f.credit_text || null, expires_at: f.expires || null, checked_at: new Date().toISOString() });
      r.refresh(); return "追加しました。"; }} /></div></div>;
}
