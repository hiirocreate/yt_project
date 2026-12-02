"""商用利用できるフリー素材(SE/BGM)の自動収集: Freesound API から「CC0(パブリックドメイン)」のものだけを取得して素材ライブラリに登録する。
CC0 は商用利用可・クレジット不要。取得元URL・作者・ライセンスを記録する(後から確認できるように)。
https://freesound.org/docs/api/ (APIキーは無料。FREESOUND_API_KEY)"""
from __future__ import annotations
import re
from pathlib import Path
from .http import Http

CC0 = {"name": "CC0 1.0 (Freesound)", "url": "https://creativecommons.org/publicdomain/zero/1.0/", "commercial": True, "youtube": True, "tiktok": True, "attribution": False}
# 効果音: 名前の先頭がカテゴリ(stages.SFX_KEYWORDS で照合)になるように登録する
SFX = {"whoosh": ("whoosh swoosh transition", 0.2, 2.0), "impact": ("cinematic impact boom", 0.4, 3.0), "ding": ("ding chime bell positive", 0.2, 2.5),
       "question": ("cartoon question curious", 0.2, 2.0), "pop": ("cartoon pop bubble", 0.05, 1.0), "rise": ("riser tension build up", 0.8, 4.0),
       "coin": ("coin collect pickup", 0.1, 1.5), "tick": ("ui click tick", 0.03, 0.6), "hit": ("cartoon hit punch", 0.1, 1.5)}
BGM = {"calm": "calm ambient piano music loop", "upbeat": "upbeat happy music loop", "tense": "suspense dark tension music loop", "cinematic": "cinematic epic orchestral music"}

class Freesound:
    BASE = "https://freesound.org/apiv2"
    def __init__(self, key: str, http: Http | None = None): self.key, self.http = key, http or Http()

    def search(self, query: str, dmin: float, dmax: float, n: int) -> list[dict]:
        if not self.key: return []
        params = {"query": query, "filter": f'license:"Creative Commons 0" duration:[{dmin} TO {dmax}]', "sort": "rating_desc", "page_size": min(n * 3, 50),
                  "fields": "id,name,username,license,duration,previews,url,tags"}
        h = {"Authorization": f"Token {self.key}"}
        try: r = self.http.json("GET", f"{self.BASE}/search/", params=params, headers=h, service="freesound")
        except Exception: r = self.http.json("GET", f"{self.BASE}/search/text/", params=params, headers=h, service="freesound")     # 旧エンドポイント
        out = []
        for s in r.get("results", []):
            if "creativecommons.org/publicdomain/zero" not in (s.get("license") or "") and "Creative Commons 0" not in (s.get("license") or ""): continue    # CC0以外は使わない
            url = (s.get("previews") or {}).get("preview-hq-mp3")
            if url: out.append({"id": s["id"], "name": s.get("name", ""), "creator": s.get("username", ""), "duration": s.get("duration"), "url": url, "page": s.get("url"), "tags": s.get("tags") or []})
            if len(out) >= n: break
        return out

    def download(self, item: dict, dest: Path) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True); dest.write_bytes(self.http.request("GET", item["url"], timeout=120, service="freesound").content); return dest

def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40] or "sound"

def collect(ctx, fs: Freesound, per_sfx: int = 4, per_bgm: int = 3) -> dict:
    """カテゴリごとに不足分だけ取得(既に同じ取得元URLがあればスキップ)。"""
    from .stages import register_asset
    db = ctx.db; work = ctx.tmp("freeassets"); added = {"sfx": 0, "bgm": 0}
    se_dir = ctx.drive.ensure_path("01_CommonAssets/SoundEffects"); bgm_dir = ctx.drive.ensure_path("01_CommonAssets/BGM")
    have = {r["source_url"] for r in db.q("select source_url from assets where source='freesound' and source_url is not null")}
    for cat, (q, dmin, dmax) in SFX.items():
        n_have = db.one("select count(*) c from assets where source='freesound' and kind='sfx' and name like %s", [f"{cat}_%"])["c"]
        for it in fs.search(q, dmin, dmax, max(per_sfx - n_have, 0)):
            if it["page"] in have: continue
            f = fs.download(it, work / f"{cat}_{it['id']}.mp3")
            register_asset(ctx, f, f"{cat}_{it['id']}_{slug(it['name'])}.mp3", "sfx", se_dir, "audio/mpeg", CC0, source="freesound", source_url=it["page"], creator=it["creator"],
                           tags=[cat] + it["tags"][:8], genres=[], duration_sec=it["duration"]); added["sfx"] += 1
    for mood, q in BGM.items():
        n_have = db.one("select count(*) c from assets where source='freesound' and kind='bgm' and mood=%s", [mood])["c"]
        for it in fs.search(q, 30, 300, max(per_bgm - n_have, 0)):
            if it["page"] in have: continue
            f = fs.download(it, work / f"bgm_{mood}_{it['id']}.mp3")
            register_asset(ctx, f, f"bgm_{mood}_{it['id']}_{slug(it['name'])}.mp3", "bgm", bgm_dir, "audio/mpeg", CC0, source="freesound", source_url=it["page"], creator=it["creator"],
                           tags=[mood] + it["tags"][:8], genres=[], duration_sec=it["duration"], mood=mood); added["bgm"] += 1
    return added
