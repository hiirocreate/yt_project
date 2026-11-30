# Google Drive 接続設定手順書

保存先はGoogle Drive（Drive API v3 / OAuth 2.0）。スコープは最小の `drive.file`（このアプリが作成したファイルのみ）。

## 手順
1. [Google Cloud Console](https://console.cloud.google.com/) でプロジェクトを作成（Gemini用とは**別でも同じでも可**。YouTubeと共用できます）。
2. 「APIとサービス → ライブラリ」で **Google Drive API** と **YouTube Data API v3** を有効化。
3. 「OAuth同意画面」: 外部／テスト。**テストユーザーに自分のGoogleアカウントを追加**。公開ステータスが「テスト」のままだとリフレッシュトークンが**7日で失効**します → 運用時は「本番（公開）」に変更（個人利用でも可。未審査アプリの警告は「詳細→移動」で進めます）。
4. 「認証情報 → OAuthクライアントID」: 種類は「ウェブアプリケーション」。承認済みリダイレクトURIに
   `https://<管理画面のドメイン>/api/oauth/google/callback` を登録。
5. クライアントIDとシークレットを環境変数 `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` に設定（Vercel と GitHub Secrets の両方）。
6. 管理画面 → 設定 → 「Google Drive（保存先）→ 接続」。同意するとルートフォルダ **ShortVideoFactory** が自動作成され、暗号化したトークンがDBに保存されます（ワーカーが自動で読みます）。
7. （任意）フォルダ構成の事前作成: `python -m factory.cli init-drive`（`00_System`〜`06_Characters` と各ジャンルのフォルダ）。作成されない場合も、初回制作時に自動作成されます。

## 容量
- 容量はDriveの「保存容量」。`about.get` で使用量を取得し、**空きが設定値（既定2GB）を下回ると新規制作を停止**します（自動削除はしません）。
- 日次レポート（`05_Reports`）と設定画面で確認できます。

## 注意
- `drive.file` スコープのため、手動でDriveに入れたファイルは読めません。素材は管理画面の「素材」→アップロードから登録してください。
- 共有リンクは作りません（公開共有は禁止）。動画プレビューは管理画面経由でストリーム再生します。
