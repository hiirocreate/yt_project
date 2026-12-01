"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";

export const STEPS: [string, string][] = [["plan", "企画"], ["script", "台本"], ["assets", "素材"], ["voice", "音声"], ["render", "編集"], ["qc", "検査"], ["drive_upload", "保存"], ["publish_youtube", "投稿"]];
type Job = { kind: string; status: string; attempts?: number; error?: string | null; updated_at?: string };

/** ジョブ一覧から各工程の状態を求める（同じ工程が複数あれば最新を採用） */
export function stepStates(jobs: Job[]) {
  const last = new Map<string, Job>(); for (const j of jobs) last.set(j.kind, j);
  return STEPS.map(([k, label]) => { const j = last.get(k); const s = !j ? "todo" : j.status === "SUCCESS" ? "done" : j.status === "RUNNING" ? "run" : j.status === "FAILED" ? "fail" : j.status === "HOLD" ? "hold" : j.status === "CANCELLED" ? "todo" : "wait"; return { k, label, s, j }; });
}
export function summarize(jobs: Job[], projectStatus: string) {
  const st = stepStates(jobs); const done = st.filter((x) => x.s === "done").length;
  const cur = st.find((x) => x.s === "run") ?? st.find((x) => x.s === "fail") ?? st.find((x) => x.s === "hold") ?? st.find((x) => x.s === "wait");
  const finished = ["published", "ready", "cancelled", "archived"].includes(projectStatus) || (done >= 7 && !cur);
  const text = jobs.length === 0 ? "開始待ち（ワーカー起動中。数十秒〜数分かかります）" : cur ? ({ run: `${cur.label}を実行中…`, fail: `${cur.label}で失敗`, hold: `${cur.label}で確認待ち`, wait: `${cur.label}の順番待ち（起動待ち）` } as Record<string, string>)[cur.s] : "完了";
  return { st, done, total: st.length, cur, finished, text, active: !finished && !(cur?.s === "fail" || cur?.s === "hold") && projectStatus !== "hold" };
}

export function AutoRefresh({ on, sec = 5 }: { on: boolean; sec?: number }) {
  const r = useRouter();
  useEffect(() => { if (!on) return; const t = setInterval(() => { if (document.visibilityState === "visible") r.refresh(); }, sec * 1000); return () => clearInterval(t); }, [on, sec, r]);
  return null;
}

const COLOR: Record<string, string> = { done: "bg-emerald-500", run: "bg-sky-400 animate-pulse", wait: "bg-sky-900", fail: "bg-red-500", hold: "bg-amber-400", todo: "bg-slate-700" };
export function ProgressBar({ jobs, status, detail = false }: { jobs: Job[]; status: string; detail?: boolean }) {
  const p = summarize(jobs, status);
  return <div className="mt-2" aria-label={`進捗 ${p.done}/${p.total}`}>
    <div className="flex gap-1">{p.st.map((x) => <div key={x.k} className="flex-1 min-w-0"><div className={`h-1.5 rounded ${COLOR[x.s]}`} />{detail && <div className={`text-[10px] mt-1 text-center truncate ${x.s === "run" ? "text-sky-300" : x.s === "fail" ? "text-red-400" : "text-slate-400"}`}>{x.label}</div>}</div>)}</div>
    <div className="text-xs text-slate-300 mt-1">{p.done}/{p.total} ・ {p.text}</div>
    <AutoRefresh on={p.active} /></div>;
}
