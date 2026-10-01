# 作業一覧（ショート動画 自動制作・投稿・収益化支援システム）

ブランチ: `claude/short-video-automation-spec-opn4cy` ／ テスト: 47件合格（型チェック・`next build` 成功、FFmpeg実描画テスト含む）

## 1. 技術判断の変更点
| 項目 | 仕様書 | 実装 | 理由・影響 |
|---|---|---|---|
| DB | Supabase PostgreSQL | **Google スプレッドシート**（`lib/db`） | ユーザー指示。トランザクション/行ロック/RLSなし → 書込み直列化・Worker1台運用・1セル5万字上限 |
| 認証 | Supabase Auth | `ADMIN_PASSWORD`＋署名付きCookie（単一オーナー） | Supabase廃止に伴う |
| RLS（仕様117） | あり | なし（単一オーナー運用で代替） | シートに行レベル権限がない |

## 2. 実装済み（Phase別）
### Phase 1 基盤
- Next.js+TS+Tailwind、ログイン、セキュリティヘッダー（HSTS等）
- 全テーブルのシート定義（`lib/db/schema.ts`、23タブ）、`npm run setup:sheets` でタブ・ヘッダー自動作成
- 画面: ホーム(ダッシュボード実データ)、動画を作る、ジャンル(追加/停止/論理削除)、SNS、素材、動画生成サービス、動画詳細、初期設定
- 4ジャンル初期投入（初回アクセス時）、ジャンル追加・論理削除（過去データ保持）
### Phase 2 調査〜台本
- ネタ選定（出典なし/重複を除外、6項目スコア）、ジャンル別構成ID（直近と同じ構成を避ける）
- 台本生成プロンプト（7段構成・断定回避・独自解説30%以上）
- ファクトチェック（FACT/UNCONFIRMED/RUMOR/FICTION、出典なしFACTは失敗扱い→再生成）
- 独自性チェック（原文類似・過去動画類似・解説量→スコア、低い場合は禁止でなく再構成、ほぼ原文はBLOCKED）
### Phase 3 音声〜動画
- Provider方式（LLM/Voice/Image/Video/Storage/Social）、無料優先・有料自動切替禁止・フォールバック連鎖
- AI動画→AI画像→フリー素材→ユーザー素材→モーション背景のフォールバック
- 字幕（短文分割、ジャンル別スタイル、安全領域）、whisper.cpp 出力パース＋失敗時は文字数配分
- FFmpeg 9:16/H.264/MP4、1080p→720pフォールバック、一時ファイル自動削除（**実機で描画確認済**）
- ローカルLLM(Ollama)、ローカルTTS(Piper等CLI)
### Phase 4-6 投稿
- YouTube / TikTok / Instagram Provider、OAuth（state=CSRF、PKCE、トークンAES-256-GCM暗号化）
- 投稿エージェント: 二重投稿防止(冪等キー)、条件未達は「投稿待ち」保持、認証切れ→投稿待ちへ戻す、リトライ、初心者向けエラー文
- YouTube: クォータ超過時は投稿しない／TikTok: 未審査は非公開固定、AIフラグ(is_aigc)／YouTube: containsSyntheticMedia
- 収益化リスクチェック（PASS/WARNING/BLOCKED、自己チェック9項目、保証しない旨の注意文）
- WARNINGは自動投稿せず確認待ち、BLOCKEDは投稿しない
### Phase 7 分析・改善
- ジャンル別の個別集計（ランキングなし）、改善提案（採用制・自動変更なし、サンプル5本未満は提案しない）
### 運用
- ジョブ実行(PENDING→RUNNING→SUCCESS/FAILED/RETRYING、指数バックオフ、ログは秘密情報マスク)
- 制作フロー: 「動画を作る」→動画行+ジョブ→生成→シート保存(台本/シーン/出典/AI記録/コンプライアンス)→投稿ジョブ
- Cloudflare Worker cron（5分毎に `/api/cron/tick`、Bearer認証）

## 3. 未実装・未検証（正直な一覧）
| 区分 | 内容 |
|---|---|
| **実API未検証** | YouTube/TikTok/Instagram の投稿・OAuth・クォータ値(1600)は私の知識ベースの実装。公式ドキュメントでの再確認と、各社アプリ審査（YouTube監査/TikTok監査/Meta審査）が必要 |
| 未実装(仕様) | シーン単位/要素別の再生成(101-102)、動画再生成・複製・版管理UI(166-167)、動画プレビュー再生(103)、投稿前チェック画面と **TikTok投稿前の同意UI(69,72)**、投稿予約UI(81)、SNS別タイトル/ハッシュタグ生成(79-80)、分析データの自動取得ジョブ(84-85)と分析画面、改善提案の画面(89-90)、保存期間の自動削除(122)、今月のAPI使用量表示(128)、素材/BGM/Voiceのアップロード画面と自分の声登録(27,35)、ジャンル別設定画面（Voice/BGM/字幕/プロンプト編集）、対話式の初期セットアップウィザード、ジャンル別固有メタデータ入力(129-132) |
| 簡略化 | ネタ収集は登録URLの本文取得のみ（Wiki/RSS等の専用クローラなし）。ジョブ種別は script_job が調査〜動画生成を一括実行（仕様116の8分割は未対応）。BGM/効果音は未ミックス。Whisperは未導入環境では文字数配分で代替 |
| 環境 | AI画像/動画Providerは未接続（素材ライブラリ→モーション背景へフォールバック）。TTSモデルのライセンスを `.env` で明示しないと商用「要確認」扱い |
| 運用注意 | 動画生成はFFmpeg/Ollama/TTSのある別サーバーで `/api/cron/tick` を実行する必要あり。Workerは1台のみ |
| テスト不足 | OAuth実通信、Upload実通信、実LLMでの品質は未テスト。Unit/Integration/Render/Retry/Duplicate/License は実施済 |

## 4. セットアップ手順
1. `cp .env.example .env.local` → 値を設定（Sheets、パスワード、`TOKEN_ENCRYPTION_KEY`=base64 32byte、`CRON_SECRET` 等）
2. スプレッドシート作成→サービスアカウントを編集者で共有→`npm run setup:sheets`
3. Ollama・ローカルTTS・FFmpeg を用意し `TTS_*` を設定
4. `npm run dev` → ログイン → 「ジャンル」で確認 → 「動画を作る」
5. 本番: `worker/` を Cloudflare にデプロイ（`APP_URL`, `CRON_SECRET`）

## 5. 推奨する次の作業順
1. 各SNS公式ドキュメントでAPI仕様を再確認し、テストアカウントで実投稿（YouTube→TikTok→Instagram）
2. 投稿前チェック画面＋TikTok同意UI＋プレビュー
3. シーン単位再生成（AI素材を `assets` に保存する処理も追加）
4. 分析取得ジョブ→分析画面→改善提案UI
5. 素材/Voice管理のアップロードUI、保存期間削除ジョブ
