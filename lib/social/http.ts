/** HTTP失敗を friendly() のコードへ分類。トークンはログに出さない。 */
export class SocialError extends Error { constructor(public code: string, public status?: number) { super(code); } }
export function classify(status: number, body: string): string {
  if (status === 401) return "auth_expired";
  if (status === 429) return "rate_limited";
  if (/quotaExceeded|dailyLimitExceeded/i.test(body)) return "quota";
  if (/spam_risk|reached_active_user_cap|daily_post/i.test(body)) return "post_limit";
  if (/unaudited_client/i.test(body)) return "unaudited";
  if (/url_ownership_unverified/i.test(body)) return "url_ownership";
  return status >= 500 || status === 0 ? "upload_failed" : "unknown";
}
export async function call(url: string, init: RequestInit): Promise<Response> {
  let r: Response; try { r = await fetch(url, init); } catch { throw new SocialError("upload_failed", 0); }
  if (!r.ok) throw new SocialError(classify(r.status, await r.text().catch(() => "")), r.status);
  return r;
}
export type TokenSource = (accountId: string) => Promise<string>; // 復号済みトークンを返す（サーバー内のみ）
