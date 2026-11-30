"""無料のストック動画: Pexels API（商用利用可・クレジット任意。ライセンス情報を記録して使う）。"""
from __future__ import annotations
from pathlib import Path
from .http import Http
from .errors import PermanentError

PEXELS = "https://api.pexels.com/videos/search"
LICENSE = {"name": "Pexels License", "url": "https://www.pexels.com/license/", "commercial": True, "youtube": True, "tiktok": True, "attribution": False}

class Pexels:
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
