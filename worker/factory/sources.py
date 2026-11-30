"""情報源: 優先順位 公的機関 > 公式 > 学術 > 報道 > その他。Geminiのグラウンディング(有料キー・無料の月5,000検索枠内)またはWikipedia(無料)から取得。"""
from __future__ import annotations
import re
from urllib.parse import urlparse
from .http import Http

RANKS = ["gov", "official", "academic", "news", "other"]
GOV = re.compile(r"(\.go\.jp|\.lg\.jp|\.gov(\.|$)|europa\.eu|\.int$|who\.int|un\.org)")
ACAD = re.compile(r"(\.ac\.jp|\.edu(\.|$)|arxiv\.org|doi\.org|nature\.com|science\.org|jstage\.jst\.go\.jp|ncbi\.nlm\.nih\.gov)")
NEWS = re.compile(r"(nhk\.or\.jp|asahi\.com|mainichi\.jp|yomiuri\.co\.jp|nikkei\.com|reuters\.com|apnews\.com|bbc\.(com|co\.uk)|kyodonews\.jp)")

def rank_of(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    if GOV.search(host): return "gov"
    if ACAD.search(host): return "academic"
    if NEWS.search(host): return "news"
    if re.search(r"(^|\.)(wikipedia\.org|wikimedia\.org)$", host): return "other"
    return "other"

def best_rank(sources: list[dict]) -> str | None:
    rs = [RANKS.index(rank_of(s["url"])) for s in sources]; return RANKS[min(rs)] if rs else None

class Wikipedia:
    """日本語Wikipedia（CC BY-SA）。出典として利用する場合はライセンス表記を説明欄に自動挿入する。"""
    API = "https://ja.wikipedia.org/w/api.php"
    def __init__(self, http: Http | None = None): self.http = http or Http()

    def lookup(self, query: str) -> dict | None:
        r = self.http.json("GET", self.API, params={"action": "query", "format": "json", "generator": "search", "gsrsearch": query, "gsrlimit": 1, "prop": "extracts|info",
                                                    "exintro": 0, "explaintext": 1, "exchars": 2500, "inprop": "url"}, headers={"User-Agent": "ShortVideoFactory/1.0"}, service="wikipedia")
        pages = (r.get("query") or {}).get("pages") or {}
        if not pages: return None
        p = sorted(pages.values(), key=lambda x: x.get("index", 0))[0]
        return {"url": p.get("fullurl"), "title": p.get("title"), "text": p.get("extract", ""), "license": "CC BY-SA 4.0", "rank": "other"}

def gather(topic: dict, grounded_llm=None, wiki: Wikipedia | None = None) -> dict:
    """戻り値: {material: str, sources: [{url,title,rank,license?}]}。取得不能なら sources=[]（呼び出し側で保留）。"""
    material, sources = [], []
    if grounded_llm:
        try:
            r = grounded_llm.complete(f"次のテーマについて、日本語で事実のみを箇条書きで調べて要約してください。数値・固有名詞は出典に基づくものだけ。不明な点は「不明」と書く。\nテーマ: {topic['title']}\n切り口: {topic.get('angle', '')}", grounded=True, temperature=0.2)
            material.append(r["text"])
            for s in r["sources"]: sources.append({"url": s["url"], "title": s["title"], "rank": rank_of(s["url"])})
        except Exception: pass
    if wiki:
        try:
            w = wiki.lookup(topic.get("keywords", [topic["title"]])[0] if topic.get("keywords") else topic["title"]) or wiki.lookup(topic["title"])
            if w and w["text"]: material.append(w["text"]); sources.append({"url": w["url"], "title": w["title"], "rank": "other", "license": w["license"]})
        except Exception: pass
    sources.sort(key=lambda s: RANKS.index(s["rank"]))
    return {"material": "\n\n".join(material), "sources": sources}
