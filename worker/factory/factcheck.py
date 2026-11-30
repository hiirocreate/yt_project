"""ファクトチェック: 数値の出所検証(決定的) + 資料との照合(LLM)。確認できない内容は断定しない/保留。架空の統計・引用を通さない。"""
from __future__ import annotations
import re, unicodedata
from .errors import HoldForReview
from .sources import RANKS, best_rank

_NUM = re.compile(r"\d+(?:[.,]\d+)?|[〇一二三四五六七八九十百千万億兆]{2,}")
def _norm(s: str) -> str: return unicodedata.normalize("NFKC", s).replace(",", "")

def numbers_in(text: str) -> set[str]: return {_norm(m) for m in _NUM.findall(_norm(text))}

def unverified_numbers(script: dict, material: str, topic: dict) -> list[str]:
    """台本中の数値のうち、調査資料/企画に存在しないもの（創作された統計の疑い）。"""
    allowed = numbers_in(material) | numbers_in(topic.get("title", "") + topic.get("angle", ""))
    used: set[str] = set()
    for sc in script["scenes"]:
        used |= numbers_in(sc["narration"]); os = sc.get("on_screen") or {}
        used |= numbers_in(f"{os.get('number','')} {os.get('headline','')}")
    return sorted(x for x in used - allowed if len(x) >= 2 or x.isdigit() and int(x) > 12)

def check(llm, script: dict, material: str, sources: list[dict], topic: dict, genre: dict, strict: bool = True) -> dict:
    policy = genre.get("source_policy") or {}; need = policy.get("requires_sources", True)
    if need and not sources: raise HoldForReview("情報源が確認できないため台本を保留しました", {"topic": topic.get("title")})
    unv = unverified_numbers(script, material, topic)
    verdict, _ = llm.json(f"""次の台本の事実主張を【資料】だけを根拠に検証してください。資料に無い主張は UNSUPPORTED、資料と食い違えば CONTRADICTED。
【資料】\n{material or '（なし）'}\n【台本】\n{script.get('narration') or ''.join(x['narration'] for x in script['scenes'])}
JSON: {{"claims":[{{"claim":"","verdict":"SUPPORTED|UNSUPPORTED|CONTRADICTED|OPINION","note":""}}],"fabricated_quote":false}}""", temperature=0.0)
    claims = verdict.get("claims", []); bad = [c for c in claims if c.get("verdict") == "CONTRADICTED"]
    unsup = [c for c in claims if c.get("verdict") == "UNSUPPORTED"]
    report = {"claims": claims, "unverified_numbers": unv, "best_source_rank": best_rank(sources), "unsupported": len(unsup), "contradicted": len(bad)}
    if bad or verdict.get("fabricated_quote") or (strict and unv):
        raise HoldForReview("台本に事実誤認または出典のない数値/引用の疑いがあります", report)
    report["needs_hedge"] = [c["claim"] for c in unsup]
    return report

def hedge(llm, script: dict, claims: list[str]) -> dict:
    """UNSUPPORTED の主張を断定しない表現へ書き換える（数値・固有名詞は増やさない）。"""
    if not claims: return script
    r, _ = llm.json(f"次の主張が含まれるシーンのナレーションだけ、「〜と言われています」「〜という説があります」等に直し、新しい事実を足さずに返してください。\n主張: {claims}\n台本scenes: {script['scenes']}\n出力JSON: {{\"scenes\": [...同じ構造...]}}", temperature=0.2)
    if len(r.get("scenes", [])) == len(script["scenes"]):
        script["scenes"] = r["scenes"]; script["narration"] = "".join(x["narration"] for x in script["scenes"])
    return script
