import { describe, it, expect } from "vitest";
import { runPipeline } from "@/lib/agents/pipeline";
import { verifyClaims } from "@/lib/agents/factcheck";
import { buildArgs } from "@/lib/render/ffmpeg";
import { splitLines, allocate, toAss } from "@/lib/render/subtitles";
import { parseWhisper } from "@/lib/render/whisper";
import { propose } from "@/lib/analytics/improve";
import { genreSummary } from "@/lib/analytics/metrics";
import { dueSlots } from "@/lib/schedule";
import { publish } from "@/lib/agents/publishing";
import { runDue } from "@/lib/jobs/runner";
import { SocialError } from "@/lib/social/http";
import type { Deps } from "@/lib/agents/types";

const topic = { title: "SCP-173 彫像", summary: "要約".repeat(80), genre: "scp", meta: {}, sources: [{ url: "https://scp-wiki.net/scp-173", name: "SCP Wiki", license: "CC BY-SA 3.0", text: "原文テキストはここに入る。".repeat(10) }] };
const script = (n = 4) => JSON.stringify({ scenes: Array.from({ length: n }, (_, i) => ({ narration: `独自の解説シーン${i}。考察を交えて背景を整理します。`.repeat(2), sec: 20, visualPrompt: "dark hallway", kind: i === 0 ? "ai_video" : "ai_image", commentary: i > 1 })) });
const deps = (over: Partial<Deps> = {}): Deps => ({
  llm: { id: "stub", isPaid: false, complete: async (p) => (p.includes("claims") ? JSON.stringify({ claims: [{ text: "x", cls: "FACT", sourceUrl: "https://scp-wiki.net/scp-173" }] }) : script()) },
  voice: { id: "v", isPaid: false, license: { license: "MIT", commercialUse: "commercial_ok" }, synthesize: async () => ({ audio: new Uint8Array(1), mime: "audio/wav" }) },
  image: [{ id: "i", isPaid: false, license: { license: "CC0", commercialUse: "commercial_ok" }, generate: async (prompt) => ({ data: new Uint8Array(1), mime: "image/png", meta: { provider: "i", model: "m", prompt, generatedAt: "now", license: "CC0" } }) }],
  video: [{ id: "bad", isPaid: false, license: { license: "x", commercialUse: "commercial_ok" }, generate: async () => { throw new Error("down"); } }],
  history: { themes: [], scripts: [], structures: [] }, fetchSources: async () => [topic], findAsset: async () => null,
  render: async () => ({ path: "/out.mp4" }), ...over,
});
const save = async () => "/tmp/x";

describe("pipeline", () => {
  it("completes end-to-end with AI video fallback to image", async () => {
    const r = await runPipeline(deps(), { genre: "scp", durationSec: 90 }, save);
    expect(r.scenes[0].used).toBe("ai_image");
    expect(r.containsAi).toBe(true);
    expect(r.compliance.overall).toBe("PASS");
  });
  it("falls to motion background when everything fails", async () => {
    const r = await runPipeline(deps({ image: [] }), { genre: "scp", durationSec: 90 }, save);
    expect(r.scenes.every((s) => s.used === "motion")).toBe(true);
  });
  it("rejects duplicate topics", async () => {
    await expect(runPipeline(deps({ history: { themes: ["SCP-173 彫像"], scripts: [], structures: [] } }), { genre: "scp", durationSec: 90 }, save)).rejects.toThrow("NO_TOPIC");
  });
  it("blocks verbatim source copy after rewrites", async () => {
    const copy = JSON.stringify({ scenes: [{ narration: topic.sources[0].text, sec: 20, visualPrompt: "a", kind: "stock" }] });
    const r = await runPipeline(deps({ llm: { id: "s", isPaid: false, complete: async (p) => (p.includes("claims") ? "{\"claims\":[]}" : copy) } }), { genre: "scp", durationSec: 90 }, save);
    expect(r.compliance.overall).toBe("BLOCKED");
  });
  it("fact check fails for sourceless FACT", () => expect(verifyClaims([{ text: "a", cls: "FACT" }], []).failed).toBe(true));
});

describe("render", () => {
  it("builds 9:16 H.264 args", () => {
    const a = buildArgs({ visuals: [{ path: "a.png", sec: 5, isVideo: false }, { path: null, sec: 5, isVideo: false }], narration: "n.wav", assPath: "s.ass", out: "o.mp4" }).join(" ");
    expect(a).toContain("scale=1080:1920"); expect(a).toContain("libx264"); expect(a).toContain("concat=n=2");
  });
  it("subtitles short & timed", () => {
    const l = splitLines("これはとても長い文章です、しかし字幕は短く分割されます。次の文です。");
    expect(l.every((x) => x.length <= 16)).toBe(true);
    const s = allocate(l, 0, 10); expect(s.at(-1)!.end).toBeCloseTo(10);
    expect(toAss(s, "bbs")).toContain("Dialogue");
  });
  it("parses whisper json", () => expect(parseWhisper({ transcription: [{ offsets: { from: 0, to: 1500 }, text: " こんにちは" }] })).toEqual([{ start: 0, end: 1.5, text: "こんにちは" }]));
});

describe("analytics", () => {
  const m = (v: number) => ({ views: v, likes: v / 10, comments: 1, shares: 0, saves: 0, followers_gained: 1 });
  const st = [90, 90, 90, 120, 120, 120].map((d, i) => ({ genre: "scp", durationSec: d, structureId: "a", postHour: 18, m: m(d === 120 ? 1000 : 100 + i) }));
  it("only proposes, never applies", () => {
    const p = propose(st, { duration: "90", structure: "a", postHour: "18" });
    expect(p).toHaveLength(1); expect(p[0]).toMatchObject({ axis: "duration", suggested: "120", status: "proposed" });
  });
  it("no proposal on few samples", () => expect(propose(st.slice(0, 2), { duration: "90", structure: "a", postHour: "18" })).toEqual([]));
  it("genre summary", () => expect(genreSummary(st)[0].posts).toBe(6));
});

describe("schedule", () => {
  it("due slots (JST) once", () => {
    const now = new Date("2026-10-01T09:30:00Z"); // 18:30 JST
    expect(dueSlots(now, ["12:00", "18:00", "21:00"], [], 5)).toEqual(["2026-10-01T12:00", "2026-10-01T18:00"]);
    expect(dueSlots(now, ["12:00", "18:00"], ["2026-10-01T12:00"], 1)).toEqual([]);
  });
});

describe("publishing", () => {
  const mk = () => { const rows: Record<string, any> = {}; return { rows, store: { existing: async (k: string) => rows[k] ?? null, update: async (k: string, p: any) => { rows[k] = { ...rows[k], ...p, attempts: p.attempts ?? rows[k]?.attempts ?? 0 }; } } }; };
  const gate = { complianceOk: true, accountConnected: true, mode: "auto" as const, confirmed: false, quotaOk: true };
  const inp = { videoPath: "v", title: "t", description: "d", hashtags: [], isAigc: false };
  const ok = { id: "youtube" as const, publish: async () => ({ publishId: "p" }) };
  it("publishes once, blocks duplicate", async () => {
    const { store } = mk();
    expect((await publish(ok, store, gate, "a", "v", inp)).status).toBe("published");
    expect((await publish(ok, store, gate, "a", "v", inp)).status).toBe("duplicate");
  });
  it("holds as waiting when blocked, never publishes", async () => {
    const { store } = mk();
    expect((await publish(ok, store, { ...gate, complianceOk: false }, "a", "v", inp)).status).toBe("waiting");
    expect((await publish(ok, store, { ...gate, mode: "review" }, "a", "v", inp)).status).toBe("waiting");
  });
  it("auth expiry -> waiting with friendly error", async () => {
    const { store, rows } = mk();
    const bad = { id: "tiktok" as const, publish: async () => { throw new SocialError("auth_expired", 401); } };
    expect((await publish(bad, store, gate, "a", "v", inp)).status).toBe("waiting");
    expect(Object.values(rows)[0].error_action).toContain("再接続");
  });
});

describe("job runner", () => {
  it("retries then fails", async () => {
    const fin: any[] = []; const j = { id: "1", kind: "k", attempts: 2, max_attempts: 3, payload: {} };
    await runDue({ claimDue: async () => [j], finish: async (_i, p) => { fin.push(p); }, log: async () => {} }, { k: async () => { throw new Error("boom"); } });
    expect(fin[0].status).toBe("FAILED");
  });
});
