"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { supabaseBrowser } from "@/lib/supabase/client";
import { ActionButton, Badge, Field, Spinner, StickySave } from "./ui";
import { Icon } from "@/components/Icon";

type St = { busy?: boolean; ok?: boolean; msg?: string };
/** 保存結果の表示: 処理中はスピナー、終わったら「保存しました」/「保存できませんでした（理由）」 */
function SaveStatus({ st }: { st: St }) {
  if (st.busy) return <p role="status" className="flex items-center gap-1.5 text-sm text-slate-300"><Spinner />保存中…</p>;
  if (!st.msg) return null; return <p role="status" className={`flex items-center gap-1.5 text-sm ${st.ok ? "text-emerald-300" : "text-rose-300"}`}><Icon name={st.ok ? "check" : "x"} />{st.msg}</p>;
}
function errText(e: { message?: string; code?: string } | null | undefined): string {
  const m = e?.message ?? ""; if (!m) return "原因不明のエラー";
  if (/JWT|auth|permission|row-level security|42501/i.test(m + (e?.code ?? ""))) return "権限がありません。ログインし直してください";
  if (/fetch|network/i.test(m)) return "通信できませんでした。接続を確認してください"; return m;
}
async function upsertSettings(rows: { key: string; value: unknown }[]): Promise<St> {
  try { const { error } = await supabaseBrowser().from("system_settings").upsert(rows); return error ? { ok: false, msg: `保存できませんでした（${errText(error)}）` } : { ok: true, msg: "保存しました" }; }
  catch (e) { return { ok: false, msg: `保存できませんでした（${errText(e as Error)}）` }; }
}

export function ChannelRow({ c }: { c: Record<string, any> }) {
  const r = useRouter(); const [st, setSt] = useState<St>({});
  const up = async (p: Record<string, unknown>) => { setSt({ busy: true }); try { const { error } = await supabaseBrowser().from("channels").update(p).eq("id", c.id); setSt(error ? { ok: false, msg: `保存できませんでした（${errText(error)}）` } : { ok: true, msg: "保存しました" }); } catch (e) { setSt({ ok: false, msg: `保存できませんでした（${errText(e as Error)}）` }); } r.refresh(); };
  return <div className="rounded-lg bg-[#0d1424] p-2.5 text-sm space-y-1.5"><div className="flex items-center justify-between gap-2"><span>{c.platform === "youtube" ? "YouTube" : "TikTok"}: {c.display_name}</span><Badge s={c.status} label={({ connected: "接続済み", expiring: "期限間近", expired: "認証切れ", disconnected: "未接続", paused: "停止中" } as Record<string, string>)[c.status]} /></div>
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs"><label className="flex items-center gap-1.5"><input type="checkbox" checked={c.auto_publish} onChange={(e) => up({ auto_publish: e.target.checked })} />自動投稿</label>
      <label className="flex items-center gap-1.5"><input type="checkbox" checked={c.api_audited} onChange={(e) => up({ api_audited: e.target.checked })} />API審査に合格済み</label>
      {c.platform === "tiktok" && <label className="flex items-center gap-1.5">方式 <select className="bg-transparent" value={c.tiktok_mode} onChange={(e) => up({ tiktok_mode: e.target.value })}><option value="inbox">受信箱へ転送（標準）</option><option value="direct" disabled={!c.api_audited}>直接投稿（審査後）</option></select></label>}
      </div>
    <SaveStatus st={st} />
    <div className="pt-1"><ActionButton danger url={`/api/channels/${c.id}/disconnect`} label={<span className="inline-flex items-center gap-1.5"><Icon name="plug" />接続を解除</span>} done="解除しました" confirm={`${c.platform === "youtube" ? "YouTube" : "TikTok"}「${c.display_name}」の接続を解除します。\n・${c.platform === "youtube" ? "Google" : "TikTok"}側の許可も取り消します\n・予約中の投稿は「未投稿」に戻ります（投稿履歴は残ります）\nよろしいですか？`} /></div>
    {c.growth_note && <p className="text-xs text-amber-300">{c.growth_note}</p>}
    {"handle" in c && <HandleField c={c} />}
    {c.platform === "youtube" && "promo_text" in c && <PromoField c={c} />}
    {!c.api_audited && <p className="text-xs text-amber-300">{c.platform === "youtube" ? "未審査のAPIでは動画が非公開になる場合があります。" : "未審査のため、公開投稿(Direct Post)は使わず受信箱へ転送します。"}</p>}</div>;
}

export function SettingsForm({ init }: { init: Record<string, any> }) {
  const [s, setS] = useState(init); const [st, setSt] = useState<Record<string, St>>({}); const [dirty, setDirty] = useState<string[]>([]);
  const set = (k: string, kk: string, v: unknown) => { setS((x) => ({ ...x, [k]: { ...x[k], [kk]: v } })); setDirty((d) => d.includes(k) ? d : [...d, k]); };
  async function save(...keys: string[]) { const id = keys.join("+"); setSt((x) => ({ ...x, [id]: { busy: true } })); const r = await upsertSettings(keys.map((key) => ({ key, value: s[key] }))); setSt((x) => ({ ...x, [id]: r })); if (r.ok) setDirty((d) => d.filter((k) => !keys.includes(k))); }
  const all = st.__all ?? {};
  async function saveAll() { setSt((x) => ({ ...x, __all: { busy: true } })); const r = await upsertSettings(dirty.map((key) => ({ key, value: s[key] }))); setSt((x) => ({ ...x, __all: r })); if (r.ok) setDirty([]); }
  const Save = ({ keys }: { keys: string[] }) => { const t = st[keys.join("+")] ?? {}; return <div className="space-y-1"><button type="button" className="btn inline-flex items-center gap-1.5 disabled:opacity-50" disabled={t.busy} onClick={() => save(...keys)}>{t.busy && <Spinner />}保存</button><SaveStatus st={t} /></div>; };
  const n = (k: string, kk: string, label: string, step = 1) => <Field label={label}><input className="inp" type="number" step={step} value={s[k]?.[kk] ?? ""} onChange={(e) => set(k, kk, +e.target.value)} /></Field>;
  return <div className="space-y-4">
    <div className="card p-3 space-y-3"><h3 className="font-bold">自動処理</h3><label className="flex items-center gap-2"><input type="checkbox" checked={!!s.automation?.paused} onChange={(e) => set("automation", "paused", e.target.checked)} /> すべての自動処理を一時停止する</label>
      <label className="flex items-center gap-2"><input type="checkbox" checked={s.automation?.auto_publish_youtube !== false} onChange={(e) => set("automation", "auto_publish_youtube", e.target.checked)} /> YouTubeへ自動投稿する</label>
      <div className="grid grid-cols-2 gap-3"><Field label="YouTubeの公開設定"><select className="inp" value={s.automation?.youtube_visibility ?? "private"} onChange={(e) => set("automation", "youtube_visibility", e.target.value)}><option value="private">非公開</option><option value="unlisted">限定公開</option><option value="public">公開（審査済みのみ有効）</option></select></Field>{n("automation", "publish_per_day", "1日の投稿上限(1チャンネル)")}</div><Field label="片方の媒体だけに投稿する限定動画の割合（%）" hint="YouTube/TikTokのどちらか一方だけに投稿する動画の割合。両方をフォローする理由になります（既定30%）"><input className="inp" type="number" min={0} max={100} step={5} value={Math.round(Number(s.automation?.exclusive_ratio ?? 0.3) * 100)} onChange={(e) => set("automation", "exclusive_ratio", Math.max(0, Math.min(100, +e.target.value)) / 100)} /></Field><Save keys={["automation"]} /></div>
    <div className="card p-3 space-y-3"><h3 className="font-bold">AI画像（キャラクターの表情・口・ポーズ差分の自動生成）</h3>
      {(() => { const M: [string, string, number][] = [["gemini-2.5-flash-image", "Gemini 2.5 Flash Image（旧・新規利用不可の場合あり・$0.039/枚）", 0.039], ["gemini-3.1-flash-lite-image", "Gemini 3.1 Flash-Lite Image（標準・約$0.034/枚）", 0.034],
          ["gemini-3.1-flash-image", "Gemini 3.1 Flash Image（高品質・約$0.067/枚）", 0.067], ["gemini-3-pro-image", "Gemini 3 Pro Image（最高品質・約$0.134/枚）", 0.134]];
        const cur = s.ai_image?.model ?? "gemini-3.1-flash-lite-image"; const known = M.some((m) => m[0] === cur);
        return <div className="grid sm:grid-cols-2 gap-3">
          <Field label="画像編集モデル" hint="料金は2026年12月時点の目安。1キャラ約19枚を最初の1回だけ生成"><select className="inp" value={known ? cur : "custom"} onChange={(e) => { const m = M.find((x) => x[0] === e.target.value); if (m) { set("ai_image", "model", m[0]); set("ai_image", "usd_per_image", m[2]); } else set("ai_image", "model", ""); }}>
            {M.map(([v, l]) => <option key={v} value={v}>{l}</option>)}<option value="custom">その他（モデル名を入力）</option></select></Field>
          {!known && <Field label="モデル名（Google AI Studioの表記）"><input className="inp" value={cur} placeholder="例: gemini-3.1-flash-image" onChange={(e) => set("ai_image", "model", e.target.value.trim())} /></Field>}
          {n("ai_image", "usd_per_image", "1枚あたりの料金（USD・予算計算用）", 0.001)}
          <Field label="顔認識に使うモデル（空欄=自動）"><input className="inp" value={s.ai_image?.vision_model ?? ""} placeholder="例: gemini-2.5-flash" onChange={(e) => set("ai_image", "vision_model", e.target.value.trim())} /></Field>
          <label className="flex items-center gap-2 text-sm sm:col-span-2"><input type="checkbox" checked={s.ai_image?.auto_variants !== false} onChange={(e) => set("ai_image", "auto_variants", e.target.checked)} /> モデル化のとき、足りない差分をAIで自動生成する</label>
          <p className="text-xs text-slate-400 sm:col-span-2">モデルを変えた後、作成済みの差分も新しいモデルで作り直すには、キャラ詳細の「AIの差分を作り直す」にチェックしてモデル化してください。費用はAI予算の「再生成・編集」枠から使います。</p>
          <div><Save keys={["ai_image"]} /></div></div>; })()}
    </div>
    <div className="card p-3 space-y-3"><h3 className="font-bold">動画</h3><div className="grid grid-cols-2 gap-3">{n("video", "min_sec", "最短(秒)")}{n("video", "max_sec", "最長(秒)")}<Field label="効果音の量" hint="素材ページで効果音を「驚き_」「疑問_」「決定_」「笑い_」「緊張_」「場面転換_」などの名前で登録すると、自作音の代わりに使います"><select className="inp" value={s.video?.sfx_level ?? "normal"} onChange={(e) => set("video", "sfx_level", e.target.value)}><option value="normal">おすすめ（場面に合う時だけ）</option><option value="many">多め</option><option value="max">とても多め</option><option value="light">控えめ</option><option value="off">なし</option></select></Field></div><Save keys={["video"]} /></div>
    <div className="card p-3 space-y-3"><h3 className="font-bold">AI動画（Gemini Omni）</h3><div className="grid grid-cols-2 gap-3"><Field label="モデルID"><input className="inp" value={s.ai_video?.model ?? ""} onChange={(e) => set("ai_video", "model", e.target.value)} /></Field>
      <Field label="解像度"><select className="inp" value={s.ai_video?.resolution ?? "720p"} onChange={(e) => set("ai_video", "resolution", e.target.value)}><option>360p</option><option>720p</option><option>1080p</option></select></Field>{n("ai_video", "seconds_per_video", "1本あたりの生成秒数(3〜15)")}{n("ai_video", "max_clips_per_video", "1本あたりの最大クリップ数")}</div>
      <p className="text-xs text-slate-500">Veo 3.1は2026年10月に提供終了のため使用できません。料金は公式の料金表で定期的に確認してください。</p><Save keys={["ai_video"]} /></div>
    <div className="card p-3 space-y-3"><h3 className="font-bold">伸ばす機能（YouTube・1日1回まとめて実行）</h3>
      {([["comment_reply", "コメントにAIが短く返信（荒らし・スパム・誹謗中傷には返信しない）"], ["first_comment", "投稿直後に問いかけのコメントを投稿（固定はAPIでは不可）"], ["playlists", "ジャンルごとの再生リストに自動で追加"],
        ["desc_links", "説明欄に関連動画・シリーズへのリンクを追加"], ["ab_titles", "伸びていない動画のタイトルを別案に差し替え、悪ければ戻す（A/B）"], ["ab_thumbnail", "A/Bのときサムネも作り直す（チャンネルの電話認証が必要）"],
        ["use_insights", "再生データの傾向を企画・台本・構成の選び方に反映"], ["cross_promo", "YouTubeとTikTokで相互に紹介（YouTubeの概要欄にTikTokのリンク、TikTokの投稿文にYouTubeの案内）"]] as const).map(([k, l]) =>
        <label key={k} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={s.growth?.[k] !== false} onChange={(e) => set("growth", k, e.target.checked)} /> {l}</label>)}
      <div className="grid grid-cols-2 gap-3">{n("growth", "reply_max_per_day", "1日の返信の上限（件）")}{n("growth", "reply_days", "返信する動画（公開から何日まで）")}
        {n("growth", "ab_after_days", "A/Bを始める（公開から何日後）")}{n("growth", "ab_eval_days", "A/Bの判定（何日後）")}{n("growth", "ab_threshold", "伸びていない基準（ジャンルの中央値の何倍未満）", 0.1)}</div>
      <p className="text-xs text-slate-500">YouTubeのAPIにはコメントへの「いいね」「ハート」が無いため、代わりに返信します。使うにはYouTubeをもう一度連携してください（権限の追加）。</p>
      <Save keys={["growth"]} /></div>
    <div className="card p-3 space-y-3"><h3 className="font-bold">AI予算 (USD)</h3><div className="grid grid-cols-2 gap-3">{n("ai_budget", "total", "月額上限", 0.5)}{n("ai_budget", "base", "基本生成", 0.1)}{n("ai_budget", "regen", "再生成・修正", 0.1)}{n("ai_budget", "reserve", "入力・テキスト・予備", 0.1)}</div><Save keys={["ai_budget"]} /></div>
    <div className="card p-3 space-y-3"><h3 className="font-bold">品質基準・保存</h3><div className="grid grid-cols-2 gap-3">{n("quality", "similarity_block", "重複とみなす類似度(0〜1)", 0.05)}{n("quality", "asr_min_ratio", "音声の一致率の下限", 0.01)}{n("storage", "min_free_gb", "Driveの最低空き容量(GB)")}</div><Save keys={["quality", "storage"]} /></div>
    <StickySave><button type="button" className="btn btn-acc inline-flex items-center gap-1.5 disabled:opacity-50" disabled={all.busy || !dirty.length} onClick={saveAll}>{all.busy ? <Spinner /> : <Icon name="save" />}{dirty.length ? `変更を保存（${dirty.length}項目）` : "変更なし"}</button><SaveStatus st={all} /></StickySave>
    </div>;
}

/** 概要欄に毎回載せる「自分の別チャンネル」の紹介文(チャンネルごと)。 */
function PromoField({ c }: { c: Record<string, any> }) {
  const [v, setV] = useState<string>(c.promo_text ?? ""); const [st, setSt] = useState<St>({});
  return <details className="text-xs rounded-lg border border-[#1f2a44] px-2.5 py-2"><summary className="cursor-pointer text-sm text-slate-200"><Icon name="note" className="w-4 h-4 mr-1 align-[-3px]" />概要欄に載せる別チャンネルの紹介{c.promo_text ? "（設定済み）" : "（タップして入力）"}</summary>
    <div className="mt-2 space-y-1.5"><textarea className="inp text-sm" rows={3} maxLength={1000} value={v} onChange={(e) => setV(e.target.value)} placeholder={"例:\n▼姉妹チャンネル「〇〇まとめ」\nhttps://www.youtube.com/@xxxx"} />
      <button type="button" className="btn inline-flex items-center gap-1.5 disabled:opacity-50" disabled={st.busy} onClick={async () => { setSt({ busy: true });
        try { const { error } = await supabaseBrowser().from("channels").update({ promo_text: v.trim() || null }).eq("id", c.id); setSt(error ? { ok: false, msg: `保存できませんでした（${errText(error)}）` } : { ok: true, msg: "保存しました（次の投稿から概要欄の最後に載ります）" }); }
        catch (e) { setSt({ ok: false, msg: `保存できませんでした（${errText(e as Error)}）` }); } }}>{st.busy && <Spinner />}保存</button><SaveStatus st={st} /></div></details>;
}

/** 相互紹介用のアカウント名(@から)。YouTubeは連携時に自動で入る。TikTokは一度だけ入力。 */
function HandleField({ c }: { c: Record<string, any> }) {
  const [v, setV] = useState<string>(c.handle ?? ""); const [st, setSt] = useState<St>({}); const tt = c.platform === "tiktok";
  const url = (h: string) => tt ? `https://www.tiktok.com/${h}` : `https://www.youtube.com/${h}`;
  return <div className="flex flex-wrap items-center gap-2 text-xs"><span className="text-slate-300">{tt ? "TikTokのユーザー名" : "YouTubeのハンドル"}</span>
    <input className="inp !min-h-9 !py-1 text-sm max-w-[220px]" value={v} onChange={(e) => setV(e.target.value)} placeholder="@username" />
    <button type="button" className="btn !min-h-9 !py-1 inline-flex items-center gap-1.5 disabled:opacity-50" disabled={st.busy} onClick={async () => { const h = v.trim() ? "@" + v.trim().replace(/^@+/, "") : "";
      setSt({ busy: true }); try { const { error } = await supabaseBrowser().from("channels").update({ handle: h || null, profile_url: h ? url(h) : null }).eq("id", c.id); setSt(error ? { ok: false, msg: `保存できませんでした（${errText(error)}）` } : { ok: true, msg: "保存しました（相互紹介に使います）" }); if (!error) setV(h); }
      catch (e) { setSt({ ok: false, msg: `保存できませんでした（${errText(e as Error)}）` }); } }}>{st.busy && <Spinner />}保存</button><SaveStatus st={st} /></div>;
}
