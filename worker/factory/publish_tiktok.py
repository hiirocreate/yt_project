"""TikTok Content Posting API (公式のみ)。 https://developers.tiktok.com/doc/content-posting-api-reference-upload-video
既定=Upload API(inbox): クラウド(ワーカー)からTikTokへ直接転送し、ユーザーはTikTokアプリで投稿を確定する（動画を端末に保存しない）。
- FILE_UPLOAD: ワーカーがDriveから取得しTikTokへ転送（ドメイン認証不要）。
- PULL_FROM_URL: 自社の検証済みドメイン+有効期限付き署名URLをTikTokが取得（設定時のみ）。
Direct Post は api_audited=true かつ明示的なユーザー同意(consent)がある場合のみ。未審査状態での公開投稿は実行しない。"""
from __future__ import annotations
import hashlib, hmac, time
from pathlib import Path
from .http import Http
from .errors import AuthExpired, FactoryError, HoldForReview, RateLimited

BASE = "https://open.tiktokapis.com/v2"
MAX_SINGLE = 64 * 1024 * 1024
STATUS_MAP = {"PROCESSING_UPLOAD": "tiktok_transferring", "PROCESSING_DOWNLOAD": "tiktok_transferring", "SEND_TO_USER_INBOX": "tiktok_confirm_wait", "PUBLISH_COMPLETE": "published", "FAILED": "failed"}

NOTE = {"PROCESSING_UPLOAD": "TikTokが動画を受け取っている途中です(数分かかることがあります)",
        "PROCESSING_DOWNLOAD": "TikTokが動画を取りに来ている途中です",
        "SEND_TO_USER_INBOX": "TikTokアプリに通知を送りました。アプリの受信箱(通知)の「編集を続ける」から開いて投稿してください。"
                              "届かない時: 連携したアカウントでログインしているか・アプリを最新にしているか・(Sandboxの間は)Target usersに入っているか確認してください"}
FAIL = {"auth_removed": "TikTokの連携が解除されています。設定から接続し直してください", "duration_check_failed": "動画の長さがこのアカウントの上限を超えています",
        "file_format_check_failed": "動画の形式が受け付けられませんでした", "frame_rate_check_failed": "フレームレートが範囲外です(23〜60fps)",
        "picture_size_check_failed": "画面サイズが範囲外です", "publish_cancelled": "TikTokアプリで投稿がキャンセルされました", "internal": "TikTok側の一時的なエラー",
        "spam_risk": "TikTokにスパムの疑いと判定されました", "spam_risk_too_many_posts": "1日の投稿数が多すぎます(アプリから投稿してください)",
        "spam_risk_user_banned_from_posting": "このアカウントは現在APIからの投稿が制限されています", "video_pull_failed": "TikTokが動画を取得できませんでした",
        "spam_risk_too_many_pending_share": "未投稿の下書きが5本たまっています。TikTokアプリで投稿するか破棄してください"}

def signed_pull_url(base_url: str, secret: str, file_id: str, ttl: int = 3600, now: float | None = None) -> str:
    """PULL_FROM_URL用の期限付き署名URL。Driveの共有URLを直接渡さない（自社ドメイン経由でストリーム）。"""
    exp = int((now or time.time()) + ttl); sig = hmac.new(secret.encode(), f"{file_id}.{exp}".encode(), hashlib.sha256).hexdigest()
    return f"{base_url.rstrip('/')}/api/pull/{file_id}.mp4?exp={exp}&sig={sig}"

class TikTok:
    def __init__(self, client_key: str, client_secret: str, refresh_token: str, http: Http | None = None):
        self.ck, self.cs, self.refresh, self.http = client_key, client_secret, refresh_token, http or Http(); self._t: str | None = None; self.new_refresh: str | None = None

    def _token(self) -> str:
        if self._t: return self._t
        try:
            r = self.http.json("POST", f"{BASE}/oauth/token/", data={"client_key": self.ck, "client_secret": self.cs, "grant_type": "refresh_token", "refresh_token": self.refresh}, service="tiktok-auth")
        except RateLimited: raise                                                 # 一時的な混雑・障害: 接続切れ扱いにしない(あとで再試行)
        except FactoryError as e: raise AuthExpired("TikTok") from e
        if "access_token" not in r:
            if str(r.get("error", "")).lower() in ("", "invalid_grant", "invalid_request", "access_token_invalid", "refresh_token_invalid"): raise AuthExpired("TikTok")
            raise RateLimited(f"tiktok token: {r.get('error')}")
        self._t = r["access_token"]; self.new_refresh = r.get("refresh_token")
        if self.new_refresh and self.new_refresh != self.refresh and callable(getattr(self, "on_refresh", None)):
            self.on_refresh(self.new_refresh)                                       # TikTokは更新のたびに新しい鍵を出す。すぐ保存しないと次回から接続切れになる
        return self._t

    def _h(self) -> dict: return {"Authorization": f"Bearer {self._token()}", "Content-Type": "application/json; charset=UTF-8"}

    def creator_info(self) -> dict:
        return self.http.json("POST", f"{BASE}/post/publish/creator_info/query/", headers=self._h(), service="tiktok")["data"]

    def _put(self, url: str, path: Path):
        size = path.stat().st_size
        self.http.request("PUT", url, data=path.read_bytes(), service="tiktok", timeout=600, ok=(200, 201, 206),
                          headers={"Content-Type": "video/mp4", "Content-Length": str(size), "Content-Range": f"bytes 0-{size - 1}/{size}"})

    def upload_inbox(self, path: Path | None = None, pull_url: str | None = None) -> str:
        """動画をTikTokの受信箱へ転送し publish_id を返す。投稿確定はTikTokアプリ側（ユーザー操作）。"""
        if pull_url: src = {"source": "PULL_FROM_URL", "video_url": pull_url}
        else:
            size = path.stat().st_size
            if size > MAX_SINGLE: raise HoldForReview("動画が大きすぎます（64MB超）。圧縮設定を見直してください", {"size": size})
            src = {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": size, "total_chunk_count": 1}
        d = self.http.json("POST", f"{BASE}/post/publish/inbox/video/init/", headers=self._h(), json={"source_info": src}, service="tiktok")["data"]
        if not pull_url: self._put(d["upload_url"], path)
        return d["publish_id"]

    def direct_post(self, path: Path, title: str, privacy: str, is_aigc: bool, consent: bool, audited: bool, creator_options: list[str], opts: dict | None = None) -> str:
        """直接投稿(管理画面の投稿画面で、ユーザーが公開範囲を選び同意した時だけ)。審査前のアプリはTikTok側で「自分だけ」に制限される。"""
        if not consent: raise HoldForReview("投稿内容へのユーザー同意が必要です")
        if privacy not in creator_options: raise HoldForReview("選択した公開範囲は現在のアカウントでは利用できません", {"options": creator_options})
        o = opts or {}; size = path.stat().st_size
        d = self.http.json("POST", f"{BASE}/post/publish/video/init/", headers=self._h(), service="tiktok", json={
            "post_info": {"title": title[:2200], "privacy_level": privacy, "disable_duet": not o.get("allow_duet"), "disable_comment": not o.get("allow_comment"), "disable_stitch": not o.get("allow_stitch"),
                          "is_aigc": is_aigc, "brand_content_toggle": bool(o.get("brand_content")), "brand_organic_toggle": bool(o.get("brand_organic")),
                          "video_cover_timestamp_ms": 1000},          # カバー(サムネ)は冒頭のタイトル画面
            "source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": size, "total_chunk_count": 1}})["data"]
        self._put(d["upload_url"], path); return d["publish_id"]

    def status(self, publish_id: str) -> dict:
        d = self.http.json("POST", f"{BASE}/post/publish/status/fetch/", headers=self._h(), json={"publish_id": publish_id}, service="tiktok")["data"]
        ids = d.get("publicaly_available_post_id") or d.get("publicly_available_post_id") or []   # 公式ドキュメント上のスペル(publicaly)に対応
        fr = d.get("fail_reason")
        return {"state": STATUS_MAP.get(d.get("status"), "tiktok_transferring"), "raw": d.get("status"), "post_id": str(ids[0]) if ids else None, "fail_reason": fr,
                "note": (FAIL.get(fr, fr) if d.get("status") == "FAILED" else NOTE.get(d.get("status"), f"TikTokの状態: {d.get('status')}")), "bytes": d.get("uploaded_bytes")}
