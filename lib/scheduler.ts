import type { Db } from "@/lib/db/types";
import { dueSlots } from "@/lib/schedule";
import { enqueueVideos } from "@/lib/services";
import { planAnalytics } from "@/lib/analytics/collect";
import { propose } from "@/lib/analytics/improve";
import { videoStats } from "@/lib/analytics/collect";
import { notify } from "@/lib/notify";
import { accountToken } from "@/lib/social/token";
import { WINDOWS, type Window } from "@/lib/analytics/metrics";
import { rmSync, existsSync } from "node:fs";
import { dirname } from "node:path";

const flag = async (db: Db, key: string) => String((await db.list("settings", { key }))[0]?.value ?? "");
export async function setSetting(db: Db, key: string, value: string) { const r = (await db.list("settings", { key }))[0]; return r ? db.update("settings", r.id, { value }) : db.insert("settings", { key, value }); }
export const getSetting = flag;

/** 完全自動モード: ジャンルごとの投稿枠(JST)ごとに1本ずつ制作を投入。枠はsettingsに記録し重複投入しない。 */
export async function autoProduce(db: Db, now = new Date()) {
  if ((await flag(db, "full_auto")) !== "true") return 0;
  let made = 0; const dur = (await flag(db, "default_duration")) || "auto";
  for (const g of (await db.list("genres")).filter((x) => x.enabled && !x.deleted_at)) {
    const done = (await db.list("settings")).filter((s) => String(s.key).startsWith(`slot:${g.id}:`)).map((s) => String(s.key).slice(`slot:${g.id}:`.length));
    const slots = dueSlots(now, (g.post_times as string[]) ?? [], done, Number(g.videos_per_day ?? 0));
    for (const slot of slots) {
      await setSetting(db, `slot:${g.id}:${slot}`, "1"); // 先に記録（二重投入防止）
      await enqueueVideos(db, { genre: String(g.slug), count: 1, dur: dur === "auto" ? "auto" : Number(dur), sns: (await db.list("social_accounts")).filter((a) => !a.deleted_at && a.post_mode !== "none" && (!a.genre_id || a.genre_id === g.id)).map((a) => String(a.platform)), mode: "auto" }); made++;
    }
  }
  return made;
}

/** 保存期間を過ぎた動画ファイルを削除（仕様122）。DB行（履歴・出典・分析）は残す。 */
export async function cleanup(db: Db, now = new Date()) {
  const days = Number((await flag(db, "retention_days")) || 30); if (!days) return 0; // 0=無期限
  let n = 0;
  for (const v of await db.list("videos")) {
    if (!v.storage_path || v.status === "purged") continue;
    if (now.getTime() - Date.parse(String(v.created_at)) < days * 86400e3) continue;
    const posted = (await db.list("posts", { video_id: v.id })).some((p) => ["waiting", "scheduled", "publishing"].includes(String(p.status)));
    if (posted) continue; // 投稿待ちは消さない
    const d = dirname(String(v.storage_path)); if (existsSync(d)) rmSync(d, { recursive: true, force: true });
    await db.update("videos", v.id, { status: "purged", storage_path: null, audio_path: null }); n++;
  }
  return n;
}

/** 改善提案の生成（保存のみ。採用は人が行う）。 */
export async function refreshProposals(db: Db) {
  const stats = await videoStats(db); let n = 0;
  for (const g of (await db.list("genres")).filter((x) => !x.deleted_at)) {
    const gs = stats.filter((s) => s.genre === g.slug); if (!gs.length) continue;
    const cur = { duration: String(gs.at(-1)!.durationSec), structure: gs.at(-1)!.structureId, postHour: String(gs.at(-1)!.postHour) };
    const existing = await db.list("improvement_proposals", { genre_id: g.id });
    for (const p of propose(gs, cur)) if (!existing.some((e) => e.axis === p.axis && e.suggested_value === p.suggested)) { await db.insert("improvement_proposals", { genre_id: g.id, axis: p.axis, current_value: p.current, suggested_value: p.suggested, evidence: p.evidence, status: "proposed" }); n++; }
  }
  return n;
}

/** 失敗ジョブ・認証切れの通知（仕様82,174）。 */
export async function healthChecks(db: Db) {
  for (const j of (await db.list("video_jobs")).filter((x) => x.status === "FAILED")) await notify(db, `job:${j.id}`, "error", `${j.kind} が失敗しました: ${j.error_what ?? ""} ${j.error_action ?? ""}`, j.video_id ? `/videos/${j.video_id}` : "");
  for (const a of (await db.list("social_accounts")).filter((x) => !x.deleted_at && x.access_token_enc && x.token_expires_at && Date.parse(String(x.token_expires_at)) < Date.now() && !x.refresh_token_enc)) {
    await db.update("social_accounts", a.id, { status: "expired" }); await notify(db, `auth:${a.id}`, "error", `${a.display_name} との接続が切れています。「再接続」を押してください。`, "/accounts");
  }
}

/** TikTokは投稿後の処理完了後にpost_idが確定する（仕様75）。status/fetch で publish_id→post_id/post_url を保存。 */
export async function pollTikTok(db: Db, f: typeof fetch = fetch) {
  let n = 0;
  for (const p of (await db.list("posts", { platform: "tiktok", status: "published" })).filter((x) => x.publish_id && !x.post_id)) {
    const acc = await db.get("social_accounts", String(p.account_id)); if (!acc) continue;
    try {
      const j = await (await f("https://open.tiktokapis.com/v2/post/publish/status/fetch/", { method: "POST", headers: { Authorization: `Bearer ${await accountToken(db, acc as never)}`, "Content-Type": "application/json" }, body: JSON.stringify({ publish_id: p.publish_id }) })).json() as any;
      const id = j.data?.publicaly_available_post_id?.[0];
      if (j.data?.status === "PUBLISH_COMPLETE" && id) { await db.update("posts", p.id, { post_id: String(id), post_url: `https://www.tiktok.com/@/video/${id}` }); n++; }
      else if (j.data?.status === "FAILED") await db.update("posts", p.id, { status: "failed", error_what: "TikTokでの処理に失敗しました。", error_cause: String(j.data?.fail_reason ?? "不明"), error_action: "動画を確認して再投稿してください。" });
    } catch { /* 次回tickで再試行 */ }
  }
  return n;
}

/** 毎tickの定期処理。 */
export async function periodic(db: Db, now = new Date()) {
  return { produced: await autoProduce(db, now), analytics: await planAnalytics(db, now, (((await flag(db, "analytics_windows")) || WINDOWS.join(",")).split(",").filter(Boolean) as Window[])), tiktok: await pollTikTok(db), proposals: await refreshProposals(db), purged: await cleanup(db, now), ...(await healthChecks(db), {}) };
}
