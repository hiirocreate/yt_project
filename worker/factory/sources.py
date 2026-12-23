"""情報源: 優先順位 公的機関 > 公式 > 学術 > 報道 > その他。Firecrawl(Web検索+本文取得)・Geminiのグラウンディング(有料キー)・Wikipedia(無料)から取得。"""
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

class Firecrawl:
    """Firecrawl Search API(v2): Web検索+上位ページ本文(Markdown)を取得。https://docs.firecrawl.dev/api-reference/endpoint/search
    1回の検索で上位数件のページ本文まで取れるため、台本の根拠資料に使う。キーが無ければ使わない。"""
    API = "https://api.firecrawl.dev/v2/search"
    def __init__(self, key: str, http: Http | None = None, limit: int = 4): self.key, self.http, self.limit = key, http or Http(), limit

    def search(self, query: str) -> list[dict]:
        if not self.key: return []
        r = self.http.json("POST", self.API, headers={"Authorization": f"Bearer {self.key}"}, timeout=120, service="firecrawl",
                           json={"query": query[:300], "limit": self.limit, "sources": [{"type": "web"}], "country": "JP",
                                 "scrapeOptions": {"formats": [{"type": "markdown"}], "onlyMainContent": True}})
        d = r.get("data") or {}; items = d.get("web", []) if isinstance(d, dict) else d
        out = []
        for it in items or []:
            url = it.get("url") or (it.get("metadata") or {}).get("sourceURL")
            if not url or not url.startswith("http"): continue
            text = clean_markdown(it.get("markdown") or it.get("description") or "")
            if len(text) < 80: continue
            out.append({"url": url, "title": (it.get("title") or (it.get("metadata") or {}).get("title") or url)[:200], "text": text[:3500], "rank": rank_of(url)})
        return out

def clean_markdown(md: str) -> str:
    """リンク・画像・空行の多いMarkdownを本文中心のテキストへ。"""
    md = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", md); md = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", md)
    lines = [l.strip() for l in md.splitlines()]
    lines = [l for l in lines if l and not re.fullmatch(r"[#*|\-_=> ]+", l) and len(l) > 1]
    return "\n".join(lines)

def gather(topic: dict, grounded_llm=None, wiki: Wikipedia | None = None, web: Firecrawl | None = None) -> dict:
    """戻り値: {material: str, sources: [{url,title,rank,license?}]}。取得不能なら sources=[]（呼び出し側で保留）。
    3つの調べ先(検索つきAI・Web・Wikipedia)は同時に問い合わせる(順番に待たない)。"""
    from concurrent.futures import ThreadPoolExecutor
    def g_grounded():
        r = grounded_llm.complete(f"次のテーマについて、日本語で事実のみを箇条書きで調べて要約してください。数値・固有名詞は出典に基づくものだけ。不明な点は「不明」と書く。\nテーマ: {topic['title']}\n切り口: {topic.get('angle', '')}", grounded=True, temperature=0.2)
        return [r["text"]], [{"url": s["url"], "title": s["title"], "rank": rank_of(s["url"])} for s in r["sources"]]
    def g_web():
        q = " ".join([topic["title"], *(topic.get("keywords") or [])[:3]])
        found = sorted(web.search(q), key=lambda s: RANKS.index(s["rank"])); budget = 5000; mat, src = [], []      # 公的機関・学術・報道を優先。無料LLMの入力上限に収まる量
        for s in found:
            if budget <= 0: break
            body = s["text"][:min(3500, budget)]; budget -= len(body)
            mat.append(f"【出典: {s['title']} ({s['url']})】\n{body}"); src.append({"url": s["url"], "title": s["title"], "rank": s["rank"]})
        return mat, src
    def g_wiki():
        w = wiki.lookup(topic.get("keywords", [topic["title"]])[0] if topic.get("keywords") else topic["title"]) or wiki.lookup(topic["title"])
        return ([w["text"]], [{"url": w["url"], "title": w["title"], "rank": "other", "license": w["license"]}]) if w and w["text"] else ([], [])
    jobs = [f for f, on in ((g_grounded, grounded_llm), (g_web, web and getattr(web, "key", None)), (g_wiki, wiki)) if on]
    material, sources = [], []
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = [ex.submit(f) for f in jobs]
        for fu in futs:
            try: m, s_ = fu.result(timeout=150); material += m; sources += s_
            except Exception: pass
    sources.sort(key=lambda s: RANKS.index(s["rank"]))
    return {"material": "\n\n".join(material), "sources": sources}
