import { getDb } from "@/lib/db";
import { ActionButton } from "../ui";

export const dynamic = "force-dynamic";
const AX: Record<string, string> = { duration: "尺", structure: "冒頭の構成", postHour: "投稿時間帯" };
export default async function Improve() {
  const db = getDb(); const ps = (await db.list("improvement_proposals")).filter((p) => p.status === "proposed"); const gs = new Map((await db.list("genres")).map((g) => [g.id, String(g.name)]));
  return <div className="space-y-3"><h1 className="text-xl font-bold">改善提案</h1>
    <p className="text-sm text-zinc-400">過去の成績から出した提案です。「採用」を押した時だけ制作ルールに反映されます（勝手には変わりません）。</p>
    {ps.length === 0 && <p className="text-sm text-zinc-500">提案はまだありません（各ジャンル5本以上の計測後に表示）。</p>}
    {ps.map((p) => <div key={p.id} className="bg-zinc-900 rounded p-3 text-sm flex justify-between items-center gap-3"><div><b>{gs.get(String(p.genre_id))}</b> / {AX[String(p.axis)]}<br />現在: {String(p.current_value)} → 提案: {String(p.suggested_value)}<br /><span className="text-zinc-500">{String(p.evidence)}</span></div>
      <div className="flex gap-2"><ActionButton url="/api/proposals" method="PATCH" body={{ id: p.id, decision: "adopted" }} label="採用" /><ActionButton url="/api/proposals" method="PATCH" body={{ id: p.id, decision: "rejected" }} label="見送り" danger /></div></div>)}</div>;
}
