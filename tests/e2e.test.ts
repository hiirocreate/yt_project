import { describe, it, expect } from "vitest";
import { MemoryDb } from "@/lib/db/memory";
import { enqueueVideos, ensureSeed, dashboard, removeGenre, activeGenres } from "@/lib/services";
import { jobStore } from "@/lib/db/stores";
import { runDue } from "@/lib/jobs/runner";
import { makeHandlers } from "@/lib/jobs/handlers";
import { mkdtempSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { connState, authorizeUrl } from "@/lib/oauth/providers";
import type { Deps } from "@/lib/agents/types";
import { requestRegen, duplicateVideo } from "@/lib/regen";
import { cleanup, autoProduce, setSetting } from "@/lib/scheduler";
import { planAnalytics, fetchMetrics } from "@/lib/analytics/collect";
import { getDb } from "@/lib/db";
import { POST } from "@/app/api/posts/route";
import { POST as POSTV } from "@/app/api/voices/route";
import { postTexts, creditsText } from "@/lib/titles";
import { writeFileSync } from "node:fs";

const dir = mkdtempSync(join(tmpdir(), "e2e-"));
execFileSync("ffmpeg", ["-y", "-f", "lavfi", "-i", "sine=duration=8", join(dir, "s.wav")], { stdio: "ignore" });
const wav = new Uint8Array(readFileSync(join(dir, "s.wav")));
const topic = { title: "SCP-173", summary: "x".repeat(300), genre: "scp", meta: {}, sources: [{ url: "https://scp-wiki.net/scp-173", name: "SCP Wiki", license: "CC BY-SA 3.0", text: "原文".repeat(100) }] };
const scenes = JSON.stringify({ scenes: [0, 1, 2].map((i) => ({ narration: `独自の解説と考察その${i}です。背景を整理して語ります。`, sec: 3, visualPrompt: "corridor", kind: "ai_image", commentary: true })) });
const png = new Uint8Array(execFileSync("ffmpeg", ["-f", "lavfi", "-i", "color=c=gray:s=320x240", "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"], { stdio: ["ignore", "pipe", "ignore"] }));
const mkDeps = async (): Promise<Deps> => ({
  llm: { id: "stub", isPaid: false, complete: async (p) => (p.includes("claims") ? JSON.stringify({ claims: [] }) : scenes) },
  voice: { id: "v", isPaid: false, license: { license: "MIT", commercialUse: "commercial_ok" }, synthesize: async () => ({ audio: wav, mime: "audio/wav" }) },
  image: [{ id: "img", isPaid: false, license: { license: "CC0", commercialUse: "commercial_ok" }, generate: async (prompt) => ({ data: png, mime: "image/png", meta: { provider: "img", model: "m", prompt, generatedAt: new Date().toISOString(), license: "CC0" } }) }],
  video: [], history: { themes: [], scripts: [], structures: [] }, fetchSources: async () => [topic], findAsset: async () => null, render: async () => ({ path: "" }),
});

describe("service layer", () => {
  it("seeds 4 genres; add/soft-delete keeps history", async () => {
    const db = new MemoryDb(); await ensureSeed(db); expect(await activeGenres(db)).toHaveLength(4);
    await removeGenre(db, (await activeGenres(db))[0].id); expect(await activeGenres(db)).toHaveLength(3); expect(await db.list("genres")).toHaveLength(4);
  });
  it("おまかせ cycles genres; dashboard counts", async () => {
    const db = new MemoryDb(); await ensureSeed(db);
    await enqueueVideos(db, { genre: "any", count: 4, dur: "auto", sns: [], mode: "draft" });
    expect(new Set((await db.list("videos")).map((v) => v.genre_id)).size).toBe(4);
    expect((await dashboard(db)).running).toBe(4);
  });
});
const drain = async (db: MemoryDb, h: ReturnType<typeof makeHandlers>) => { let t = { ok: 0, failed: 0 }; for (let k = 0; k < 40; k++) { const r = await runDue(jobStore(db), h); if (!r.ok && !r.failed) break; t = { ok: t.ok + r.ok, failed: t.failed + r.failed }; } return t; };
describe("full flow (real ffmpeg, staged jobs)", () => {
  it("research→script→factcheck→asset→voice→render; review mode holds upload; scene regen makes v2", async () => {
    const db = new MemoryDb(); await ensureSeed(db);
    await db.insert("social_accounts", { platform: "youtube", display_name: "yt", post_mode: "review", status: "connected", access_token_enc: "x" });
    const [vid] = await enqueueVideos(db, { genre: "scp", count: 1, dur: 90, sns: ["youtube"], mode: "review" });
    await db.update("videos", vid, { generation_log: { requested: { sns: ["youtube"], mode: "review" } } });
    let uploaded = 0;
    const social = { youtube: { id: "youtube" as const, publish: async () => { uploaded++; return { publishId: "p" }; } } };
    const h = makeHandlers(db, { dataDir: dir, makeDeps: mkDeps, social });
    const r = await drain(db, h); expect(r.failed).toBe(0);
    const kinds = (await db.list("video_jobs")).map((j) => j.kind);
    for (const k of ["research_job", "script_job", "factcheck_job", "asset_job", "voice_job", "render_job", "upload_job"]) expect(kinds).toContain(k);
    const v = (await db.get("videos", vid))!;
    expect(v.status).toBe("ready"); expect(existsSync(String(v.storage_path))).toBe(true); expect(v.contains_ai_generated_content).toBe(true);
    expect((await db.list("compliance_checks"))[0].overall_status).toBe("PASS");
    expect((await db.list("scenes", { video_id: vid })).filter((s) => s.is_ai_generated)).toHaveLength(3);
    expect((await db.list("assets")).filter((a) => a.ai_generated)).toHaveLength(3); expect((await db.list("asset_licenses"))).toHaveLength(3);
    expect(uploaded).toBe(0); expect((await db.list("posts"))[0].status).toBe("waiting");
    // シーン単位再生成 → v2（他シーンは再利用）
    await requestRegen(db, { dataDir: dir, makeDeps: mkDeps }, vid, "scene", { sceneIdx: 1 });
    expect((await drain(db, h)).failed).toBe(0);
    const v2 = (await db.get("videos", vid))!; expect(v2.version).toBe(2); expect(existsSync(String(v2.storage_path))).toBe(true);
    expect((await db.list("posts"))).toHaveLength(1); // 再生成では新規投稿しない
    // 複製
    const d = await duplicateVideo(db, vid); expect(d.parent_video_id).toBe(vid); expect(await db.list("scenes", { video_id: d.id })).toHaveLength(3);
  }, 120_000);
  it("retention cleanup removes files, keeps rows", async () => {
    const db = new MemoryDb(); const f = join(mkdtempSync(join(tmpdir(), "ret-")), "v1.mp4"); writeFileSync(f, "x");
    const v = await db.insert("videos", { storage_path: f, status: "ready", created_at: "2000-01-01T00:00:00Z" });
    expect(await cleanup(db)).toBe(1); expect(existsSync(f)).toBe(false); expect((await db.get("videos", v.id))!.status).toBe("purged");
  });
});
describe("scheduler & analytics", () => {
  it("full-auto enqueues once per due slot", async () => {
    const db = new MemoryDb(); await ensureSeed(db); await setSetting(db, "full_auto", "true");
    const now = new Date("2026-10-01T14:30:00Z"); // 23:30 JST → 12/18/21/23時 → 本数上限2
    expect(await autoProduce(db, now)).toBe(8); expect(await autoProduce(db, now)).toBe(0);
  });
  it("plans & collects metrics per window", async () => {
    const db = new MemoryDb(); const p = await db.insert("posts", { video_id: "v", account_id: "a", platform: "youtube", status: "published", post_id: "yt1", published_at: new Date(Date.now() - 2 * 3600e3).toISOString() });
    expect(await planAnalytics(db)).toBe(1); expect(await planAnalytics(db)).toBe(0); // 2h経過→1hのみ
    void p;
  });
  it("fetchMetrics parses youtube", async () => {
    const f = (async () => new Response(JSON.stringify({ items: [{ statistics: { viewCount: "10", likeCount: "2", commentCount: "1" } }] }))) as unknown as typeof fetch;
    expect(await fetchMetrics("youtube", "x", "t", f)).toMatchObject({ views: 10, likes: 2, comments: 1 });
  });
});
describe("posts api", () => {
  it("requires TikTok consent; blocks BLOCKED; no dup", async () => {
    const db = getDb(); const v = await db.insert("videos", { title: "t", status: "ready", contains_ai_generated_content: true });
    await db.insert("compliance_checks", { video_id: v.id, overall_status: "PASS" });
    const post = (items: unknown[]) => POST(new Request("http://x/api/posts", { method: "POST", body: JSON.stringify({ videoId: v.id, items }) }));
    const base = { platform: "tiktok", accountId: "a", title: "t", description: "", hashtags: [], visibility: "SELF_ONLY" };
    expect((await post([{ ...base, consent: false }])).status).toBe(422);
    expect((await post([{ ...base, consent: true }])).status).toBe(202);
    expect((await db.list("posts"))[0]).toMatchObject({ is_aigc: true, confirmed: true });
    await post([{ ...base, consent: true }]); expect(await db.list("posts")).toHaveLength(1);
    const b = await db.insert("videos", { title: "b", status: "blocked" }); await db.insert("compliance_checks", { video_id: b.id, overall_status: "BLOCKED" });
    expect((await POST(new Request("http://x", { method: "POST", body: JSON.stringify({ videoId: b.id, items: [{ ...base, platform: "youtube", consent: true }] }) }))).status).toBe(422);
  });
  it("titles respect platform caps and add credits", async () => {
    const t = await postTexts(null, "youtube", { title: "あ".repeat(300), summary: "s", credits: creditsText([{ source_name: "SCP Wiki", license: "CC BY-SA 3.0" }]) });
    expect(t.title.length).toBe(100); expect(t.description).toContain("Source:"); expect(t.hashtags).toContain("#shorts");
  });
  it("UserVoice requires rights", async () => {
    const mk = (rights: boolean) => POSTV(new Request("http://x", { method: "POST", body: JSON.stringify({ name: "me", provider: "UserVoice", rights }) }));
    expect((await mk(false)).status).toBe(422); expect((await mk(true)).status).toBe(201);
  });
});
describe("oauth", () => {
  it("state/pkce in URL, token states", () => {
    const u = new URL(authorizeUrl("tiktok", "https://a/cb", "st", "ver", { TIKTOK_CLIENT_KEY: "k" } as never));
    expect(u.searchParams.get("state")).toBe("st"); expect(u.searchParams.get("code_challenge_method")).toBe("S256"); expect(u.searchParams.get("client_key")).toBe("k");
    expect(connState({})).toBe("disconnected"); expect(connState({ access_token_enc: "x", token_expires_at: "2000-01-01" })).toBe("expired");
    expect(connState({ access_token_enc: "x", token_expires_at: new Date(Date.now() + 3600e3).toISOString() })).toBe("expiring");
  });
});
