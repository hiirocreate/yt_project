import { redact } from "@/lib/security/crypto";
import type { Job, JobStore } from "@/lib/jobs/runner";
import type { PostStore } from "@/lib/agents/publishing";
import type { Db } from "./types";

export const jobStore = (db: Db): JobStore => ({
  async claimDue(limit) {
    const now = new Date().toISOString();
    const due = (await db.list("video_jobs")).filter((j) => ["PENDING", "RETRYING"].includes(String(j.status)) && String(j.run_after ?? "") <= now).slice(0, limit);
    const out: Job[] = [];
    for (const j of due) { // 単一Workerが処理する前提。RUNNINGにしてから返す
      await db.update("video_jobs", j.id, { status: "RUNNING", updated_at: now });
      out.push({ id: j.id, kind: String(j.kind), attempts: Number(j.attempts ?? 0), max_attempts: Number(j.max_attempts ?? 3), payload: (j.payload as Record<string, unknown>) ?? {} });
    }
    return out;
  },
  async finish(id, patch) { await db.update("video_jobs", id, { ...patch, updated_at: new Date().toISOString() }); },
  async log(row) { await db.insert("system_logs", redact(row)); },
});

export const postStore = (db: Db, ctx: { videoId: string; accountId: string; platform: string }): PostStore => ({
  async existing(key) {
    const p = (await db.list("posts", { idempotency_key: key }))[0];
    return p ? { id: p.id, platform: String(p.platform), accountId: String(p.account_id), videoId: String(p.video_id), status: String(p.status), attempts: Number(p.attempts ?? 0), idempotencyKey: key } : null;
  },
  async update(key, patch) {
    const p = (await db.list("posts", { idempotency_key: key }))[0];
    if (p) await db.update("posts", p.id, patch);
    else await db.insert("posts", { video_id: ctx.videoId, account_id: ctx.accountId, platform: ctx.platform, idempotency_key: key, ...patch });
  },
});
