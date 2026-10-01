import { getDb } from "@/lib/db";
export const dynamic = "force-dynamic";
export default async function Logs() {
  const ls = (await getDb().list("system_logs")).slice(-100).reverse();
  return <div className="space-y-2"><h1 className="text-xl font-bold">操作ログ</h1>{ls.map((l) => <p key={l.id} className="text-xs bg-zinc-900 rounded px-3 py-1">{String(l.created_at).slice(0, 19)} ・ {String(l.operation)} ・ {String(l.status)}</p>)}</div>;
}
