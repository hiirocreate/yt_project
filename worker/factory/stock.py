"""無料のストック動画: Pexels または Pixabay（どちらかのAPIキーがあれば使用。商用利用可・クレジット任意。ライセンス情報を記録して使う）。"""
from __future__ import annotations
from pathlib import Path
from .http import Http
from .errors import PermanentError

PEXELS = "https://api.pexels.com/videos/search"
LICENSE = {"name": "Pexels License", "url": "https://www.pexels.com/license/", "commercial": True, "youtube": True, "tiktok": True, "attribution": False}

class Pexels:
    source = "pexels"; license = LICENSE
    def __init__(self, key: str, http: Http | None = None): self.key, self.http = key, http or Http()

    def search(self, query: str, n: int = 5) -> list[dict]:
        if not self.key: return []
        r = self.http.json("GET", PEXELS, headers={"Authorization": self.key}, params={"query": query, "orientation": "portrait", "size": "medium", "per_page": n}, service="pexels")
        out = []
        for v in r.get("videos", []):
            files = sorted([f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and (f.get("height") or 0) >= (f.get("width") or 0)],
                           key=lambda f: abs((f.get("height") or 0) - 1920))
            if files: out.append({"id": str(v["id"]), "url": files[0]["link"], "page": v.get("url"), "creator": (v.get("user") or {}).get("name", ""), "duration": v.get("duration"), "w": files[0].get("width"), "h": files[0].get("height")})
        return out

    def download(self, item: dict, dest: Path) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not item["url"].startswith("https://"): raise PermanentError("insecure url")
        dest.write_bytes(self.http.request("GET", item["url"], timeout=300, service="pexels").content); return dest


PIXABAY = "https://pixabay.com/api/videos/"
PIXABAY_LICENSE = {"name": "Pixabay Content License", "url": "https://pixabay.com/service/license-summary/", "commercial": True, "youtube": True, "tiktok": True, "attribution": False}

class Pixabay:
    """Pixabay動画API（無料のAPIキー）。横長が多いが、編集側で9:16にクロップする。"""
    source = "pixabay"; license = PIXABAY_LICENSE
    def __init__(self, key: str, http: Http | None = None): self.key, self.http = key, http or Http()

    def search(self, query: str, n: int = 5) -> list[dict]:
        if not self.key: return []
        r = self.http.json("GET", PIXABAY, params={"key": self.key, "q": query[:100], "per_page": max(n, 3), "safesearch": "true", "video_type": "film"}, service="pixabay")
        out = []
        for v in r.get("hits", []):
            vs = v.get("videos") or {}; f = vs.get("large") or vs.get("medium") or vs.get("small")
            if f and f.get("url"): out.append({"id": str(v["id"]), "url": f["url"], "page": v.get("pageURL"), "creator": v.get("user", ""), "duration": v.get("duration"), "w": f.get("width"), "h": f.get("height")})
        return out[:n]

    def download(self, item: dict, dest: Path) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not item["url"].startswith("https://"): raise PermanentError("insecure url")
        dest.write_bytes(self.http.request("GET", item["url"], timeout=300, service="pixabay").content); return dest
