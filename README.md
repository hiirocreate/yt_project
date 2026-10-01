# ショート動画 自動運営システム

Next.js + TypeScript + Tailwind / **Google Sheets(DB)** / FFmpeg。仕様は依頼文書（190項）準拠。

## 構成（全Phase骨格・テスト35件）
| Phase | 場所 | 状態 |
|---|---|---|
| 1 基盤 | `app/`, `lib/db`(Sheets), `lib/auth.ts`, `lib/security`, `lib/compliance` | 実装済(UIは静的表示) |
| 2 調査〜台本 | `lib/agents/{research,script,factcheck}.ts`, `compliance/originality.ts` | ロジック実装・LLMはProvider注入 |
| 3 音声〜動画 | `lib/render/{subtitles,whisper,ffmpeg}.ts`, `providers/builtin.ts`(Ollama/Piper) | 引数生成・字幕・パース実装。実行ラッパー未 |
| 4-6 投稿 | `lib/social/{youtube,tiktok,instagram}.ts`, `agents/publishing.ts` | 実装済・**実API未検証**（公式仕様の再確認要） |
| 7 分析/改善 | `lib/analytics/*`, `0002_improvement.sql` | 実装済（提案のみ・自動適用なし） |
| 運用 | `worker/`(Cloudflare cron), `lib/jobs/runner.ts`, `app/api/cron/tick` | runner+Sheets JobStore接続済(handler未) |

パイプライン: `lib/agents/pipeline.ts`（Research→Script→FactCheck→Originality→Scene→Voice→Video→Compliance）。

## 未接続（次の作業）
1. 各APIルート/UIのDB接続（`getDb()`経由。JobStore/PostStoreは実装済）
2. FFmpeg/whisper.cpp 実行ラッパーと実機での描画テスト
3. OAuthフロー（YouTube→TikTok→Instagram）と実API検証
4. 素材/BGM/Voice管理UI、動画詳細（出典・ライセンス・収益化リスク）画面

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
