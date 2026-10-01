import { getDb } from "@/lib/db";
import { genreSummary } from "@/lib/analytics/metrics";
import { videoStats } from "@/lib/analytics/collect";

export const dynamic = "force-dynamic";
export default async function Analytics() {
  const db = getDb(); const stats = await videoStats(db); const sum = genreSummary(stats); const genres = (await db.list("genres")).filter((g) => !g.deleted_at);
  const posts = await db.list("posts");
  return <div className="space-y-6"><h1 className="text-xl font-bold">分析</h1>
    <p className="text-xs text-zinc-500">各ジャンルの数値を個別に表示しています（順位付けはしません）。取得できる範囲の指標のみ保存します（YouTube/TikTokでは保存数・フォロワー増加は取得できない場合があります）。</p>
    <div className="grid gap-3 sm:grid-cols-2">{genres.map((g) => { const s = sum.find((x) => x.genre === g.slug); const n = posts.filter((p) => p.status === "published").length;
      return <div key={g.id} className="bg-zinc-900 rounded p-4 space-y-1 text-sm"><div className="font-bold">{String(g.name)}</div>
        {s ? <><div>計測済み投稿 {s.posts}</div><div>平均再生 {Math.round(s.avgViews)}</div><div>平均いいね率 {(s.avgLikeRate * 100).toFixed(1)}%</div><div>平均コメント {s.avgComments.toFixed(1)}</div><div>平均フォロワー増加 {s.avgFollowers.toFixed(1)}</div></> : <div className="text-zinc-500">まだデータがありません（投稿後24時間〜に自動取得）{n === 0 ? "" : ""}</div>}</div>; })}</div></div>;
}
