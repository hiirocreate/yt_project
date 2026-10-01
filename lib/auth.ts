// 単一オーナー用の簡易認証（ADMIN_PASSWORD + 署名付きCookie）。Edge/Node両対応(Web Crypto)。
const enc = new TextEncoder();
export const COOKIE = "session";
const key = (secret: string) => crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
const hex = (b: ArrayBuffer) => [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, "0")).join("");

export async function signSession(secret: string, ttlSec = 7 * 86400, now = Date.now()) {
  const exp = String(Math.floor(now / 1000) + ttlSec);
  return `${exp}.${hex(await crypto.subtle.sign("HMAC", await key(secret), enc.encode(exp)))}`;
}
export async function verifySession(secret: string, token: string | undefined, now = Date.now()) {
  if (!secret || !token) return false;
  const [exp, sig] = token.split(".");
  if (!exp || !sig || Number(exp) * 1000 < now) return false;
  const want = hex(await crypto.subtle.sign("HMAC", await key(secret), enc.encode(exp)));
  let d = want.length ^ sig.length; for (let i = 0; i < want.length; i++) d |= want.charCodeAt(i) ^ (sig.charCodeAt(i) || 0);
  return d === 0;
}
