# ショート動画 自動運営システム

Next.js + TypeScript + Tailwind / Supabase / FFmpeg。仕様は依頼文書（190項）準拠。

## 構成（全Phase骨格・テスト35件）
| Phase | 場所 | 状態 |
|---|---|---|
| 1 基盤 | `app/`, `supabase/migrations`, `lib/security`, `lib/compliance` | 実装済(UIは静的表示) |
| 2 調査〜台本 | `lib/agents/{research,script,factcheck}.ts`, `compliance/originality.ts` | ロジック実装・LLMはProvider注入 |
| 3 音声〜動画 | `lib/render/{subtitles,whisper,ffmpeg}.ts`, `providers/builtin.ts`(Ollama/Piper) | 引数生成・字幕・パース実装。実行ラッパー未 |
| 4-6 投稿 | `lib/social/{youtube,tiktok,instagram}.ts`, `agents/publishing.ts` | 実装済・**実API未検証**（公式仕様の再確認要） |
| 7 分析/改善 | `lib/analytics/*`, `0002_improvement.sql` | 実装済（提案のみ・自動適用なし） |
| 運用 | `worker/`(Cloudflare cron), `lib/jobs/runner.ts`, `app/api/cron/tick` | runner実装、Supabase JobStore未接続 |

パイプライン: `lib/agents/pipeline.ts`（Research→Script→FactCheck→Originality→Scene→Voice→Video→Compliance）。

## 未接続（次の作業）
1. Supabase JobStore/PostStore と各APIルートのDB接続、UIの実データ化
2. FFmpeg/whisper.cpp 実行ラッパーと実機での描画テスト
3. OAuthフロー（YouTube→TikTok→Instagram）と実API検証
4. 素材/BGM/Voice管理UI、動画詳細（出典・ライセンス・収益化リスク）画面

## 開発
`cp .env.example .env.local` → `npm run dev` / `npm test` / `npm run typecheck`。
Supabase未設定時は認証をスキップして画面確認のみ可能。
