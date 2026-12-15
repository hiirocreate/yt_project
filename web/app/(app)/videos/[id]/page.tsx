import { notFound } from "next/navigation";
import { supabaseServer } from "@/lib/supabase/server";
import { ActionButton, Badge, Section } from "@/components/ui";
import { AutoRefresh, ProgressBar } from "@/components/Progress";
import { HoldPanel } from "@/components/HoldPanel";
import { isPublishing, PublishBar } from "@/components/PublishBar";
import { fmtDate, JOB_KIND, PROJECT_STATUS, PUB_STATUS } from "@/lib/labels";
import { Icon } from "@/components/Icon";
import { JaNote, LangBadge } from "@/components/LangNote";
import { langOf } from "@/lib/lang";

export default async function VideoDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params; const sb = await supabaseServer();
  const { data: p } = await sb.from("video_projects").select("*, genres(*), characters(name)").eq("id", id).maybeSingle(); if (!p) notFound();
  const [{ data: scripts }, { data: scenes }, { data: jobs }, { data: qc }, { data: pubs }, { data: usage }, { data: meta }, { data: assets }] = await Promise.all([
    sb.from("video_scripts").select("*").eq("project_id", id).order("version", { ascending: false }).limit(1), sb.from("video_scenes").select("*").eq("project_id", id).order("idx"),
    sb.from("video_jobs").select("id,kind,status,error,attempts,updated_at").eq("project_id", id).order("created_at"), sb.from("quality_reports").select("*").eq("project_id", id).order("created_at", { ascending: false }).limit(1),
    sb.from("publishing_jobs").select("*").eq("project_id", id), sb.from("ai_usage_logs").select("kind,model,units,cost_usd,resolution").eq("project_id", id), sb.from("metadata").select("*").eq("project_id", id),
    sb.from("asset_usages").select("scene_idx,assets(name,source,source_url,creator,asset_licenses(license_name,commercial_ok,youtube_ok,tiktok_ok))").eq("project_id", id) ]);
  const sc = scripts?.[0] as any; const q = qc?.[0] as any; const finalReady = !!p.final_drive_file_id;
  const { data: fin } = await sb.from("generated_files").select("meta").eq("project_id", id).eq("kind", "final").order("created_at", { ascending: false }).limit(1);
  const cast = Object.values(((fin?.[0]?.meta as any)?.character?.dialogue ?? {}) as Record<string, { name: string; level: string; notes?: string[]; warning?: boolean }>);
  const castBad = cast.filter((c) => c.level === "none" || c.warning);
  return <div>
    <div className="flex items-start justify-between gap-3 mb-3"><div><h1 className="text-xl font-bold">{p.title ?? "（企画中）"} <LangBadge lang={langOf((p as any).genres)} /></h1><JaNote lang={langOf((p as any).genres)} topic={p.topic} /><div className="text-sm text-slate-400">{(p as any).genres?.name}{(p as any).characters?.name ? ` ・ ${(p as any).characters.name}` : ""} ・ v{p.version}</div></div><Badge s={p.status} label={PROJECT_STATUS[p.status]} /></div>
    {p.status === "hold" && <HoldPanel p={p as any} />}
    <div className="flex flex-wrap gap-2 mb-4">
      {["planned", "scripting", "assets", "voice", "render", "qc", "upload", "failed"].includes(p.status) && <ActionButton url={`/api/projects/${id}/action`} body={{ action: "kick" }} label="今すぐ処理を開始" done="起動しました。数分お待ちください" />}
      {!["cancelled", "published", "ready"].includes(p.status) && <ActionButton url={`/api/projects/${id}/action`} body={{ action: "cancel" }} label={<span className="inline-flex items-center gap-1.5"><Icon name="stop" />途中で止める</span>} confirm="この動画の制作を中止します（実行中の工程は終わり次第止まります）。よろしいですか？" />}
      {p.status !== "published" && <ActionButton danger url={`/api/projects/${id}/action`} body={{ action: "delete" }} to="/videos" label={<span className="inline-flex items-center gap-1.5"><Icon name="trash" />削除</span>} confirm="この動画を一覧から削除します。元に戻せません（Drive上のファイルは残ります）。よろしいですか？" />}
    </div>
    {!["scripting", "assets", "voice", "render", "qc", "upload", "hold"].includes(p.status) && <div className="flex flex-wrap gap-2 mb-4"><ActionButton url={`/api/projects/${id}/action`} body={{ action: "rerender" }} label="再編集（編集からやり直し）" confirm="新しいバージョンとして編集をやり直します。よろしいですか？" /><ActionButton url={`/api/projects/${id}/action`} body={{ action: "regenerate" }} label="再生成（台本から）" confirm="台本から作り直します（AI動画の費用が発生する場合があります）。よろしいですか？" /><ActionButton url={`/api/projects/${id}/action`} body={{ action: "hold_publish" }} label="投稿を保留" /></div>}
    {finalReady && <Section title="プレビュー"><video className="rounded-xl bg-black w-full max-w-[360px] mx-auto" controls playsInline preload="metadata" src={`/api/media/${p.final_drive_file_id}`} /><p className="text-xs text-slate-500 text-center mt-1">端末には保存されません（Driveから直接再生）</p></Section>}
    <Section title="制作の進み具合"><div className="card p-3 mb-3"><ProgressBar jobs={(jobs ?? []) as any} status={p.status} detail /></div><div className="flex flex-wrap gap-2">{(jobs ?? []).map((j) => <span key={j.id} className="text-xs"><Badge s={j.status} label={`${JOB_KIND[j.kind] ?? j.kind}${j.attempts > 1 ? ` (${j.attempts}回目)` : ""}`} /></span>)}</div>
      {(jobs ?? []).filter((j) => j.status === "FAILED").map((j) => <div key={j.id} className="card p-3 mt-2 text-sm"><b>{JOB_KIND[j.kind]}</b> が失敗: <span className="text-slate-400 break-words">{j.error}</span><div className="mt-2"><ActionButton url={`/api/jobs/${j.id}/retry`} label="再実行" /></div></div>)}</Section>
    {castBad.length > 0 && <div role="alert" className="card p-3 mb-4 border-amber-600/60 text-sm space-y-1"><b className="text-amber-200">キャラクターの表示に問題がありました</b>
      {castBad.map((c, i) => <p key={i}>{c.name}: {c.level === "none" ? "品質チェックに通らず非表示" : "品質チェックの一部が不合格(表示はしています)"}<span className="block text-xs text-slate-400">{(c.notes ?? []).join(" / ")}</span></p>)}
      <p className="text-xs text-slate-400">キャラクター →「モデル化」で作り直すと直ることがあります。直らない時はこの内容を送ってください。</p></div>}
    {q && <Section title="品質検査"><div className="card p-3 text-sm space-y-1">{(q.checks as any[]).map((c, i) => <div key={i} className="flex justify-between gap-2"><span className="flex items-center gap-1.5">{c.passed ? <Icon name="check" className="w-4 h-4 text-emerald-300" /> : c.severity === "warning" ? <Icon name="warn" className="w-4 h-4 text-amber-300" /> : <Icon name="x" className="w-4 h-4 text-rose-300" />}{c.name}</span><span className="text-slate-400 text-xs text-right break-all">{c.detail}</span></div>)}</div></Section>}
    {sc && <Section title="台本"><div className="card p-3 text-sm space-y-2"><div className="text-slate-400 text-xs">構成: {sc.structure} ・ 類似度 {sc.similarity?.score ?? "-"}</div>{(scenes ?? []).map((s: any) => <div key={s.id} className="border-t border-[var(--line)] pt-2"><div>{s.idx + 1}. {s.narration}</div><div className="text-xs text-slate-500">映像: {s.visual_kind}{s.ai_generated ? "（AI生成）" : ""}{s.emotion ? ` ・ 表情:${s.emotion}` : ""}{s.gesture ? ` ・ 動き:${s.gesture}` : ""}</div></div>)}</div></Section>}
    {sc?.sources?.length > 0 && <Section title="出典"><ul className="card p-3 text-sm space-y-1 list-disc pl-6">{(sc.sources as any[]).map((s, i) => <li key={i}><a className="underline break-all" href={s.url} target="_blank" rel="noreferrer">{s.title || s.url}</a> <span className="text-xs text-slate-400">({s.rank})</span></li>)}</ul></Section>}
    {(assets ?? []).length > 0 && <Section title="使用素材とライセンス"><div className="card p-3 text-sm space-y-1">{(assets as any[]).map((a, i) => <div key={i}>{a.assets?.name} <span className="text-xs text-slate-400">{a.assets?.source} / {a.assets?.asset_licenses?.license_name ?? "不明"}{a.assets?.asset_licenses?.tiktok_ok && a.assets?.asset_licenses?.youtube_ok ? " 確認済み" : " 要確認"}</span></div>)}</div></Section>}
    {(usage ?? []).length > 0 && <Section title="AI利用"><div className="card p-3 text-sm space-y-1">{(usage as any[]).map((u, i) => <div key={i} className="flex justify-between"><span>{u.kind} / {u.model}{u.units ? `（${u.units}${u.resolution ? "秒 " + u.resolution : ""}）` : ""}</span><span>${Number(u.cost_usd).toFixed(3)}</span></div>)}</div></Section>}
    {finalReady && <Section title="投稿（YouTube・TikTokは別々に管理）"><div className="grid sm:grid-cols-2 gap-2">{(["youtube", "tiktok"] as const).map((plat) => { const b = (pubs ?? []).filter((x) => x.platform === plat).sort((x, y) => (x.created_at < y.created_at ? 1 : -1))[0];
      const can = !b || ["unposted", "failed", "queued", "retry", "needs_human"].includes(b.status); const PL = plat === "youtube" ? "YouTube" : "TikTok";
      return <div key={plat} className="card p-3 text-sm space-y-2"><div className="flex items-center justify-between gap-2"><b>{PL}</b><Badge s={b?.status ?? "unposted"} label={b ? PUB_STATUS[b.status] : "投稿しない（限定動画の対象外）"} /></div>
        {b?.scheduled_at && b.status !== "unposted" && <div className="text-xs text-slate-400">予約 {fmtDate(b.scheduled_at)}{b.external_url && <> ・ <a className="underline" href={b.external_url} target="_blank" rel="noreferrer">開く</a></>}</div>}
        {b?.error && <div className="text-xs text-amber-300 break-words">{b.error}</div>}<PublishBar status={b?.status ?? ""} progress={(b as any)?.progress} />
        {can && <div className="flex flex-wrap gap-2"><ActionButton url="/api/publish/target" body={{ project_id: id, platform: plat, op: "now" }} label="▶ 今すぐ投稿" acc done="投稿を開始しました" confirm={`${PL}へ今すぐ投稿します。よろしいですか？`} />
          {(!b || ["unposted", "failed"].includes(b.status)) && <ActionButton url="/api/publish/target" body={{ project_id: id, platform: plat, op: "add" }} label="次の枠に予約" done="予約しました" />}
          {b && ["queued", "retry", "needs_human"].includes(b.status) && <ActionButton url="/api/publish/target" body={{ project_id: id, platform: plat, op: "cancel" }} label="予約を取り消す" />}</div>}</div>; })}</div>
      <AutoRefresh on={(pubs ?? []).some((x) => isPublishing(x.status))} /></Section>}
    {(meta ?? []).filter((m) => m.platform !== "master").map((m) => <Section key={m.platform} title={`${m.platform === "youtube" ? "YouTube" : "TikTok"}の投稿文`}><div className="card p-3 text-sm whitespace-pre-wrap break-words"><b>{m.title}</b>{"\n"}{m.description}{"\n"}{(m.hashtags ?? []).join(" ")}</div></Section>)}
  </div>;
}
