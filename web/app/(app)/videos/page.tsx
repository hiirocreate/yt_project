import Link from "next/link";
import { supabaseServer } from "@/lib/supabase/server";
import { Badge } from "@/components/ui";
import { VideoMenu } from "@/components/VideoMenu";
import { BulkSelect, SelectBox } from "@/components/BulkSelect";
import { ProgressBar } from "@/components/Progress";
import { fmtDate, PROJECT_STATUS } from "@/lib/labels";
import { JaNote, LangBadge } from "@/components/LangNote";
import { langOf } from "@/lib/lang";

const FILTERS: [string, string, string[] | null][] = [["all", "すべて", null], ["run", "制作中", ["planned", "scripting", "assets", "voice", "render", "qc", "upload"]], ["hold", "確認待ち", ["hold"]], ["done", "完成・投稿済み", ["ready", "published"]], ["fail", "失敗", ["failed"]]];
export default async function Videos({ searchParams }: { searchParams: Promise<{ f?: string }> }) {
  const { f = "all" } = await searchParams; const flt = FILTERS.find((x) => x[0] === f) ?? FILTERS[0];
  const sb = await supabaseServer();
  const { data } = await sb.from("video_projects").select("*,genres(*)").order("created_at", { ascending: false }).limit(100);
  const list = (data ?? []).filter((v: any) => !flt[2] || flt[2].includes(v.status));
  const ids = (data ?? []).map((v: any) => v.id);
  const { data: jobs } = ids.length ? await sb.from("video_jobs").select("project_id,kind,status,created_at").in("project_id", ids).order("created_at") : { data: [] as any[] };
  const by = new Map<string, any[]>(); for (const j of jobs ?? []) (by.get(j.project_id) ?? by.set(j.project_id, []).get(j.project_id)!).push(j);
  return <div><h1 className="text-xl font-bold mb-3">動画一覧</h1><div className="flex gap-2 overflow-x-auto pb-2 mb-2" role="tablist">{FILTERS.map(([k, label]) => <Link key={k} href={k === "all" ? "/videos" : `/videos?f=${k}`} className="chip whitespace-nowrap" aria-current={k === flt[0]}>{label}</Link>)}</div><BulkSelect ids={list.map((v: any) => v.id)} deletable={list.filter((v: any) => v.status !== "published").map((v: any) => v.id)}><div className="space-y-2">{list.map((v: any) => <div key={v.id} className="card hoverable p-3 flex items-start justify-between gap-2"><SelectBox id={v.id} /><Link href={`/videos/${v.id}`} className="min-w-0 flex-1"><div className="truncate font-medium">{v.format === "long" && <span className="mr-1.5 rounded bg-sky-900/70 px-1.5 py-0.5 text-[11px] text-sky-200">横長</span>}{v.format === "compilation" && <span className="mr-1.5 rounded bg-violet-900/70 px-1.5 py-0.5 text-[11px] text-violet-200">総集編</span>}{v.title ?? "（企画中）"} <LangBadge lang={langOf(v.genres)} /></div><JaNote lang={langOf(v.genres)} topic={v.topic} /><div className="text-xs text-slate-400">{v.genres?.name} ・ {fmtDate(v.created_at)}{v.duration_sec ? ` ・ ${Math.round(v.duration_sec)}秒` : ""}{v.contains_ai ? " ・ AI映像あり" : ""}{v.character_id ? " ・ キャラ出演" : ""}</div>{v.status === "hold" && <div className="text-xs text-amber-300 truncate">{v.hold_reason}</div>}<ProgressBar jobs={by.get(v.id) ?? []} status={v.status} /></Link>
    <div className="flex flex-col items-end gap-2 shrink-0"><Badge s={v.status} label={PROJECT_STATUS[v.status]} /><VideoMenu id={v.id} status={v.status} /></div></div>)}{list.length === 0 && <div className="card p-6 text-center text-sm text-slate-400">{(data ?? []).length === 0 ? <><p className="mb-3">まだ動画がありません。</p><Link href="/create" className="btn btn-acc">＋ 最初の動画を作る</Link></> : "この条件の動画はありません。"}</div>}</div></BulkSelect></div>;
}
