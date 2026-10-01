import { describe, it, expect } from "vitest";
import { generateKeyPairSync } from "node:crypto";
import { SheetsDb, colLetter, toCell, fromCell } from "@/lib/db/sheets";
import { MemoryDb } from "@/lib/db/memory";
import { SCHEMA } from "@/lib/db/schema";
import { jobStore, postStore } from "@/lib/db/stores";
import { runDue } from "@/lib/jobs/runner";
import { publish } from "@/lib/agents/publishing";
import { signSession, verifySession } from "@/lib/auth";

/** 簡易Sheets API偽サーバー: タブごとの2次元配列を保持。 */
function fakeSheets() {
  const tabs: Record<string, unknown[][]> = {}; const calls: string[] = [];
  const f = (async (url: string, init: any = {}) => {
    const u = new URL(url); const path = decodeURIComponent(u.pathname); calls.push(`${init.method ?? "GET"} ${path}`);
    const ok = (b: unknown) => new Response(JSON.stringify(b), { status: 200 });
    if (u.host === "oauth2.googleapis.com") return ok({ access_token: "t", expires_in: 3600 });
    if (path.endsWith(":batchUpdate")) { for (const r of JSON.parse(init.body).requests) tabs[r.addSheet.properties.title] = []; return ok({}); }
    const m = path.match(/\/values\/([^!]+)!([A-Z]+)(\d*)(?::([A-Z]+)(\d*))?(:append)?$/);
    if (path.endsWith("/spreadsheets/S") ) return ok({ sheets: Object.keys(tabs).map((title) => ({ properties: { title } })) });
    if (!m) return new Response("", { status: 404 });
    const [, tab, , r1, , , app] = m; const vals = init.body ? JSON.parse(init.body).values : null;
    if (!init.method || init.method === "GET") return ok({ values: tabs[tab] });
    if (app || path.endsWith(":append")) { tabs[tab].push(...vals); return ok({}); }
    tabs[tab][Number(r1) - 1] = vals[0]; return ok({});
  }) as unknown as typeof fetch;
  return { f, tabs, calls };
}
const mkSheets = () => {
  const { privateKey } = generateKeyPairSync("rsa", { modulusLength: 2048, privateKeyEncoding: { type: "pkcs8", format: "pem" }, publicKeyEncoding: { type: "spki", format: "pem" } });
  const s = fakeSheets(); return { ...s, db: new SheetsDb({ spreadsheetId: "S", clientEmail: "x@y", privateKey, cacheMs: 0, fetch: s.f }) };
};

describe("sheets db", () => {
  it("column letters", () => { expect(colLetter(0)).toBe("A"); expect(colLetter(25)).toBe("Z"); expect(colLetter(26)).toBe("AA"); });
  it("cell roundtrip", () => {
    const c = { name: "x", type: "j" as const }; expect(fromCell(toCell(["a", 1], c), c)).toEqual(["a", 1]);
    expect(fromCell("TRUE", { name: "b", type: "b" })).toBe(true); expect(fromCell("", { name: "n", type: "n" })).toBeNull();
  });
  it("setup creates all tabs with headers once", async () => {
    const { db, tabs } = mkSheets();
    expect((await db.setup()).length).toBe(Object.keys(SCHEMA).length);
    expect(tabs.genres[0][0]).toBe("id");
    const again = await db.setup(); expect(again).toEqual([]);
  });
  it("insert / get / list / update / softDelete", async () => {
    const { db, tabs } = mkSheets(); await db.setup();
    // headers are written by PUT; emulate sheet having header row
    const g = await db.insert("genres", { slug: "scp", name: "SCP", enabled: true, post_times: ["12:00", "18:00"], videos_per_day: 2 });
    const got = await db.get("genres", g.id);
    expect(got).toMatchObject({ slug: "scp", enabled: true, post_times: ["12:00", "18:00"], videos_per_day: 2 });
    expect(await db.list("genres", { slug: "x" })).toEqual([]);
    const u = await db.update("genres", g.id, { name: "SCP財団" });
    expect(u.name).toBe("SCP財団"); expect((await db.get("genres", g.id))!.name).toBe("SCP財団");
    await db.softDelete("genres", g.id); expect((await db.get("genres", g.id))!.deleted_at).toBeTruthy();
    expect(tabs.genres.length).toBeGreaterThan(0);
  });
});

describe("stores on db", () => {
  it("job claim → success; failure → FAILED when out of attempts", async () => {
    const db = new MemoryDb(); const past = new Date(Date.now() - 1000).toISOString();
    const a = await db.insert("video_jobs", { kind: "k", status: "PENDING", attempts: 0, max_attempts: 3, run_after: past });
    const b = await db.insert("video_jobs", { kind: "bad", status: "PENDING", attempts: 2, max_attempts: 3, run_after: past });
    const r = await runDue(jobStore(db), { k: async () => {}, bad: async () => { throw new Error("x"); } });
    expect(r).toEqual({ ok: 1, failed: 1 });
    expect((await db.get("video_jobs", a.id))!.status).toBe("SUCCESS");
    expect((await db.get("video_jobs", b.id))!.status).toBe("FAILED");
    expect(await db.list("system_logs")).toHaveLength(2);
  });
  it("posts: one row per idempotency key, duplicates blocked", async () => {
    const db = new MemoryDb(); const ctx = { videoId: "v", accountId: "a", platform: "youtube" };
    const prov = { id: "youtube" as const, publish: async () => ({ publishId: "p", postUrl: "u" }) };
    const g = { complianceOk: true, accountConnected: true, mode: "auto" as const, confirmed: false, quotaOk: true };
    const inp = { videoPath: "v", title: "t", description: "d", hashtags: [], isAigc: false };
    expect((await publish(prov, postStore(db, ctx), g, "a", "v", inp)).status).toBe("published");
    expect((await publish(prov, postStore(db, ctx), g, "a", "v", inp)).status).toBe("duplicate");
    const rows = await db.list("posts"); expect(rows).toHaveLength(1); expect(rows[0]).toMatchObject({ status: "published", post_url: "u" });
  });
});

describe("session auth", () => {
  it("valid, tampered, expired", async () => {
    const t = await signSession("s"); expect(await verifySession("s", t)).toBe(true);
    expect(await verifySession("other", t)).toBe(false); expect(await verifySession("s", t.slice(0, -1) + "0")).toBe(false);
    expect(await verifySession("s", await signSession("s", 1, 0))).toBe(false);
  });
});
