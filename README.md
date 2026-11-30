# Short Video Factory

YouTube Shorts / TikTok 向けのショート動画を、企画→台本→ファクトチェック→音声→編集（AI VTuber型キャラクター含む）→品質検査→Drive保存→投稿準備まで自動化するシステム。2ジャンル×月15本以上、AI利用料は月$20以内。

| ディレクトリ | 内容 |
|---|---|
| `web/` | 管理画面（Next.js 16 / TypeScript / Tailwind、Android対応PWA、スマホはスピードダイヤルUI） |
| `worker/` | 制作ワーカー（Python: 企画・台本・音声・FFmpeg・Drive・YouTube/TikTok・キャラクター） + FastAPI + テスト |
| `supabase/migrations/` | DB定義（PostgreSQL + RLS） |
| `.github/workflows/` | GitHub Actions（仕様の10ワークフロー + キャラクター + 巡回 + CI） |
| `docs/` | 手順書・マニュアル・テスト結果 |

**最初に読む**: `docs/00_はじめに_仕様との差異と確認結果.md`（Veo 3.1提供終了によりGemini Omniへ変更 など）→ `docs/09_デプロイ手順書.md`。

## ローカルでのテスト
```bash
pip install './worker[dev]'     # FFmpeg(日本語フォント)とPostgreSQL 16が必要
python -m pytest worker/tests -q
cd web && npm ci && npx tsc --noEmit && npm test
```
## 注意
- 収益化は保証されません。SNSのAPI仕様・規約・料金は変更されます（`docs/00`の確認先を定期的に確認）。
- 外部サービス（Gemini/Groq/Pexels/Google/YouTube/TikTok/VOICEVOX）への**実接続は未検証**です（`docs/16_テスト結果.md`）。
