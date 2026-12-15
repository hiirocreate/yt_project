"""YouTubeとTikTokの相互紹介(同じジャンルにつながっているアカウント同士)。
- YouTubeの概要欄: 「TikTokでも投稿中」+ TikTokのプロフィールURL(クリックできる)
- TikTokの投稿文: 「YouTubeでは長編・総集編も公開中」+ チャンネル名(TikTokの投稿文のURLは押せないので、検索してもらう形)
- 片方だけの限定動画は、もう片方では見られないことも一言添える
設定(growth.cross_promo)で止められる。アカウント名・URLは管理画面の設定(チャンネル欄)で入れる。"""
from __future__ import annotations

def accounts(db, genre_id, platform: str) -> list[dict]:
    from .stages import _has_col, channel_genre_id
    if not _has_col(db, "channels", "handle"): return []
    genre_id = channel_genre_id(db, genre_id)                                  # 別ジャンルのチャンネルに投稿している場合はそちらの紹介先
    return db.q("""select display_name, handle, profile_url from channels where genre_id=%s and platform=%s and archived_at is null
                   and status in ('connected','expiring') order by created_at""", [genre_id, platform])

def enabled(db) -> bool:
    return bool(db.setting("growth").get("cross_promo", True))

def _code(db, genre_id) -> str:
    from .lang import of
    return of(db.get("genres", genre_id)) if genre_id else "ja"

def youtube_block(db, genre_id) -> str:
    """YouTubeの概要欄に足す文(TikTokの紹介)。紹介先が無ければ空。"""
    if not enabled(db): return ""
    from .lang import t
    tts = [a for a in accounts(db, genre_id, "tiktok") if a.get("profile_url") or a.get("handle")]
    if not tts: return ""
    lines = [t(_code(db, genre_id), "tt_promo")]
    for a in tts[:2]: lines.append(f"{a['display_name'] or a['handle']} {a['profile_url'] or 'https://www.tiktok.com/' + a['handle']}")
    return "\n".join(lines)

def tiktok_line(db, genre_id, long_enabled: bool = False) -> str:
    """TikTokの投稿文に足す一言(YouTubeの紹介)。紹介先が無ければ空。"""
    if not enabled(db): return ""
    yts = accounts(db, genre_id, "youtube")
    if not yts: return ""
    a = yts[0]; name = a["display_name"] or a["handle"]                       # IDではなくチャンネル名(覚えやすい・検索しやすい)
    from .lang import t
    c = _code(db, genre_id); return t(c, "yt_promo", name=name, what=t(c, "yt_long" if long_enabled else "yt_other"))

def apply(db, genre: dict, meta: dict) -> dict:
    """投稿メタデータ(媒体別)に相互紹介を足す。"""
    from .longform import settings as lset
    yb = youtube_block(db, genre["id"]); tl = tiktok_line(db, genre["id"], bool(lset(genre).get("enabled")))
    if yb and "youtube" in meta: meta["youtube"] = {**meta["youtube"], "description": (meta["youtube"]["description"] + "\n\n" + yb)[:5000]}
    if tl and "tiktok" in meta:
        m = meta["tiktok"]; meta["tiktok"] = {**m, "caption": f"{m.get('caption') or ''}\n{tl}".strip()[:2200], "description": f"{m.get('description') or ''}\n{tl}".strip()[:2200]}
    return meta
