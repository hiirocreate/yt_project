"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { api, Spinner } from "./ui";
import { Icon } from "./Icon";

type Info = { nickname?: string; username?: string; avatar?: string; privacy: string[]; commentOff: boolean; duetOff: boolean; stitchOff: boolean; maxSec: number | null };
const PRIV: Record<string, string> = { PUBLIC_TO_EVERYONE: "全員に公開", MUTUAL_FOLLOW_FRIENDS: "友達(相互フォロー)", FOLLOWER_OF_CREATOR: "フォロワー", SELF_ONLY: "自分だけ" };

/** TikTokへ直接投稿(PC・スマホどちらでも)。TikTokの直接投稿の決まりに合わせた画面:
 *  投稿先アカウントの表示 / 公開範囲は毎回自分で選ぶ(初期値なし) / コメント・デュエット・ステッチは初期オフ(アカウントで無効なら選べない) /
 *  商用コンテンツの表示 / 音楽利用の確認への同意文 / 動画のプレビュー / 説明文は編集できる。 */
export function TikTokDirectPost({ id, videoFileId, caption, durationSec }: { id: string; videoFileId?: string | null; caption: string; durationSec?: number | null }) {
  const r = useRouter(); const [open, setOpen] = useState(false); const [info, setInfo] = useState<Info | null>(null); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  const [cap, setCap] = useState(caption); const [priv, setPriv] = useState(""); const [cm, setCm] = useState(false); const [du, setDu] = useState(false); const [stc, setStc] = useState(false);
  const [biz, setBiz] = useState(false); const [own, setOwn] = useState(false); const [paid, setPaid] = useState(false); const [done, setDone] = useState("");
  async function start() {
    setOpen(true); setErr(""); setInfo(null); setDone("");
    const x = await api(`/api/tiktok/creator?id=${id}`, "GET"); if (!x.ok) { setErr(x.data?.message ?? "TikTokの情報を取得できませんでした"); return; }
    setInfo(x.data as Info);
  }
  const tooLong = !!(info?.maxSec && durationSec && durationSec > info.maxSec);
  const bizBad = biz && !own && !paid; const paidSelf = paid && priv === "SELF_ONLY";
  const ready = !!info && !!priv && !tooLong && !bizBad && !paidSelf && cap.length <= 2200 && !busy;
  async function post() {
    setBusy(true); setErr("");
    const x = await api("/api/publish/approve", "POST", { id, now: true, direct: true, consent: true, privacy: priv, caption: cap, allow_comment: cm, allow_duet: du, allow_stitch: stc, brand_organic: biz && own, brand_content: biz && paid });
    setBusy(false); if (!x.ok) { setErr(x.data?.message ?? "投稿を開始できませんでした"); return; }
    setDone("投稿を開始しました。TikTok側の処理に数分かかります（終わるとこの画面の状態が「投稿成功」になります）。"); r.refresh();
  }
  if (!open) return <button type="button" className="btn btn-acc inline-flex items-center gap-1.5" onClick={start}><Icon name="upload" />TikTokに直接投稿</button>;
  return <div className="w-full rounded-xl border border-[var(--line)] bg-[#0d1424] p-3 space-y-3 text-sm">
    <div className="flex items-center justify-between"><b>TikTokに投稿</b><button type="button" aria-label="閉じる" className="btn !min-h-8 !px-2" onClick={() => setOpen(false)}><Icon name="x" /></button></div>
    {!info && !err && <p className="flex items-center gap-2 text-slate-300"><Spinner />投稿先のTikTokアカウントを確認しています…</p>}
    {err && <p role="alert" className="text-rose-300">{err}</p>}
    {info && <>
      <div className="flex items-center gap-2">{info.avatar && <img src={info.avatar} alt="" className="w-9 h-9 rounded-full" />}<div><div className="font-medium">{info.nickname}</div>{info.username && <div className="text-xs text-slate-400">@{info.username}</div>}</div></div>
      <div className="grid sm:grid-cols-[160px_1fr] gap-3">
        {videoFileId && <video className="rounded-lg bg-black w-full max-w-[160px] aspect-[9/16]" src={`/api/media/${videoFileId}`} controls playsInline preload="metadata" />}
        <div className="space-y-3">
          <label className="block"><span className="lbl">説明文・ハッシュタグ（{cap.length}/2200）</span><textarea className="inp" rows={5} value={cap} onChange={(e) => setCap(e.target.value)} /></label>
          <label className="block"><span className="lbl">公開範囲（毎回選んでください）</span><select className="inp" value={priv} onChange={(e) => setPriv(e.target.value)} required>
            <option value="" disabled>選んでください</option>{info.privacy.map((p) => <option key={p} value={p} disabled={paid && p === "SELF_ONLY"}>{PRIV[p] ?? p}</option>)}</select></label>
          {info.privacy.length === 1 && info.privacy[0] === "SELF_ONLY" && <p className="text-xs text-amber-300">TikTokの審査が通るまでは「自分だけ」でしか投稿できません。</p>}
          <fieldset className="flex flex-wrap gap-x-4 gap-y-1"><legend className="lbl">視聴者に許可すること</legend>
            <label className={`flex items-center gap-1.5 ${info.commentOff ? "opacity-50" : ""}`}><input type="checkbox" disabled={info.commentOff} checked={cm} onChange={(e) => setCm(e.target.checked)} />コメント</label>
            <label className={`flex items-center gap-1.5 ${info.duetOff ? "opacity-50" : ""}`}><input type="checkbox" disabled={info.duetOff} checked={du} onChange={(e) => setDu(e.target.checked)} />デュエット</label>
            <label className={`flex items-center gap-1.5 ${info.stitchOff ? "opacity-50" : ""}`}><input type="checkbox" disabled={info.stitchOff} checked={stc} onChange={(e) => setStc(e.target.checked)} />ステッチ</label></fieldset>
          <div className="space-y-1"><label className="flex items-center gap-1.5"><input type="checkbox" checked={biz} onChange={(e) => { setBiz(e.target.checked); if (!e.target.checked) { setOwn(false); setPaid(false); } }} />商用コンテンツであることを表示する</label>
            {biz && <div className="pl-5 space-y-1 text-xs"><label className="flex items-center gap-1.5"><input type="checkbox" checked={own} onChange={(e) => setOwn(e.target.checked)} />自分のブランド（自分の商品・サービスの宣伝）</label>
              <label className="flex items-center gap-1.5"><input type="checkbox" checked={paid} onChange={(e) => setPaid(e.target.checked)} />ブランドコンテンツ（他社からの依頼・提供）</label>
              {bizBad && <p className="text-amber-300">どちらかを選んでください。</p>}{paidSelf && <p className="text-amber-300">ブランドコンテンツは「自分だけ」には設定できません。</p>}
              <p className="text-slate-400">{paid ? "「有料パートナーシップ」と表示されます。" : own ? "「プロモーション」と表示されます。" : ""}</p></div>}</div>
          {tooLong && <p className="text-amber-300">この動画({Math.round(durationSec!)}秒)はこのアカウントの上限({info.maxSec}秒)を超えています。</p>}
          <p className="text-xs text-slate-400">投稿すると、TikTokの<a className="underline" href="https://www.tiktok.com/legal/page/global/music-usage-confirmation/en" target="_blank" rel="noreferrer">音楽利用の確認</a>{paid && <>と<a className="underline" href="https://www.tiktok.com/legal/page/global/bc-policy/en" target="_blank" rel="noreferrer">ブランドコンテンツポリシー</a></>}に同意したことになります。</p>
          <button type="button" className="btn btn-acc inline-flex items-center gap-1.5 disabled:opacity-50" disabled={!ready} onClick={post}>{busy ? <Spinner /> : <Icon name="upload" />}この内容で投稿する</button>
          {done && <p role="status" className="text-emerald-300">{done}</p>}
        </div></div></>}
  </div>;
}
