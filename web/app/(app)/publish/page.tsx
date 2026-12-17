import Link from "next/link";
import { supabaseServer } from "@/lib/supabase/server";
import { ActionButton, Badge, Section } from "@/components/ui";
import { fmtDate, PUB_STATUS } from "@/lib/labels";
import { AutoRefresh } from "@/components/Progress";
import { CopyText } from "@/components/CopyText";
import { TikTokDirectPost } from "@/components/TikTokDirectPost";
import { isPublishing, PublishBar } from "@/components/PublishBar";
import { JaNote, LangBadge } from "@/components/LangNote";
import { langOf } from "@/lib/lang";

// TikTokを開く: https のリンクならiPhone/Androidはアプリが開き(入っていれば)、PCはブラウザで開く。動画はAPIで既にTikTokへ転送済みなので、端末への保存は不要。
const TT_OPEN = "https://www.tiktok.com/";

export default async function Publish() {
  const sb = await supabaseServer();
  const { data } = await sb.from("publishing_jobs").select("*, video_projects(id,title,contains_ai,status,topic,final_drive_file_id,duration_sec,genres(*)), channels(display_name,api_audited,tiktok_mode)").neq("status", "published").order("scheduled_at"); const rows = (data ?? []) as any[];
  const { data: done } = await sb.from("publishing_jobs").select("*, video_projects(title)").eq("status", "published").order("published_at", { ascending: false }).limit(10);
  const making = (r: any) => !["ready", "published"].includes(r.video_projects?.status ?? "ready");      // 作り直し中(新しい動画の完成待ち)
  const tt = rows.filter((r) => r.platform === "tiktok" && ["tiktok_confirm_wait", "tiktok_transferring", "api_transfer_wait", "tiktok_post_wait"].includes(r.status));
  const { data: metas } = await sb.from("metadata").select("project_id,caption,hashtags").eq("platform", "tiktok").in("project_id", rows.filter((r) => r.platform === "tiktok").map((r) => r.project_id).concat(["00000000-0000-0000-0000-000000000000"]));
  const capOf = (pid: string) => { const m = (metas ?? []).find((x: any) => x.project_id === pid) as any; if (!m) return ""; const tags = (m.hashtags ?? []).filter((h: string) => h && !(m.caption ?? "").includes(h)).join(" "); return [m.caption ?? "", tags].filter(Boolean).join("\n"); };
  const yt = rows.filter((r) => r.platform === "youtube"); const other = rows.filter((r) => r.platform === "tiktok" && !tt.includes(r));
  return <div><h1 className="text-xl font-bold mb-1">投稿待ち</h1><p className="text-xs text-slate-400 mb-4">制作とは別に、予約日時になると自動で投稿します（毎時チェック）。YouTubeとTikTokは別々に管理され、片方だけの限定動画もあります。</p><AutoRefresh on={rows.some((r) => isPublishing(r.status))} />
    <Section title="TikTok：投稿の確定待ち（最優先）">
      <p className="text-xs text-slate-400 mb-2">「TikTokに直接投稿」なら、PC・スマホのどちらからでも説明文・ハッシュタグ付きでそのまま投稿できます（公開範囲を選んで押すだけ）。下書きとして受信箱に送った動画は、アプリで説明文を貼り付けて投稿することもできます。TikTokアプリの「受信箱」→ 通知の「編集を続ける」から開いて投稿してください（届くまで数分かかることがあります）。端末への保存は不要です。公開範囲はアプリで投稿する時に自分で選べます。</p>
      <div className="space-y-2">{tt.map((r) => <div key={r.id} className="card p-3 space-y-2"><div className="flex justify-between gap-2"><span className="font-medium truncate">{r.video_projects?.title} <LangBadge lang={langOf(r.video_projects?.genres)} /></span><Badge s={r.status} label={PUB_STATUS[r.status]} /></div>
        <div className="text-xs text-slate-400">{r.channels?.display_name} ・ 予定 {fmtDate(r.scheduled_at)}{r.video_projects?.contains_ai ? " ・ AI生成表示あり" : ""}{!r.channels?.api_audited ? " ・ 未審査アプリのため受信箱への転送のみ" : ""}</div><PublishBar status={r.status} progress={r.progress} />
        <JaNote lang={langOf(r.video_projects?.genres)} topic={r.video_projects?.topic} />
        {r.error && <p className="text-xs text-amber-300">{r.error}</p>}
        {capOf(r.project_id) && <p className="text-xs text-slate-300 whitespace-pre-wrap line-clamp-3 rounded-lg bg-[#0d1424] p-2">{capOf(r.project_id)}</p>}
        <div className="flex flex-wrap gap-2">{!making(r) && <TikTokDirectPost id={r.id} videoFileId={r.video_projects?.final_drive_file_id} caption={capOf(r.project_id)} durationSec={r.video_projects?.duration_sec} />}<CopyText text={capOf(r.project_id)} label="説明文・ハッシュタグをコピー" /><a className="btn btn-acc" href={TT_OPEN} target="_blank" rel="noreferrer">TikTokを開く</a><ActionButton url="/api/publish/check" body={{ id: r.id }} label="投稿した → 状態を確認" done="確認を始めました。1〜3分後にこの画面に反映されます" /></div></div>)}
        {tt.length === 0 && <p className="text-sm text-slate-400">確定待ちのTikTok動画はありません。</p>}</div></Section>
    <Section title="YouTube"><div className="space-y-2">{yt.map((r) => <div key={r.id} className="card p-3 flex flex-wrap items-center justify-between gap-2"><div className="min-w-0 flex-1"><div className="truncate font-medium">{r.video_projects?.title} <LangBadge lang={langOf(r.video_projects?.genres)} /></div><JaNote lang={langOf(r.video_projects?.genres)} topic={r.video_projects?.topic} /><div className="text-xs text-slate-400">{r.channels?.display_name} ・ 予定 {fmtDate(r.scheduled_at)}{r.error ? ` ・ ${r.error}` : ""}</div><PublishBar status={r.status} progress={r.progress} /></div>
      <div className="flex items-center gap-2">{making(r) ? <Badge s="render" label="作り直し中" /> : <Badge s={r.status} label={PUB_STATUS[r.status]} />}{!making(r) && ["needs_human", "failed", "retry", "queued", "unposted"].includes(r.status) && <ActionButton url="/api/publish/approve" body={{ id: r.id, now: true }} label="▶ 今すぐ投稿" done="投稿を開始しました（数分かかります）" confirm={`「${r.video_projects?.title ?? "この動画"}」を今すぐYouTubeに投稿します。よろしいですか？${!r.channels?.api_audited ? "\n（API監査前のため非公開で投稿されます）" : ""}`} acc />}</div></div>)}{yt.length === 0 && <p className="text-sm text-slate-400">YouTubeの投稿待ちはありません。</p>}</div></Section>
    {other.length > 0 && <Section title="その他のTikTok"><div className="space-y-2">{other.map((r) => <div key={r.id} className="card p-3 flex flex-wrap justify-between gap-2 text-sm"><span className="min-w-0"><span className="block truncate">{r.video_projects?.title}</span>{r.error && <span className="block text-xs text-amber-300">{r.error}</span>}</span><span className="flex flex-wrap items-center gap-2 justify-end">{making(r) ? <Badge s="render" label="作り直し中" /> : <Badge s={r.status} label={PUB_STATUS[r.status]} />}{!making(r) && <TikTokDirectPost id={r.id} videoFileId={r.video_projects?.final_drive_file_id} caption={capOf(r.project_id)} durationSec={r.video_projects?.duration_sec} />}{!making(r) && ["needs_human", "failed", "retry", "queued", "unposted"].includes(r.status) && <ActionButton url="/api/publish/approve" body={{ id: r.id, now: true }} label="下書きとして送る" done="転送を開始しました" acc />}</span></div>)}</div></Section>}
    <Section title="最近の投稿完了"><div className="space-y-2">{(done ?? []).map((r: any) => <div key={r.id} className="card p-3 flex justify-between gap-2 text-sm"><span className="truncate">{r.video_projects?.title} ({r.platform})</span>{r.external_url ? <a className="underline" href={r.external_url} target="_blank" rel="noreferrer">開く</a> : <span className="text-slate-500">{fmtDate(r.published_at)}</span>}</div>)}</div></Section>
    <p className="text-xs text-slate-500">TikTokはAPI審査が完了するまで、公式の受信箱への転送(Upload API)のみを使用します。非公式APIやログイン情報の自動入力は使用しません。</p></div>;
}
