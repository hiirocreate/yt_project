import { DEFAULT_GENRES } from "@/lib/genres";
export default function Genres() {
  return <div className="space-y-3"><h1 className="text-xl font-bold">ジャンル</h1>
    {DEFAULT_GENRES.map((g) => <div key={g.slug} className="bg-zinc-900 rounded p-4 flex justify-between"><span>{g.name}</span><span className="text-sm text-zinc-400">2本/日・有効</span></div>)}</div>;
}
