import { createCipheriv, createDecipheriv, randomBytes } from "node:crypto";
// OAuthトークン暗号化保存（AES-256-GCM）。サーバー専用。
const key = () => {
  const k = process.env.TOKEN_ENCRYPTION_KEY;
  if (!k || Buffer.from(k, "base64").length !== 32) throw new Error("TOKEN_ENCRYPTION_KEY (base64 32 bytes) is not set");
  return Buffer.from(k, "base64");
};
export function encrypt(plain: string): string {
  const iv = randomBytes(12); const c = createCipheriv("aes-256-gcm", key(), iv);
  const enc = Buffer.concat([c.update(plain, "utf8"), c.final()]);
  return [iv, c.getAuthTag(), enc].map((b) => b.toString("base64")).join(".");
}
export function decrypt(blob: string): string {
  const [iv, tag, enc] = blob.split(".").map((s) => Buffer.from(s, "base64"));
  const d = createDecipheriv("aes-256-gcm", key(), iv); d.setAuthTag(tag);
  return Buffer.concat([d.update(enc), d.final()]).toString("utf8");
}
const SECRET_KEYS = /(token|secret|password|api[_-]?key|authorization)/i;
/** ログへ秘密情報を出さない（仕様179）。 */
export function redact<T>(v: T): T {
  if (Array.isArray(v)) return v.map(redact) as T;
  if (v && typeof v === "object") return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, SECRET_KEYS.test(k) ? "[REDACTED]" : redact(x)])) as T;
  return v;
}
