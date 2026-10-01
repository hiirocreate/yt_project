import { getDb } from "@/lib/db";
import { LICENSE_WARNING } from "@/lib/compliance/license";

export const dynamic = "force-dynamic";
const L = { commercial_ok: "商用利用可能", commercial_ng: "商用利用不可", needs_review: "要確認" } as Record<string, string>;
export default async function Assets() {
  const db = getDb(); const [as, ls, vs] = await Promise.all([db.list("assets"), db.list("asset_licenses"), db.list("voices")]);
  const lic = new Map(ls.map((l) => [String(l.asset_id), l]));
  return <div className="space-y-6"><h1 className="text-xl font-bold">素材管理</h1>
    <section><h2 className="font-bold mb-2">画像・動画・BGM・効果音</h2>{as.length === 0 && <p className="text-sm text-zinc-500">素材はまだありません。</p>}
      {as.map((a) => { const s = String(lic.get(a.id)?.commercial_use ?? "needs_review"); return <div key={a.id} className="bg-zinc-900 rounded p-3 mb-1 flex justify-between text-sm"><span>{String(a.kind)} / {String(a.category ?? "-")} / {String(a.file_path)}</span><span className={s === "commercial_ok" ? "text-green-400" : "text-amber-400"}>{s === "commercial_ok" ? L[s] : `⚠ ${L[s]}`}</span></div>; })}
      <p className="text-xs text-zinc-500">{LICENSE_WARNING}。ライセンス不明の素材は自動では使われません。</p></section>
    <section><h2 className="font-bold mb-2">音声</h2>{vs.map((v) => <div key={v.id} className="bg-zinc-900 rounded p-3 mb-1 text-sm">{String(v.name)} / {L[String(v.commercial_use)]}</div>)}</section></div>;
}
