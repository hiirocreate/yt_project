"""ファクトチェック: 数値の出所検証(決定的) + 資料との照合(LLM)。確認できない内容は断定しない/保留。架空の統計・引用を通さない。"""
from __future__ import annotations
import re, unicodedata
from .errors import HoldForReview
from . import scriptgen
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

def mode_of(genre: dict) -> str:
    """事実確認の厳しさ: strict=疑いがあれば保留 / auto=自動で直し、直らない時だけ保留(既定) / fiction=創作(都市伝説・もしも話・まとめ風)なので検証しない。"""
    m = (genre.get("source_policy") or {}).get("factcheck")
    if m in ("strict", "auto", "fiction"): return m
    return "fiction" if (genre.get("style") or {}).get("format") == "thread" else "auto"

def check(llm, script: dict, material: str, sources: list[dict], topic: dict, genre: dict, strict: bool = True, final: bool = True) -> dict:
    """final=False のときは保留せず、問題点を report["issues"] に入れて返す(呼び出し側で自動修正→再検査)。"""
    policy = genre.get("source_policy") or {}; need = policy.get("requires_sources", True)
    if mode_of(genre) == "fiction": return {"mode": "fiction", "claims": [], "unverified_numbers": [], "needs_hedge": []}
    if need and not sources: raise HoldForReview("情報源が確認できないため台本を保留しました", {"topic": topic.get("title")})
    unv = unverified_numbers(script, material, topic)
    verdict, _ = llm.json(f"""次の台本の事実主張を【資料】だけを根拠に検証してください。資料に無い主張は UNSUPPORTED、資料と食い違えば CONTRADICTED。
【資料】\n{material or '（なし）'}\n【台本】\n{script.get('narration') or ''.join(x.get('narration', '') for x in script['scenes'])}
JSON: {{"claims":[{{"claim":"","verdict":"SUPPORTED|UNSUPPORTED|CONTRADICTED|OPINION","note":""}}],"fabricated_quote":false}}""", temperature=0.0, think="low")
    if isinstance(verdict, list): verdict = {"claims": verdict}                  # 配列だけ返してくることがある
    if not isinstance(verdict, dict): verdict = {}
    claims = [c if isinstance(c, dict) else {"claim": str(c), "verdict": "UNSUPPORTED"} for c in (verdict.get("claims") or []) if c]
    for c in claims: c["claim"] = scriptgen._txt(c.get("claim")); c["verdict"] = str(c.get("verdict") or "").upper().strip()
    bad = [c for c in claims if c.get("verdict") == "CONTRADICTED"]
    unsup = [c for c in claims if c.get("verdict") == "UNSUPPORTED"]
    report = {"claims": claims, "unverified_numbers": unv, "best_source_rank": best_rank(sources), "unsupported": len(unsup), "contradicted": len(bad)}
    specific = [c["claim"] for c in unsup if SPECIFIC.search(c["claim"] or "")]   # 出典の無い「具体的な事実」(年・数・発見・判明など)はぼかさず削除/修正に回す
    if bad or verdict.get("fabricated_quote") or (strict and unv) or (specific and not final):
        if not final:
            report["issues"] = {"contradicted": [c.get("claim") for c in bad], "numbers": unv, "quote": bool(verdict.get("fabricated_quote")), "unsupported": specific}; return report
        raise HoldForReview("台本に事実誤認または出典のない数値/引用の疑いがあります", report)
    report["needs_hedge"] = [c["claim"] for c in unsup]
    return report

SPECIFIC = re.compile(r"\d|年|月|日|発見|判明|証明|確認され|研究|調査|公式|逮捕|死亡|実在|本当は|正体は|found|proved|prove|confirm|reveal|discover|research|study|studies|official|arrest|died|actually|turned out", re.I)

def hedge(llm, script: dict, claims: list[str], code: str = "ja") -> dict:
    """UNSUPPORTED の主張を断定しない表現へ書き換える（数値・固有名詞は増やさない）。台本の言語で書く(英語の台本に日本語の決まり文句を足さない)。"""
    if not claims: return script
    if code == "ja":
        ask = "次の主張が含まれる文だけを、文の中で自然に「〜と言われています」「〜という説があります」「〜という話もあります」などに言い換えてください(毎回同じ言い方にしない)。"
    else:
        from . import lang as L
        ask = (f"Rewrite only the sentences that contain these claims so they are not stated as certain, in natural {L.llm_name(code)} "
               "(e.g. 'reportedly', 'some say', 'according to the legend', 'the story goes'), woven into the sentence and varied. Never add Japanese words or Japanese punctuation.")
    r, _ = llm.json(f"{ask} 新しい事実は足さない。それ以外の文はそのまま。\nclaims: {claims}\nscenes: {[{'narration': x.get('narration', ''), **({'lines': x['lines']} if x.get('lines') else {})} for x in script['scenes']]}\n"
                    "出力JSON: {\"scenes\": [{\"narration\": \"\"}] (same number and order of scenes)}", temperature=0.2, think="low")
    return _merge(script, r)

def _merge(script: dict, r) -> dict:
    """直した台本を受け取る。形が崩れていたり場面の数が変わっていたら採用しない(元の台本のまま進める)。"""
    r = scriptgen.coerce_script(r if isinstance(r, dict) else {"scenes": r if isinstance(r, list) else []})
    if len(r.get("scenes") or []) == len(script["scenes"]) and all(x.get("narration") for x in r["scenes"]):
        new = []
        for old, x in zip(script["scenes"], r["scenes"]): new.append({**old, **{k: v for k, v in x.items() if k in ("narration", "lines")}})   # 文だけ差し替え(画面表示などは元のまま)
        script["scenes"] = new; script["narration"] = "".join(x.get("narration", "") for x in new)
    return script

def repair(llm, script: dict, issues: dict) -> dict:
    """事実確認で引っかかった箇所だけ直す: 出典の無い数値は消すかぼかす(「数多く」「かなり」等)、資料と食い違う主張は削除、出所不明の引用は言い換え。新しい事実は足さない。"""
    r, _ = llm.json(f"""次の台本を、指摘された箇所だけ直してください。
- 出典の無い数値 {issues.get('numbers')} は削除するか「多く」「かなり」などのぼかした表現にする(新しい数値は書かない)
- 資料と食い違う主張 {issues.get('contradicted')} は削除するか「〜という説もある」に弱める
- 資料で確認できない具体的な主張 {issues.get('unsupported') or []} は削除する(つなぎが不自然にならないよう前後の文を少しだけ整える。代わりの事実を作らない)
- {'出所不明の引用(「」で誰かの発言とするもの)は地の文に言い換える' if issues.get('quote') else ''}
台本と同じ言語で書く(日本語以外の台本に日本語を混ぜない)。それ以外の文・構成・長さ・on_screen 等の項目はそのまま。
台本scenes: {script['scenes']}
出力JSON: {{"scenes": [...同じ構造...]}}""", temperature=0.2, think="low")
    return _merge(script, r)
