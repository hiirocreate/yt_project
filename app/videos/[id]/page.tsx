import Link from "next/link";
import { notFound } from "next/navigation";
import { getDb } from "@/lib/db";
import { DISCLAIMER } from "@/lib/compliance/overall";
import { LICENSE_WARNING } from "@/lib/compliance/license";
import { ActionButton, RegenMenu } from "../../ui";

export const dynamic = "force-dynamic";
const color = { PASS: "text-green-400", WARNING: "text-amber-400", BLOCKED: "text-red-400" } as Record<string, string>;
const STEPS: [string, string][] = [["research_job", "ネタ"], ["script_job", "台本"], ["factcheck_job", "確認"], ["asset_job", "素材"], ["voice_job", "音声"], ["render_job", "編集・字幕・完成"], ["upload_job", "投稿"]];
export default async function VideoDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params; const db = getDb(); const v = await db.get("videos", id); if (!v) notFound();
  const [scenes, comp, rs, jobs, posts, assets, lics] = await Promise.all([db.list("scenes", { video_id: id }), db.list("compliance_checks", { video_id: id }), v.research_item_id ? db.list("research_sources", { research_item_id: String(v.research_item_id) }) : Promise.resolve([]), db.list("video_jobs", { video_id: id }), db.list("posts", { video_id: id }), db.list("assets"), db.list("asset_licenses")]);
  const c = comp.at(-1); const log = (v.generation_log ?? {}) as any;
  const rows: [string, unknown][] = c ? [["独自性", c.originality_status], ["出典", c.source_status], ["ライセンス", c.license_status], ["AI表示", c.ai_status], ["投稿先ルール", c.platform_status]] : [];
  const unlicensed = scenes.some((s) => { const l = lics.find((x) => x.asset_id === s.asset_id); return s.asset_id && l?.commercial_use !== "commercial_ok"; });
  return <div className="space-y-6">
    <h1 className="text-xl font-bold">{String(v.title ?? "制作中の動画")}</h1>
    <p className="text-sm text-zinc-400">状態: {String(v.status)} ・ {String(v.duration_sec)}秒 ・ v{String(v.version)} ・ AI生成素材: {v.contains_ai_generated_content ? "あり" : "なし"} ・ 構成: {String(v.script_structure_id ?? "-")}</p>
    <div className="flex gap-1 text-xs flex-wrap">{STEPS.map(([k, l]) => { const js = jobs.filter((j) => j.kind === k); const st = js.at(-1)?.status; return <span key={k} className={`rounded px-2 py-1 ${st === "SUCCESS" ? "bg-green-900" : st === "FAILED" ? "bg-red-900" : st ? "bg-amber-900" : "bg-zinc-800"}`}>{l} {st === "SUCCESS" ? "✓" : st === "FAILED" ? "×" : st ? "…" : ""}</span>; })}</div>
    {jobs.filter((j) => j.status === "FAILED" || j.status === "RETRYING").map((j) => <div key={j.id} className="bg-red-950 rounded p-3 text-sm space-y-1"><b>{String(j.error_what)}</b><br />原因: {String(j.error_cause)}<br />対応: {String(j.error_action)}<div><ActionButton url="/api/jobs" method="POST" body={{ id: j.id }} label="再実行" /></div></div>)}
    {v.storage_path ? <video src={`/api/media/${id}`} controls className="max-h-[70vh] rounded bg-black" /> : null}
    <div className="flex gap-2 flex-wrap items-center">{v.storage_path ? <Link href={`/videos/${id}/publish`} className="rounded bg-red-600 px-4 py-2 text-sm font-bold">投稿前チェック・投稿へ</Link> : null}<ActionButton url={`/api/videos/${id}/regen`} body={{ target: "duplicate" }} label="複製して編集" /><RegenMenu videoId={id} /></div>
    <section><h2 className="font-bold mb-2">収益化リスクチェック</h2>
      {rows.map(([k, s]) => <div key={k} className="flex justify-between bg-zinc-900 rounded px-4 py-1 mb-1"><span>{k}</span><span className={color[String(s)]}>{String(s)}</span></div>)}
      {Array.isArray(c?.warnings) && (c!.warnings as string[]).length > 0 && <ul className="text-sm text-amber-400 list-disc pl-5">{(c.warnings as string[]).map((w) => <li key={w}>{w}</li>)}</ul>}
      {!c && <p className="text-sm text-zinc-500">未実施</p>}<p className="text-xs text-zinc-500 mt-2">{DISCLAIMER}</p></section>
    <section><h2 className="font-bold mb-2">出典</h2>{rs.map((s) => <p key={s.id} className="text-sm">{String(s.source_name)} / {String(s.source_author ?? "-")} / {String(s.license ?? "ライセンス要確認")}<br /><span className="text-zinc-500">{String(s.source_url)}</span></p>)}</section>
    <section><h2 className="font-bold mb-2">シーン</h2>{scenes.sort((a, b) => Number(a.idx) - Number(b.idx)).map((s) => { const a = assets.find((x) => x.id === s.asset_id); const l = lics.find((x) => x.asset_id === s.asset_id);
      return <div key={s.id} className="text-sm bg-zinc-900 rounded p-2 mb-1 space-y-1"><div>#{Number(s.idx) + 1}（{String(s.duration_sec)}秒）{String(s.narration)}</div>
        <div className="text-xs text-zinc-400">映像: {String(s.used_kind ?? "-")}{a ? ` / ${String(a.file_path).split("/").pop()}` : ""} / ライセンス: {String(l?.commercial_use ?? "-")}{s.is_ai_generated ? ` / AI生成: ${s.ai_provider}・${s.ai_model}` : ""}</div><RegenMenu videoId={id} sceneIdx={Number(s.idx)} /></div>; })}</section>
    <section><h2 className="font-bold mb-2">投稿</h2>{posts.map((p) => <p key={p.id} className="text-sm">{String(p.platform)}: {String(p.status)} {p.post_url ? <a className="underline" href={String(p.post_url)}>{String(p.post_url)}</a> : null} {p.error_what ? `— ${p.error_what} ${p.error_action}` : ""}</p>)}</section>
    <section><h2 className="font-bold mb-2">生成履歴</h2><p className="text-xs text-zinc-400">LLM: {String(log.llm ?? "-")} ／ 音声: {String(log.voice ?? "-")} ／ 版: {(log.history ?? []).length + 1}</p></section>
    {unlicensed && <p className="text-xs text-amber-400">{LICENSE_WARNING}</p>}</div>;
}
