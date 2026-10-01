import { createHash, randomBytes } from "node:crypto";

// 実装時点の公式仕様を要確認（エンドポイント/スコープは変更され得る）。
export type OAuthCfg = { authUrl: string; tokenUrl: string; scope: string; clientIdEnv: string; clientSecretEnv: string; clientIdParam: string; pkce: boolean; extra?: Record<string, string> };
export const OAUTH: Record<string, OAuthCfg> = {
  youtube: { authUrl: "https://accounts.google.com/o/oauth2/v2/auth", tokenUrl: "https://oauth2.googleapis.com/token", scope: "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly", clientIdEnv: "GOOGLE_CLIENT_ID", clientSecretEnv: "GOOGLE_CLIENT_SECRET", clientIdParam: "client_id", pkce: false, extra: { access_type: "offline", prompt: "consent" } },
  tiktok: { authUrl: "https://www.tiktok.com/v2/auth/authorize/", tokenUrl: "https://open.tiktokapis.com/v2/oauth/token/", scope: "user.info.basic,video.upload,video.publish", clientIdEnv: "TIKTOK_CLIENT_KEY", clientSecretEnv: "TIKTOK_CLIENT_SECRET", clientIdParam: "client_key", pkce: true },
  instagram: { authUrl: "https://www.facebook.com/v21.0/dialog/oauth", tokenUrl: "https://graph.facebook.com/v21.0/oauth/access_token", scope: "instagram_basic,instagram_content_publish,pages_show_list", clientIdEnv: "META_APP_ID", clientSecretEnv: "META_APP_SECRET", clientIdParam: "client_id", pkce: false },
};

export const newState = () => randomBytes(24).toString("base64url");
export const newVerifier = () => randomBytes(32).toString("base64url");
export const challenge = (v: string) => createHash("sha256").update(v).digest("base64url");

export function authorizeUrl(p: string, redirect: string, state: string, verifier?: string, env = process.env) {
  const c = OAUTH[p]; const u = new URL(c.authUrl);
  u.searchParams.set(c.clientIdParam, env[c.clientIdEnv] ?? "");
  u.searchParams.set("redirect_uri", redirect); u.searchParams.set("response_type", "code"); u.searchParams.set("scope", c.scope); u.searchParams.set("state", state);
  for (const [k, v] of Object.entries(c.extra ?? {})) u.searchParams.set(k, v);
  if (c.pkce && verifier) { u.searchParams.set("code_challenge", challenge(verifier)); u.searchParams.set("code_challenge_method", "S256"); }
  return u.toString();
}

export type Tokens = { access: string; refresh?: string; expiresAt?: string };
export async function exchange(p: string, code: string, redirect: string, verifier?: string, f: typeof fetch = fetch, env = process.env): Promise<Tokens> {
  const c = OAUTH[p];
  const body = new URLSearchParams({ [c.clientIdParam]: env[c.clientIdEnv] ?? "", client_secret: env[c.clientSecretEnv] ?? "", code, grant_type: "authorization_code", redirect_uri: redirect });
  if (verifier) body.set("code_verifier", verifier);
  const r = await f(c.tokenUrl, { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" }, body });
  if (!r.ok) throw new Error("token_exchange_failed");
  const j = (await r.json()) as { access_token: string; refresh_token?: string; expires_in?: number };
  return { access: j.access_token, refresh: j.refresh_token, expiresAt: j.expires_in ? new Date(Date.now() + j.expires_in * 1000).toISOString() : undefined };
}

/** 接続状態（仕様110）。 */
export function connState(a: Record<string, unknown>, now = Date.now()): "connected" | "expiring" | "expired" | "disconnected" {
  if (!a.access_token_enc) return "disconnected";
  const e = a.token_expires_at ? Date.parse(String(a.token_expires_at)) : NaN;
  if (!isNaN(e) && e < now) return "expired";
  if (!isNaN(e) && e - now < 3 * 86400_000) return "expiring";
  return "connected";
}

/** 期限切れ前のアクセストークン更新。新トークンは呼び出し側で暗号化保存する。 */
export async function refresh(p: string, refreshToken: string, f: typeof fetch = fetch, env = process.env): Promise<Tokens> {
  const c = OAUTH[p];
  const body = p === "tiktok"
    ? new URLSearchParams({ client_key: env[c.clientIdEnv] ?? "", client_secret: env[c.clientSecretEnv] ?? "", grant_type: "refresh_token", refresh_token: refreshToken })
    : p === "instagram"
      ? new URLSearchParams({ grant_type: "fb_exchange_token", client_id: env[c.clientIdEnv] ?? "", client_secret: env[c.clientSecretEnv] ?? "", fb_exchange_token: refreshToken })
      : new URLSearchParams({ client_id: env[c.clientIdEnv] ?? "", client_secret: env[c.clientSecretEnv] ?? "", grant_type: "refresh_token", refresh_token: refreshToken });
  const r = await f(c.tokenUrl, { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" }, body });
  if (!r.ok) throw new Error("refresh_failed");
  const j = (await r.json()) as { access_token: string; refresh_token?: string; expires_in?: number };
  return { access: j.access_token, refresh: j.refresh_token ?? refreshToken, expiresAt: j.expires_in ? new Date(Date.now() + j.expires_in * 1000).toISOString() : undefined };
}
