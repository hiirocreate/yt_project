"""読み間違い防止: 固有名詞辞書・数字/単位・略語の読み変換（VOICEVOXへ渡す前の正規化）。"""
from __future__ import annotations
import re

UNITS = {"km": "キロメートル", "kg": "キログラム", "cm": "センチメートル", "mm": "ミリメートル", "m": "メートル", "g": "グラム", "%": "パーセント",
         "℃": "度", "GB": "ギガバイト", "MB": "メガバイト", "AI": "エーアイ", "GPS": "ジーピーエス", "NASA": "ナサ", "USB": "ユーエスビー"}
_KAN = "〇一二三四五六七八九"

def num_to_kanji_reading(n: int) -> str:
    """整数→日本語読み(漢数字)。VOICEVOXは漢数字の方が安定する。"""
    if n == 0: return "ゼロ"
    units = [(10 ** 12, "兆"), (10 ** 8, "億"), (10 ** 4, "万")]
    out = ""
    for u, s in units:
        if n >= u: out += num_to_kanji_reading(n // u) + s; n %= u
    for u, s in [(1000, "千"), (100, "百"), (10, "十")]:
        d = n // u
        if d: out += ("" if d == 1 else _KAN[d]) + s
        n %= u
    return out + (_KAN[n] if n else "")

def normalize(text: str, dictionary: dict[str, str] | None = None) -> str:
    t = text
    for k in sorted((dictionary or {}), key=len, reverse=True): t = t.replace(k, dictionary[k])
    t = re.sub(r"(\d+(?:\.\d+)?)\s*(km|kg|cm|mm|GB|MB|℃|%|m|g)(?![A-Za-z])", lambda m: _num(m.group(1)) + UNITS[m.group(2)], t)
    for k in sorted(UNITS, key=len, reverse=True):
        if k.isalpha() and k.isupper(): t = re.sub(rf"(?<![A-Za-z]){k}(?![A-Za-z])", UNITS[k], t)
    t = re.sub(r"(\d{1,3}(?:,\d{3})+)", lambda m: str(int(m.group(1).replace(",", ""))), t)
    t = re.sub(r"\d+(?:\.\d+)?", lambda m: _num(m.group(0)), t)
    return t

def _num(s: str) -> str:
    if "." in s:
        a, b = s.split("."); return num_to_kanji_reading(int(a)) + "てん" + "".join(_KAN[int(c)] for c in b)
    return num_to_kanji_reading(int(s))
