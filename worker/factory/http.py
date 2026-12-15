from __future__ import annotations
import re, time, requests
from .errors import RateLimited, PermanentError, AuthExpired

_SECRET = re.compile(r"(key|token|secret|authorization|password)=([^&\s]+)", re.I)
def redact(s: str) -> str:
    return _SECRET.sub(r"\1=[REDACTED]", s)

class Http:
    """requests の薄いラッパー: タイムアウト・再試行(指数バックオフ)・エラー分類・秘密情報のマスク。"""
    def __init__(self, session: requests.Session | None = None, sleep=time.sleep):
        self.s = session or requests.Session(); self.sleep = sleep

    def request(self, method: str, url: str, *, retries: int = 3, timeout: int = 120, ok=(200, 201, 202, 204, 206, 308), service: str = "api", **kw) -> requests.Response:
        last = None
        for i in range(retries + 1):
            try:
                r = self.s.request(method, url, timeout=timeout, **kw)
            except requests.RequestException as e:
                last = redact(str(e)); self.sleep(min(2 ** i, 20)); continue
            if r.status_code in ok: return r
            if r.status_code in (401, 403) and service in ("drive", "youtube", "tiktok") and "quota" not in r.text.lower() and "rate" not in r.text.lower():
                raise AuthExpired(service)
            if r.status_code == 429 and any(w in r.text.lower() for w in ("exceeded your current quota", "resource_exhausted", "per day", "daily")):
                raise RateLimited(f"{service} quota exhausted: {redact(r.text[:240])}")       # 1日の無料枠切れ: 待っても戻らないので、すぐ次のAIへ
            if r.status_code == 429 or r.status_code >= 500:
                last = f"{r.status_code}: {redact(r.text[:240])}"; self.sleep(min(2 ** i * 2, 30)); continue
            raise PermanentError(f"{service} {r.status_code}: {redact(r.text[:300])}")
        raise RateLimited(f"{service} unavailable after retries: {last}")

    def json(self, method: str, url: str, **kw) -> dict:
        return self.request(method, url, **kw).json()
