# YouTube API 設定手順書
1. Google Cloud（02の手順で作成したプロジェクト）で **YouTube Data API v3** を有効化。
2. OAuth同意画面にスコープ `youtube.upload` と `youtube.readonly`、テストユーザーに投稿先のアカウントを追加。
3. 管理画面 → 設定 → ジャンルごとの「YouTubeを接続」。**投稿先のチャンネルを持つGoogleアカウント（ブランドアカウントの場合はそのチャンネルを選択）**で許可。
4. 公開設定: 既定は非公開。**未審査のAPIプロジェクトでアップロードした動画は非公開に固定される場合があります。**公開で運用するには [YouTube API Services Audit](https://support.google.com/youtube/contact/yt_api_form) を申請し、合格後に管理画面で「API審査に合格済み」を有効にして公開設定を変更。

## クォータ（2026-11確認）
`videos.insert` は専用バケット **100回/日**、その他は10,000units/日。システムは1チャンネルの1日投稿上限（設定）を守り、超過分は翌日へ延期します。`thumbnails.set`は50 units（チャンネルの電話認証が必要。失敗しても投稿は成功扱い）。
## 投稿内容
タイトル・説明（出典/クレジット/AI開示）・タグ・`containsSyntheticMedia`（AI映像を含む場合true）・`selfDeclaredMadeForKids=false`。重複投稿防止のため、投稿ごとに冪等キー(platform+channel+project)を持ちます。
## 収益化への配慮
動画尺だけでは収益化されません。YouTubeパートナープログラム条件・オリジナルコンテンツ要件・著作権ポリシーを確認してください（量産テンプレートを避ける設計ですが、収益化は保証されません）。
