import { notFound } from "next/navigation";
import { getDb } from "@/lib/db";
import { activeAccounts } from "@/lib/services";
import { postTexts, creditsText } from "@/lib/titles";
import { CAPS, type Platform } from "@/lib/platform";
import { DISCLAIMER } from "@/lib/compliance/overall";
import { LICENSE_WARNING } from "@/lib/compliance/license";
import { PublishForm } from "../../../ui";

export const dynamic = "force-dynamic";
export default async function Publish({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params; const db = getDb(); const v = await db.get("videos", id); if (!v) notFound();
  const accs = (await activeAccounts(db)).filter((a) => a.access_token_enc && (!a.genre_id || a.genre_id === v.genre_id));
  const rs = v.research_item_id ? await db.list("research_sources", { research_item_id: String(v.research_item_id) }) : [];
  const c = (await db.list("compliance_checks", { video_id: id })).at(-1);
  const texts: Record<string, { title: string; description: string; hashtags: string }> = {};
  for (const p of Object.keys(CAPS) as Platform[]) { const t = await postTexts(null, p, { title: String(v.title ?? ""), summary: String(v.description ?? ""), credits: creditsText(rs) }); texts[p] = { ...t, hashtags: t.hashtags.join(" ") }; }
  const scenes = await db.list("scenes", { video_id: id }); const lics = await db.list("asset_licenses");
  const bad = scenes.filter((s) => s.asset_id && lics.find((l) => l.asset_id === s.asset_id)?.commercial_use !== "commercial_ok").length;
  return <div className="space-y-6"><h1 className="text-xl font-bold">投稿前チェック</h1>
    <video src={`/api/media/${id}`} controls className="max-h-[50vh] rounded bg-black" />
    <ul className="text-sm space-y-1 bg-zinc-900 rounded p-3"><li>タイトル: {String(v.title)}</li><li>出典: {rs.length}件（説明欄にクレジットを自動挿入）</li><li>使用素材: {scenes.length}シーン / ライセンス未確認 {bad}件{bad ? ` — ${LICENSE_WARNING}` : ""}</li>
      <li>AI生成フラグ: {v.contains_ai_generated_content ? "あり" : "なし"}</li><li>収益化リスクチェック: {String(c?.overall_status ?? "未実施")}</li></ul>
    <p className="text-xs text-zinc-500">{DISCLAIMER}</p>
    <PublishForm videoId={id} aiFlag={!!v.contains_ai_generated_content} blocked={c?.overall_status === "BLOCKED"} texts={texts} accounts={accs.map((a) => ({ id: a.id, platform: String(a.platform), name: String(a.display_name), audited: a.api_audit_status === "audited" }))} /></div>;
}
