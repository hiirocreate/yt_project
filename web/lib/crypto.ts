import { createCipheriv, createDecipheriv, randomBytes } from "node:crypto";
// Python(worker/factory/crypto.py)と同一形式: base64( nonce(12) || ciphertext || tag(16) )。AES-256-GCM。
const key = () => { const k = Buffer.from(process.env.TOKEN_ENCRYPTION_KEY ?? "", "base64"); if (k.length !== 32) throw new Error("TOKEN_ENCRYPTION_KEY must be base64 of 32 bytes"); return k; };
export function encryptJson(obj: unknown, k: Buffer = key()): string {
  const nonce = randomBytes(12); const c = createCipheriv("aes-256-gcm", k, nonce);
  const ct = Buffer.concat([c.update(JSON.stringify(obj), "utf8"), c.final()]); return Buffer.concat([nonce, ct, c.getAuthTag()]).toString("base64");
}
export function decryptJson<T = Record<string, unknown>>(blob: string, k: Buffer = key()): T {
  const raw = Buffer.from(blob, "base64"); const d = createDecipheriv("aes-256-gcm", k, raw.subarray(0, 12));
  d.setAuthTag(raw.subarray(raw.length - 16)); return JSON.parse(Buffer.concat([d.update(raw.subarray(12, raw.length - 16)), d.final()]).toString("utf8")) as T;
}
