import type { Db } from "@/lib/db/types";
import { decrypt, encrypt } from "@/lib/security/crypto";
import { refresh } from "@/lib/oauth/providers";

/** 有効なアクセストークンを返す。期限5分前なら更新して暗号化保存。 */
export async function accountToken(db: Db, acc: { id: string; platform: unknown; access_token_enc: unknown; refresh_token_enc: unknown; token_expires_at: unknown }) {
  const exp = acc.token_expires_at ? Date.parse(String(acc.token_expires_at)) : Infinity;
  if (exp - Date.now() < 5 * 60_000 && acc.refresh_token_enc) { // 期限5分前なら更新
    const t = await refresh(String(acc.platform), decrypt(String(acc.refresh_token_enc)));
    await db.update("social_accounts", acc.id, { access_token_enc: encrypt(t.access), refresh_token_enc: t.refresh ? encrypt(t.refresh) : acc.refresh_token_enc, token_expires_at: t.expiresAt ?? null, status: "connected" });
    return t.access;
  }
  return decrypt(String(acc.access_token_enc));
}

