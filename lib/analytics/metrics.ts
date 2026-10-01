export const WINDOWS = ["1h", "6h", "24h", "48h", "7d"] as const;
export type Window = (typeof WINDOWS)[number];
export type Metric = { views: number; likes: number; comments: number; shares: number; saves: number; followers_gained: number };
export type VideoStat = { genre: string; durationSec: number; structureId: string; postHour: number; hook?: string; m: Metric };

const avg = (xs: number[]) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : 0);
/** ジャンル別の個別数値（ランキングにしない: 仕様149）。 */
export function genreSummary(stats: VideoStat[]) {
  const by = new Map<string, VideoStat[]>();
  stats.forEach((s) => by.set(s.genre, [...(by.get(s.genre) ?? []), s]));
  return [...by].map(([genre, v]) => ({ genre, posts: v.length, avgViews: avg(v.map((x) => x.m.views)),
    avgLikeRate: avg(v.map((x) => (x.m.views ? x.m.likes / x.m.views : 0))), avgComments: avg(v.map((x) => x.m.comments)), avgFollowers: avg(v.map((x) => x.m.followers_gained)) }));
}
