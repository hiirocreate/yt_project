import { mkdir, writeFile, readFile } from "node:fs/promises";
import { join } from "node:path";
import { randomUUID } from "node:crypto";
import type { Db } from "@/lib/db/types";
import type { Row } from "@/lib/db/schema";
import type { Deps, Script, Topic } from "@/lib/agents/types";
import type { FactReport } from "@/lib/agents/factcheck";
import { research } from "@/lib/agents/research";
import { writeScript } from "@/lib/agents/script";
import { factCheck } from "@/lib/agents/factcheck";
import { resolveScene, type ResolvedScene } from "@/lib/agents/scene";
import { complianceAgent } from "@/lib/agents/compliance";
import { checkOriginality, type OriginalityResult } from "@/lib/compliance/originality";
import { canAutoUse, canAutoSelectVoice, type Commercial } from "@/lib/compliance/license";
import { renderVideo } from "@/lib/render/run";
import type { SubStyle } from "@/lib/render/subtitles";
import { getActivePrompt } from "@/lib/prompts";
import { recordUsage } from "@/lib/usage";

export type Env = { dataDir: string; makeDeps: (db: Db, genreSlug: string) => Promise<Deps>; social?: Record<string, import("@/lib/providers/types").SocialProvider>; signedUrl?: (p: string) => Promise<string>; whisper?: { bin?: string; model?: string } };
const MIME_EXT: Record<string, string> = { "image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "video/mp4": "mp4", "audio/wav": "wav", "audio/mpeg": "mp3" };
const MAX_REWRITES = 2;

export const enqueue = (db: Db, videoId: string, kind: string, payload: Record<string, unknown> = {}, runAfter = new Date()) =>
  db.insert("video_jobs", { video_id: videoId, kind, status: "PENDING", attempts: 0, max_attempts: 3, run_after: runAfter.toISOString(), payload });

type State = { topic?: Topic; script?: Script; fact?: FactReport; orig?: OriginalityResult; tries?: number; itemId?: string };
const dirOf = (env: Env, id: string) => join(env.dataDir, "videos", id);
export async function loadState(env: Env, id: string): Promise<State> { try { return JSON.parse(await readFile(join(dirOf(env, id), "state.json"), "utf8")); } catch { return {}; } }
export async function saveState(env: Env, id: string, s: State) { await mkdir(dirOf(env, id), { recursive: true }); await writeFile(join(dirOf(env, id), "state.json"), JSON.stringify(s)); }
export const saver = (env: Env, id: string) => async (data: Uint8Array, mime: string) => { const d = dirOf(env, id); await mkdir(d, { recursive: true }); const p = join(d, `${randomUUID()}.${MIME_EXT[mime] ?? "bin"}`); await writeFile(p, data); return p; };

const genreOf = async (db: Db, v: Row) => (await db.get("genres", String(v.genre_id)))!;

/** research_job */
export async function researchStage(db: Db, env: Env, videoId: string) {
  const v = (await db.get("videos", videoId))!; const g = await genreOf(db, v); const d = await env.makeDeps(db, String(g.slug));
  const { topic } = await research(d, String(g.slug));
  const item = await db.insert("research_items", { genre_id: g.id, title: topic.title, summary: topic.summary, genre_meta: topic.meta, scores: topic.scores ?? {}, status: "used" });
  for (const s of topic.sources) await db.insert("research_sources", { research_item_id: item.id, source_url: s.url, source_name: s.name, source_author: s.author, license: s.license, license_url: s.licenseUrl });
  await db.update("videos", videoId, { research_item_id: item.id, status: "researched" });
  await saveState(env, videoId, { topic, tries: 0, itemId: item.id });
  await enqueue(db, videoId, "script_job");
}
/** script_job */
export async function scriptStage(db: Db, env: Env, videoId: string) {
  const v = (await db.get("videos", videoId))!; const g = await genreOf(db, v); const st = await loadState(env, videoId);
  const d = await env.makeDeps(db, String(g.slug)); const prompt = await getActivePrompt(db, "script", String(g.id), String(g.script_prompt ?? ""));
  st.script = await writeScript(d, st.topic!, String(g.slug), Number(v.duration_sec ?? 90), prompt);
  await recordUsage(db, d.llm.id, "llm", 1); await saveState(env, videoId, st);
  await db.update("videos", videoId, { status: "scripted", script_structure_id: st.script.structureId });
  await enqueue(db, videoId, "factcheck_job");
}
/** factcheck_job（独自性チェック含む。不合格→再構成/再調査） */
export async function factcheckStage(db: Db, env: Env, videoId: string) {
  const v = (await db.get("videos", videoId))!; const g = await genreOf(db, v); const st = await loadState(env, videoId); const d = await env.makeDeps(db, String(g.slug));
  st.fact = await factCheck(d, st.script!, st.topic!);
  st.orig = checkOriginality({ script: st.script!.body, sourceTexts: st.topic!.sources.map((s) => s.text ?? ""), pastScripts: d.history.scripts, commentaryChars: st.script!.commentaryChars });
  const bad = st.orig.action !== "ok" || st.fact.failed;
  if (bad && (st.tries ?? 0) < MAX_REWRITES) { st.tries = (st.tries ?? 0) + 1; await saveState(env, videoId, st); return void (await enqueue(db, videoId, "script_job")); }
  const ver = (await db.list("scripts", { video_id: videoId })).length + 1;
  const sc = await db.insert("scripts", { video_id: videoId, version: ver, body: st.script!.body, originality_score: st.orig.score, fact_report: st.fact.claims });
  await db.insert("script_versions", { script_id: sc.id, version: ver, body: st.script!.body, note: st.tries ? `rewrite x${st.tries}` : "initial" });
  await db.update("videos", videoId, { status: "checked", generation_log: { ...(v.generation_log as object), originality: st.orig, factFailed: st.fact.failed, factReasons: st.fact.reasons } });
  await saveState(env, videoId, st); await enqueue(db, videoId, "asset_job");
}

/** 生成素材をassets/asset_licensesへ保存（出所・ライセンス・生成メタを記録）。 */
async function persistAsset(db: Db, a: NonNullable<ResolvedScene["asset"]>, kind: string, category: string, mime: string) {
  const row = await db.insert("assets", { kind: kind === "ai_video" ? "video" : "image", category, file_path: a.path, mime, ai_generated: !!a.ai, gen_meta: a.ai ?? {} });
  await db.insert("asset_licenses", { asset_id: row.id, source: a.ai ? `ai:${a.ai.provider}` : "library", license: a.ai ? "provider terms" : "library", commercial_use: a.commercial_use, attribution_required: false });
  return row.id;
}
/** asset_job: シーン素材の解決（フォールバック連鎖） */
export async function assetStage(db: Db, env: Env, videoId: string) {
  const v = (await db.get("videos", videoId))!; const g = await genreOf(db, v); const st = await loadState(env, videoId); const d = await env.makeDeps(db, String(g.slug));
  for (const old of await db.list("scenes", { video_id: videoId })) await db.update("scenes", old.id, { video_id: `${videoId}#old` }); // 再実行時は旧行を退避
  for (const s of st.script!.scenes) {
    const r = await resolveScene(d, s, saver(env, videoId));
    const assetId = r.asset ? (r.ai ? await persistAsset(db, r.asset, r.used, s.visualPrompt, r.used === "ai_video" ? "video/mp4" : "image/png") : r.asset.id) : null;
    if (r.ai) await recordUsage(db, r.ai.provider, r.used === "ai_video" ? "video" : "image", 1);
    await db.insert("scenes", { video_id: videoId, idx: s.idx, narration: s.narration, duration_sec: s.sec, asset_id: assetId, is_ai_generated: !!r.ai, ai_provider: r.ai?.provider, ai_model: r.ai?.model, prompt: s.visualPrompt, generated_at: r.ai?.generatedAt, fact_class: "UNCONFIRMED", used_kind: r.used });
  }
  await db.update("videos", videoId, { status: "assets" }); await enqueue(db, videoId, "voice_job");
}
/** voice_job */
export async function voiceStage(db: Db, env: Env, videoId: string, payload: Record<string, unknown> = {}, voiceName = "default") {
  const v = (await db.get("videos", videoId))!; const g = await genreOf(db, v); const d = await env.makeDeps(db, String(g.slug));
  const scenes = (await db.list("scenes", { video_id: videoId })).sort((a, b) => Number(a.idx) - Number(b.idx));
  // ジャンル設定のVoiceを使用。商用可否が未確認/自分の声で権利未確認のものは自動選択しない（仕様29,27）
  const vrow = g.voice_id ? await db.get("voices", String(g.voice_id)) : null;
  const okVoice = vrow && canAutoSelectVoice({ provider: String(vrow.provider), commercial_use: String(vrow.commercial_use) as Commercial, user_owned_rights_confirmed: !!vrow.user_owned_rights_confirmed }) ? vrow : null;
  const voice = await d.voice.synthesize(scenes.map((s) => String(s.narration)).join("\n"), okVoice?.model ? String(okVoice.model) : voiceName);
  const path = await saver(env, videoId)(voice.audio, voice.mime);
  await recordUsage(db, d.voice.id, "voice", 1);
  await db.update("videos", videoId, { audio_path: path, voice_id: okVoice?.id ?? null, status: "voiced", generation_log: { ...(v.generation_log as object), llm: d.llm.id, voice: d.voice.id } });
  await enqueue(db, videoId, "render_job", payload.regen ? { regen: true, newVersion: true } : {});
}

/** 使用可能なBGM（商用OKのみ）。ジャンル設定があれば優先。 */
async function pickBgm(db: Db, g: Row) {
  const m = (await db.list("music")).filter((x) => canAutoUse(String(x.commercial_use) as Commercial));
  return (m.find((x) => x.id === g.bgm_id) ?? m.find((x) => x.genre === g.slug) ?? m[0])?.file as string | undefined;
}
/** DBの状態から描画→収益化チェック→保存。シーン単位再生成からも使う。 */
export async function renderFromDb(db: Db, env: Env, videoId: string, opts: { newVersion?: boolean } = {}) {
  const v = (await db.get("videos", videoId))!; const g = await genreOf(db, v);
  const scenes = (await db.list("scenes", { video_id: videoId })).sort((a, b) => Number(a.idx) - Number(b.idx));
  const assets = new Map((await db.list("assets")).map((a) => [a.id, a])); const lics = new Map((await db.list("asset_licenses")).map((l) => [String(l.asset_id), l]));
  const version = opts.newVersion ? Number(v.version ?? 1) + 1 : Number(v.version ?? 1);
  const out = join(dirOf(env, videoId), `v${version}.mp4`); const bgm = await pickBgm(db, g); const sfx = (await db.list("sound_effects")).find((x) => canAutoUse(String(x.commercial_use) as Commercial))?.file as string | undefined;
  await renderVideo({ scenes: scenes.map((s) => { const a = assets.get(String(s.asset_id)); return { narration: String(s.narration), sec: Number(s.duration_sec), path: a ? String(a.file_path) : null, isVideo: s.used_kind === "ai_video" || a?.kind === "video" }; }),
    narrationPath: String(v.audio_path), bgm, sfx, style: ((v.caption_style || g.subtitle_style) as SubStyle) ?? "plain", out, whisper: env.whisper });
  const resolved = scenes.map((s) => { const a = assets.get(String(s.asset_id)); const l = a ? lics.get(a.id) : undefined; const meta = (a?.gen_meta ?? {}) as Record<string, string>;
    return { idx: Number(s.idx), narration: String(s.narration), sec: Number(s.duration_sec), visualPrompt: String(s.prompt ?? ""), kind: "motion" as const, used: "motion" as const, errors: [] as string[],
      asset: a ? { id: a.id, path: String(a.file_path), commercial_use: String(l?.commercial_use ?? "needs_review") as Commercial } : null, ai: s.is_ai_generated ? { provider: String(s.ai_provider), model: String(s.ai_model), prompt: String(meta.prompt ?? s.prompt), generatedAt: String(s.generated_at) } : undefined } as ResolvedScene; });
  const sources = v.research_item_id ? await db.list("research_sources", { research_item_id: String(v.research_item_id) }) : [];
  const log = (v.generation_log ?? {}) as { originality?: OriginalityResult; factFailed?: boolean; factReasons?: string[] };
  const recent = (await db.list("videos")).filter((x) => x.genre_id === v.genre_id && x.id !== videoId).sort((a, b) => String(a.created_at).localeCompare(String(b.created_at))).map((x) => String(x.script_structure_id ?? ""));
  const aiFlag = resolved.some((s) => s.ai);
  const comp = complianceAgent({ topic: { title: String(v.title ?? ""), summary: "", genre: String(g.slug), meta: {}, sources: sources.map((s) => ({ url: String(s.source_url), name: String(s.source_name) })) }, originality: log.originality ?? { score: 0, status: "WARNING", reasons: ["独自性チェック未実施"], action: "restructure" },
    fact: { claims: [], failed: !!log.factFailed, reasons: log.factReasons ?? [] }, scenes: resolved, aiFlag, structureId: String(v.script_structure_id ?? ""), recentStructures: recent, platformOk: true });
  await db.insert("compliance_checks", { video_id: videoId, originality_status: comp.checks.originality, license_status: comp.checks.license, source_status: comp.checks.source, ai_status: comp.checks.ai, platform_status: comp.checks.platform, overall_status: comp.overall, warnings: comp.warnings });
  const title = String(v.title ?? "") || String((await db.get("research_items", String(v.research_item_id)))?.title ?? "");
  await db.update("videos", videoId, { title, description: String(v.description ?? "") || title, version, storage_path: out, status: comp.overall === "BLOCKED" ? "blocked" : "ready", contains_ai_generated_content: aiFlag,
    generation_log: { ...(v.generation_log as object), history: [...(((v.generation_log as any)?.history) ?? []), ...(opts.newVersion ? [{ version: v.version, path: v.storage_path }] : [])], scenes: scenes.map((s) => ({ idx: s.idx, used: s.used_kind, ai: s.is_ai_generated ? s.ai_provider : null })), renderedAt: new Date().toISOString() } });
  return comp;
}

/** scene_regen_job: 指定シーンの素材だけ解決し直し→新バージョンで再描画。 */
export async function sceneRegenStage(db: Db, env: Env, videoId: string, sceneIdx: number, force?: "ai_video" | "ai_image") {
  const v = (await db.get("videos", videoId))!; const g = await genreOf(db, v); const d = await env.makeDeps(db, String(g.slug));
  const sc = (await db.list("scenes", { video_id: videoId })).find((s) => Number(s.idx) === sceneIdx)!;
  const draft = { idx: sceneIdx, narration: String(sc.narration), sec: Number(sc.duration_sec), visualPrompt: String(sc.prompt ?? ""), kind: force ?? "ai_image" } as import("@/lib/agents/types").SceneDraft;
  const r = await resolveScene(d, draft, saver(env, videoId));
  const assetId = r.asset ? (r.ai ? await persistAsset(db, r.asset, r.used, draft.visualPrompt, r.used === "ai_video" ? "video/mp4" : "image/png") : r.asset.id) : null;
  if (r.ai) await recordUsage(db, r.ai.provider, r.used === "ai_video" ? "video" : "image", 1);
  await db.update("scenes", sc.id, { asset_id: assetId, is_ai_generated: !!r.ai, ai_provider: r.ai?.provider ?? null, ai_model: r.ai?.model ?? null, generated_at: r.ai?.generatedAt ?? null, used_kind: r.used });
  await enqueue(db, videoId, "render_job", { regen: true, newVersion: true });
}
