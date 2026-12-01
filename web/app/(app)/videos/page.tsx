import Link from "next/link";
import { supabaseServer } from "@/lib/supabase/server";
import { Badge } from "@/components/ui";
import { ProgressBar } from "@/components/Progress";
import { fmtDate, PROJECT_STATUS } from "@/lib/labels";

export default async function Videos() {
  const sb = await supabaseServer();
  const { data } = await sb.from("video_projects").select("id,title,status,hold_reason,duration_sec,created_at,contains_ai,character_id,genres(name)").order("created_at", { ascending: false }).limit(100);
  const ids = (data ?? []).map((v: any) => v.id);
  const { data: jobs } = ids.length ? await sb.from("video_jobs").select("project_id,kind,status,created_at").in("project_id", ids).order("created_at") : { data: [] as any[] };
  const by = new Map<string, any[]>(); for (const j of jobs ?? []) (by.get(j.project_id) ?? by.set(j.project_id, []).get(j.project_id)!).push(j);
  return <div><h1 className="text-xl font-bold mb-4">動画一覧</h1><div className="space-y-2">{(data ?? []).map((v: any) => <Link key={v.id} href={`/videos/${v.id}`} className="card p-3 flex items-center justify-between gap-2 hover:border-slate-500">
    <div className="min-w-0"><div className="truncate font-medium">{v.title ?? "（企画中）"}</div><div className="text-xs text-slate-400">{v.genres?.name} ・ {fmtDate(v.created_at)}{v.duration_sec ? ` ・ ${Math.round(v.duration_sec)}秒` : ""}{v.contains_ai ? " ・ AI映像あり" : ""}{v.character_id ? " ・ キャラ出演" : ""}</div>{v.status === "hold" && <div className="text-xs text-amber-300 truncate">{v.hold_reason}</div>}<ProgressBar jobs={by.get(v.id) ?? []} status={v.status} /></div>
    <Badge s={v.status} label={PROJECT_STATUS[v.status]} /></Link>)}{(data ?? []).length === 0 && <p className="text-sm text-slate-400">まだ動画がありません。「＋ 動画を作る」から始めましょう。</p>}</div></div>;
}
