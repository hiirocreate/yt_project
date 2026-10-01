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
describe("full flow (real ffmpeg)", () => {
  it("queued → generated mp4 → compliance saved → upload held for review", async () => {
    const db = new MemoryDb(); await ensureSeed(db);
    await db.insert("social_accounts", { platform: "youtube", display_name: "yt", post_mode: "review", status: "connected", access_token_enc: "x" });
    const [vid] = await enqueueVideos(db, { genre: "scp", count: 1, dur: 90, sns: ["youtube"], mode: "review" });
    let uploaded = 0;
    const social = { youtube: { id: "youtube" as const, publish: async () => { uploaded++; return { publishId: "p" }; } } };
    const h = makeHandlers(db, { dataDir: dir, makeDeps: mkDeps, social });
    expect(await runDue(jobStore(db), h)).toEqual({ ok: 1, failed: 0 });
    const v = (await db.get("videos", vid))!;
    expect(v.status).toBe("ready"); expect(existsSync(String(v.storage_path))).toBe(true); expect(v.contains_ai_generated_content).toBe(true);
    expect((await db.list("compliance_checks"))[0].overall_status).toBe("PASS");
    expect((await db.list("scenes")).filter((s) => s.is_ai_generated)).toHaveLength(3);
    expect(await runDue(jobStore(db), h)).toEqual({ ok: 1, failed: 0 }); // upload_job
    expect(uploaded).toBe(0); // review mode: 確認前は投稿しない
    expect((await db.list("posts"))[0].status).toBe("waiting");
  }, 90_000);
});
describe("oauth", () => {
  it("state/pkce in URL, token states", () => {
    const u = new URL(authorizeUrl("tiktok", "https://a/cb", "st", "ver", { TIKTOK_CLIENT_KEY: "k" } as never));
    expect(u.searchParams.get("state")).toBe("st"); expect(u.searchParams.get("code_challenge_method")).toBe("S256"); expect(u.searchParams.get("client_key")).toBe("k");
    expect(connState({})).toBe("disconnected"); expect(connState({ access_token_enc: "x", token_expires_at: "2000-01-01" })).toBe("expired");
    expect(connState({ access_token_enc: "x", token_expires_at: new Date(Date.now() + 3600e3).toISOString() })).toBe("expiring");
  });
});
