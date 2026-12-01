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

# ---- 数字の読み(ひらがな)。漢数字にするとVOICEVOXが「一人=いちにん」等と読むことがあるため、かなで渡す
_D = ["", "いち", "に", "さん", "よん", "ご", "ろく", "なな", "はち", "きゅう"]
_HUN = {1: "ひゃく", 3: "さんびゃく", 6: "ろっぴゃく", 8: "はっぴゃく"}
_SEN = {1: "せん", 3: "さんぜん", 8: "はっせん"}

def _under_10000(n: int) -> str:
    out = ""; th, n = divmod(n, 1000); hu, n = divmod(n, 100); te, on = divmod(n, 10)
    if th: out += _SEN.get(th, _D[th] + "せん")
    if hu: out += _HUN.get(hu, _D[hu] + "ひゃく")
    if te: out += ("" if te == 1 else _D[te]) + "じゅう"
    return out + _D[on]

def num_kana(n: int) -> str:
    if n == 0: return "ゼロ"
    out = ""
    for u, name in [(10 ** 12, "ちょう"), (10 ** 8, "おく"), (10 ** 4, "まん")]:
        if n >= u: q, n = divmod(n, u); out += ("いっ" if q == 1 and u == 10 ** 12 else _under_10000(q)) + name
    return out + (_under_10000(n) if n else "")

# 助数詞: 特別な読み(和語・促音・半濁音)。キーは数字(1〜10)、無い数字は「数字のかな+通常の読み」
COUNTERS: dict[str, tuple[str, dict[int, str]]] = {
    "人": ("にん", {1: "ひとり", 2: "ふたり", 4: "よにん", 7: "ななにん"}),
    "つ": ("", {1: "ひとつ", 2: "ふたつ", 3: "みっつ", 4: "よっつ", 5: "いつつ", 6: "むっつ", 7: "ななつ", 8: "やっつ", 9: "ここのつ", 10: "とお"}),
    "日間": ("にちかん", {1: "いちにちかん", 2: "ふつかかん", 3: "みっかかん", 4: "よっかかん", 5: "いつかかん", 6: "むいかかん", 7: "なのかかん", 8: "ようかかん", 10: "とおかかん"}),
    "本": ("ほん", {1: "いっぽん", 3: "さんぼん", 6: "ろっぽん", 8: "はっぽん", 10: "じゅっぽん"}),
    "匹": ("ひき", {1: "いっぴき", 3: "さんびき", 6: "ろっぴき", 8: "はっぴき", 10: "じゅっぴき"}),
    "杯": ("はい", {1: "いっぱい", 3: "さんばい", 6: "ろっぱい", 8: "はっぱい", 10: "じゅっぱい"}),
    "分": ("ふん", {1: "いっぷん", 3: "さんぷん", 4: "よんぷん", 6: "ろっぷん", 8: "はっぷん", 10: "じゅっぷん"}),
    "回": ("かい", {1: "いっかい", 6: "ろっかい", 8: "はっかい", 10: "じゅっかい"}),
    "個": ("こ", {1: "いっこ", 6: "ろっこ", 8: "はっこ", 10: "じゅっこ"}),
    "件": ("けん", {1: "いっけん", 6: "ろっけん", 8: "はっけん", 10: "じゅっけん"}),
    "歳": ("さい", {1: "いっさい", 8: "はっさい", 10: "じゅっさい", 20: "はたち"}),
    "才": ("さい", {1: "いっさい", 8: "はっさい", 10: "じゅっさい", 20: "はたち"}),
    "階": ("かい", {1: "いっかい", 3: "さんがい", 6: "ろっかい", 8: "はっかい", 10: "じゅっかい"}),
    "軒": ("けん", {1: "いっけん", 3: "さんげん", 6: "ろっけん", 8: "はっけん", 10: "じゅっけん"}),
    "週間": ("しゅうかん", {1: "いっしゅうかん", 8: "はっしゅうかん", 10: "じゅっしゅうかん"}),
    "ヶ月": ("かげつ", {1: "いっかげつ", 6: "ろっかげつ", 8: "はっかげつ", 10: "じゅっかげつ"}),
    "か月": ("かげつ", {1: "いっかげつ", 6: "ろっかげつ", 8: "はっかげつ", 10: "じゅっかげつ"}),
    "カ月": ("かげつ", {1: "いっかげつ", 6: "ろっかげつ", 8: "はっかげつ", 10: "じゅっかげつ"}),
    "年": ("ねん", {4: "よねん", 9: "きゅうねん"}),
    "時": ("じ", {4: "よじ", 7: "しちじ", 9: "くじ"}),
    "時間": ("じかん", {4: "よじかん", 7: "しちじかん", 9: "くじかん"}),
    "月": ("がつ", {4: "しがつ", 7: "しちがつ", 9: "くがつ"}),
    "円": ("えん", {4: "よえん"}),
    "度": ("ど", {}), "倍": ("ばい", {}), "番": ("ばん", {}), "位": ("い", {}), "秒": ("びょう", {}), "枚": ("まい", {}), "冊": ("さつ", {1: "いっさつ", 8: "はっさつ", 10: "じゅっさつ"}),
    "台": ("だい", {}), "話": ("わ", {}), "割": ("わり", {}), "代": ("だい", {}),
}
_CNT = sorted(COUNTERS, key=len, reverse=True)

def _counter(m: re.Match) -> str:
    n = int(m.group(1).replace(",", "")); c = m.group(2); base, special = COUNTERS[c]
    if n in special: return special[n]
    if c == "日間": return num_kana(n) + "にちかん"
    return num_kana(n) + base

# ネットスラング・記号（そのままだと英字読みになるもの）
SLANG = [(r"[wｗ]{2,}(?![A-Za-zＡ-Ｚａ-ｚ])", "わら"), (r"(?<=[ぁ-んァ-ヶ一-龠ー！!？?。、])[wｗ](?![A-Za-zＡ-Ｚａ-ｚ])", "わら"), (r"草生える", "くさはえる"),
         (r"orz", "がっくり"), (r"(?<![A-Za-z])lol(?![A-Za-z])", "わら"), (r"〜", "から"), (r"＆", "アンド"), (r"&", "アンド")]

def normalize(text: str, dictionary: dict[str, str] | None = None) -> str:
    t = text
    for k in sorted((dictionary or {}), key=len, reverse=True): t = t.replace(k, dictionary[k])
    for pat, rep in SLANG: t = re.sub(pat, rep, t)
    t = re.sub(r"(\d{1,3}(?:,\d{3})+|\d+)(" + "|".join(map(re.escape, _CNT)) + ")", _counter, t)
    t = re.sub(r"(\d+(?:\.\d+)?)\s*(km|kg|cm|mm|GB|MB|℃|%|m|g)(?![A-Za-z])", lambda m: _num(m.group(1)) + UNITS[m.group(2)], t)
    for k in sorted(UNITS, key=len, reverse=True):
        if k.isalpha() and k.isupper(): t = re.sub(rf"(?<![A-Za-z]){k}(?![A-Za-z])", UNITS[k], t)
    t = re.sub(r"(\d{1,3}(?:,\d{3})+)", lambda m: str(int(m.group(1).replace(",", ""))), t)
    t = re.sub(r"\d+(?:\.\d+)?", lambda m: _num(m.group(0)), t)
    return t

def llm_readings(llm, text: str) -> dict[str, str]:
    """読み間違えやすい語(難読語・熟字訓・固有名詞・同形異音語・略語・スラング)の読みをLLMに挙げてもらい、置換辞書にする。
    本文の書き換えはさせず、本文中に実在する語だけを採用(安全)。失敗しても空辞書で続行。"""
    prompt = ("次のナレーション原稿を音声合成(VOICEVOX)で読み上げます。誤読しやすい語だけを抜き出し、文脈に合った正しい読みをひらがなで答えてください。\n"
              "対象: 難読語・熟字訓・同じ漢字で読みが複数ある語(例: 洒落→しゃれ、一人→ひとり、今日→きょう、上手→じょうず)、固有名詞、英字略語・ネットスラング(例: www→わらわら)。\n"
              "誤読の心配がない語は含めない。原稿の表記をそのまま surface に入れる。\n"
              'JSONのみで返答: {"readings":[{"surface":"洒落","reading":"しゃれ"}]}\n\n原稿:\n' + text[:4000])
    try:
        r, _ = llm.json(prompt, temperature=0.1)
        items = r.get("readings", []) if isinstance(r, dict) else []
    except Exception: return {}
    out: dict[str, str] = {}
    for it in items[:60]:
        if not isinstance(it, dict): continue
        s, rd = str(it.get("surface", "")).strip(), str(it.get("reading", "")).strip()
        if 1 <= len(s) <= 20 and s in text and rd and re.fullmatch(r"[ぁ-ゖァ-ヺー・　 ]+", rd) and s != rd: out[s] = rd
    return out

def _num(s: str) -> str:
    if "." in s:
        a, b = s.split("."); return num_to_kanji_reading(int(a)) + "てん" + "".join(_KAN[int(c)] for c in b)
    return num_to_kanji_reading(int(s))
