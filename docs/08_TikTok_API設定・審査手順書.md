# TikTok API 設定・審査手順書
## 現在の方式（審査前でも使える）
**Upload API（受信箱）**: ワーカーがDriveから動画を取得し、TikTokの `inbox/video/init` → `upload_url` へ転送します。**端末に動画を保存する必要はありません。**あとはTikTokアプリの通知（受信箱）から投稿を確定します。管理画面「投稿待ち」→「TikTokアプリを開く」で起動できます。
- 「投稿済み」にするのは、TikTok側が `PUBLISH_COMPLETE` を返した時だけ（それまでは「TikTok側確認待ち」）。約2日確定されなければ「人間確認待ち」。
- `PULL_FROM_URL`（任意）: 自社の**検証済みドメイン**を `TIKTOK_PULL_BASE_URL` に設定すると、期限付き署名URL（`/api/pull/...`）をTikTokが取得します。Driveの共有URLは渡しません。

## 手順
1. [TikTok for Developers](https://developers.tiktok.com/) でアプリを作成 → **Content Posting API** を追加。
2. スコープ: `user.info.basic`, `video.upload`（Direct Postを使う場合のみ `video.publish`）。
3. リダイレクトURI: `https://<管理画面のドメイン>/api/oauth/tiktok/callback`。
4. `TIKTOK_CLIENT_KEY/SECRET` を設定 → 管理画面で「TikTokを接続」。
5. アプリのレビューが完了するまでは、テスト用ユーザー（Sandbox/Target users）として認可する必要があります（TikTok側の設定を確認）。

## 重要な制約（仕様書11-3）
- 未審査のクライアントのDirect Postは公開投稿できません。システムは**未審査状態でDirect Postを実行しません**（`api_audited=false`なら受信箱転送のみ）。
- **自分/自社チームのアカウントだけに投稿する内部用ツールは、審査上許容されない用途に当たる可能性があります。**審査申請の前にTikTokの最新ガイドライン（Content Sharing Guidelines / App Review）で用途の適合性を確認してください。通らない場合は、公式のUpload API（受信箱）で人が確定する現方式を継続します。
- 非公式API・ブラウザ自動操作・ログイン情報の流用は実装していません。
## Direct Post（審査合格後）
管理画面で「API審査に合格済み」＋「直接投稿」を選び、投稿ごとにクリエイター情報の取得→公開範囲の選択→**ユーザーの明示的な同意**→投稿、の順で実行します（`consent`が無ければ実行しません）。AI映像を含む場合は `is_aigc=true`。
