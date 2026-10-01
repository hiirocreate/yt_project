import type { Db } from "@/lib/db/types";
import { accountToken } from "@/lib/social/token";
import { WINDOWS, type Window, type Metric } from "./metrics";
import { enqueue } from "@/lib/stages";
import type { Job } from "@/lib/jobs/runner";

export const WINDOW_MS: Record<Window, number> = { "1h": 3600e3, "6h": 6 * 3600e3, "24h": 24 * 3600e3, "48h": 48 * 3600e3, "7d": 7 * 86400e3 };
const n = (v: unknown) => Number(v ?? 0) || 0;

// 実装時点の公式仕様を要確認。取得できない指標(保存/シェア/フォロワー増加)は0で保存し、取得可否を画面に明示する。
export async function fetchMetrics(platform: string, postId: string, token: string, f: typeof fetch = fetch): Promise<Metric> {
  const empty: Metric = { views: 0, likes: 0, comments: 0, shares: 0, saves: 0, followers_gained: 0 };
  if (platform === "youtube") {
    const j = await (await f(`https://www.googleapis.com/youtube/v3/videos?part=statistics&id=${encodeURIComponent(postId)}`, { headers: { Authorization: `Bearer ${token}` } })).json() as any;
    const s = j.items?.[0]?.statistics ?? {}; return { ...empty, views: n(s.viewCount), likes: n(s.likeCount), comments: n(s.commentCount) };
  }
  if (platform === "tiktok") {
    const j = await (await f("https://open.tiktokapis.com/v2/video/query/?fields=id,view_count,like_count,comment_count,share_count", { method: "POST", headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" }, body: JSON.stringify({ filters: { video_ids: [postId] } }) })).json() as any;
    const v = j.data?.videos?.[0] ?? {}; return { ...empty, views: n(v.view_count), likes: n(v.like_count), comments: n(v.comment_count), shares: n(v.share_count) };
  }
  const j = await (await f(`https://graph.facebook.com/v21.0/${postId}/insights?metric=views,likes,comments,shares,saved&access_token=${encodeURIComponent(token)}`)).json() as any;
  const m = Object.fromEntries((j.data ?? []).map((d: any) => [d.name, d.values?.[0]?.value]));
  return { ...empty, views: n(m.views), likes: n(m.likes), comments: n(m.comments), shares: n(m.shares), saves: n(m.saved) };
}

/** 投稿済みの各投稿について、経過した計測窓のうち未取得のものをジョブ化（設定の窓のみ）。 */
export async function planAnalytics(db: Db, now = new Date(), windows: readonly Window[] = WINDOWS) {
  let made = 0; const metrics = await db.list("post_metrics");
  for (const p of (await db.list("posts")).filter((x) => x.status === "published" && x.post_id && x.published_at)) {
    for (const w of windows) {
      if (now.getTime() < Date.parse(String(p.published_at)) + WINDOW_MS[w]) continue;
      if (metrics.some((m) => m.post_id === p.id && m.window === w)) continue;
      const pending = (await db.list("video_jobs", { kind: "analytics_job" })).some((j) => j.status !== "FAILED" && j.status !== "SUCCESS" && (j.payload as any)?.postId === p.id && (j.payload as any)?.window === w);
      if (pending) continue;
      await enqueue(db, String(p.video_id), "analytics_job", { postId: p.id, window: w }); made++;
    }
  }
  return made;
}

export async function collectMetrics(db: Db, j: Job, env: { fetch?: typeof fetch } = {}) {
  const { postId, window } = j.payload as { postId: string; window: Window };
  const p = (await db.get("posts", postId))!; const acc = (await db.get("social_accounts", String(p.account_id)))!;
  const m = await fetchMetrics(String(p.platform), String(p.post_id), await accountToken(db, acc as never), env.fetch);
  const row = { post_id: postId, window, ...m, fetched_at: new Date().toISOString() };
  const ex = (await db.list("post_metrics", { post_id: postId, window }))[0];
  if (ex) await db.update("post_metrics", ex.id, row); else await db.insert("post_metrics", row);
}

/** 画面用: 動画統計へ整形。 */
export async function videoStats(db: Db) {
  const [posts, metrics, videos] = await Promise.all([db.list("posts"), db.list("post_metrics"), db.list("videos")]);
  const genres = new Map((await db.list("genres")).map((g) => [g.id, String(g.slug)]));
  return metrics.filter((m) => m.window === "24h" || m.window === "7d").flatMap((m) => {
    const p = posts.find((x) => x.id === m.post_id); const v = videos.find((x) => x.id === p?.video_id); if (!p || !v) return [];
    return [{ genre: genres.get(String(v.genre_id)) ?? "?", durationSec: Number(v.duration_sec), structureId: String(v.script_structure_id ?? ""), postHour: new Date(String(p.published_at)).getHours(), m: { views: n(m.views), likes: n(m.likes), comments: n(m.comments), shares: n(m.shares), saves: n(m.saves), followers_gained: n(m.followers_gained) } }];
  });
}
