import Link from "next/link";
import { DEFAULT_GENRES } from "@/lib/genres";

// TODO(Phase1後半): Supabaseから実データを取得。現在は表示構造のみ。
const today = Object.fromEntries(DEFAULT_GENRES.map((g) => [g.slug, { done: 0, goal: 2 }]));

export default function Home() {
  return (
    <div className="space-y-8">
      <div className="text-center py-10">
        <Link href="/create" className="inline-block rounded-xl bg-red-600 hover:bg-red-500 px-10 py-5 text-xl font-bold">＋ 動画を作る</Link>
      </div>
      <section>
        <h2 className="font-bold mb-2">今日の動画</h2>
        <ul className="space-y-1">
          {DEFAULT_GENRES.map((g) => <li key={g.slug} className="flex justify-between bg-zinc-900 rounded px-4 py-2"><span>{g.name}</span><span>{today[g.slug].done}/{today[g.slug].goal}</span></li>)}
        </ul>
      </section>
      <section className="grid grid-cols-3 gap-3 text-center">
        {[["生成中", 0], ["投稿成功", 0], ["投稿失敗", 0]].map(([l, n]) => <div key={l as string} className="bg-zinc-900 rounded p-4"><div className="text-2xl font-bold">{n}</div><div className="text-sm text-zinc-400">{l}</div></div>)}
      </section>
    </div>
  );
}
