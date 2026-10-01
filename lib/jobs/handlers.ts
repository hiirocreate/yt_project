import { readFile } from "node:fs/promises";
import type { Db } from "@/lib/db/types";
import { publish } from "@/lib/agents/publishing";
import { postStore } from "@/lib/db/stores";
import { canUploadToday, YT_UPLOAD_COST } from "@/lib/publish/quota";
import { allowedPrivacy } from "@/lib/publish/tiktok";
import { youtube } from "@/lib/social/youtube";
import { tiktok } from "@/lib/social/tiktok";
import { instagram } from "@/lib/social/instagram";
import { accountToken } from "@/lib/social/token";
import { friendly } from "@/lib/errors";
import { notify } from "@/lib/notify";
import { collectMetrics } from "@/lib/analytics/collect";
import { researchStage, scriptStage, factcheckStage, assetStage, voiceStage, renderFromDb, sceneRegenStage, enqueue, type Env } from "@/lib/stages";
import type { Handlers, Job } from "./runner";
import type { SocialProvider } from "@/lib/providers/types";
export type { Env };

const vid = async (db: Db, j: Job) => String((await db.get("video_jobs", j.id))!.video_id);
const ymd = () => new Date().toISOString().slice(0, 10);

/** render_job: 描画・収益化チェック後、投稿先ごとに upload_job（または投稿待ち）を作成。 */
async function render(db: Db, env: Env, j: Job) {
  const id = await vid(db, j); const comp = await renderFromDb(db, env, id, { newVersion: !!j.payload.newVersion });
  if (j.payload.regen || comp.overall === "BLOCKED") return; // 再生成時は投稿しない / BLOCKEDは投稿しない
  const gen = ((await db.get("videos", id))!.generation_log as any)?.requested ?? {};
  if (gen.mode === "draft") return;
  await planPosts(db, id, gen.sns ?? [], gen.mode ?? "review");
}
export async function planPosts(db: Db, videoId: string, sns: string[], mode: string, schedule?: string) {
  const v = (await db.get("videos", videoId))!;
  for (const p of sns) {
    const acc = (await db.list("social_accounts")).find((a) => a.platform === p && !a.deleted_at && (!a.genre_id || a.genre_id === v.genre_id));
    if (!acc) { await notify(db, "no_account", "warn", `${p} が未接続のため投稿待ちにできませんでした。「SNS」から接続してください。`, "/accounts"); continue; }
    const m = acc.post_mode === "none" ? "none" : mode === "auto" && acc.post_mode === "auto" ? "auto" : "review";
    await enqueue(db, videoId, "upload_job", { platform: p, accountId: acc.id, mode: m }, schedule ? new Date(schedule) : new Date());
  }
}

async function upload(db: Db, env: Env, j: Job) {
  const { platform, accountId, mode } = j.payload as { platform: string; accountId: string; mode: "auto" | "review" | "none" };
  const v = (await db.get("videos", await vid(db, j)))!; const acc = (await db.get("social_accounts", accountId))!;
  const comp = (await db.list("compliance_checks", { video_id: v.id })).at(-1);
  const posted = (await db.list("posts", { platform })).filter((p) => p.status === "published" && String(p.published_at ?? "").startsWith(ymd())).length;
  const qKey = `yt_units_${ymd()}`; const qRow = (await db.list("settings", { key: qKey }))[0]; const used = Number(qRow?.value ?? 0);
  const prov: SocialProvider = env.social?.[platform] ?? (() => { const tok = () => accountToken(db, acc as never); const rd = async (p: string) => new Uint8Array(await readFile(p));
    return platform === "youtube" ? youtube(tok, rd) : platform === "tiktok" ? tiktok(tok, rd) : instagram(tok, env.signedUrl ?? (async () => { throw new Error("no signed url"); })); })();
  const audited = acc.api_audit_status === "audited";
  const vis = platform === "tiktok" ? allowedPrivacy(audited, ["PUBLIC_TO_EVERYONE", "SELF_ONLY"])[0] : audited ? "public" : "private"; // 未審査は非公開
  const existing = (await db.list("posts", { platform, account_id: accountId, video_id: v.id }))[0];
  const confirmed = !!existing?.confirmed; const meta = existing ?? {};
  const r = await publish(prov, postStore(db, { videoId: v.id, accountId, platform }), {
    complianceOk: comp?.overall_status === "PASS" || (comp?.overall_status === "WARNING" && mode !== "auto"), // WARNINGは自動投稿せず確認待ち
    accountConnected: !!acc.access_token_enc && acc.status !== "paused" && !acc.deleted_at, mode, confirmed, quotaOk: platform !== "youtube" || canUploadToday(used, posted, 5).allow,
  }, accountId, v.id, { videoPath: String(v.storage_path), title: String(meta.title ?? v.title), description: String(meta.description ?? v.description ?? ""), hashtags: (meta.hashtags as string[]) ?? ["#shorts"], isAigc: !!v.contains_ai_generated_content, visibility: String(meta.visibility ?? vis) });
  if (r.status === "published" && platform === "youtube") { if (qRow) await db.update("settings", qRow.id, { value: String(used + YT_UPLOAD_COST) }); else await db.insert("settings", { key: qKey, value: String(YT_UPLOAD_COST) }); }
  if (r.status === "waiting") await notify(db, "post_waiting", "info", `「${v.title}」は${platform}への投稿待ちです。`, `/videos/${v.id}/publish`);
  if (r.status === "waiting" && existing?.error_action?.toString().includes("再接続")) await notify(db, "auth", "error", friendly(platform, "auth_expired").what + friendly(platform, "auth_expired").action, "/accounts");
  if ("notifyUser" in r && r.notifyUser) await notify(db, "post_failed", "error", `「${v.title}」の${platform}投稿が失敗しました。`, `/videos/${v.id}`);
  if (r.status === "failed") throw new Error("publish failed");
}

export const makeHandlers = (db: Db, env: Env): Handlers => ({
  research_job: async (j) => researchStage(db, env, await vid(db, j)),
  script_job: async (j) => scriptStage(db, env, await vid(db, j)),
  factcheck_job: async (j) => factcheckStage(db, env, await vid(db, j)),
  asset_job: async (j) => assetStage(db, env, await vid(db, j)),
  voice_job: async (j) => { const id = await vid(db, j); await voiceStage(db, env, id, j.payload); },
  scene_regen_job: async (j) => sceneRegenStage(db, env, await vid(db, j), Number(j.payload.sceneIdx), j.payload.force as never),
  render_job: (j) => render(db, env, j),
  upload_job: (j) => upload(db, env, j),
  analytics_job: (j) => collectMetrics(db, j),
});
