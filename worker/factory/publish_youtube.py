"""YouTube Data API v3 (OAuth2)。videos.insert(再開可能アップロード)。公式: https://developers.google.com/youtube/v3/docs/videos/insert
クォータ(2026-11確認): videos.insert は専用バケット 100回/日、その他 10,000 units/日。未監査のAPIプロジェクトのアップロードは非公開に固定される場合がある。"""
from __future__ import annotations
from pathlib import Path
from .http import Http
from .errors import AuthExpired, FactoryError

UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos"
DAILY_INSERT_LIMIT = 100

class YouTube:
    def __init__(self, client_id: str, client_secret: str, refresh_token: str, http: Http | None = None):
        self.cid, self.secret, self.refresh, self.http = client_id, client_secret, refresh_token, http or Http(); self._t: str | None = None

    def _token(self) -> str:
        if self._t: return self._t
        try:
            r = self.http.json("POST", "https://oauth2.googleapis.com/token", data={"client_id": self.cid, "client_secret": self.secret, "refresh_token": self.refresh, "grant_type": "refresh_token"}, service="youtube-auth")
        except FactoryError as e: raise AuthExpired("YouTube") from e
        self._t = r["access_token"]; return self._t

    def upload(self, path: Path, meta: dict, contains_ai: bool, visibility: str = "private", publish_at: str | None = None, on_progress=None) -> dict:
        status = {"privacyStatus": visibility, "selfDeclaredMadeForKids": False, "containsSyntheticMedia": bool(contains_ai)}
        if publish_at and visibility == "private": status["publishAt"] = publish_at          # 予約公開(private→指定時刻にpublic)
        body = {"snippet": {"title": meta["title"][:100], "description": meta["description"][:5000], "tags": [t.lstrip("#") for t in meta.get("hashtags", [])][:15], "categoryId": "22", "defaultLanguage": "ja", "defaultAudioLanguage": "ja"}, "status": status}
        size = path.stat().st_size
        init = self.http.request("POST", UPLOAD, params={"uploadType": "resumable", "part": "snippet,status"}, json=body, service="youtube",
                                 headers={"Authorization": f"Bearer {self._token()}", "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)})
        session = init.headers["Location"]; offset = 0; chunk = 8 * 1024 * 1024
        with open(path, "rb") as f:
            while True:
                f.seek(offset); data = f.read(chunk); end = offset + len(data) - 1
                r = self.http.request("PUT", session, data=data, ok=(200, 201, 308), service="youtube", timeout=300,
                                      headers={"Authorization": f"Bearer {self._token()}", "Content-Length": str(len(data)), "Content-Range": f"bytes {offset}-{end}/{size}"})
                if r.status_code in (200, 201):
                    vid = r.json()["id"]
                    if on_progress: on_progress(1.0)
                    return {"id": vid, "url": f"https://www.youtube.com/shorts/{vid}"}
                rng = r.headers.get("Range"); offset = int(rng.split("-")[1]) + 1 if rng else offset
                if on_progress and size: on_progress(min(offset / size, 0.99))

    def set_thumbnail(self, video_id: str, thumb: Path) -> bool:
        """thumbnails.set(50 units)。チャンネルの電話認証が必要。失敗しても投稿自体は成功扱い。"""
        try:
            self.http.request("POST", "https://www.googleapis.com/upload/youtube/v3/thumbnails/set", params={"videoId": video_id}, data=thumb.read_bytes(),
                              headers={"Authorization": f"Bearer {self._token()}", "Content-Type": "image/jpeg"}, service="youtube", retries=0); return True
        except Exception: return False
