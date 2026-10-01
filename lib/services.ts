import { getDb } from "@/lib/db";
import type { Db } from "@/lib/db/types";
import { DEFAULT_GENRES } from "@/lib/genres";
import { resolveDuration } from "@/lib/duration";

/** 初回アクセス時に4ジャンルを投入（何も設定しなくても動画が作れる: 仕様171）。 */
export async function ensureSeed(db: Db = getDb()) {
  if ((await db.list("genres")).length) return;
  for (const g of DEFAULT_GENRES) await db.insert("genres", { slug: g.slug, name: g.name, description: "", enabled: true, videos_per_day: 2, post_times: ["12:00", "18:00", "21:00", "23:00"], subtitle_style: g.subtitle_style, script_prompt: "" });
}
const slugify = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || `g-${Date.now().toString(36)}`;

export async function addGenre(db: Db, name: string, description = "") {
  return db.insert("genres", { slug: slugify(name), name, description, enabled: true, videos_per_day: 1, post_times: ["18:00"], subtitle_style: "plain", script_prompt: "" });
}
/** 論理削除。過去の動画・投稿・分析は保持。 */
export const removeGenre = (db: Db, id: string) => db.softDelete("genres", id);
export const activeGenres = async (db: Db) => (await db.list("genres")).filter((g) => !g.deleted_at);
export const activeAccounts = async (db: Db) => (await db.list("social_accounts")).filter((a) => !a.deleted_at);

export type CreateReq = { genre: string; count: number; dur: number | "auto"; sns: string[]; mode: "draft" | "review" | "auto" };
/** 「動画を作る」: 動画行と generate ジョブを作成。おまかせは有効ジャンルを巡回。 */
export async function enqueueVideos(db: Db, r: CreateReq) {
  const genres = (await activeGenres(db)).filter((g) => g.enabled);
  if (!genres.length) throw new Error("NO_GENRE");
  const ids: string[] = [];
  for (let n = 0; n < r.count; n++) {
    const g = r.genre === "any" ? genres[n % genres.length] : genres.find((x) => x.slug === r.genre || x.id === r.genre);
    if (!g) throw new Error("GENRE_NOT_FOUND");
    const v = await db.insert("videos", { genre_id: g.id, version: 1, status: "queued", duration_sec: resolveDuration(r.dur), width: 1080, height: 1920, contains_ai_generated_content: false, generation_log: { requested: r } });
    await db.insert("video_jobs", { video_id: v.id, kind: "script_job", status: "PENDING", attempts: 0, max_attempts: 3, run_after: new Date().toISOString(), payload: { videoId: v.id, genreSlug: g.slug, sns: r.sns, mode: r.mode, dur: r.dur } });
    ids.push(v.id);
  }
  return ids;
}

/** ダッシュボード集計。 */
export async function dashboard(db: Db, now = new Date()) {
  const today = now.toISOString().slice(0, 10);
  const [genres, videos, jobs, posts] = await Promise.all([activeGenres(db), db.list("videos"), db.list("video_jobs"), db.list("posts")]);
  return {
    perGenre: genres.map((g) => ({ id: g.id, name: String(g.name), goal: Number(g.videos_per_day ?? 0), done: videos.filter((v) => v.genre_id === g.id && String(v.created_at).startsWith(today) && v.status !== "queued").length })),
    running: jobs.filter((j) => ["PENDING", "RUNNING", "RETRYING"].includes(String(j.status))).length,
    published: posts.filter((p) => p.status === "published").length,
    failed: posts.filter((p) => p.status === "failed").length + jobs.filter((j) => j.status === "FAILED").length,
  };
}
