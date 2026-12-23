import Link from "next/link";
import { supabaseServer } from "@/lib/supabase/server";
import { ActionButton, Badge, Bar, Section } from "@/components/ui";
import { fmtDate, JOB_KIND, PROJECT_STATUS, PUB_STATUS, yen } from "@/lib/labels";
import { Icon } from "@/components/Icon";
import { LangBadge } from "@/components/LangNote";
import { langOf } from "@/lib/lang";
import { HoldList } from "@/components/HoldList";

export default async function Dashboard() {
  const sb = await supabaseServer(); const month = new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 7);
  const [{ data: genres }, { data: projects }, { data: pubs }, { data: budget }, { data: settings }, { data: failed }, { data: holds }, { data: chans }] = await Promise.all([
    sb.from("genres").select("*").is("archived_at", null).order("created_at"),
    sb.from("video_projects").select("id,genre_id,status,title,created_at").eq("month", month),
    sb.from("publishing_jobs").select("id,platform,status,project_id,scheduled_at,video_projects(title)").not("status", "eq", "published").order("scheduled_at"),
    sb.from("ai_budget").select("*").eq("month", month), sb.from("system_settings").select("key,value").in("key", ["ai_budget", "last_report", "automation"]),
    sb.from("video_jobs").select("id,kind,error,updated_at,project_id").eq("status", "FAILED").order("updated_at", { ascending: false }).limit(5),
    sb.from("video_projects").select("id,title,hold_reason,stage").eq("status", "hold"), sb.from("channels").select("id,platform,display_name,status").is("archived_at", null).in("status", ["expired", "disconnected"]),
  ]);
  const cfg = (settings?.find((s) => s.key === "ai_budget")?.value ?? { total: 20 }) as { total: number; billing_adjustment_usd?: number }; const last = settings?.find((s) => s.key === "last_report")?.value as { drive?: { used: number; limit: number | null } } | undefined;
  const spent = (budget ?? []).reduce((a, b) => a + Number(b.spent_usd) + Number(b.reserved_usd), 0) + Number(cfg.billing_adjustment_usd ?? 0);
  const done = (gid: string) => (projects ?? []).filter((p) => p.genre_id === gid && ["ready", "published"].includes(p.status)).length;
  const total = (projects ?? []).filter((p) => ["ready", "published"].includes(p.status)).length; const attention = (holds?.length ?? 0) + (chans?.length ?? 0) + (pubs ?? []).filter((p) => p.status === "needs_human" || p.status === "tiktok_confirm_wait").length;
  const autoCfg = (settings?.find((s) => s.key === "automation")?.value ?? {}) as { youtube_visibility?: string };
  const { data: ytChans } = await sb.from("channels").select("id,display_name,api_audited").eq("platform", "youtube").is("archived_at", null);
  const ytPrivate = (ytChans ?? []).length > 0 && ((autoCfg.youtube_visibility ?? "private") !== "public" || (ytChans ?? []).some((c) => !c.api_audited));
  return <div>
    {ytPrivate && <div role="alert" className="card p-4 mb-5 border-red-600/70 bg-red-950/30"><div className="font-bold mb-1 flex items-center gap-1.5"><Icon name="warn" className="w-4 h-4 text-red-300" />YouTubeに「非公開」で投稿されています（誰にも表示されないため再生されません）</div>
      <ul className="text-sm list-disc pl-5 space-y-0.5 text-slate-300">
        {(autoCfg.youtube_visibility ?? "private") !== "public" && <li>設定 →「YouTubeの公開設定」が「{autoCfg.youtube_visibility === "unlisted" ? "限定公開" : "非公開"}」です。「公開」にしてください。</li>}
        {(ytChans ?? []).filter((c) => !c.api_audited).map((c) => <li key={c.id}>{c.display_name}: 「API審査」が未チェックのため非公開に固定しています。Google の YouTube API 審査（監査）を通過したら、設定のチャンネル欄で「API審査」にチェックしてください。</li>)}
      </ul><Link href="/settings" className="btn mt-2 inline-flex">設定を開く</Link></div>}
    <div className="flex items-center justify-between mb-4 gap-3"><h1 className="text-xl font-bold">ダッシュボード</h1><Link href="/create" className="btn btn-acc hidden sm:inline-flex items-center">＋ 動画を作る</Link></div>
    {attention > 0 && <div role="alert" className="card p-4 mb-5 border-amber-600/60"><div className="font-bold mb-2 flex items-center gap-1.5"><Icon name="warn" className="w-4 h-4 text-amber-300" />確認が必要なものが {attention} 件あります</div><HoldList holds={(holds ?? []) as any} /><ul className="space-y-2 text-sm mt-2">
      {chans?.map((c) => <li key={c.id}>{c.display_name}（{c.platform}）の接続が切れています → <Link className="underline" href="/settings">再接続</Link></li>)}
      {pubs?.filter((p) => ["needs_human", "tiktok_confirm_wait"].includes(p.status)).map((p) => <li key={p.id}>{PUB_STATUS[p.status]}: <Link className="underline" href="/publish">{(p as any).video_projects?.title ?? p.platform}</Link></li>)}</ul></div>}
    <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">
      <Stat label="今月の完成" value={`${total}本`} sub={`目標 ${(genres ?? []).reduce((a, g) => a + g.monthly_target, 0)}本`} /><Stat label="投稿待ち" value={`${(pubs ?? []).length}件`} />
      <Stat label="AI利用額" value={`$${spent.toFixed(2)}`} sub={`上限 $${cfg.total}（残り${yen(cfg.total - spent)}）`} /><Stat label="Drive使用" value={last?.drive ? `${(last.drive.used / 1e9).toFixed(1)}GB` : "-"} sub={last?.drive?.limit ? `/ ${(last.drive.limit / 1e9).toFixed(0)}GB` : ""} /></div>
    <Section title="ジャンル別の制作本数"><div className="space-y-3">{genres?.map((g) => <div key={g.id} className="card p-3"><div className="flex justify-between gap-3 text-sm mb-1.5"><span className="min-w-0 truncate"><LangBadge lang={langOf(g)} /> {g.name}{!g.enabled && "（停止中）"}</span><span className="shrink-0 whitespace-nowrap tabular-nums">{done(g.id)} / {g.monthly_target}本</span></div><Bar value={done(g.id)} max={g.monthly_target} warn={2} /></div>)}</div></Section>
    <Section title="AI予算"><div className="card p-3"><div className="flex justify-between text-sm mb-1.5"><span>${spent.toFixed(2)} / ${cfg.total}</span><Link className="underline text-slate-300" href="/budget">詳細</Link></div><Bar value={spent} max={cfg.total} /></div></Section>
    <Section title="投稿の状況" right={<Link href="/publish" className="text-sm underline">すべて見る</Link>}><div className="space-y-2">{(pubs ?? []).slice(0, 5).map((p) => <div key={p.id} className="card p-3 flex items-center justify-between text-sm gap-2"><span className="truncate">{(p as any).video_projects?.title ?? "-"} <span className="text-slate-400">({p.platform})</span></span><span className="flex items-center gap-2 shrink-0"><span className="text-slate-400">{fmtDate(p.scheduled_at)}</span><Badge s={p.status} label={PUB_STATUS[p.status]} /></span></div>)}{(pubs ?? []).length === 0 && <p className="text-sm text-slate-400">投稿待ちはありません。</p>}</div></Section>
    {(failed?.length ?? 0) > 0 && <Section title="直近のエラー"><div className="space-y-2">{failed!.map((j) => <div key={j.id} className="card p-3 text-sm"><b>{JOB_KIND[j.kind] ?? j.kind}</b> が失敗しました（{fmtDate(j.updated_at)}）<div className="text-slate-400 break-words">{j.error}</div><div className="mt-2"><ActionButton url={`/api/jobs/${j.id}/retry`} label="再実行" /></div></div>)}</div></Section>}
  </div>;
}
function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) { return <div className="card p-3"><div className="text-xs text-slate-400">{label}</div><div className="text-xl font-bold">{value}</div>{sub && <div className="text-xs text-slate-500">{sub}</div>}</div>; }
