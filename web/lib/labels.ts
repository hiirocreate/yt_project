// 画面表示用の日本語ラベル。専門用語を避け、状態を一目で分かるように。
export const PROJECT_STATUS: Record<string, string> = { planned: "企画中", scripting: "台本作成中", assets: "素材準備中", voice: "音声作成中", render: "編集中", qc: "品質検査中", upload: "保存中", ready: "投稿準備完了", published: "投稿済み", hold: "確認待ち", failed: "失敗", cancelled: "中止" };
export const PUB_STATUS: Record<string, string> = { unposted: "未投稿", queued: "投稿待ち", publishing: "投稿中", published: "投稿成功", failed: "投稿失敗", retry: "再試行待ち", needs_human: "人間確認待ち",
  api_transfer_wait: "API転送待ち", tiktok_transferring: "TikTok転送中", tiktok_confirm_wait: "TikTok側確認待ち", tiktok_post_wait: "投稿確定待ち" };
export const JOB_KIND: Record<string, string> = { plan: "企画", script: "台本", assets: "素材", voice: "音声・字幕", render: "編集", qc: "品質検査", drive_upload: "Drive保存", publish_youtube: "YouTube投稿", tiktok_upload: "TikTok転送", tiktok_status: "TikTok状態確認", report: "日次レポート", character_model: "キャラのモデル化", character_preview: "キャラのプレビュー" };
export const CHAR_STATUS: Record<string, string> = { draft: "下書き", modeling: "モデル化中", review: "確認待ち", approved: "承認済み", archived: "アーカイブ" };
export const badge = (s: string) => ["published", "approved", "ready", "connected", "SUCCESS"].includes(s) ? "bg-emerald-900/60 text-emerald-200" : ["hold", "needs_human", "tiktok_confirm_wait", "review", "RETRYING", "HOLD", "expiring"].includes(s) ? "bg-amber-900/60 text-amber-200" : ["failed", "FAILED", "expired"].includes(s) ? "bg-rose-900/60 text-rose-200" : "bg-slate-700/60 text-slate-200";
export const yen = (usd: number, rate = 150) => `約${Math.round(usd * rate).toLocaleString()}円`;
export const fmtDate = (s?: string | null) => (s ? new Date(s).toLocaleString("ja-JP", { timeZone: "Asia/Tokyo", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "-");
