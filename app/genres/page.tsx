import { getDb } from "@/lib/db";
import { activeGenres, ensureSeed } from "@/lib/services";
import { ActionButton, AddGenre } from "../ui";

export const dynamic = "force-dynamic";
export default async function Genres() {
  const db = getDb(); await ensureSeed(db); const gs = await activeGenres(db);
  return <div className="space-y-3"><h1 className="text-xl font-bold">ジャンル</h1>
    {gs.map((g) => <div key={g.id} className="bg-zinc-900 rounded p-4 flex items-center justify-between gap-3">
      <div><a href={`/genres/${g.id}`} className="underline">{String(g.name)}</a><div className="text-sm text-zinc-400">{Number(g.videos_per_day)}本/日 ・ {(g.post_times as string[] ?? []).join(" ")} ・ {g.enabled ? "有効" : "停止中"}</div></div>
      <div className="flex gap-2"><ActionButton url="/api/genres" method="PATCH" body={{ id: g.id, enabled: !g.enabled }} label={g.enabled ? "停止" : "有効にする"} />
        <ActionButton url={`/api/genres?id=${g.id}`} method="DELETE" label="削除" danger /></div></div>)}
    <AddGenre /><p className="text-xs text-zinc-500">削除しても過去の動画・投稿データは残ります。</p></div>;
}
