import { describe, it, expect } from "vitest";
import { canAutoUse, licenseStatus, canAutoSelectVoice } from "@/lib/compliance/license";
import { checkOriginality } from "@/lib/compliance/originality";
import { overall, templateStatus } from "@/lib/compliance/overall";
import { idempotencyKey } from "@/lib/publish/idempotency";
import { canUploadToday } from "@/lib/publish/quota";
import { allowedPrivacy, canDirectPost } from "@/lib/publish/tiktok";
import { nextOnFailure } from "@/lib/jobs";
import { isSafeUrl, validUpload } from "@/lib/security/url";
import { redact } from "@/lib/security/crypto";
import { resolveChain, register, withFallback } from "@/lib/providers/registry";
import { pickStructure } from "@/lib/genres";
import { clampDuration } from "@/lib/duration";

describe("license", () => {
  it("unknown license is blocked", () => {
    expect(canAutoUse("needs_review")).toBe(false);
    expect(licenseStatus([{ commercial_use: "needs_review" }])).toBe("BLOCKED");
    expect(licenseStatus([{ commercial_use: "commercial_ok" }])).toBe("PASS");
  });
  it("unconfirmed user voice not auto-selected", () => {
    expect(canAutoSelectVoice({ provider: "UserVoice", commercial_use: "commercial_ok" })).toBe(false);
  });
});
describe("originality", () => {
  const src = "この施設では異常な物体が収容されており職員は厳重な管理の下で観察を続けている".repeat(3);
  it("blocks verbatim copy", () => expect(checkOriginality({ script: src, sourceTexts: [src], pastScripts: [], commentaryChars: 0 }).status).toBe("BLOCKED"));
  it("passes original text", () => {
    const s = "まったく別の語り口で、背景と考察を交えながら全体像を整理していきます。".repeat(5);
    expect(checkOriginality({ script: s, sourceTexts: [src], pastScripts: [], commentaryChars: s.length }).status).toBe("PASS");
  });
});
describe("overall/template", () => {
  it("worst wins", () => expect(overall({ originality: "PASS", license: "PASS", source: "PASS", ai: "PASS", platform: "PASS", template: "WARNING" })).toBe("WARNING"));
  it("repeat structure warns", () => expect(templateStatus("a", ["b", "a"])).toBe("WARNING"));
});
describe("duplicate", () => {
  it("idempotency key stable & distinct", () => {
    expect(idempotencyKey("youtube", "a", "v")).toBe(idempotencyKey("youtube", "a", "v"));
    expect(idempotencyKey("youtube", "a", "v")).not.toBe(idempotencyKey("tiktok", "a", "v"));
  });
});
describe("quota / tiktok / retry", () => {
  it("defers when quota short", () => expect(canUploadToday(9000, 1, 5).allow).toBe(false));
  it("allows with quota", () => expect(canUploadToday(0, 0, 5).allow).toBe(true));
  it("unaudited => private only", () => expect(allowedPrivacy(false, ["PUBLIC_TO_EVERYONE", "SELF_ONLY"])).toEqual(["SELF_ONLY"]));
  it("needs consent", () => expect(canDirectPost({ account: "a", privacy: "SELF_ONLY", title: "t", videoId: "v", confirmedByUser: false })).toBe(false));
  it("retry then fail", () => {
    expect(nextOnFailure(0, 3).status).toBe("RETRYING");
    expect(nextOnFailure(2, 3)).toMatchObject({ status: "FAILED", notifyUser: true });
  });
});
describe("security", () => {
  it("SSRF", () => {
    for (const u of ["http://127.0.0.1", "http://localhost", "http://10.0.0.1", "file:///etc/passwd", "http://169.254.169.254"]) expect(isSafeUrl(u)).toBe(false);
    expect(isSafeUrl("https://example.com/a")).toBe(true);
  });
  it("upload validation", () => { expect(validUpload("application/x-sh", 10)).toBe(false); expect(validUpload("image/png", 10)).toBe(true); });
  it("redacts secrets", () => expect(redact({ access_token: "x", a: { apiKey: "y", ok: 1 } })).toEqual({ access_token: "[REDACTED]", a: { apiKey: "[REDACTED]", ok: 1 } }));
});
describe("providers", () => {
  it("never selects paid unless allowed", () => {
    register("llm", { id: "free", isPaid: false, complete: async () => "" });
    register("llm", { id: "paid", isPaid: true, complete: async () => "" });
    expect(resolveChain("llm", ["paid", "free"]).map((p) => p.id)).toEqual(["free"]);
  });
  it("fallback chain ends with last resort", async () => {
    const r = await withFallback([async () => { throw new Error("x"); }, async () => { throw new Error("y"); }], async () => "motion-bg");
    expect(r).toMatchObject({ value: "motion-bg", usedIndex: 2 });
  });
});
describe("misc", () => {
  it("structure not repeated", () => { for (let i = 0; i < 50; i++) expect(pickStructure(["a", "b", "c"], ["a"])).not.toBe("a"); });
  it("duration clamp", () => { expect(clampDuration(10)).toBe(70); expect(clampDuration(999)).toBe(180); });
});
