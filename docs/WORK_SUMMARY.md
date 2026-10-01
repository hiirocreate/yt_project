# 作業一覧（ショート動画 自動制作・投稿・収益化支援システム）

ブランチ: `claude/short-video-automation-spec-opn4cy`
検証: テスト54件合格 / 型チェック・`next build` 成功 / **FFmpeg実描画**（9:16・H.264・字幕・BGM・効果音）と、**調査→台本→確認→素材→音声→描画→シーン再生成→複製** の一連をジョブ駆動で通しテスト済み
合意した完了定義: 「ユーザー側の作業以外はすべて構築済み」→ 本書は構築済み内容と、**ユーザー側の作業**を分けて記載

## 1. 技術判断（仕様からの変更）
| 項目 | 仕様書 | 実装 | 影響 |
|---|---|---|---|
| DB | Supabase | **Google スプレッドシート**（`lib/db`、23タブ） | ユーザー指示。行ロック/トランザクション/RLSなし → 書込み直列化、Worker1台運用、1セル5万字上限 |
| 認証 | Supabase Auth | `ADMIN_PASSWORD`＋署名付きCookie（単一オーナー）＋同一オリジンCSRFチェック | RLSは単一オーナー運用で代替 |

## 2. 構築済み
**制作パイプライン（ジョブ8分割＝仕様116）**
`research_job → script_job → factcheck_job → asset_job → voice_job → render_job → upload_job`、`analytics_job`、`scene_regen_job`。失敗は指数バックオフで再試行→FAILED→通知。画面から「再実行」可。
- ネタ: 出典なし/重複を除外、6項目評価、ジャンル別メタ入力（SCP番号/Level/発祥/スレURL等）
- 台本: 7段構成、構成IDを直近と被らないよう選択、断定回避、ジャンル別追加指示、プロンプト版管理（改善提案の採用時のみ新版）
- ファクトチェック(FACT/UNCONFIRMED/RUMOR/FICTION)・独自性チェック（低ければ最大2回再構成/再調査）
- 素材: AI動画→AI画像→フリー/ユーザー素材→モーション背景のフォールバック、AI素材は `assets`/`asset_licenses` に provider・model・prompt・生成日時を保存
- 音声: ジャンル別Voice、商用可否未確認/自分の声で権利未確認は自動選択しない、使用量記録
- 動画: 字幕（ジャンル別スタイル・安全領域・Whisper対応/代替）、BGM(商用OKのみ)・効果音ミックス、1080p→720pフォールバック、一時ファイル自動削除
- 収益化リスクチェック（PASS/WARNING/BLOCKED、保証しない旨の表示）。WARNINGは自動投稿せず確認待ち、BLOCKEDは投稿不可
**投稿**
- YouTube/TikTok/Instagram Provider、OAuth（state・PKCE・トークンAES-GCM暗号化・自動更新）
- 投稿前チェック画面（動画プレビュー・SNS別タイトル/説明/ハッシュタグ・出典クレジット自動挿入・素材ライセンス・AI生成フラグ）
- 複数SNS同時、即時/予約、確認後/自動/投稿しない（アカウント別）、二重投稿防止(冪等キー)、投稿待ち保持、認証復旧後の自動再投稿
- TikTok: Creator情報取得・公開範囲・投稿同意UI（同意なしは422）、未審査は非公開のみ、`is_aigc`、投稿後の post_id/URL 取得
- YouTube: クォータ管理（不足時は延期）、`containsSyntheticMedia`、利用枠表示。Instagram: permalink 保存
- エラーは「何が/原因/対応/再実行」を平易な文で表示、認証切れ・投稿失敗は通知
**運用**
- 完全自動モード（投稿枠ごとに自動制作・二重投入防止）、設定画面（自動運用ON/OFF・既定の尺・保存期間 7/30/90日/無期限）、保存期間超過の動画ファイル自動削除（DB履歴は保持）
- ダッシュボード（本数/生成中/成功/失敗/通知）、動画詳細（進行状況・出典・素材ライセンス・生成履歴・版管理・複製）
- 部分再生成: 台本/ナレーション/字幕/タイトル/説明文/シーン単位(画像・AI動画)。再描画は新バージョン(v2…)で、全体は作り直さない
- 素材管理（アップロード: MIME/サイズ検証、ライセンス必須、要確認は自動使用不可）、Voice登録（自分の声は権利確認必須）、ネタ元登録（SSRF検証）
- 分析: 1h/6h/24h/48h/7d の自動取得ジョブ、ジャンル別の個別集計、改善提案（採用/見送り。自動変更なし）
- 動画生成サービス/今月のAPI使用量、無料枠超過で停止（有料への自動切替なし）、操作ログ（秘密情報はマスク）
- Cloudflare Worker cron、`Dockerfile`（FFmpeg＋日本語フォント）、`npm run setup:sheets`

## 3. ユーザー側の作業（私には実施できないもの）
| # | 作業 | 備考 |
|---|---|---|
| 1 | Google Cloud でサービスアカウント作成・Sheets API有効化、スプレッドシートを共有 → `npm run setup:sheets` | `.env` に SHEETS_* |
| 2 | `.env.local` の秘密値を設定 | `ADMIN_PASSWORD` `SESSION_SECRET` `TOKEN_ENCRYPTION_KEY`(base64 32byte) `CRON_SECRET` |
| 3 | 各社の開発者アプリ作成とOAuth設定（リダイレクトURI `https://<ドメイン>/api/oauth/callback`） | Google/YouTube、TikTok、Meta(Instagram) |
| 4 | **公式ドキュメントとの照合・実投稿テスト** | SNS API呼び出しは公式仕様の再確認＋テストアカウントでの実通信が未実施（YouTubeクォータ値1600も要確認） |
| 5 | **API審査**（YouTube監査、TikTok Direct Post監査、Meta審査） | 審査完了後、アカウントの `api_audit_status` を `audited` に変更（公開投稿が可能になる） |
| 6 | Ollama(LLM)・ローカルTTS(Piper等)・必要ならwhisper.cppの導入と `.env`(`TTS_*`, `WHISPER_*`) | TTSモデルの商用可否を `TTS_MODEL_COMMERCIAL` で明示 |
| 7 | 素材/BGM/効果音/自分の声の登録と、ライセンスの確認 | 「素材」画面。AI画像(Pollinations等)の商用可否は規約確認後 `POLLINATIONS_COMMERCIAL=commercial_ok` |
| 8 | ネタ元URLの登録（SCP/Backrooms/都市伝説/掲示板）と**各ライセンスの確認** | 「ジャンル」→各ジャンル。ライセンス不明は出典エラーになる |
| 9 | デプロイ: アプリ（Docker可）＋Cloudflare Worker（`APP_URL`,`CRON_SECRET`）、動画制作はFFmpegのある1台のみで実行 | Workerは1台のみ（ジョブ二重取得防止） |
| 10 | 実LLMでの台本品質確認・プロンプト調整、初回の動画を手動確認モードで数本確認してから自動運用ON | |

## 4. 既知の制約（仕様上の限界）
- スプレッドシートDB: 同時書込みや大量データに弱い（読取り5秒キャッシュ、429は再試行）。本格運用で行数が増えたらDB移行を推奨
- 取得できない分析指標（YouTube/TikTokの保存数・フォロワー増加等）は0保存。画面で明示
- 収益化リスクチェックは内部の制作リスク管理で、各プラットフォームの収益化審査を保証しない
- ネタ収集は登録URLの本文取得（専用クローラ/RSSなし）。Whisper未導入時は文字数比で字幕タイミング代替
