import { supabaseServer } from "@/lib/supabase/server";
import { Section } from "@/components/ui";
import { fmtDate } from "@/lib/labels";
import { Icon } from "@/components/Icon";

/** 伸ばす機能の状況: 再生データ・タイトルA/B・コメント返信・分析の傾向(1日1回 growth-daily で更新) */
export default async function Growth() {
  const sb = await supabaseServer();
  const [{ data: stats }, { data: tests }, { data: cmts }, { data: ins }, { data: genres }, { data: chans }] = await Promise.all([
    sb.from("video_stats").select("video_id,day,views,likes,comments,avg_view_pct,subs_gained,project_id,video_projects(title)").order("day", { ascending: false }).limit(400),
    sb.from("title_tests").select("*").order("started_at", { ascending: false }).limit(30),
    sb.from("yt_comments").select("id,video_id,author,text,status,reply_text,skip_reason,handled_at").neq("status", "new").order("handled_at", { ascending: false }).limit(40),
    sb.from("system_settings").select("value").eq("key", "growth_insights").maybeSingle(),
    sb.from("genres").select("id,name"), sb.from("channels").select("display_name,growth_note").eq("platform", "youtube").not("growth_note", "is", null)]);
  const { data: trendRows } = await sb.from("system_settings").select("key,value").like("key", "trends:%");
  const latest = new Map<string, any>(); for (const s of stats ?? []) if (!latest.has(s.video_id)) latest.set(s.video_id, s);
  const vids = [...latest.values()].sort((a, b) => b.views - a.views);
  const gname = Object.fromEntries((genres ?? []).map((g) => [g.id, g.name])); const insight = (ins?.value ?? {}) as Record<string, any>;
  const S: Record<string, string> = { running: "検証中", kept: "新タイトルを採用", reverted: "元に戻した", failed: "失敗" };
  return <div><h1 className="text-xl font-bold mb-1">伸ばす（運用）</h1><p className="text-sm text-slate-400 mb-4">毎日1回まとめて、再生データの取得・コメント返信・タイトルの見直しを行います。グラフでの分析は <a className="underline" href="/analytics">分析</a> へ。</p>
    {(chans ?? []).map((c) => <p key={c.display_name} className="card p-3 mb-3 text-sm text-amber-300">{c.display_name}: {c.growth_note}</p>)}
    <Section title="動画ごとの成績"><div className="card divide-y divide-white/5 text-sm">{vids.length === 0 && <p className="p-3 text-slate-400">まだデータがありません（投稿後、翌日以降に表示されます）。</p>}
      {vids.slice(0, 50).map((v) => <a key={v.video_id} href={`https://www.youtube.com/shorts/${v.video_id}`} target="_blank" rel="noreferrer" className="flex items-center justify-between gap-2 p-2.5 hover:bg-white/5">
        <span className="truncate">{v.video_projects?.title ?? v.video_id}</span><span className="shrink-0 text-xs text-slate-300 tabular-nums inline-flex items-center gap-1"><Icon name="film" className="w-3.5 h-3.5" />{v.views.toLocaleString()}<Icon name="like" className="w-3.5 h-3.5 ml-1" />{v.likes}<Icon name="comment" className="w-3.5 h-3.5 ml-1" />{v.comments}{v.avg_view_pct != null ? ` 視聴率${Math.round(v.avg_view_pct)}%` : ""}{v.subs_gained ? ` 登録+${v.subs_gained}` : ""}</span></a>)}</div></Section>
    <Section title="類似ジャンルで今伸びている動画（企画に自動で反映・1日1回更新）"><div className="space-y-2">{(trendRows ?? []).length === 0 && <p className="card p-3 text-sm text-slate-400">次の企画のときに自動で調べます（YouTubeの連携が必要）。</p>}
      {(trendRows ?? []).map((r) => { const v = (r.value ?? {}) as { at?: string; items?: any[]; error?: string; queries?: string[] }; const [, gid, fmt] = r.key.split(":");
        return <div key={r.key} className="card p-3 text-sm space-y-1 min-w-0"><b>{gname[gid] ?? "ジャンル"}</b>（{fmt === "long" ? "横長" : "ショート"}・{v.at ? fmtDate(v.at) : "未取得"}{v.queries?.length ? `・検索: ${v.queries.join(" / ")}` : ""}）
          {v.error && <p className="text-xs text-amber-300">取得できませんでした: {v.error}</p>}
          <ol className="list-decimal pl-5 space-y-0.5">{(v.items ?? []).slice(0, 8).map((x, i) => <li key={i} className="min-w-0"><a className="underline break-all" href={x.url} target="_blank" rel="noreferrer">{x.title}</a> <span className="text-xs text-slate-400 tabular-nums">{Number(x.per_day).toLocaleString()}回/日・{x.channel}</span></li>)}</ol></div>; })}</div></Section>
    <Section title="伸びた傾向（企画・台本に自動で反映）"><div className="space-y-2">{Object.keys(insight).length === 0 && <p className="card p-3 text-sm text-slate-400">動画が3本以上たまると表示されます。</p>}
      {Object.entries(insight).map(([gid, g]) => <div key={gid} className="card p-3 text-sm space-y-1"><b>{gname[gid] ?? "ジャンル"}</b>（{g.videos}本{g.avg_view_pct != null ? `・平均視聴率${g.avg_view_pct}%` : ""}）
        <p className="text-emerald-300">伸びた: {(g.top_titles ?? []).slice(0, 3).join(" ／ ")}</p>{g.low_titles?.length > 0 && <p className="text-slate-400">伸びなかった: {g.low_titles.slice(0, 3).join(" ／ ")}</p>}
        {g.retention && <div className="text-slate-300 space-y-0.5"><p>視聴維持: {g.retention.hook_keep != null ? `冒頭3秒で${g.retention.hook_keep}%が残る` : ""}（{g.retention.videos}本の分析）</p>
          {g.retention.strong?.length > 0 && <p className="text-emerald-300">見続けられた場面: {g.retention.strong.slice(0, 2).join(" ／ ")}</p>}
          {g.retention.weak?.length > 0 && <p className="text-rose-300">離脱が多い場面: {g.retention.weak.slice(0, 2).join(" ／ ")}</p>}</div>}
        {g.best_hours?.length > 0 && <p className="text-slate-300">伸びやすい投稿時刻: {g.best_hours.map((h: number) => `${h}時`).join("・")}（ジャンルの投稿時刻の参考に）</p>}</div>)}</div></Section>
    <Section title="タイトル・サムネの見直し（A/B）"><div className="card divide-y divide-white/5 text-sm">{(tests ?? []).length === 0 && <p className="p-3 text-slate-400">まだありません。伸びていない動画が出ると自動で試します。</p>}
      {(tests ?? []).map((t) => <div key={t.id} className="p-2.5"><div className="flex justify-between gap-2"><span className="text-xs text-slate-400">{fmtDate(t.started_at)}</span><span className="text-xs">{S[t.status] ?? t.status}{t.thumb_changed ? "・サムネも変更" : ""}</span></div>
        <p className="text-slate-400 line-through">{t.old_title}</p><p>{t.new_title}</p></div>)}</div></Section>
    <Section title="コメント返信"><div className="card divide-y divide-white/5 text-sm">{(cmts ?? []).length === 0 && <p className="p-3 text-slate-400">まだありません。</p>}
      {(cmts ?? []).map((c) => <div key={c.id} className="p-2.5 space-y-0.5"><p className="text-xs text-slate-400">{c.author} ・ {c.handled_at ? fmtDate(c.handled_at) : ""}</p><p>{c.text}</p>
        {c.status === "replied" ? <p className="text-emerald-300 flex gap-1.5"><Icon name="reply" className="w-4 h-4 mt-0.5" />{c.reply_text}</p> : <p className="text-xs text-slate-500">返信しなかった: {c.skip_reason}</p>}</div>)}</div></Section>
  </div>;
}
