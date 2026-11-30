"""重複検知: タイトル/台本/キーワード類似度(文字n-gram + Jaccard/コサイン)。意味的類似度はLLM埋め込みなしでも近似する。"""
from __future__ import annotations
import math, re, unicodedata
from collections import Counter

def norm(s: str) -> str:
    return re.sub(r"[\s\W_]+", "", unicodedata.normalize("NFKC", s or "").lower())

def ngrams(s: str, n: int = 3) -> Counter:
    t = norm(s); return Counter(t[i:i + n] for i in range(max(0, len(t) - n + 1)))

def cosine(a: Counter, b: Counter) -> float:
    if not a or not b: return 0.0
    dot = sum(v * b.get(k, 0) for k, v in a.items())
    return dot / (math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values())) or 1)

def text_sim(a: str, b: str) -> float:
    return cosine(ngrams(a), ngrams(b))

def keyword_overlap(a: list[str], b: list[str]) -> float:
    sa, sb = {norm(x) for x in a if x}, {norm(x) for x in b if x}
    return len(sa & sb) / len(sa | sb) if sa and sb else 0.0

def max_similarity(candidate: dict, past: list[dict]) -> dict:
    """candidate/past: {title, text, keywords, theme}。タイトル・本文・キーワード・テーマの最大値を返す。"""
    best = {"score": 0.0, "title": 0.0, "text": 0.0, "keywords": 0.0, "theme": False, "against": None}
    for p in past:
        t = text_sim(candidate.get("title", ""), p.get("title", ""))
        x = text_sim(candidate.get("text", ""), p.get("text", "")) if candidate.get("text") and p.get("text") else 0.0
        k = keyword_overlap(candidate.get("keywords", []), p.get("keywords", []))
        th = bool(candidate.get("theme")) and candidate.get("theme") == p.get("theme")
        score = max(t, x, k * 0.9, 0.8 if th else 0.0)
        if score > best["score"]: best = {"score": round(score, 3), "title": round(t, 3), "text": round(x, 3), "keywords": round(k, 3), "theme": th, "against": p.get("id")}
    return best
