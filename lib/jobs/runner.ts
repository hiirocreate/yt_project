import { nextOnFailure } from "@/lib/jobs";
import { redact } from "@/lib/security/crypto";

export type Job = { id: string; kind: string; attempts: number; max_attempts: number; payload: Record<string, unknown> };
export type JobStore = {
  claimDue: (limit: number) => Promise<Job[]>; // PENDING/RETRYING かつ run_after<=now を RUNNING にして返す
  finish: (id: string, patch: Record<string, unknown>) => Promise<void>;
  log: (row: Record<string, unknown>) => Promise<void>;
};
export type Handlers = Record<string, (j: Job) => Promise<void>>;

/** Workerから呼ばれる。レンダリングは別サーバーのhandlerが担当（Worker内では動画処理しない）。 */
export async function runDue(store: JobStore, handlers: Handlers, limit = 5) {
  const jobs = await store.claimDue(limit); let ok = 0, failed = 0;
  for (const j of jobs) {
    try {
      const h = handlers[j.kind]; if (!h) throw new Error(`no handler: ${j.kind}`);
      await h(j); await store.finish(j.id, { status: "SUCCESS" }); ok++;
      await store.log({ operation: j.kind, status: "SUCCESS", job_id: j.id });
    } catch (e) {
      const n = nextOnFailure(j.attempts, j.max_attempts);
      await store.finish(j.id, { status: n.status, attempts: j.attempts + 1, run_after: n.runAfter?.toISOString(), error_what: "処理に失敗しました。", error_cause: e instanceof Error ? e.message.slice(0, 200) : "unknown", error_action: n.status === "RETRYING" ? "自動で再実行します。" : "「再実行」を押してください。" });
      await store.log(redact({ operation: j.kind, status: n.status, job_id: j.id }));
      failed++;
    }
  }
  return { ok, failed };
}
