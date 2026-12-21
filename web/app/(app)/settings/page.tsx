import { LEGAL } from "@/components/LegalLinks";
import { supabaseServer } from "@/lib/supabase/server";
import { Badge, Section } from "@/components/ui";
import { SettingsForm, ChannelRow } from "@/components/SettingsForm";
import { fmtDate } from "@/lib/labels";
import { Icon } from "@/components/Icon";
import { driveToken } from "@/lib/drive";

export default async function Settings({ searchParams }: { searchParams: Promise<{ connected?: string; error?: string; detail?: string }> }) {
  const q = await searchParams; const sb = await supabaseServer();
  const [{ data: set }, { data: chans0, error: chErr }, { data: genres }, { data: drive }, { data: jobs }] = await Promise.all([sb.from("system_settings").select("key,value"), sb.from("channels").select("id,platform,display_name,status,genre_id,auto_publish,api_audited,tiktok_mode,archived_at,token_expires_at,growth_note,promo_text,handle,profile_url").is("archived_at", null).order("created_at"),
    sb.from("genres").select("id,name").is("archived_at", null), sb.from("system_settings").select("value").eq("key", "drive_auth").maybeSingle(), sb.from("video_jobs").select("updated_at,status").eq("status", "SUCCESS").order("updated_at", { ascending: false }).limit(1)]);
  let driveErr = "";                                                                // 実際にGoogleへ問い合わせて、認証が生きているか確かめる
  if (drive) { try { await driveToken(); } catch (e) { driveErr = (e as Error).message; } }
  // 追加の列(0005/0006のSQL)がまだ無いDBでもチャンネル一覧は出す
  const chans = chans0 ?? (await sb.from("channels").select("id,platform,display_name,status,genre_id,auto_publish,api_audited,tiktok_mode,archived_at,token_expires_at").is("archived_at", null).order("created_at")).data;
  const needSql = !chans0 && !!chans;
  const s = Object.fromEntries((set ?? []).map((x) => [x.key, x.value])) as Record<string, any>;
  s.growth = { comment_reply: true, reply_max_per_day: 40, reply_days: 30, first_comment: true, playlists: true, desc_links: true, ab_titles: true, ab_thumbnail: true, ab_after_days: 3, ab_eval_days: 3, ab_threshold: 0.6, use_insights: true, cross_promo: true, ...(s.growth ?? {}) };   /* worker の既定値と同じ */ const err: Record<string, string> = { state: "認証の確認に失敗しました。もう一度お試しください。", denied: "接続がキャンセルされました。", exchange: "接続に失敗しました。", norefresh: "更新用トークンが取得できませんでした。Googleアカウントの「アクセス権」でこのアプリを削除してから再接続してください。", nochannel: "YouTubeチャンネルが見つかりませんでした。", tiktok_nokey: "VercelにTIKTOK_CLIENT_KEY / TIKTOK_CLIENT_SECRETが設定されていません（設定後にRedeployが必要です）。", login: "ログインし直してください。" };
  return <div><h1 className="text-xl font-bold mb-4">設定</h1>
    <section className="mb-6"><h2 className="font-bold mb-2">公開ページ（審査・申請用）</h2><div className="card p-3 space-y-2 text-sm"><p className="text-xs text-slate-400">ログインなしで誰でも見られるページです。YouTube／TikTokの審査やOAuth同意画面に、このURLを登録します。</p>
      {LEGAL.map(([h, l]) => <div key={h} className="flex flex-wrap items-center justify-between gap-2"><span>{l}</span><a className="btn !min-h-9 !py-1" href={h} target="_blank" rel="noreferrer"><span className="inline-flex items-center gap-1">開く<Icon name="external" className="w-3.5 h-3.5" /></span></a></div>)}</div></section>
    {q.connected && <p role="status" className="card p-3 mb-4 text-emerald-300 text-sm">接続しました（{q.connected}）。</p>}{q.error && <p role="alert" className="card p-3 mb-4 text-amber-300 text-sm">{err[q.error] ?? "接続できませんでした。"}{q.detail && <span className="block text-xs text-slate-300 mt-1 break-all">TikTok/Googleからの理由: {q.detail}</span>}</p>}
    <Section title="外部サービスの接続"><div className="space-y-2">
      {needSql && <p className="card p-3 text-sm text-amber-300">一部の設定（別チャンネルの紹介など）が読み込めません。Supabaseで 0005〜0008 のSQL（supabase/migrations）を実行し、実行済みなら SQL Editor で <code>NOTIFY pgrst, 'reload schema';</code> を実行してください。<span className="block text-xs text-slate-400 mt-1">詳細: {chErr?.message}</span></p>}
      <div className="card p-3 flex items-center justify-between gap-2"><div><div className="font-medium">Google Drive（保存先）</div><div className="text-xs text-slate-400">{drive ? (driveErr ? <span className="text-amber-300">{driveErr}</span> : "接続済み（認証を確認しました）") : "未接続"}。ルートフォルダ「ShortVideoFactory」を自動作成します。</div></div><a className="btn btn-acc" href="/api/oauth/google/start?purpose=drive">{drive ? "再接続" : "接続"}</a></div>
      {(genres ?? []).map((g) => <div key={g.id} className="card p-3 space-y-2"><div className="font-medium">{g.name} の投稿先</div><div className="flex flex-wrap gap-2"><a className="btn" href={`/api/oauth/google/start?purpose=youtube&genre=${g.id}`}>YouTubeを接続</a><a className="btn" href={`/api/oauth/tiktok/start?genre=${g.id}`}>TikTokを接続</a></div>
        {(chans ?? []).filter((c) => c.genre_id === g.id).map((c) => <ChannelRow key={c.id} c={c} />)}</div>)}</div></Section>
    <Section title="動作設定"><SettingsForm init={s} /></Section>
    <Section title="ワーカーの状態"><div className="card p-3 text-sm">最後に成功した処理: {fmtDate(jobs?.[0]?.updated_at)} <Badge s={jobs?.[0] && Date.now() - Date.parse(jobs[0].updated_at) < 36 * 3600e3 ? "connected" : "hold"} label={jobs?.[0] ? "稼働中" : "未実行"} /><p className="text-xs text-slate-500 mt-1">処理はGitHub Actionsで動きます。止まっている場合はGitHubの「Actions」タブを確認してください。</p></div></Section></div>;
}
