import { mkdir, writeFile, readFile } from "node:fs/promises";
import { join } from "node:path";
import { randomUUID } from "node:crypto";
import type { Db } from "@/lib/db/types";
import type { Deps } from "@/lib/agents/types";
import { runPipeline } from "@/lib/agents/pipeline";
import { publish } from "@/lib/agents/publishing";
import { postStore } from "@/lib/db/stores";
import { decrypt } from "@/lib/security/crypto";
import { canUploadToday } from "@/lib/publish/quota";
import { allowedPrivacy } from "@/lib/publish/tiktok";
import { youtube } from "@/lib/social/youtube";
import { tiktok } from "@/lib/social/tiktok";
import { instagram } from "@/lib/social/instagram";
import { renderVideo } from "@/lib/render/run";
import type { Handlers, Job } from "./runner";
import type { SubStyle } from "@/lib/render/subtitles";
import type { SocialProvider } from "@/lib/providers/types";

export type Env = { dataDir: string; makeDeps: (db: Db, genreSlug: string) => Promise<Deps>; social?: Record<string, SocialProvider>; signedUrl?: (p: string) => Promise<string> };
const MIME_EXT: Record<string, string> = { "image/png": "png", "image/jpeg": "jpg", "video/mp4": "mp4", "audio/wav": "wav", "audio/mpeg": "mp3" };

/** 生成ジョブ: パイプライン実行→結果をシートへ保存→投稿ジョブ/投稿待ちを作成。 */
async function generate(db: Db, env: Env, j: Job) {
  const videoId = String(j.payload.videoId ?? (await db.get("video_jobs", j.id))?.video_id);
  const v = await db.get("videos", videoId); if (!v) throw new Error("video not found");
  const slug = String(j.payload.genreSlug); const genre = (await db.list("genres")).find((g) => g.slug === slug && !g.deleted_at);
  const dir = join(env.dataDir, "videos", videoId); await mkdir(dir, { recursive: true });
  const save = async (data: Uint8Array, mime: string) => { const p = join(dir, `${randomUUID()}.${MIME_EXT[mime] ?? "bin"}`); await writeFile(p, data); return p; };

  const base = await env.makeDeps(db, slug);
  const out = join(dir, `v${v.version}.mp4`);
  const deps: Deps = { ...base, render: async (plan: any) => {
    const r = await renderVideo({ scenes: plan.scenes.map((s: any) => ({ narration: s.narration, sec: s.sec, path: s.asset?.path ?? null, isVideo: s.used === "ai_video" })), narrationPath: plan.audioPath, style: (genre?.subtitle_style as SubStyle) ?? "plain", out });
    return { path: r.out };
  } };
  const r = await runPipeline(deps, { genre: slug, durationSec: Number(v.duration_sec ?? 90), customPrompt: String(genre?.script_prompt ?? "") }, save);

  const item = await db.insert("research_items", { genre_id: v.genre_id, title: r.topic.title, summary: r.topic.summary, genre_meta: r.topic.meta, status: "used" });
  for (const s of r.topic.sources) await db.insert("research_sources", { research_item_id: item.id, source_url: s.url, source_name: s.name, source_author: s.author, license: s.license, license_url: s.licenseUrl });
  const sc = await db.insert("scripts", { video_id: videoId, version: 1, body: r.script.body, originality_score: r.originality.score, fact_report: r.fact.claims });
  await db.insert("script_versions", { script_id: sc.id, version: 1, body: r.script.body, note: "initial" });
  for (const s of r.scenes) await db.insert("scenes", { video_id: videoId, idx: s.idx, narration: s.narration, duration_sec: s.sec, asset_id: s.asset?.id, is_ai_generated: !!s.ai, ai_provider: s.ai?.provider, ai_model: s.ai?.model, prompt: s.visualPrompt, generated_at: s.ai?.generatedAt, fact_class: "UNCONFIRMED" });
  const c = r.compliance.checks;
  await db.insert("compliance_checks", { video_id: videoId, originality_status: c.originality, license_status: c.license, source_status: c.source, ai_status: c.ai, platform_status: c.platform, overall_status: r.compliance.overall, warnings: r.compliance.warnings });
  await db.update("videos", videoId, { research_item_id: item.id, title: r.topic.title, description: r.topic.summary.slice(0, 500), status: r.compliance.overall === "BLOCKED" ? "blocked" : "ready", storage_path: r.videoPath, contains_ai_generated_content: r.containsAi, script_structure_id: r.script.structureId,
    generation_log: { ...(v.generation_log as object), llm: deps.llm.id, voice: deps.voice.id, structure: r.script.structureId, scenes: r.scenes.map((s) => ({ used: s.used, ai: s.ai ?? null, errors: s.errors })), generatedAt: new Date().toISOString() } });

  if (j.payload.mode === "draft" || r.compliance.overall === "BLOCKED") return; // 下書き/BLOCKEDは投稿しない
  for (const p of (j.payload.sns as string[]) ?? []) {
    const acc = (await db.list("social_accounts")).find((a) => a.platform === p && !a.deleted_at && (!a.genre_id || a.genre_id === v.genre_id));
    if (!acc) continue; // 未接続は投稿待ちにもできないためスキップ（UIで接続を促す）
    await db.insert("video_jobs", { video_id: videoId, kind: "upload_job", status: "PENDING", attempts: 0, max_attempts: 3, run_after: new Date().toISOString(), payload: { platform: p, accountId: acc.id, mode: acc.post_mode === "none" ? "none" : j.payload.mode === "auto" && acc.post_mode === "auto" ? "auto" : "review" } });
  }
}

async function upload(db: Db, env: Env, j: Job) {
  const { platform, accountId, mode } = j.payload as { platform: string; accountId: string; mode: "auto" | "review" | "none" };
  const job = (await db.get("video_jobs", j.id))!; const v = (await db.get("videos", String(job.video_id)))!; const acc = (await db.get("social_accounts", accountId))!;
  const comp = (await db.list("compliance_checks", { video_id: v.id })).at(-1);
  const today = new Date().toISOString().slice(0, 10);
  const posted = (await db.list("posts", { platform })).filter((p) => p.status === "published" && String(p.published_at ?? "").startsWith(today)).length;
  const prov = env.social?.[platform] ?? (() => { const tok = async () => decrypt(String(acc.access_token_enc)); const rd = async (p: string) => new Uint8Array(await readFile(p));
    return platform === "youtube" ? youtube(tok, rd) : platform === "tiktok" ? tiktok(tok, rd) : instagram(tok, env.signedUrl ?? (async () => { throw new Error("no signed url"); })); })();
  const audited = acc.api_audit_status === "audited";
  const vis = platform === "tiktok" ? allowedPrivacy(audited, ["PUBLIC_TO_EVERYONE", "SELF_ONLY"])[0] : audited ? "public" : "private"; // 未審査は非公開
  const r = await publish(prov, postStore(db, { videoId: v.id, accountId, platform }), {
    complianceOk: comp?.overall_status === "PASS" || (comp?.overall_status === "WARNING" && mode !== "auto"), // WARNINGは自動投稿せず確認待ち
    accountConnected: !!acc.access_token_enc && acc.status !== "paused" && !acc.deleted_at, mode, confirmed: false, quotaOk: platform !== "youtube" || canUploadToday(0, posted, 5).allow,
  }, accountId, v.id, { videoPath: String(v.storage_path), title: String(v.title), description: String(v.description ?? ""), hashtags: ["#shorts"], isAigc: !!v.contains_ai_generated_content, visibility: vis });
  if (r.status === "failed") throw new Error("publish failed");
}

export const makeHandlers = (db: Db, env: Env): Handlers => ({
  script_job: (j) => generate(db, env, j),
  upload_job: (j) => upload(db, env, j),
});
