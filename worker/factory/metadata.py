"""投稿メタデータ。マスターから媒体別(YouTube/TikTok)を派生。出典・クレジット・音声クレジット・AI生成開示を説明欄へ自動挿入。"""
from __future__ import annotations
import datetime as dt
from .config import JST

LIMITS = {"youtube": {"title": 100, "desc": 5000, "tags": 5}, "tiktok": {"title": 90, "desc": 2200, "tags": 5}}

def credits_block(sources: list[dict], voice_credit: str, asset_credits: list[str], ai: bool, code: str = "ja") -> str:
    from .lang import t
    out = []
    if sources:
        out.append("【出典】" if code == "ja" else f"[{t(code, 'sources')}]"); out += [f"・{s.get('title') or s['url']} {s['url']}" + (f" ({s['license']})" if s.get("license") else "") for s in sources[:5]]
    if voice_credit: out.append(voice_credit)
    out += asset_credits
    if ai: out.append("※一部の映像はAIで生成しています" if code == "ja" else t(code, "ai"))
    return "\n".join(out)

def build(script: dict, genre: dict, sources: list[dict], voice_credit: str, asset_credits: list[str], contains_ai: bool) -> dict:
    pol = genre.get("hashtag_policy") or {}; mx = int(pol.get("max", 5)); out = {}
    base_tags = [t if t.startswith("#") else f"#{t}" for t in (script.get("hashtags") or [])]
    from .lang import of
    credits = credits_block(sources, voice_credit, asset_credits, contains_ai, of(genre))
    for plat in ("youtube", "tiktok"):
        L = LIMITS[plat]; tags = list(dict.fromkeys(base_tags + (pol.get(plat) or [])))[:min(mx, L["tags"])]
        title = script["title"][:L["title"]]
        cap = (script.get("caption") or script.get("hook") or "").strip()
        desc = (cap + "\n\n" + credits).strip()
        if plat == "tiktok": desc = (cap + " " + " ".join(tags)).strip()[:L["desc"]]; credits_tt = credits   # TikTokは短いキャプション。出典は管理画面に保持
        out[plat] = {"title": title, "caption": cap, "description": desc[:L["desc"]], "hashtags": tags, "credits": credits}
    out["master"] = {"title": script["title"], "caption": script.get("caption", ""), "description": credits, "hashtags": base_tags[:mx], "credits": credits}
    return out

def schedule_times(post_times: list[str], per_day: int, taken: set[dt.datetime], now: dt.datetime | None = None, days: int = 14) -> list[dt.datetime]:
    """genres.post_times(JST)の次の空き枠を返す。1日あたりの投稿数上限・既存枠を考慮。"""
    now = (now or dt.datetime.now(JST)).astimezone(JST); out = []
    for d in range(days):
        day = (now + dt.timedelta(days=d)).date(); n = sum(1 for t in taken if t.astimezone(JST).date() == day)
        for hhmm in sorted(post_times):
            h, m = map(int, hhmm.split(":")); t = dt.datetime(day.year, day.month, day.day, h, m, tzinfo=JST)
            if t > now + dt.timedelta(minutes=15) and t not in taken and n < per_day: out.append(t); n += 1
    return out
