import { notFound } from "next/navigation";
import { getDb } from "@/lib/db";
import { DISCLAIMER } from "@/lib/compliance/overall";
import { LICENSE_WARNING } from "@/lib/compliance/license";

export const dynamic = "force-dynamic";
const color = { PASS: "text-green-400", WARNING: "text-amber-400", BLOCKED: "text-red-400" } as Record<string, string>;
export default async function VideoDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params; const db = getDb(); const v = await db.get("videos", id); if (!v) notFound();
  const [scenes, comp, rs, jobs] = await Promise.all([db.list("scenes", { video_id: id }), db.list("compliance_checks", { video_id: id }), v.research_item_id ? db.list("research_sources", { research_item_id: String(v.research_item_id) }) : [], db.list("video_jobs", { video_id: id })]);
  const c = comp.at(-1);
  const rows: [string, unknown][] = c ? [["独自性", c.originality_status], ["出典", c.source_status], ["ライセンス", c.license_status], ["AI表示", c.ai_status], ["投稿先ルール", c.platform_status]] : [];
  return <div className="space-y-6">
    <h1 className="text-xl font-bold">{String(v.title ?? "制作中の動画")}</h1>
    <p className="text-sm text-zinc-400">状態: {String(v.status)} ・ {String(v.duration_sec)}秒 ・ v{String(v.version)} ・ AI生成素材: {v.contains_ai_generated_content ? "あり" : "なし"}</p>
    {jobs.filter((j) => j.error_what).map((j) => <div key={j.id} className="bg-red-950 rounded p-3 text-sm"><b>{String(j.error_what)}</b><br />原因: {String(j.error_cause)}<br />対応: {String(j.error_action)}</div>)}
    <section><h2 className="font-bold mb-2">収益化リスクチェック</h2>
      {rows.map(([k, s]) => <div key={k} className="flex justify-between bg-zinc-900 rounded px-4 py-1 mb-1"><span>{k}</span><span className={color[String(s)]}>{String(s)}</span></div>)}
      {!c && <p className="text-sm text-zinc-500">未実施</p>}<p className="text-xs text-zinc-500 mt-2">{DISCLAIMER}</p></section>
    <section><h2 className="font-bold mb-2">出典</h2>{rs.map((s) => <p key={s.id} className="text-sm">{String(s.source_name)} / {String(s.source_author ?? "-")} / {String(s.license ?? "ライセンス要確認")}<br /><span className="text-zinc-500">{String(s.source_url)}</span></p>)}</section>
    <section><h2 className="font-bold mb-2">シーン</h2>{scenes.sort((a, b) => Number(a.idx) - Number(b.idx)).map((s) => <p key={s.id} className="text-sm bg-zinc-900 rounded p-2 mb-1">#{Number(s.idx) + 1} {String(s.narration)} {s.is_ai_generated ? <span className="text-xs text-zinc-400">[AI: {String(s.ai_provider)}/{String(s.ai_model)}]</span> : null}</p>)}</section>
    <p className="text-xs text-amber-400">{LICENSE_WARNING}（ライセンス未確認の素材がある場合）</p></div>;
}
