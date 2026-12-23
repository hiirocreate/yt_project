"""類似ジャンルでYouTubeで伸びている動画を調べ、企画の参考にする。
YouTube Data API(チャンネル連携の権限)で、ジャンルのキーワードを直近14日・再生数順に検索し、
「1日あたりの再生数」(伸びの速さ)で並べ替える。結果は1日キャッシュ(API枠: 検索1回100ユニット × キーワード3つ程度/日/ジャンル)。
内容の丸写しはしない: 伸びている理由(テーマ・切り口・フック・タイトルの型)を読み取り、同じ需要に別の切り口で応える企画にする。"""
from __future__ import annotations
import datetime as dt, re

DAYS = 14

def queries(genre: dict) -> list[str]:
    st = genre.get("style") or {}
    q = [x for x in (st.get("trend_queries") or []) if isinstance(x, str) and x.strip()]
    if not q: q = [x for x in (genre.get("themes") or []) if isinstance(x, str) and x.strip()][:3] or [genre.get("name") or ""]
    return [x.strip()[:60] for x in q if x.strip()][:4]

def _iso_dur(s: str) -> int:
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s or "")
    return (int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)) if m else 0

def _client(ctx, genre: dict):
    """ジャンルの投稿先(なければ連携済みのどれか)のYouTube権限で読む。"""
    db = ctx.db; gid = genre.get("publish_genre_id") or genre.get("id")
    chs = db.q("select * from channels where platform='youtube' and archived_at is null and token_enc is not null order by (genre_id = %s) desc nulls last", [gid])
    if not chs or not ctx.youtube_factory: return None, []
    from .publishing import _channel_creds
    try: creds = _channel_creds(ctx, chs[0])
    except Exception: return None, []
    return ctx.youtube_factory(creds["refresh_token"]), [c.get("external_id") for c in chs if c.get("external_id")]

def fetch(ctx, genre: dict, fmt: str = "short", force: bool = False) -> list[dict]:
    """伸びている動画(1日あたりの再生数順・最大12件)。取れなければ空(企画はいつも通り作る)。"""
    db = ctx.db; key = f"trends:{genre.get('id')}:{fmt}"; now = ctx.now()
    cache = db.setting(key) or {}
    if not force and cache.get("at") and now - dt.datetime.fromisoformat(cache["at"]) < dt.timedelta(hours=20): return cache.get("items") or []
    yt, own = _client(ctx, genre)
    if yt is None: return cache.get("items") or []
    from . import lang as L
    code = L.of(genre); region = {"ja": "JP", "en": "US", "en-gb": "GB", "es": "ES", "fr": "FR", "it": "IT", "pt": "BR", "de": "DE", "ko": "KR"}.get(code, "JP")
    after = (now - dt.timedelta(days=DAYS)).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"); ids: list[str] = []
    try:
        for q in queries(genre):
            for d in (["short"] if fmt == "short" else ["medium", "long"]):
                ids += yt.search_videos(q, after, d, region, code.split("-")[0], 25)
        vids = yt.videos(list(dict.fromkeys(ids)))
    except Exception as e:
        db.set_setting(key, {**cache, "error": f"{type(e).__name__}: {str(e)[:200]}", "tried_at": now.isoformat()}); return cache.get("items") or []
    items = []
    for v in vids:
        sn, stt, cd = v.get("snippet") or {}, v.get("statistics") or {}, v.get("contentDetails") or {}
        if sn.get("channelId") in own: continue                                 # 自分のチャンネルは除く
        sec = _iso_dur(cd.get("duration")); views = int(stt.get("viewCount") or 0)
        if fmt == "short" and sec > 180: continue
        if fmt != "short" and sec < 240: continue
        try: pub = dt.datetime.fromisoformat((sn.get("publishedAt") or "").replace("Z", "+00:00"))
        except ValueError: continue
        hours = max((now - pub).total_seconds() / 3600, 6.0)
        items.append({"title": sn.get("title", "")[:100], "channel": sn.get("channelTitle", "")[:40], "views": views, "per_day": int(views / hours * 24),
                      "likes": int(stt.get("likeCount") or 0), "comments": int(stt.get("commentCount") or 0), "sec": sec, "published": pub.date().isoformat(),
                      "tags": [t for t in (sn.get("tags") or [])][:6], "url": f"https://www.youtube.com/watch?v={v.get('id')}"})
    items.sort(key=lambda x: -x["per_day"]); items = items[:12]
    db.set_setting(key, {"at": now.isoformat(), "items": items, "queries": queries(genre)}); return items

def prompt_block(items: list[dict]) -> str:
    if not items: return ""
    lines = "\n".join(f"{i + 1}. 「{x['title']}」 {x['per_day']:,}回/日(累計{x['views']:,}回・{x['published']}・{x['channel']})" for i, x in enumerate(items[:10]))
    return (f"\n【類似ジャンルで直近{DAYS}日に伸びている動画(1日あたり再生数順)】\n{lines}\n"
            "→ これらに共通する「視聴者の需要」(テーマ・切り口・冒頭のつかみ・タイトルの型・感情の動き)を読み取り、同じ需要に応える企画を優先する。"
            "ただしタイトル・構成・内容の丸写し、他チャンネル固有のシリーズ名・キャラ名・企画名の流用は禁止(必ず独自の切り口・独自の内容で)。"
            "各案に \"trend_ref\"(参考にした番号。無ければnull) と \"why_trending\"(その需要が伸びている理由を一言) を付ける。")
