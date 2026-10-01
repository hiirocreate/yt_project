import { isIP } from "node:net";
/** SSRF対策: http(s)のみ、内部/予約アドレスを拒否（仕様117）。DNS解決後の再検証も呼び出し側で行うこと。 */
export function isSafeUrl(raw: string): boolean {
  let u: URL; try { u = new URL(raw); } catch { return false; }
  if (!["http:", "https:"].includes(u.protocol) || u.username || u.password) return false;
  const h = u.hostname.toLowerCase().replace(/^\[|\]$/g, "");
  if (h === "localhost" || h.endsWith(".local") || h.endsWith(".internal")) return false;
  if (isIP(h) === 4) {
    const [a, b] = h.split(".").map(Number);
    return !(a === 10 || a === 127 || a === 0 || (a === 169 && b === 254) || (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168));
  }
  if (isIP(h) === 6) return false;
  return true;
}
export const ALLOWED_UPLOAD_MIME = ["image/png", "image/jpeg", "image/webp", "video/mp4", "audio/mpeg", "audio/wav"];
export const MAX_UPLOAD_BYTES = 200 * 1024 * 1024;
export const validUpload = (mime: string, size: number) => ALLOWED_UPLOAD_MIME.includes(mime) && size > 0 && size <= MAX_UPLOAD_BYTES;
