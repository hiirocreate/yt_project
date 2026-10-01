// YouTube Data API 既定クォータ。実装時に公式ドキュメントで再確認すること。
export const YT_DAILY_UNITS = 10_000;
export const YT_UPLOAD_COST = 1600; // videos.insert（公式の最新値を要確認）

export type QuotaDecision = { allow: boolean; reason?: string };
/** クォータ不足時は絶対に投稿せず待機（仕様67）。 */
export function canUploadToday(usedUnits: number, postsToday: number, maxPostsPerDay: number, limit = YT_DAILY_UNITS): QuotaDecision {
  if (postsToday >= maxPostsPerDay) return { allow: false, reason: "1日の最大投稿数に達しました。次回の枠で投稿します。" };
  if (usedUnits + YT_UPLOAD_COST > limit) return { allow: false, reason: "YouTubeの本日の利用枠が不足しています。投稿待ちにして次回実行します。" };
  return { allow: true };
}
