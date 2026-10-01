export type JobStatus = "PENDING" | "RUNNING" | "SUCCESS" | "FAILED" | "RETRYING" | "CANCELLED";
export const PIPELINE = ["research_job", "script_job", "factcheck_job", "voice_job", "asset_job", "render_job", "upload_job", "analytics_job"] as const;

/** 失敗時: 回数内ならRETRYING(指数バックオフ)、超えたらFAILED→ユーザー通知。 */
export function nextOnFailure(attempts: number, max: number, now = Date.now()) {
  if (attempts + 1 >= max) return { status: "FAILED" as const, notifyUser: true, runAfter: null };
  return { status: "RETRYING" as const, notifyUser: false, runAfter: new Date(now + 2 ** attempts * 60_000) };
}
