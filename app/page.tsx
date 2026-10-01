import Link from "next/link";
import { getDb } from "@/lib/db";
import { dashboard, ensureSeed } from "@/lib/services";
import { ActionButton } from "./ui";

export const dynamic = "force-dynamic";
export default async function Home() {
  const db = getDb(); await ensureSeed(db); const d = await dashboard(db);
  const videos = (await db.list("videos")).slice(-8).reverse();
  const notes = (await db.list("notifications")).filter((n) => !n.read).slice(-5).reverse();
  return (
    <div className="space-y-8">
      <div className="text-center py-10"><Link href="/create" className="inline-block rounded-xl bg-red-600 hover:bg-red-500 px-10 py-5 text-xl font-bold">＋ 動画を作る</Link></div>
      {notes.length > 0 && <section className="space-y-1">{notes.map((n) => <div key={n.id} className={`rounded px-4 py-2 text-sm flex justify-between ${n.level === "error" ? "bg-red-950" : "bg-amber-950"}`}><span>{String(n.message)} {n.link ? <Link className="underline" href={String(n.link)}>開く</Link> : null}</span><ActionButton url={`/api/notifications?id=${n.id}`} method="PATCH" label="既読" /></div>)}</section>}
      <section><h2 className="font-bold mb-2">今日の動画</h2><ul className="space-y-1">
        {d.perGenre.map((g) => <li key={g.id} className="flex justify-between bg-zinc-900 rounded px-4 py-2"><span>{g.name}</span><span>{g.done}/{g.goal}</span></li>)}</ul></section>
      <section className="grid grid-cols-3 gap-3 text-center">
        {([["生成中", d.running], ["投稿成功", d.published], ["投稿失敗", d.failed]] as const).map(([l, n]) => <div key={l} className="bg-zinc-900 rounded p-4"><div className="text-2xl font-bold">{n}</div><div className="text-sm text-zinc-400">{l}</div></div>)}</section>
      <section><h2 className="font-bold mb-2">最近の動画</h2><ul className="space-y-1">
        {videos.map((v) => <li key={v.id}><Link href={`/videos/${v.id}`} className="flex justify-between bg-zinc-900 rounded px-4 py-2"><span>{String(v.title ?? "制作中の動画")}</span><span className="text-zinc-400 text-sm">{String(v.status)}</span></Link></li>)}</ul></section>
    </div>
  );
}
