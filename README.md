# ショート動画 自動運営システム

Next.js + TypeScript + Tailwind / **Google Sheets(DB)** / FFmpeg。仕様は依頼文書（190項）準拠。

## 構成
構築済みの内容・ユーザー側の作業・制約は **`docs/WORK_SUMMARY.md`** を参照。
パイプライン: `lib/stages.ts`（research→script→factcheck→asset→voice→render→upload）、ジョブ: `lib/jobs/`、定期処理: `lib/scheduler.ts`、DB: `lib/db/`、SNS: `lib/social/`、描画: `lib/render/`。

## DB = Google Sheets
1. Google Cloudでサービスアカウント作成→Sheets API有効化→JSON鍵を取得。
2. 空のスプレッドシートを作成し、サービスアカウントのメールに「編集者」で共有。
3. `.env.local` に `SHEETS_ID` / `SHEETS_CLIENT_EMAIL` / `SHEETS_PRIVATE_KEY` を設定し `npm run setup:sheets`（全タブとヘッダーを作成）。

制約: トランザクション/行ロック/RLSなし。単一オーナー・書込みは直列化・読取りは5秒キャッシュ。
Sheets APIの毎分上限(429)は指数バックオフで再試行。1セル5万字上限（台本等は超えない前提）。
Workerは1つだけ動かすこと（ジョブの二重取得防止）。動画/音声ファイルはシートに入れず別ストレージ(StorageProvider)。
認証は `ADMIN_PASSWORD` + `SESSION_SECRET`（Supabase Auth廃止）。

## 開発
`cp .env.example .env.local` → `npm run dev` / `npm test` / `npm run typecheck`。
SHEETS_*未設定時はメモリDB、認証未設定時は認証スキップ（ローカル確認用）。
