import type { Db } from "@/lib/db/types";
import { enqueue, loadState, saveState, type Env } from "@/lib/stages";
import { postTexts, creditsText } from "@/lib/titles";

export type RegenTarget = "script" | "narration" | "scene" | "image" | "ai_video" | "subtitles" | "title" | "description";
/** 部分再生成（仕様101-102）。scene系は対象シーンのみ作り直し→新バージョンで再描画。全体は作り直さない。 */
export async function requestRegen(db: Db, env: Env, videoId: string, target: RegenTarget, opts: { sceneIdx?: number; prompt?: string } = {}) {
  const v = await db.get("videos", videoId); if (!v) throw new Error("NOT_FOUND");
  switch (target) {
    case "script": { const st = await loadState(env, videoId); st.tries = 0; await saveState(env, videoId, st); return enqueue(db, videoId, "script_job"); }
    case "narration": return enqueue(db, videoId, "voice_job", { regen: true, newVersion: true });
    case "subtitles": return enqueue(db, videoId, "render_job", { regen: true, newVersion: true });
    case "scene": case "image": case "ai_video": {
      if (opts.sceneIdx == null) throw new Error("SCENE_REQUIRED");
      const sc = (await db.list("scenes", { video_id: videoId })).find((s) => Number(s.idx) === opts.sceneIdx); if (!sc) throw new Error("SCENE_NOT_FOUND");
      if (opts.prompt) await db.update("scenes", sc.id, { prompt: opts.prompt });
      return enqueue(db, videoId, "scene_regen_job", { sceneIdx: opts.sceneIdx, force: target === "ai_video" ? "ai_video" : target === "image" ? "ai_image" : undefined });
    }
    case "title": case "description": {
      const rs = v.research_item_id ? await db.list("research_sources", { research_item_id: String(v.research_item_id) }) : [];
      const t = await postTexts(null, "youtube", { title: String(v.title ?? ""), summary: String(v.description ?? ""), credits: creditsText(rs) });
      return db.update("videos", videoId, target === "title" ? { title: t.title } : { description: t.description });
    }
  }
}

/** 過去動画の複製して編集/新バージョン作成（仕様166-167）。シーン・台本をコピーし、新しい動画行を返す。 */
export async function duplicateVideo(db: Db, videoId: string) {
  const v = (await db.get("videos", videoId))!;
  const { id, created_at, ...rest } = v; void id; void created_at;
  const n = await db.insert("videos", { ...rest, parent_video_id: videoId, version: 1, status: "ready" });
  for (const s of await db.list("scenes", { video_id: videoId })) { const { id: _i, created_at: _c, ...r } = s; void _i; void _c; await db.insert("scenes", { ...r, video_id: n.id }); }
  for (const s of await db.list("scripts", { video_id: videoId })) { const { id: _i, created_at: _c, ...r } = s; void _i; void _c; await db.insert("scripts", { ...r, video_id: n.id }); }
  return n;
}
