"""素材ライセンス判定。YouTube/TikTok両方で商用利用でき、期限内で、確認済みのものだけ自動使用できる。不明(null)は使用不可。"""
from __future__ import annotations
import datetime as dt

def usable(lic: dict | None, now: dt.datetime | None = None) -> tuple[bool, str]:
    if not lic: return False, "ライセンス情報がありません"
    for k, label in (("commercial_ok", "商用利用"), ("youtube_ok", "YouTube利用"), ("tiktok_ok", "TikTok利用")):
        if lic.get(k) is not True: return False, f"{label}可否が未確認/不可です"
    exp = lic.get("expires_at"); now = now or dt.datetime.now(dt.timezone.utc)
    if exp and exp < now: return False, "利用期限が切れています"
    return True, ""

def credit_lines(rows: list[dict]) -> list[str]:
    """クレジット表記が必要な素材のみ説明欄へ（重複排除）。"""
    out, seen = [], set()
    for r in rows:
        if r.get("attribution_required") and r.get("credit_text") and r["credit_text"] not in seen: seen.add(r["credit_text"]); out.append(r["credit_text"])
    return out
