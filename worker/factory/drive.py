"""Google Drive API v3 (OAuth2 refresh token)。Resumable Upload、フォルダ構成の自動作成、容量取得、SHA-256による二重アップロード防止。
Drive上の原本は削除しない（このクラスにdeleteメソッドは存在しない）。"""
from __future__ import annotations
import hashlib, shutil
from pathlib import Path
from .http import Http
import time
from .errors import AuthExpired, DriveFull, PermanentError

API = "https://www.googleapis.com/drive/v3"
UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"
FOLDER = "application/vnd.google-apps.folder"
CHUNK = 8 * 1024 * 1024   # 256KiBの倍数

TREE = ["00_System/settings", "00_System/logs", "00_System/reports", "00_System/templates",
        "01_CommonAssets/BGM", "01_CommonAssets/SoundEffects", "01_CommonAssets/Backgrounds", "01_CommonAssets/Transitions", "01_CommonAssets/Fonts",
        "01_CommonAssets/Overlays", "01_CommonAssets/Illustrations", "01_CommonAssets/MotionGraphics", "01_CommonAssets/LicenseDocuments",
        "04_Posting/YouTube", "04_Posting/TikTok", "05_Reports", "06_Characters"]
PROJECT_SUBS = ["Final", "Script", "Audio", "Subtitles", "GeneratedAssets", "Metadata", "Reports"]

def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()

def _q(s: str) -> str: return s.replace("\\", "\\\\").replace("'", "\\'")

class Drive:
    def __init__(self, client_id: str, client_secret: str, refresh_token: str, root_id: str, http: Http | None = None):
        self.cid, self.secret, self.refresh, self.root, self.http = client_id, client_secret, refresh_token, root_id, http or Http()
        self._tok: str | None = None; self._exp = 0.0; self._cache: dict[tuple[str, str], str] = {}

    # ---- auth ----
    def _token(self, force: bool = False) -> str:
        if self._tok and not force and time.time() < self._exp: return self._tok      # アクセストークンは約1時間で切れる → 期限前に取り直す
        cands = [t for t in (self.refresh if isinstance(self.refresh, (list, tuple)) else [self.refresh]) if t]   # 再接続した最新のトークン → 環境変数の古いトークンの順に試す
        err: Exception | None = None
        for t in cands:
            try:
                r = self.http.json("POST", "https://oauth2.googleapis.com/token", data={"client_id": self.cid, "client_secret": self.secret, "refresh_token": t, "grant_type": "refresh_token"}, service="drive-auth")
                self._tok = r["access_token"]; self._exp = time.time() + int(r.get("expires_in") or 3600) - 300; return self._tok
            except PermanentError as e: err = e
        if err is None or "invalid_grant" in str(err) or not cands: raise AuthExpired("Googleドライブ")
        raise err

    def _h(self) -> dict: return {"Authorization": f"Bearer {self._token()}"}
    def _req(self, method: str, url: str, **kw):
        kw.setdefault("service", "drive"); extra = kw.get("headers", {})
        kw["headers"] = {**self._h(), **extra}
        try: return self.http.request(method, url, **kw)
        except AuthExpired:                               # 長い処理の途中でアクセストークンが切れた → 取り直して1回だけやり直す(本当に切れている時だけ認証切れにする)
            self._token(force=True); kw["headers"] = {**self._h(), **extra}
            return self.http.request(method, url, **kw)

    # ---- folders ----
    def child(self, parent: str, name: str, mime: str | None = None) -> dict | None:
        q = f"'{parent}' in parents and name='{_q(name)}' and trashed=false" + (f" and mimeType='{mime}'" if mime else "")
        r = self._req("GET", f"{API}/files", params={"q": q, "fields": "files(id,name,size,mimeType,appProperties)", "pageSize": 5, "supportsAllDrives": "true", "includeItemsFromAllDrives": "true"}).json()
        return (r.get("files") or [None])[0]

    def ensure_folder(self, parent: str, name: str) -> str:
        key = (parent, name)
        if key in self._cache: return self._cache[key]
        f = self.child(parent, name, FOLDER)
        if not f:
            f = self._req("POST", f"{API}/files", params={"supportsAllDrives": "true"}, json={"name": name, "mimeType": FOLDER, "parents": [parent]}).json()
        self._cache[key] = f["id"]; return f["id"]

    def ensure_path(self, path: str, parent: str | None = None) -> str:
        cur = parent or self.root
        for part in [p for p in path.split("/") if p]: cur = self.ensure_folder(cur, part)
        return cur

    def init_tree(self, genre_slugs: list[str]) -> dict:
        for p in TREE: self.ensure_path(p)
        for g in genre_slugs: self.ensure_path(f"{g}/GenreAssets"); self.ensure_path(f"{g}/Videos")
        return {"root": self.root}

    def project_folders(self, genre_dir: str, year_month: str, video_id: str) -> dict[str, str]:
        y, m = year_month.split("-"); base = self.ensure_path(f"{genre_dir}/Videos/{y}/{m}/{video_id}")
        return {s: self.ensure_folder(base, s) for s in PROJECT_SUBS} | {"base": base}

    # ---- files ----
    def upload(self, path: Path, parent: str, name: str | None = None, mime: str = "application/octet-stream") -> dict:
        """Resumable upload。同名・同一SHA-256が既にあれば再アップロードしない（二重アップロード防止）。"""
        name = name or path.name; digest = sha256_file(path); size = path.stat().st_size
        ex = self.child(parent, name)
        if ex and (ex.get("appProperties") or {}).get("sha256") == digest: return {"id": ex["id"], "size": size, "sha256": digest, "reused": True}
        meta = {"name": name, "parents": [parent], "appProperties": {"sha256": digest}}
        init = self._req("POST", UPLOAD, params={"uploadType": "resumable", "supportsAllDrives": "true"}, json=meta,
                         headers={"X-Upload-Content-Type": mime, "X-Upload-Content-Length": str(size)})
        session = init.headers["Location"]; offset = 0
        with open(path, "rb") as f:
            while True:
                f.seek(offset); chunk = f.read(CHUNK); end = offset + len(chunk) - 1
                hdr = {"Content-Length": str(len(chunk)), "Content-Range": f"bytes {offset}-{end}/{size}" if size else "bytes */0"}
                r = self.http.request("PUT", session, data=chunk, headers=hdr, ok=(200, 201, 308), service="drive", timeout=300)
                if r.status_code in (200, 201): return {"id": r.json()["id"], "size": size, "sha256": digest, "reused": False}
                rng = r.headers.get("Range")   # 308: 受信済み範囲（中断再開）
                offset = int(rng.split("-")[1]) + 1 if rng else offset

    def download(self, file_id: str, dest: Path) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        r = self._req("GET", f"{API}/files/{file_id}", params={"alt": "media", "supportsAllDrives": "true"}, timeout=600)
        dest.write_bytes(r.content); return dest

    def read_text(self, file_id: str) -> str:
        return self._req("GET", f"{API}/files/{file_id}", params={"alt": "media", "supportsAllDrives": "true"}).text

    def quota(self) -> dict:
        q = self._req("GET", f"{API}/about", params={"fields": "storageQuota"}).json()["storageQuota"]
        limit = int(q["limit"]) if q.get("limit") else None; used = int(q["usage"])
        return {"limit": limit, "used": used, "free": (limit - used) if limit else None}

    def ensure_space(self, need_bytes: int, min_free_gb: float):
        """容量不足なら DriveFull（新規制作を停止）。古いファイルを自動削除して空けることはしない。"""
        q = self.quota()
        if q["free"] is not None and q["free"] - need_bytes < min_free_gb * 1024 ** 3: raise DriveFull(q)

    def trash(self, file_ids) -> int:
        """不要になったファイルをゴミ箱へ(30日間は復元可能)。アプリが作ったファイルだけ操作できる(drive.file)。失敗しても処理は止めない。"""
        n = 0
        for fid in {f for f in (file_ids or []) if f}:
            try: self._req("PATCH", f"{API}/files/{fid}", params={"supportsAllDrives": "true"}, json={"trashed": True}); n += 1
            except Exception: pass
        return n

    def share_link_blocked(self): raise PermanentError("公開共有は禁止されています")


class LocalDrive:
    """テスト/ローカル検証用の同一インターフェース実装（ディレクトリ=Drive）。"""
    def __init__(self, root: Path, free_bytes: int = 10 ** 12):
        self.root_path = root; root.mkdir(parents=True, exist_ok=True); self.root = "root"; self._free = free_bytes
        self.ids: dict[str, Path] = {"root": root}; self.uploads = 0

    def _id_for(self, p: Path) -> str:
        for k, v in self.ids.items():
            if v == p: return k
        k = f"id{len(self.ids)}"; self.ids[k] = p; return k

    def ensure_path(self, path: str, parent: str | None = None) -> str:
        p = self.ids[parent or "root"] / path; p.mkdir(parents=True, exist_ok=True); return self._id_for(p)
    def ensure_folder(self, parent: str, name: str) -> str: return self.ensure_path(name, parent)
    def init_tree(self, slugs):
        for p in TREE: self.ensure_path(p)
        for g in slugs: self.ensure_path(f"{g}/GenreAssets"); self.ensure_path(f"{g}/Videos")
        return {}
    def project_folders(self, genre_dir, ym, vid):
        y, m = ym.split("-"); base = self.ensure_path(f"{genre_dir}/Videos/{y}/{m}/{vid}")
        return {s: self.ensure_folder(base, s) for s in PROJECT_SUBS} | {"base": base}
    def upload(self, path: Path, parent: str, name: str | None = None, mime: str = "") -> dict:
        dest = self.ids[parent] / (name or path.name); digest = sha256_file(path)
        if dest.exists() and sha256_file(dest) == digest: return {"id": self._id_for(dest), "size": dest.stat().st_size, "sha256": digest, "reused": True}
        shutil.copy(path, dest); self.uploads += 1
        return {"id": self._id_for(dest), "size": dest.stat().st_size, "sha256": digest, "reused": False}
    def download(self, file_id: str, dest: Path) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True); shutil.copy(self.ids[file_id], dest); return dest
    def read_text(self, file_id: str) -> str: return self.ids[file_id].read_text()
    def quota(self): return {"limit": self._free + 1, "used": 1, "free": self._free}
    def trash(self, file_ids) -> int:
        n = 0
        for fid in {f for f in (file_ids or []) if f}:
            p = self.ids.get(fid)
            if p and p.is_file(): p.unlink(); n += 1
        return n
    def ensure_space(self, need, min_free_gb):
        if self._free - need < min_free_gb * 1024 ** 3: raise DriveFull(self.quota())
