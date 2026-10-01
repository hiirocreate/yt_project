export type FriendlyError = { what: string; cause: string; action: string; retryable: boolean };

/** 生のAPIエラーを初心者向け文章へ（仕様100, 173）。 */
export function friendly(platform: string, code: string): FriendlyError {
  const p = platform === "tiktok" ? "TikTok" : platform === "youtube" ? "YouTube" : platform === "instagram" ? "Instagram" : platform;
  const map: Record<string, FriendlyError> = {
    auth_expired: { what: `${p}との接続が切れています。`, cause: "ログインの有効期限が切れました。", action: "「再接続」を押してください。", retryable: false },
    rate_limited: { what: `${p}への投稿が一時的に制限されています。`, cause: "短時間に操作が多すぎました。", action: "しばらく待つと自動で再実行します。", retryable: true },
    post_limit: { what: "本日の投稿上限に達しました。", cause: `${p}の1日の投稿数の上限です。`, action: "明日自動で投稿されます。", retryable: true },
    unaudited: { what: "公開投稿ができません（非公開で投稿されます）。", cause: `${p}のAPI審査がまだ完了していません。`, action: "審査完了までは非公開で投稿されます。", retryable: false },
    url_ownership: { what: "動画URLの所有権を確認できませんでした。", cause: "投稿元URLが未認証です。", action: "ファイルアップロード方式に切り替えて再実行してください。", retryable: false },
    upload_failed: { what: "動画のアップロードに失敗しました。", cause: "通信エラーの可能性があります。", action: "「再実行」を押してください。", retryable: true },
    quota: { what: "投稿を延期しました。", cause: `${p}の本日の利用枠が不足しています。`, action: "次回の実行時に自動で投稿します。", retryable: true },
  };
  return map[code] ?? { what: "予期しない問題が発生しました。", cause: "原因を特定できませんでした。", action: "「再実行」を押し、直らない場合はログを確認してください。", retryable: true };
}
