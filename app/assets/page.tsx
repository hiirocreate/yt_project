import { getDb } from "@/lib/db";
import { LICENSE_WARNING } from "@/lib/compliance/license";
import { ActionButton, UploadForm, VoiceForm } from "../ui";

export const dynamic = "force-dynamic";
const L: Record<string, string> = { commercial_ok: "商用利用可能", commercial_ng: "商用利用不可", needs_review: "要確認" };
const K: Record<string, string> = { image: "画像", video: "動画", bgm: "BGM", sfx: "効果音" };
export default async function Assets() {
  const db = getDb(); const [as, ls, vs] = await Promise.all([db.list("assets"), db.list("asset_licenses"), db.list("voices")]); const lic = new Map(ls.map((l) => [String(l.asset_id), l]));
  return <div className="space-y-6"><h1 className="text-xl font-bold">素材管理</h1><UploadForm />
    <section><h2 className="font-bold mb-2">画像・動画・BGM・効果音</h2>{as.length === 0 && <p className="text-sm text-zinc-500">素材はまだありません。</p>}
      {as.map((a) => { const l = lic.get(a.id); const s = String(l?.commercial_use ?? "needs_review"); return <div key={a.id} className="bg-zinc-900 rounded p-3 mb-1 flex justify-between items-center text-sm gap-2"><span>{K[String(a.kind)] ?? String(a.kind)} / {String(a.category ?? "-")} / {String(a.file_path).split("/").pop()}{a.ai_generated ? "（AI生成）" : ""} <span className="text-zinc-500">{String(l?.license ?? "")}</span></span>
        <span className="flex items-center gap-2"><span className={s === "commercial_ok" ? "text-green-400" : "text-amber-400"}>{s === "commercial_ok" ? L[s] : `⚠ ${L[s]}`}</span>{s !== "commercial_ok" && <ActionButton url="/api/assets" method="PATCH" body={{ id: a.id, commercial_use: "commercial_ok" }} label="確認済み・商用OKにする" />}</span></div>; })}
      <p className="text-xs text-zinc-500">{LICENSE_WARNING}。ライセンス不明の素材は自動では使われません。</p></section>
    <section className="space-y-2"><h2 className="font-bold">音声</h2><VoiceForm />{vs.map((v) => <div key={v.id} className="bg-zinc-900 rounded p-3 text-sm">{String(v.name)} / {String(v.provider)} / {L[String(v.commercial_use)]}</div>)}</section></div>;
}
