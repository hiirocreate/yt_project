import { notFound } from "next/navigation";
import { supabaseServer } from "@/lib/supabase/server";
import { ActionButton, Badge, Section } from "@/components/ui";
import { CHAR_STATUS, fmtDate } from "@/lib/labels";
import { BuildPanel, CharacterEdit, OriginalsPanel, RightsPanel } from "@/components/CharacterPanel";
import { ModelEditor } from "@/components/ModelEditor";

export default async function CharacterPage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ edit?: string }> }) {
  const { id } = await params; const { edit } = await searchParams; const sb = await supabaseServer();
  const { data: c } = await sb.from("characters").select("*").eq("id", id).maybeSingle(); if (!c) notFound();
  const { data: genres } = await sb.from("genres").select("id,name").is("archived_at", null);
  const [{ data: originals }, { data: versions }, { data: rights }, { data: jobs }, { data: usage }] = await Promise.all([
    sb.from("character_assets").select("id,label,name,drive_file_id,kind,source").eq("character_id", id).in("kind", ["original", "variant"]).order("created_at"),
    sb.from("character_versions").select("*").eq("character_id", id).order("version", { ascending: false }),
    sb.from("character_rights").select("*").eq("character_id", id), sb.from("video_jobs").select("id,kind,status,error,payload").in("kind", ["character_model", "character_preview"]).in("status", ["PENDING", "RUNNING", "RETRYING", "FAILED"]).order("created_at", { ascending: false }).limit(20),
    sb.from("video_projects").select("character_version_id").eq("character_id", id) ]);
  const usedBy = (vid: string) => (usage ?? []).filter((u) => u.character_version_id === vid).length;
  const myJobs = (jobs ?? []).filter((j) => (j.payload as any)?.character_id === id);
  let editor: { model: any; files: Record<string, string>; versionId: string } | null = null;
  if (edit) { const v = versions?.find((x) => x.id === edit); if (v) { const { data: as } = await sb.from("character_assets").select("name,drive_file_id").eq("version_id", v.id).in("kind", ["part", "expression", "mouth", "pose"]); editor = { model: v.model, files: Object.fromEntries((as ?? []).map((a) => [a.name, a.drive_file_id])), versionId: v.id }; } }
  return <div>
    <div className="flex items-start justify-between gap-3 mb-4"><div><h1 className="text-xl font-bold">{c.name} <span className="text-sm text-slate-500">{c.code}</span></h1></div><Badge s={c.status} label={CHAR_STATUS[c.status]} /></div>
    {myJobs.map((j) => <div key={j.id} className={`card p-3 mb-3 text-sm ${j.status === "FAILED" ? "border-rose-600/60" : ""}`}>{j.status === "FAILED" ? <><b>モデル化に失敗しました（再試行は上限に達したため停止）</b><div className="text-slate-400 break-words">{j.error}</div><div className="mt-2"><ActionButton url={`/api/jobs/${j.id}/retry`} label="もう一度実行" /></div></> : <>処理中です（{j.status === "PENDING" ? "順番待ち" : "実行中"}）… 数分後に再読み込みしてください。</>}</div>)}
    {editor && <Section title="モデル編集（簡易）"><ModelEditor characterId={id} versionId={editor.versionId} model={editor.model} files={editor.files} /></Section>}
    <Section title="基本情報・使うチャンネル"><CharacterEdit c={c as any} genres={genres ?? []} /></Section>
    <Section title="1. 元イラストの登録"><OriginalsPanel characterId={id} rows={(originals ?? []) as any} /></Section>
    <Section title="2. モデル化"><BuildPanel characterId={id} /></Section>
    <Section title="3. 版の確認と承認"><div className="space-y-3">{(versions ?? []).map((v) => <div key={v.id} className="card p-3 space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2"><div><b>v{v.version}</b> <span className="text-xs text-slate-400">{fmtDate(v.created_at)} ・ {v.fallback_level === "static" ? "静止画キャラ" : "口パク・瞬き・表情あり"}{usedBy(v.id) ? ` ・ ${usedBy(v.id)}本の動画で使用` : ""}{c.current_version_id === v.id ? " ・ 現在使用中" : ""}</span></div><Badge s={v.status} label={{ building: "作成中", review: "確認待ち", approved: "承認済み", rejected: "却下", failed: "失敗" }[v.status as string] ?? v.status} /></div>
      {v.report?.detect_file_id && <figure className="max-w-[240px]"><img src={`/api/media/${v.report.detect_file_id}`} alt="顔認識の結果" className="rounded-lg bg-white w-full" loading="lazy" /><figcaption className="text-xs text-slate-400 mt-1">顔認識: <span className="text-sky-300">青=顔</span> <span className="text-emerald-300">緑=目</span> <span className="text-rose-300">赤=口</span>。ずれていれば「顔の位置を手動で指定」で直せます</figcaption></figure>}
      {v.preview_drive_file_id && <video className="rounded-xl bg-black w-full max-w-[240px]" controls playsInline preload="none" src={`/api/media/${v.preview_drive_file_id}`} />}
      {(v.report?.estimated?.length > 0 || v.report?.warnings?.length > 0) && <ul className="text-xs text-amber-300 list-disc pl-5">{(v.report.estimated ?? []).map((e: string) => <li key={e}>{({ mouth_shapes: "一部の口形を自動合成しました", mouth_anchor: "口の位置を推定しました（要調整）", eyelids: "まぶたを自動合成しました", static_fallback: "静止画キャラとして保存しました" } as Record<string, string>)[e] ?? e}</li>)}{(v.report.warnings ?? []).map((w: string) => <li key={w}>{w}</li>)}</ul>}
      {v.note && v.status === "failed" && <p className="text-xs text-rose-300 break-words">{v.note}</p>}
      <div className="flex flex-wrap gap-2">{v.status === "review" && <><ActionButton url={`/api/characters/${id}/versions/${v.id}/approve`} label="承認して使う" acc /><ActionButton url={`/api/characters/${id}/versions/${v.id}/reject`} label="却下" danger confirm="却下すると、この版と元イラスト・差分画像がDriveから削除されます(30日間はDriveのゴミ箱から復元可)。よろしいですか？" /></>}
        {v.status !== "failed" && Object.keys(v.model ?? {}).length > 0 && <a className="btn" href={`/characters/${id}?edit=${v.id}`}>パーツを調整する</a>}</div></div>)}
      {(versions ?? []).length === 0 && <p className="text-sm text-slate-400">まだモデルがありません。</p>}</div></Section>
    <Section title="4. 権利・声・キャラ設定"><RightsPanel characterId={id} character={c} rights={rights ?? []} /></Section>
    <Section title="5. アーカイブ"><ActionButton url={`/api/characters/${id}/archive`} label={c.archived_at ? "復元" : "使用停止（アーカイブ）"} danger confirm="このキャラクターを使用停止にしますか？過去の動画には影響しません。" /></Section>
  </div>;
}
