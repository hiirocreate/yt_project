"""無料のストック動画: Pexels または Pixabay（どちらかのAPIキーがあれば使用。商用利用可・クレジット任意。ライセンス情報を記録して使う）。"""
from __future__ import annotations
import re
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
        r = self.http.json("GET", PEXELS, headers={"Authorization": self.key}, params={"query": query, "orientation": getattr(self, "orientation", "portrait"), "size": "medium", "per_page": n}, service="pexels")
        out = []
        for v in r.get("videos", []):
            land = getattr(self, "orientation", "portrait") == "landscape"          # 横長の通常動画は横長の素材
            files = sorted([f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and ((f.get("width") or 0) >= (f.get("height") or 0) if land else (f.get("height") or 0) >= (f.get("width") or 0))],
                           key=lambda f: abs(((f.get("width") if land else f.get("height")) or 0) - 1920))
            if files: out.append({"id": str(v["id"]), "desc": re.sub(r"[-/]+", " ", (v.get("url") or "").rstrip("/").rsplit("/", 1)[-1]), "url": files[0]["link"], "page": v.get("url"), "creator": (v.get("user") or {}).get("name", ""), "duration": v.get("duration"), "w": files[0].get("width"), "h": files[0].get("height")})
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
            if f and f.get("url"): out.append({"id": str(v["id"]), "desc": f"{v.get('tags', '')} " + re.sub(r"[-/]+", " ", (v.get("pageURL") or "").rstrip("/").rsplit("/", 1)[-1]), "url": f["url"], "page": v.get("pageURL"), "creator": v.get("user", ""), "duration": v.get("duration"), "w": f.get("width"), "h": f.get("height")})
        return out[:n]

    def download(self, item: dict, dest: Path) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not item["url"].startswith("https://"): raise PermanentError("insecure url")
        dest.write_bytes(self.http.request("GET", item["url"], timeout=300, service="pixabay").content); return dest


STOP = {"a", "an", "the", "of", "and", "in", "on", "with", "for", "to", "at", "by", "video", "background", "footage", "shot", "view", "close", "up"}
def relevance(query: str, item: dict) -> float:
    """検索語と素材の説明(タグ・URLのスラッグ)の一致度。0なら内容と無関係とみなして使わない。"""
    q = {w for w in re.findall(r"[a-z]+", (query or "").lower()) if w not in STOP and len(w) > 2}
    d = set(re.findall(r"[a-z]+", (item.get("desc") or "").lower()))
    if not q: return 0.0
    stem = lambda w: w[:4] if len(w) >= 4 else w                       # snowy/snow, mountains/mountain を同じ語とみなす
    ds = {stem(x) for x in d}; hit = sum(1 for w in q if w in d or stem(w) in ds); return hit / len(q)
