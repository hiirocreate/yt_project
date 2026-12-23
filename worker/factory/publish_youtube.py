"""YouTube Data API v3 (OAuth2)。videos.insert(再開可能アップロード)。公式: https://developers.google.com/youtube/v3/docs/videos/insert
クォータ(2026-11確認): videos.insert は専用バケット 100回/日、その他 10,000 units/日。未監査のAPIプロジェクトのアップロードは非公開に固定される場合がある。"""
from __future__ import annotations
from pathlib import Path
from .http import Http
from .errors import AuthExpired, FactoryError, RateLimited

UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos"
DAILY_INSERT_LIMIT = 100

class YouTube:
    def __init__(self, client_id: str, client_secret: str, refresh_token: str, http: Http | None = None):
        self.cid, self.secret, self.refresh, self.http = client_id, client_secret, refresh_token, http or Http(); self._t: str | None = None

    def _token(self) -> str:
        if self._t: return self._t
        try:
            r = self.http.json("POST", "https://oauth2.googleapis.com/token", data={"client_id": self.cid, "client_secret": self.secret, "refresh_token": self.refresh, "grant_type": "refresh_token"}, service="youtube-auth")
        except RateLimited: raise                                                 # 一時的な混雑・障害は接続切れ扱いにしない
        except FactoryError as e: raise AuthExpired("YouTube") from e
        self._t = r["access_token"]; return self._t

    def upload(self, path: Path, meta: dict, contains_ai: bool, visibility: str = "private", publish_at: str | None = None, on_progress=None) -> dict:
        status = {"privacyStatus": visibility, "selfDeclaredMadeForKids": False, "containsSyntheticMedia": bool(contains_ai)}
        if publish_at and visibility == "private": status["publishAt"] = publish_at          # 予約公開(private→指定時刻にpublic)
        body = {"snippet": {"title": meta["title"][:100], "description": meta["description"][:5000], "tags": (meta.get("tags") or [t.lstrip("#") for t in meta.get("hashtags", [])])[:30], "categoryId": "22", "defaultLanguage": meta.get("language") or "ja", "defaultAudioLanguage": meta.get("language") or "ja"}, "status": status}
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
        """thumbnails.set(50 units)。カスタムサムネはチャンネルの電話番号確認が必要。失敗理由は self.thumb_error に残す(投稿自体は成功扱い)。"""
        self.thumb_error = ""
        try:
            self.http.request("POST", "https://www.googleapis.com/upload/youtube/v3/thumbnails/set", params={"videoId": video_id, "uploadType": "media"}, data=thumb.read_bytes(),
                              headers={"Authorization": f"Bearer {self._token()}", "Content-Type": "image/jpeg"}, service="youtube-growth", retries=1); return True
        except Exception as e: self.thumb_error = str(e)[:300]; return False

    # ------------------------------------------------------------ 伸ばす機能(youtube.force-ssl / yt-analytics.readonly が必要)
    API = "https://www.googleapis.com/youtube/v3"
    def _api(self, method: str, path: str, **kw) -> dict:
        """growth系は service='youtube-growth'(403でも認証切れ扱いにせず、権限不足として扱う)。"""
        h = {"Authorization": f"Bearer {self._token()}"}
        r = self.http.request(method, f"{self.API}/{path}", headers=h, service="youtube-growth", retries=2, **kw)
        return r.json() if r.content else {}

    def search_videos(self, q: str, published_after: str, duration: str = "short", region: str = "JP", lang: str = "ja", n: int = 25) -> list[str]:
        """キーワードで直近の動画を再生数順に探す(1回100ユニット)。動画IDを返す。"""
        r = self._api("GET", "search", params={"part": "id", "q": q, "type": "video", "order": "viewCount", "publishedAfter": published_after, "videoDuration": duration,
                                               "regionCode": region, "relevanceLanguage": lang, "maxResults": n})
        return [it["id"]["videoId"] for it in r.get("items", []) if (it.get("id") or {}).get("videoId")]

    def videos(self, ids: list[str]) -> list[dict]:
        """動画の題名・チャンネル・再生数・公開日時・長さ・タグ(1回1ユニット/50件)。"""
        out = []
        for i in range(0, len(ids), 50):
            r = self._api("GET", "videos", params={"part": "snippet,statistics,contentDetails", "id": ",".join(ids[i:i + 50]), "maxResults": 50})
            out += r.get("items", [])
        return out

    def comment_threads(self, video_id: str, max_pages: int = 3) -> list[dict]:
        """動画のコメント(スレッド)一覧。1回1unit。返信も含めて返す(自分が返信済みか判定するため)。"""
        out, tok = [], None
        for _ in range(max_pages):
            r = self._api("GET", "commentThreads", params={"part": "snippet,replies", "videoId": video_id, "maxResults": 100, "order": "time", "textFormat": "plainText", **({"pageToken": tok} if tok else {})})
            out += r.get("items", []); tok = r.get("nextPageToken")
            if not tok: break
        return out

    def reply(self, parent_id: str, text: str) -> str:
        """コメントへの返信(comments.insert, 50units)。"""
        return self._api("POST", "comments", params={"part": "snippet"}, json={"snippet": {"parentId": parent_id, "textOriginal": text[:900]}}).get("id", "")

    def post_comment(self, video_id: str, text: str) -> str:
        """動画へのコメント(commentThreads.insert, 50units)。固定(ピン留め)はAPIでは不可。"""
        return self._api("POST", "commentThreads", params={"part": "snippet"}, json={"snippet": {"videoId": video_id, "topLevelComment": {"snippet": {"textOriginal": text[:900]}}}}).get("id", "")

    def video_snippet(self, video_id: str) -> dict:
        items = self._api("GET", "videos", params={"part": "snippet,statistics", "id": video_id}).get("items") or []
        return items[0] if items else {}

    def update_snippet(self, video_id: str, title: str | None = None, description: str | None = None) -> None:
        """タイトル・説明の差し替え(videos.update, 50units)。categoryId等は現在値を引き継ぐ。"""
        cur = self.video_snippet(video_id).get("snippet") or {}
        sn = {k: cur[k] for k in ("title", "description", "tags", "categoryId", "defaultLanguage", "defaultAudioLanguage") if k in cur}
        if title: sn["title"] = title[:100]
        if description is not None: sn["description"] = description[:5000]
        sn.setdefault("categoryId", "22"); self._api("PUT", "videos", params={"part": "snippet"}, json={"id": video_id, "snippet": sn})

    def ensure_playlist(self, title: str, existing: str | None = None) -> str:
        if existing: return existing
        return self._api("POST", "playlists", params={"part": "snippet,status"}, json={"snippet": {"title": title[:150], "description": f"{title}の動画まとめ", "defaultLanguage": "ja"}, "status": {"privacyStatus": "public"}})["id"]

    def add_to_playlist(self, playlist_id: str, video_id: str) -> None:
        self._api("POST", "playlistItems", params={"part": "snippet"}, json={"snippet": {"playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}})

    def retention(self, video_id: str, start: str, end: str) -> list[tuple[float, float, float]]:
        """視聴維持率のグラフ: [(経過割合0-1, その時点で見ている割合, 同じ長さの動画と比べた良さ0-1)]。データが無ければ空。"""
        r = self.http.json("GET", "https://youtubeanalytics.googleapis.com/v2/reports", headers={"Authorization": f"Bearer {self._token()}"}, service="youtube-growth", retries=2,
                           params={"ids": "channel==MINE", "startDate": start, "endDate": end, "dimensions": "elapsedVideoTimeRatio", "filters": f"video=={video_id}",
                                   "metrics": "audienceWatchRatio,relativeRetentionPerformance"})
        cols = [c["name"] for c in r.get("columnHeaders", [])]; out = []
        for row in r.get("rows") or []:
            d = dict(zip(cols, row)); out.append((float(d.get("elapsedVideoTimeRatio", 0)), float(d.get("audienceWatchRatio", 0)), float(d.get("relativeRetentionPerformance") or 0.5)))
        return sorted(out)

    def analytics(self, video_ids: list[str], start: str, end: str) -> list[dict]:
        """YouTube Analytics API: 動画ごとの再生数・高評価・コメント・平均視聴率・登録者増。"""
        if not video_ids: return []
        h = {"Authorization": f"Bearer {self._token()}"}; out = []
        for i in range(0, len(video_ids), 200):
            r = self.http.json("GET", "https://youtubeanalytics.googleapis.com/v2/reports", headers=h, service="youtube-growth", retries=2,
                               params={"ids": "channel==MINE", "startDate": start, "endDate": end, "dimensions": "video", "filters": "video==" + ",".join(video_ids[i:i + 200]),
                                       "metrics": "views,likes,comments,averageViewPercentage,averageViewDuration,subscribersGained", "maxResults": 200})
            cols = [c["name"] for c in r.get("columnHeaders", [])]; out += [dict(zip(cols, row)) for row in r.get("rows") or []]
        return out
