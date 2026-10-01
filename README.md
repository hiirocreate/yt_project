# ショート動画 自動運営システム

Next.js + TypeScript + Tailwind / Supabase / FFmpeg。仕様は依頼文書（190項）準拠。

## 進捗
- [x] Phase 1: 雛形・認証(Supabase Auth, middleware)・ダッシュボード・動画作成UI・ジャンル/SNS画面(静的)・全テーブル+RLS(`supabase/migrations`)
- [x] 基盤ロジック（単体テスト済）: Provider registry(無料優先/有料自動切替禁止/フォールバック)、ライセンス判定、独自性チェック、PASS/WARNING/BLOCKED、冪等キー、YouTubeクォータ、TikTok公開範囲、リトライ、SSRF/MIME検証、トークン暗号化、秘密情報マスク、初心者向けエラー文
- [ ] Phase 2: ネタ取得・台本・Fact Check・Originality（LLMProvider実装）
- [ ] Phase 3: TTS・Whisper・素材・FFmpeg
- [ ] Phase 4: YouTube / 5: TikTok / 6: Instagram（実装時に公式ドキュメントで仕様再確認）
- [ ] Phase 7: 分析・改善提案（採用制）

## 開発
`cp .env.example .env.local` → `npm run dev` / `npm test` / `npm run typecheck`。
Supabase未設定時は認証をスキップして画面確認のみ可能。
