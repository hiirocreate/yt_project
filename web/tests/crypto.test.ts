import { describe, it, expect } from "vitest";
import { randomBytes } from "node:crypto";
import { encryptJson, decryptJson } from "@/lib/crypto";
import { WORKFLOW_FOR } from "@/lib/github";
import { PROJECT_STATUS, PUB_STATUS } from "@/lib/labels";

describe("crypto (Python互換のAES-256-GCM)", () => {
  const k = randomBytes(32);
  it("暗号化→復号で元に戻り、平文を含まない", () => { const b = encryptJson({ refresh_token: "secret-token" }, k); expect(b).not.toContain("secret"); expect(decryptJson(b, k)).toEqual({ refresh_token: "secret-token" }); });
  it("改ざんを検出する", () => { const b = Buffer.from(encryptJson({ a: 1 }, k), "base64"); b[20] ^= 1; expect(() => decryptJson(b.toString("base64"), k)).toThrow(); });
  it("別の鍵では復号できない", () => { expect(() => decryptJson(encryptJson({ a: 1 }, k), randomBytes(32))).toThrow(); });
});
describe("表示ラベル", () => {
  it("仕様の投稿状態がすべて日本語化されている", () => { for (const s of ["unposted", "queued", "publishing", "published", "failed", "retry", "needs_human", "api_transfer_wait", "tiktok_transferring", "tiktok_confirm_wait", "tiktok_post_wait"]) expect(PUB_STATUS[s]).toBeTruthy(); expect(PROJECT_STATUS.hold).toBe("確認待ち"); });
  it("すべての制作ジョブに対応するワークフローがある", () => { for (const k of ["plan", "script", "assets", "voice", "render", "qc", "drive_upload", "publish_youtube", "tiktok_upload", "character_model"]) expect(WORKFLOW_FOR[k]).toMatch(/\.yml$/); });
});
