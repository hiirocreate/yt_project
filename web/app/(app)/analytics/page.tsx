import { supabaseServer } from "@/lib/supabase/server";
import { Analytics, type VideoRow } from "@/components/Analytics";

/** 分析: 動画ごとの再生データを1画面で。グラフは全体用に1セットだけ置き、動画は一覧から選んで詳細を見る(動画ごとにグラフを並べない)。 */
export default async function AnalyticsPage() {
  const sb = await supabaseServer();
  const [{ data: stats }, { data: pubs }, { data: genres }, { data: scripts }] = await Promise.all([
    sb.from("video_stats").select("video_id,day,views,likes,comments,avg_view_pct,subs_gained").order("day").limit(20000),
    sb.from("publishing_jobs").select("external_id,published_at,project_id,video_projects(title,genre_id,topic)").eq("platform", "youtube").eq("status", "published").not("external_id", "is", null),
    sb.from("genres").select("id,name"),
    sb.from("video_scripts").select("project_id,structure,version").order("version", { ascending: false }).limit(5000)]);
  const { data: keeps } = await sb.from("video_retention").select("video_id,curve,scenes,hook_keep").limit(500);          // 視聴維持(0011のSQLが未実行なら空)
  const keep = new Map<string, any>((keeps ?? []).map((k: any) => [k.video_id, { curve: k.curve, scenes: k.scenes, hook: k.hook_keep }]));
  const { data: bgms } = await sb.from("asset_usages").select("project_id,assets(name,mood)").eq("scene_idx", -1).limit(5000);       // 動画ごとのBGM
  const bgm = new Map<string, { name: string; mood: string }>(); for (const b of (bgms ?? []) as any[]) { const a = Array.isArray(b.assets) ? b.assets[0] : b.assets; if (a) bgm.set(b.project_id, { name: String(a.name ?? "").replace(/\.[a-z0-9]+$/i, ""), mood: a.mood ?? "" }); }
  const structure = new Map<string, string>(); for (const s of scripts ?? []) if (!structure.has(s.project_id)) structure.set(s.project_id, s.structure ?? "");
  const series = new Map<string, { day: string; views: number }[]>(); const last = new Map<string, any>();
  for (const r of stats ?? []) { (series.get(r.video_id) ?? series.set(r.video_id, []).get(r.video_id)!).push({ day: r.day, views: r.views }); last.set(r.video_id, r); }
  const videos: VideoRow[] = (pubs ?? []).filter((p) => last.has(p.external_id)).map((p: any) => {
    const l = last.get(p.external_id); const vp = Array.isArray(p.video_projects) ? p.video_projects[0] : p.video_projects;
    return { id: p.external_id, title: vp?.title ?? p.external_id, genre: vp?.genre_id ?? "", published: p.published_at, keywords: (vp?.topic?.keywords ?? []).slice(0, 6),
      structure: structure.get(p.project_id) ?? "", views: l.views, likes: l.likes, comments: l.comments, retention: l.avg_view_pct, subs: l.subs_gained, series: series.get(p.external_id) ?? [], bgm: bgm.get(p.project_id)?.name, bgmMood: bgm.get(p.project_id)?.mood, keep: keep.get(p.external_id) };
  });
  return <div><h1 className="text-xl font-bold mb-1">分析</h1><p className="text-sm text-slate-400 mb-4">YouTubeの再生データ（毎日1回更新）。動画は一覧から選ぶと詳細が開きます。</p>
    <Analytics videos={videos} genres={Object.fromEntries((genres ?? []).map((g) => [g.id, g.name]))} now={Date.now()} /></div>;
}
