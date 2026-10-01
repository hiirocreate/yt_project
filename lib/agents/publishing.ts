import type { SocialProvider, PostInput } from "@/lib/providers/types";
import { idempotencyKey } from "@/lib/publish/idempotency";
import { friendly } from "@/lib/errors";
import { nextOnFailure } from "@/lib/jobs";
import { SocialError } from "@/lib/social/http";

export type PostRow = { id: string; platform: string; accountId: string; videoId: string; status: string; attempts: number; idempotencyKey: string };
export type PostStore = {
  existing: (key: string) => Promise<PostRow | null>;
  update: (key: string, patch: Record<string, unknown>) => Promise<void>;
};
export type Gate = { complianceOk: boolean; accountConnected: boolean; mode: "auto" | "review" | "none"; confirmed: boolean; quotaOk: boolean };

/** 自動投稿の安全設計（仕様13,67,175）: 条件を満たさない場合は削除せず「投稿待ち」で保持。 */
export async function publish(prov: SocialProvider, store: PostStore, g: Gate, accountId: string, videoId: string, input: Omit<PostInput, "idempotencyKey">, maxAttempts = 3) {
  const key = idempotencyKey(prov.id, accountId, videoId);
  const ex = await store.existing(key);
  if (ex && ["published", "publishing"].includes(ex.status)) return { status: "duplicate" as const };
  if (g.mode === "none" || !g.complianceOk || !g.accountConnected || !g.quotaOk || (g.mode === "review" && !g.confirmed)) {
    await store.update(key, { status: "waiting" });
    return { status: "waiting" as const };
  }
  await store.update(key, { status: "publishing" });
  try {
    const r = await prov.publish(accountId, { ...input, idempotencyKey: key });
    await store.update(key, { status: "published", publish_id: r.publishId, post_id: r.postId, post_url: r.postUrl, published_at: new Date().toISOString() });
    return { status: "published" as const, result: r };
  } catch (e) {
    const code = e instanceof SocialError ? e.code : "unknown";
    const f = friendly(prov.id, code), attempts = (ex?.attempts ?? 0) + 1;
    const next = f.retryable ? nextOnFailure(attempts - 1, maxAttempts) : { status: "FAILED" as const, notifyUser: true, runAfter: null };
    // 認証切れは再接続後に自動投稿できるよう「投稿待ち」に戻す（仕様176）
    const status = code === "auth_expired" || code === "quota" ? "waiting" : next.status === "RETRYING" ? "scheduled" : "failed";
    await store.update(key, { status, attempts, error_what: f.what, error_cause: f.cause, error_action: f.action, scheduled_at: next.runAfter?.toISOString() });
    return { status, notifyUser: next.notifyUser, error: f };
  }
}
