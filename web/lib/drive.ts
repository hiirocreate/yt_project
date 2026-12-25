import { supabaseAdmin } from "./supabase/admin";
import { decryptJson } from "./crypto";

const API = "https://www.googleapis.com/drive/v3";
let cache: { token: string; exp: number } | null = null;

/** Driveの認証(管理画面のOAuth接続で保存した暗号化refresh token)からアクセストークンを取得。 */
export async function driveToken(): Promise<string> {
  if (cache && cache.exp > Date.now() + 60_000) return cache.token;
  // 設定画面で再接続した最新のトークンを優先し、ダメなら環境変数の古いトークンも試す(古い方が先に使われて「認証切れ」が続くのを防ぐ)
  const cands: string[] = [];
  const { data } = await supabaseAdmin().from("system_settings").select("value").eq("key", "drive_auth").maybeSingle();
  if (data) { try { cands.push(decryptJson<{ refresh_token: string }>((data.value as { token_enc: string }).token_enc).refresh_token); } catch { /* 復号できない古い保存値は無視 */ } }
  const envTok = process.env.GOOGLE_REFRESH_TOKEN ?? ""; if (envTok && !cands.includes(envTok)) cands.push(envTok);
  if (!cands.length) throw new Error("Googleドライブが未接続です（設定 → Google接続）");
  let r: Response | null = null; let err: { error?: string } = {};
  for (const refresh of cands) {
    r = await fetch("https://oauth2.googleapis.com/token", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ client_id: process.env.GOOGLE_CLIENT_ID!, client_secret: process.env.GOOGLE_CLIENT_SECRET!, refresh_token: refresh, grant_type: "refresh_token" }) });
    if (r.ok) break;
    err = (await r.json().catch(() => ({}))) as { error?: string };
  }
  if (!r || !r.ok) {
    if (err.error === "invalid_grant") throw new Error("Googleの認証が切れています。Google Cloudの「OAuth同意画面(Google Auth Platform → 対象)」が「テスト」のままだと7日で切れるので、「本番環境」に変更してから、設定で再接続してください");
    throw new Error(`Googleに一時的に接続できませんでした（${err.error ?? r?.status}）。少し待ってからもう一度お試しください`);
  }
  const j = (await r.json()) as { access_token: string; expires_in: number }; cache = { token: j.access_token, exp: Date.now() + j.expires_in * 1000 }; return j.access_token;
}

/** Driveファイルをストリームで返す(Range対応)。 */
export async function driveStream(fileId: string, range: string | null): Promise<Response> {
  const t = await driveToken();
  return fetch(`${API}/files/${encodeURIComponent(fileId)}?alt=media&supportsAllDrives=true`, { headers: { Authorization: `Bearer ${t}`, ...(range ? { Range: range } : {}) } });
}

/** ブラウザから直接アップロードするための再開可能アップロードセッションを作成(トークンはブラウザへ渡さない)。 */
export async function createUploadSession(name: string, parent: string, mime: string, size: number, origin: string): Promise<string> {
  const t = await driveToken();
  const r = await fetch("https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable&supportsAllDrives=true", { method: "POST",
    headers: { Authorization: `Bearer ${t}`, "Content-Type": "application/json", "X-Upload-Content-Type": mime, "X-Upload-Content-Length": String(size), Origin: origin }, body: JSON.stringify({ name, parents: [parent] }) });
  if (!r.ok) throw new Error(`upload session failed (${r.status})`); return r.headers.get("location")!;
}

export async function ensureFolder(parent: string, name: string): Promise<string> {
  const t = await driveToken(); const h = { Authorization: `Bearer ${t}`, "Content-Type": "application/json" };
  const q = encodeURIComponent(`'${parent}' in parents and name='${name.replace(/'/g, "\\'")}' and mimeType='application/vnd.google-apps.folder' and trashed=false`);
  const f = (await (await fetch(`${API}/files?q=${q}&fields=files(id)&supportsAllDrives=true&includeItemsFromAllDrives=true`, { headers: h })).json()) as { files?: { id: string }[] };
  if (f.files?.[0]) return f.files[0].id;
  return ((await (await fetch(`${API}/files?supportsAllDrives=true`, { method: "POST", headers: h, body: JSON.stringify({ name, mimeType: "application/vnd.google-apps.folder", parents: [parent] }) })).json()) as { id: string }).id;
}
export async function ensurePath(root: string, path: string): Promise<string> { let cur = root; for (const p of path.split("/").filter(Boolean)) cur = await ensureFolder(cur, p); return cur; }

export async function driveQuota() {
  const t = await driveToken(); const j = (await (await fetch(`${API}/about?fields=storageQuota`, { headers: { Authorization: `Bearer ${t}` } })).json()) as { storageQuota: { limit?: string; usage: string } };
  const limit = j.storageQuota.limit ? Number(j.storageQuota.limit) : null; const used = Number(j.storageQuota.usage); return { limit, used, free: limit ? limit - used : null };
}
export async function rootFolder(): Promise<string | null> {
  if (process.env.DRIVE_ROOT_FOLDER_ID) return process.env.DRIVE_ROOT_FOLDER_ID;
  const { data } = await supabaseAdmin().from("system_settings").select("value").eq("key", "drive").maybeSingle(); return (data?.value as { root_id?: string } | undefined)?.root_id ?? null;
}

/** 不要になったファイル/フォルダをDriveのゴミ箱へ移動(30日間は復元可能)。アプリが作ったものだけ操作できる(drive.file)。失敗しても処理は止めない。 */
export async function trashFiles(ids: (string | null | undefined)[]): Promise<number> {
  const list = [...new Set(ids.filter((x): x is string => !!x))]; if (!list.length) return 0;
  let t: string; try { t = await driveToken(); } catch { return 0; }
  let n = 0;
  for (const id of list) {
    const r = await fetch(`${API}/files/${encodeURIComponent(id)}?supportsAllDrives=true`, { method: "PATCH", headers: { Authorization: `Bearer ${t}`, "Content-Type": "application/json" }, body: JSON.stringify({ trashed: true }) }).catch(() => null);
    if (r?.ok) n++;
  }
  return n;
}
