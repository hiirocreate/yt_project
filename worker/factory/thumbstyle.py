"""YouTuberらしいタイトル画面・サムネイル。
- 雰囲気(ムード)ごとに書体を変える: ホラー=筆文字+明朝(赤)、面白い=極太ゴシック+ポップ体(黄)、雑学=極太ゴシック+明朝(金)、感動=明朝
- 強調したい語だけ書体・色・大きさを変える(台本の title_emphasis。無ければ自動で選ぶ)
- 【悲報】などの頭の括弧はラベル(色付きの箱)にする
- 背景はムードに合わせて色調補正(ホラー=暗く赤い周辺減光とざらつき、面白い=集中線と鮮やかさ…)
- 表情豊かなキャラ(驚き・ドヤ顔など)をステッカー風(白フチ+影)で大きく置く
フォントはすべて SIL OFL 1.1(assets/fonts)。"""
from __future__ import annotations
import hashlib, math, random, re
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps
from . import cards

FONTS = {"brush": "YujiBoku-Regular.ttf", "mincho": "ShipporiMinchoB1-ExtraBold.ttf", "pop": "PottaOne-Regular.ttf", "reggae": "ReggaeOne-Regular.ttf",
         "impact": "DelaGothicOne-Regular.ttf", "round": "MPLUSRounded1c-ExtraBold.ttf",
         "latin": "Anton-Regular.ttf", "serif": "PlayfairDisplay[wght].ttf", "tokumin": "KaiseiTokumin-ExtraBold.ttf", "antique": "ZenAntique-Regular.ttf",
         "gothic": "NotoSansJP[wght].ttf"}
FONT_VAR = {"serif": b"Black", "gothic": b"Black"}                              # 可変フォントの太さ(いちばん太い)                                          # 英語などの外国語サムネ: 縦長の極太(海外サムネの定番)

MOODS = {
    "horror":    {"base": "tokumin", "em": "tokumin", "fill": (236, 232, 228), "line": (8, 0, 0),    "em_fill": (215, 20, 30),  "em_line": (0, 0, 0),     "glow": (190, 0, 0),     "em_k": 1.45,
                  "tag": (150, 0, 0), "expr": "panic", "pose": "surprise"},
    "funny":     {"base": "impact", "em": "gothic",    "fill": (255, 255, 255), "line": (20, 20, 30), "em_fill": (255, 222, 40), "em_line": (210, 30, 30), "glow": None,            "em_k": 1.6,
                  "tag": (220, 30, 40), "expr": "smug", "pose": "joy"},
    "thread":    {"base": "impact", "em": "gothic",    "fill": (255, 255, 255), "line": (20, 20, 30), "em_fill": (255, 222, 40), "em_line": (200, 20, 30), "glow": None,            "em_k": 1.6,
                  "tag": (220, 30, 40), "expr": "surprise", "pose": "surprise"},
    "info":      {"base": "impact", "em": "tokumin", "fill": (255, 255, 255), "line": (12, 16, 30), "em_fill": (255, 205, 60), "em_line": (12, 16, 30), "glow": None,            "em_k": 1.3,
                  "tag": (30, 90, 210), "expr": "surprise", "pose": "point"},
    "emotional": {"base": "tokumin", "em": "tokumin", "fill": (255, 255, 255), "line": (30, 24, 40), "em_fill": (255, 196, 214), "em_line": (60, 20, 50), "glow": (255, 170, 200), "em_k": 1.25,
                  "tag": (200, 70, 120), "expr": "cry", "pose": None},
}
TAG_COLORS = {"悲報": (40, 90, 220), "朗報": (220, 40, 50), "衝撃": (220, 120, 0), "速報": (220, 30, 40), "驚愕": (200, 30, 120), "閲覧注意": (120, 0, 0), "恐怖": (110, 0, 0)}
_KW = {"horror": ["ホラー", "怖", "心霊", "怪談", "都市伝説", "呪", "幽霊", "事故物件", "閲覧注意", "未解決", "怪奇", "恐怖", "きさらぎ", "人面犬"],
       "funny": ["面白", "爆笑", "草", "ネタ", "ｗ", "www", "笑", "珍", "あるある"],
       "emotional": ["感動", "泣", "涙", "切な", "家族", "別れ"],
       "info": ["雑学", "解説", "歴史", "科学", "知識", "仕組み", "理由", "なぜ", "実は"]}

_FONT_CACHE: dict = {}
def font(kind: str, size: int):
    """書体(大きさごとにキャッシュ)。f._kind に種類を覚えておき、ジャンプ率の縮小で同じ書体を作り直す。"""
    key = (kind, int(size))
    if key in _FONT_CACHE: return _FONT_CACHE[key]
    from PIL import ImageFont
    f = None
    if kind in FONT_VAR and (cards.ASSET_FONTS / FONTS[kind]).exists():
        f = ImageFont.truetype(str(cards.ASSET_FONTS / FONTS[kind]), int(size))
        try: f.set_variation_by_name(FONT_VAR[kind])
        except Exception: pass
    if f is None:
        k2 = kind if kind not in FONT_VAR else "impact"; fp = cards.ASSET_FONTS / FONTS.get(k2, FONTS["impact"])
        f = ImageFont.truetype(str(fp), int(size)) if fp.exists() else cards.font(int(size), "impact")
    try: f._kind = kind
    except Exception: pass
    _FONT_CACHE[key] = f; return f

def mood_of(genre: dict, title: str = "", topic: dict | None = None) -> str:
    """ジャンルの設定(タイトルの雰囲気)を優先。おまかせなら、ジャンル名・雰囲気・タイトルの言葉から推定。"""
    st = genre.get("style") or {}; m = st.get("title_mood")
    if m in MOODS: return m
    text = " ".join([genre.get("name") or "", genre.get("tone") or "", title or "", (topic or {}).get("theme") or "", " ".join(genre.get("themes") or [])])
    for k in ("horror", "emotional", "funny", "info"):
        if any(w in text for w in _KW[k]): return "thread" if k == "funny" and st.get("format") == "thread" else k
    return "thread" if st.get("format") == "thread" else "info"

def split_title(title: str) -> tuple[list[str], str]:
    """先頭の【悲報】などのラベルと、本文に分ける。"""
    tags = []; t = title.strip()
    while True:
        m = re.match(r"^[【\[]([^】\]]{1,8})[】\]]\s*", t)
        if not m: break
        tags.append(m.group(1)); t = t[m.end():]
    return tags, t

def pick_emphasis(body: str, given: str | None = None) -> str:
    """強調する語: 台本の指定 → 「」の中 → 数字を含む語 → 驚きの言葉 → 最後の語句。"""
    if given and given in body: return given
    m = re.search(r"「([^」]{1,12})」", body)
    if m: return m.group(1)
    m = re.search(r"[0-9０-９][0-9０-９,.万億千百]*[^\s、。！？!?]{0,3}", body)
    if m and len(m.group(0)) >= 2: return m.group(0)
    for w in ("ヤバすぎ", "ヤバい", "最強", "最悪", "衝撃", "禁断", "閲覧注意", "本当", "正体", "真相", "実は", "絶対", "ガチ"):
        if w in body: return w
    from .subtitles import phrases
    ps = [p for p in (phrases(body) or [body]) if len(p.strip("、。！？!?ｗw")) >= 2]
    w = max(ps[-2:] or [body], key=len).strip("、。！？!? ") if ps else body
    return "" if w == body.strip("、。！？!? ") else w                          # 全部を強調すると強調にならない

# ------------------------------------------------------------------ 文字組み
OPEN = "「『（(【〔［[“‘"                                                   # 行末に来てはいけない
CLOSE = "」』）)】〕］]”’、。，．,.！？!?…‥ー～〜ｗwっゃゅょぁぃぅぇぉッャュョァィゥェォ"       # 行頭に来てはいけない

def _tokens(body: str, em: str) -> list[tuple[str, bool]]:
    from .subtitles import phrases
    out: list[tuple[str, bool]] = []; i = body.find(em) if em else -1
    parts = [(body, False)] if i < 0 else [(body[:i], False), (em, True), (body[i + len(em):], False)]
    for t, e in parts:
        if not t: continue
        if e: out.append((t, True)); continue                                 # 強調語は途中で改行しない
        out += [(p, e) for p in (phrases(t) or [t])]
    return out

def _latin_tokens(body: str, em: str) -> list[tuple[str, bool]]:
    """英語など: 単語ごと(後ろの空白込み)。強調語の範囲の単語は強調。"""
    i = body.find(em) if em else -1; out = []; pos = 0
    for w in body.split():
        j = body.find(w, pos); pos = j + len(w); out.append((w + " ", i >= 0 and j < i + len(em) and pos > i))
    if out: out[-1] = (out[-1][0].rstrip(), out[-1][1])
    return out

def units(tokens: list[tuple[str, bool]]) -> list[list[tuple[str, bool]]]:
    """改行できない並びをまとめる(禁則): 「の直後・」や句読点の直前では改行しない。「」の中が短ければ丸ごと1かたまり。"""
    us: list[list[tuple[str, bool]]] = []
    for t, e in tokens:
        # 先頭の閉じ記号・句読点は前のかたまりに付ける(1文字ずつ見て、残りは新しいかたまりへ)
        while t and t[0] in CLOSE and us: us[-1].append((t[0], e)); t = t[1:]
        if not t: continue
        if us and (us[-1][-1][0][-1:] in OPEN): us[-1].append((t, e)); continue          # 前が「で終わる → つなげる
        if us and re.fullmatch(r"(を|は|が|に|で|と|の|も|へ|や|から|まで|より|って|など)[、。！？!?ｗw]*", t): us[-1].append((t, e)); continue   # 助詞だけで行を始めない
        us.append([(t, e)])
    out: list[list[tuple[str, bool]]] = []; i = 0                                    # 「…」の中では改行しない(セリフの途中で折ると読みにくい)。直後の短い助詞(」と など)も付ける
    while i < len(us):
        u = list(us[i]); txt = "".join(x for x, _ in u)
        if "「" in txt and "」" not in txt.split("「")[-1]:
            j = i + 1
            while j < len(us) and "」" not in "".join(x for x, _ in us[j]) : u += us[j]; txt += "".join(x for x, _ in us[j]); j += 1
            if j < len(us): u += us[j]; txt += "".join(x for x, _ in us[j]); j += 1           # 」を含むかたまり
            if j < len(us) and re.fullmatch(r"(と|って|の|を|が|に|は|も)[、。！？!?ｗw]*", "".join(x for x, _ in us[j])): u += us[j]; j += 1
            out.append(u); i = j; continue
        out.append(u); i += 1
    return out

_TRACK = [0.0]                                                                  # 字間(文字の大きさに対する割合。マイナスで詰める)

_JUMP = [False]                                                                # ジャンプ率: 助詞・かっこを小さく(大事な語が相対的に大きく見える)
PARTICLES = set("のがはをにでともへやねよ")
_HIRA = lambda c: "\u3040" <= c <= "\u309f"

def _cscale(t: str, i: int) -> float:
    """i文字目の縮小率。語の後ろの助詞1字(前が漢字・カタカナ)とかぎかっこを小さく。"""
    if not _JUMP[0]: return 1.0
    c = t[i]
    if c in "「」『』": return 0.8
    if c in PARTICLES and i > 0 and all(ch in "「」『』、。！？!? " for ch in t[i + 1:]) and not _HIRA(t[i - 1]) and t[i - 1] not in "「」『』": return 0.72
    return 1.0

def _cfont(f, sc: float):
    return f if sc == 1.0 or not hasattr(f, "_kind") else font(f._kind, max(int(f.size * sc), 8))

def tlen(d, t: str, f) -> float:
    """字間・ジャンプ率込みの幅。"""
    if not _JUMP[0]: return d.textlength(t, font=f) + _TRACK[0] * f.size * len(t)
    return sum(d.textlength(c, font=_cfont(f, _cscale(t, i))) + _TRACK[0] * f.size for i, c in enumerate(t))

def ttext(d, xy, t: str, f, **kw):
    """字間・ジャンプ率込みで1文字ずつ書く(ベースラインはそろえる)。"""
    if not _TRACK[0] and not _JUMP[0]: return d.text(xy, t, font=f, **kw)
    x, y = xy
    for i, ch in enumerate(t):
        fc = _cfont(f, _cscale(t, i)); d.text((x, y), ch, font=fc, **kw); x += d.textlength(ch, font=fc) + _TRACK[0] * f.size

def vstretch(imgs: list, bb, k: float) -> list:
    """文字の部分だけを縦に少し伸ばす(上端は固定)。参考のような縦長の力強さ。"""
    if not bb or abs(k - 1) < 0.01: return imgs
    out = []
    for im in imgs:
        part = im.crop((0, bb[1], im.width, bb[3])); part = part.resize((im.width, int(part.height * k)), Image.LANCZOS)
        n = im.copy(); ImageDraw.Draw(n).rectangle([0, bb[1], im.width, bb[3]], fill=(0, 0, 0, 0) if im.mode == "RGBA" else 0); n.paste(part, (0, bb[1])); out.append(n)
    return out

def bulge(imgs: list, bb, k: float = 0.12) -> list:
    """魚眼レンズのように文字の中央をふくらませる(端は縮む)。k が小さいほど控えめ。文字がつぶれないよう弱めに。"""
    import numpy as np
    if not bb or k <= 0: return imgs
    x0, y0, x1, y1 = bb; w, h = x1 - x0, y1 - y0
    if w < 8 or h < 8: return imgs
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32); u = (xx / (w - 1)) * 2 - 1; v = (yy / (h - 1)) * 2 - 1
    r2 = np.clip(u * u + v * v * 0.6, 0, 1); f = 1 - k * (1 - r2)                  # 中央ほど元の小さい範囲を拡大して見せる
    sx = np.clip(((u * f + 1) / 2) * (w - 1), 0, w - 1.001); sy = np.clip(((v * f + 1) / 2) * (h - 1), 0, h - 1.001)
    ix, iy = sx.astype(np.int32), sy.astype(np.int32); fx_, fy_ = sx - ix, sy - iy                 # なめらかに(双線形補間)。ギザギザにしない
    out = []
    for im in imgs:
        a = np.asarray(im.crop((x0, y0, x1, y1))).astype(np.float32); sq = a.ndim == 2
        if sq: a = a[..., None]
        p00, p01, p10, p11 = a[iy, ix], a[iy, ix + 1], a[iy + 1, ix], a[iy + 1, ix + 1]
        wx, wy = fx_[..., None], fy_[..., None]
        warped = (p00 * (1 - wx) * (1 - wy) + p01 * wx * (1 - wy) + p10 * (1 - wx) * wy + p11 * wx * wy).clip(0, 255).astype(np.uint8)
        n = im.copy(); n.paste(Image.fromarray(warped[..., 0] if sq else warped, im.mode), (x0, y0)); out.append(n)
    return out

def layout(tokens: list[tuple[str, bool]], mood: dict, box_w: int, box_h: int, max_lines: int = 3, start: int = 220, em_line: bool = False, lead: float = 1.14):
    """かたまり単位で折り返し、枠に収まる最大の文字サイズを探す(大きく・余白を少なく)。戻り値: (行=[(text,is_em,font)], 行の高さ)"""
    d = ImageDraw.Draw(Image.new("RGBA", (8, 8))); us = units(tokens)
    if mood["em_k"] > 1.12 and any(e for _, e in tokens):                       # 強調語はしっかり大きく: 全体が2割以上小さくならない限り、強調の倍率を下げない
        a_ = layout(tokens, {**mood, "em_k": 1.0}, box_w, box_h, max_lines, start, em_line, lead); b_ = _fit(d, us, mood, mood["em_k"], box_w, box_h, max_lines, start, em_line, lead)
        if b_ and min(f.size for ln in b_[0] for t, e, f in ln if not e) >= min((f.size for ln in a_[0] for _, _, f in ln), default=0) * 0.8: return b_
        mood = {**mood, "em_k": min(mood["em_k"], 1.3)}
    ks = sorted({mood["em_k"], min(mood["em_k"], 1.12), 1.0}, reverse=True)       # 強調語が長くて全体が小さくなる時は、強調語の拡大を控えめにする
    for size, k in ((s_, k_) for s_ in range(start, 30, -4) for k_ in ks):
        fb, fe = font(mood["base"], size), font(mood["em"], int(size * k))
        lines: list[list] = [[]]; w = 0
        for u in us:
            seg = [(t, e, fe if e else fb) for t, e in u]; uw = sum(tlen(d, t, f) for t, _, f in seg)
            brk = em_line and lines[-1] and (any(e for _, e in u) != any(e for _, e, _ in lines[-1]))     # 特大パターン: 強調語だけで1行
            if (w + uw > box_w or brk) and lines[-1]: lines.append([]); w = 0
            lines[-1] += seg; w += uw
        lh = [max(f.size for _, _, f in ln) * lead for ln in lines]
        if len(lines) <= max_lines and sum(lh) <= box_h and all(sum(tlen(d, t, f) for t, _, f in ln) <= box_w * 1.02 for ln in lines): return lines, lh
    return lines, lh

def _fit(d, us, mood, k, box_w, box_h, max_lines, start, em_line, lead):
    """強調の倍率kを固定して、枠に収まる最大の大きさを探す。無ければ None。"""
    for size in range(start, 30, -4):
        fb, fe = font(mood["base"], size), font(mood["em"], int(size * k)); lines = [[]]; w = 0
        for u in us:
            seg = [(t, e, fe if e else fb) for t, e in u]; uw = sum(tlen(d, t, f) for t, _, f in seg)
            brk = em_line and lines[-1] and (any(e for _, e in u) != any(e for _, e, _ in lines[-1]))
            if (w + uw > box_w or brk) and lines[-1]: lines.append([]); w = 0
            lines[-1] += seg; w += uw
        lh = [max(f.size for _, _, f in ln) * lead for ln in lines]
        if len(lines) <= max_lines and sum(lh) <= box_h and all(sum(tlen(d, t, f) for t, _, f in ln) <= box_w * 1.02 for ln in lines) and any(e for ln in lines for _, e, _ in ln if True):
            if any(not e for ln in lines for _, e, _ in ln): return lines, lh
    return None

def draw_title(canvas: Image.Image, title: str, mood_name: str, box: tuple[int, int, int, int], emphasis: str | None = None, align: str = "left", accent=None, max_lines: int = 3,
               em_line: bool = False, fx: str = "default", censor: list[str] | None = None, valign: str = "center", warp: str = "none") -> Image.Image:
    """box(x0,y0,x1,y1)の中にタイトルを組む。ラベル(【悲報】)は上に色箱で。"""
    mood = MOODS.get(mood_name, MOODS["info"]); x0, y0, x1, y1 = box; bw, bh = x1 - x0, y1 - y0
    tags, body = split_title(title); em = pick_emphasis(body, emphasis)
    from .subtitles import is_latin
    latin = is_latin(body)
    if latin:                                                                   # 外国語: 大文字の極太(Anton)。強調語は色だけ変えて少し大きく
        body, em = body.upper(), (em or "").upper(); mood = {**mood, "base": "latin", "em": "latin", "em_k": min(mood["em_k"], 1.15)}
    fxd = FX.get(fx) or {}
    if fxd: mood = {**mood, **{k: v for k, v in fxd.items() if k in ("fill", "line", "em_fill", "em_line", "glow", "base", "em")}}
    if latin: mood = {**mood, "base": fxd.get("latin", "latin"), "em": fxd.get("latin", "latin")}
    _TRACK[0] = fxd.get("track_latin", -0.01) if latin else fxd.get("track", -0.04 if mood.get("base") in ("tokumin", "mincho", "gothic") else 0.0)   # 参考は字間を詰めている
    _JUMP[0] = not latin                                                        # 日本語は助詞・かっこを小さく(ジャンプ率)
    em_line = em_line and bool(em) and em != body
    if em_line: mood = {**mood, "em_k": 1.9 if not latin else 1.5}
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0)); d = ImageDraw.Draw(layer); y = y0
    for tg in tags[:2]:                                                         # ラベル: 色付きの箱に白文字
        tf = font("impact", max(int(bh * 0.09), 28)); tw = d.textlength(tg, font=tf); pad = tf.size * 0.35
        col = next((c for k, c in TAG_COLORS.items() if k in tg), mood["tag"]); tx = x0 if align == "left" else (x0 + x1 - tw - pad * 2) / 2
        d.rounded_rectangle([tx, y, tx + tw + pad * 2, y + tf.size * 1.45], radius=int(tf.size * 0.2), fill=col + (255,), outline=(255, 255, 255, 255), width=max(tf.size // 12, 3))
        d.text((tx + pad, y + tf.size * 0.72), tg, font=tf, fill=(255, 255, 255, 255), anchor="lm"); y += tf.size * 1.75
    toks = _latin_tokens(body, em) if latin else _tokens(body, em)
    lead = fxd.get("lead", 1.14) if not latin else min(fxd.get("lead", 1.14), 1.0)          # 参考は行間を詰める(英語の大文字は特に)
    start = max(220, int(min(canvas.size) * 0.36))                             # 文字はできるだけ大きく(縦長1080幅なら最大約390px)
    lines, lh = layout(toks, mood, bw, int(y1 - y), max_lines=max_lines, em_line=em_line, lead=lead, start=start)
    big = 10 ** 6 if em_line else min((f.size for ln in lines for _, _, f in ln), default=0)                # 本文(強調語以外)の大きさで比べる
    for m in range(1, len(lines)):                                              # 少し小さくなるだけなら行数が少ない方(一行で読める方が強い)
        l2, h2 = layout(toks, mood, bw, int(y1 - y), max_lines=m, lead=lead, start=start)
        if len(l2) <= m and sum(h2) <= (y1 - y) and min((f.size for ln in l2 for _, _, f in ln), default=0) >= big * 0.74: lines, lh = l2, h2; break
    if valign != "top": y += max((y1 - y) - sum(lh), 0) / 2                     # 上下の真ん中に(横長のサムネは上寄せ: 参考サムネと同じ)
    mb, me = Image.new("L", canvas.size, 0), Image.new("L", canvas.size, 0); dmb, dme = ImageDraw.Draw(mb), ImageDraw.Draw(me)   # 文字の中身(塗り)の形: 質感(グラデ・光沢)を後から流し込む
    spans, hide = [], []; terms = [c.upper() if latin else c for c in (censor or []) if c]; yy = y
    for ln, h in zip(lines, lh):
        y_, yy = yy, yy + h
        spans.append((y_ - (h * 0.12 if not spans else 0), y_ + h))             # 行の帯(重ならない。最後の行は下へ広げる)
        x_ = x0 if align == "left" else (x0 + x1 - sum(tlen(d, t, f) for t, _, f in ln)) / 2
        for t, e, f in ln:                                                      # 伏字にする語の位置
            for c in terms:
                k = t.find(c)
                while k >= 0:
                    k2, c2 = k, c
                    if latin:                                                   # 英語は1文字だけ伏せる(K*LLER のように読める程度に)
                        v = next((i for i, ch in enumerate(c) if ch in "AEIOU"), 1); k2, c2 = k + v, c[v]
                    a_ = x_ + tlen(d, t[:k2], f); hide.append((a_, y_ + h * 0.82 - f.size * (0.78 if latin else 0.9), a_ + d.textlength(c2, font=f), y_ + h * 0.82 + f.size * 0.08, f.size)); k = t.find(c, k + 1)
            x_ += tlen(d, t, f)
    for ln, h in zip(lines, lh):
        lw = sum(tlen(d, t, f) for t, _, f in ln); x = x0 if align == "left" else (x0 + x1 - lw) / 2
        for t, e, f in ln:
            sw = max(int(f.size / 10 * fxd.get("line_k", 1.0)), 3); fill, line = (mood["em_fill"], mood["em_line"]) if e else (mood["fill"], mood["line"])
            by = y + h * 0.82                                                   # ベースラインをそろえる(強調語だけ大きくても行がそろう)
            if fxd.get("flat"): ttext(d, (x, by), t, f, fill=fill + (255,), anchor="ls")          # 縁取りなし(影と霧は後で)
            else:
                ttext(d, (x, by), t, f, fill=fill + (255,), anchor="ls", stroke_width=max(int(sw * (1.15 if e else 0.8)), 2), stroke_fill=line + (255,))   # 縁は1本だけ(強調語は少し太く)
            ttext(dme if e else dmb, (x, by), t, f, fill=255, anchor="ls")
            x += tlen(d, t, f)
        y += h
    if spans: spans[-1] = (spans[-1][0], spans[-1][1] + lh[-1] * 0.3)
    bb0 = layer.getchannel("A").getbbox(); k = fxd.get("vstretch", 1.0 if latin else 1.07)      # 縦に少し伸ばす(英語の極太はもともと縦長なので伸ばさない)
    if bb0 and k != 1.0:
        layer, mb, me = vstretch([layer, mb, me], bb0, k); mp = lambda v: bb0[1] + (v - bb0[1]) * k
        spans = [(mp(a), mp(b)) for a, b in spans]; hide = [(r[0], mp(r[1]), r[2], mp(r[3]), r[4]) for r in hide]
    if warp == "bulge":                                                         # 魚眼レンズ風(真ん中がふくらむ)
        bb1 = layer.getchannel("A").getbbox()
        if bb1: layer, mb, me = bulge([layer, mb, me], bb1, 0.16)
    under = None
    if fxd: layer, under = apply_fx(layer, mb, me, fx, mood, spans, seed=title, size=min((f.size for ln in lines for _, _, f in ln), default=60), latin=latin)
    elif mood_name == "horror": layer = distress(layer)                         # ホラー: かすれた質感(印刷がはがれたような)
    for r in hide: scribble(layer, r, title)                                    # 伏字: 一度書いた文字の上から、ペンでぐちゃぐちゃに塗りつぶす
    canvas.info["title_bbox"] = layer.getchannel("A").getbbox(); canvas.info["min_font"] = min((f.size for ln in lines for _, _, f in ln), default=0)
    if mood.get("glow"):                                                        # ホラー・感動: 文字のまわりに色の光
        g = Image.new("RGBA", canvas.size, mood["glow"] + (0,)); g.putalpha(layer.getchannel("A").filter(ImageFilter.GaussianBlur(22)).point(lambda v: int(v * 0.4)))   # 光は控えめに広く(縁取りに見えないように)
        canvas.alpha_composite(g)
    if not fxd.get("flat"): canvas.alpha_composite(_shadows(layer.getchannel("A"), min((f.size for ln in lines for _, _, f in ln), default=60)))
    if fxd.get("flat") and canvas.getchannel("A").getextrema()[0] == 255:        # 背景の上に置く時だけ、背景の光と空気を文字に映す
        layer = integrate(canvas, layer, min((f.size for ln in lines for _, _, f in ln), default=60), title, rain=mood_name == "horror")
    if under is not None: canvas.alpha_composite(under)
    _TRACK[0] = 0.0; _JUMP[0] = False
    canvas.alpha_composite(layer); return canvas

CENSOR = ["殺", "死"]                                                            # サムネで伏字にする字(台本が足すこともできる)
CENSOR_LATIN = ["KILL", "MURDER", "DEAD", "DEATH", "SUICIDE"]

def censor_terms(genre: dict, thumb: dict | None = None) -> list[str]:
    """伏字にする語: 既定(殺・死など) + 台本が選んだ語。ジャンル設定でオフにできる。"""
    if (genre.get("style") or {}).get("thumb_censor") is False: return []
    extra = [str(x)[:8] for x in ((thumb or {}).get("censor") or []) if isinstance(x, str) and x.strip()][:4]
    return list(dict.fromkeys([*extra, *CENSOR, *CENSOR_LATIN]))

def OFF_(w: int, h: int) -> Image.Image: return Image.new("L", (w, h), 0)

def scribble(layer: Image.Image, rect, seed: str = ""):
    """伏字: 太い油性マーカーで斜めにぐしゃぐしゃっと塗りつぶした形(実物のマーカーの塗りを素材にして使う)。
    字は完全に隠れ、外側は塗りの端のかすれ・ストロークの先が少しはみ出す。向き・大きさは毎回少し変える。"""
    x0, y0, x1, y1, size = rect; rnd = random.Random(f"{seed}:{int(x0)}:{int(y0)}"); w, h = x1 - x0, y1 - y0
    tex = _marker_tex()
    if tex is None: tex = Image.new("L", (100, 100), 255)
    if rnd.random() < 0.5: tex = ImageOps.mirror(tex)
    tex = tex.rotate(rnd.uniform(-12, 12), resample=Image.BICUBIC, expand=True)
    if w < h * 0.5: tex = tex.rotate(90, expand=True); tw, th = int(max(w * 1.35, h * 0.36)), int(h * 1.22)   # 細い字(英語の I など)は縦に細く塗る
    else: tw, th = int(max(w, h * 0.8) * 1.42), int(h * 1.42 * 1.05)            # 塗りの中心(ベタの部分)が字を完全に覆う大きさ
    m = tex.resize((max(tw, 8), max(th, 8)), Image.LANCZOS)
    alpha = m.point(lambda v: 255 if v > 100 else int(v * 2.55))                 # ベタの部分は完全に不透明(字が透けない)
    ink = Image.composite(Image.new("RGB", m.size, (8, 8, 10)), Image.new("RGB", m.size, (44, 44, 48)), m.point(lambda v: 255 if v > 205 else int(v * 0.9)))   # 線の重なりの濃淡(実物の筋)
    ink = ink.convert("RGBA"); ink.putalpha(alpha)
    layer.alpha_composite(ink, (int((x0 + x1) / 2 - m.width / 2), int((y0 + y1) / 2 - m.height / 2)))

_MARKER = None
def _marker_tex():
    global _MARKER
    if _MARKER is None:
        f = Path(__file__).resolve().parent.parent / "assets" / "textures" / "marker.png"
        _MARKER = Image.open(f).convert("L") if f.exists() else False
    return _MARKER or None

# ------------------------------------------------------------------ 文字の質感(内容に合わせて)
FX = {   # fill/line/em_*: 色(グラデの時は代表色), grad: 塗りのグラデ(上→下), em_grad: 強調語のグラデ, gloss: 上側の光沢
    # flat: 太い縁取りをせず、やわらかい影 + 背景の霧で浮かせる(ホラーサムネの定番)。grunge: かすれ。mist: 文字の後ろの色の霧
    # ---- 参考サムネを分析して作ったレシピ(docs/thumbnail-text-recipes.md) ----
    # 赤い部屋: 太い筆系の明朝・ベタの赤・暗いまだら・内側の横線からも細いしずく・縁取りなし・後ろに赤い煙
    "blood": {"flat": True, "fill": (214, 28, 28), "line": (60, 0, 0), "em_fill": (214, 28, 28), "em_line": (60, 0, 0), "glow": None, "base": "tokumin", "em": "tokumin",
              "grad": ((222, 32, 32), (196, 20, 22)), "em_grad": ((222, 32, 32), (196, 20, 22)), "drip": True, "rough": True, "bold": 0.022, "mottle": (80, 0, 0), "mottle_k": 0.28, "smoke": (150, 8, 12), "track": -0.07},
    # 人面犬: 極太ゴシック・真っ白・縁取りなし・広い黒い影・後ろにひび割れた赤い煙・最後の字に爪痕
    "claw": {"flat": True, "fill": (255, 255, 255), "line": (0, 0, 0), "em_fill": (255, 255, 255), "em_line": (0, 0, 0), "glow": None, "base": "gothic", "em": "gothic",
             "grad": ((255, 255, 255), (244, 244, 246)), "em_grad": ((255, 255, 255), (244, 244, 246)), "claw": True, "smoke": (160, 8, 14), "shadow_k": 1.4, "track": -0.03},
    # 存在しない駅 / KILLER SMILE: 筆系の太い明朝(英語は太いセリフ)・白にひび割れ・強調語は赤・英語は細い黒縁・行間は詰める・後ろに赤い煙
    "grunge": {"flat": True, "fill": (244, 241, 236), "line": (0, 0, 0), "em_fill": (226, 24, 28), "em_line": (0, 0, 0), "glow": None, "base": "tokumin", "em": "tokumin", "latin": "serif",
               "grad": ((248, 246, 242), (232, 228, 222)), "em_grad": ((232, 30, 32), (204, 16, 20)), "rough": True, "bold": 0.018, "crack": (24, 16, 16), "latin_outline": (8, 6, 8), "smoke": (150, 8, 12), "smoke_k": 1.3, "lead": 1.0, "track": -0.07, "track_latin": -0.02},
    "metal": {"flat": True, "fill": (150, 152, 158), "line": (0, 0, 0), "em_fill": (170, 40, 36), "em_line": (0, 0, 0), "glow": None, "base": "gothic", "em": "gothic",
              "grad": ((150, 152, 158), (90, 92, 98)), "em_grad": ((170, 40, 36), (90, 16, 14)), "metal": True, "smoke": (110, 6, 10)},
    "gloss_claw": {"fill": (30, 30, 34), "base": "impact", "em": "impact", "line_k": 0.6, "line": (200, 0, 10), "em_fill": (200, 10, 20), "em_line": (20, 0, 0), "glow": (160, 0, 0),
                   "grad": ((95, 95, 105), (8, 8, 10)), "em_grad": ((255, 70, 70), (110, 0, 0)), "gloss": True, "claw": True},
    "gloss_black": {"fill": (30, 30, 34), "base": "impact", "em": "impact", "line_k": 0.6, "line": (210, 0, 10), "em_fill": (210, 10, 20), "em_line": (20, 0, 0), "glow": (150, 0, 0),
                    "grad": ((95, 95, 105), (8, 8, 10)), "em_grad": ((255, 70, 70), (110, 0, 0)), "gloss": True},
    "melt": {"fill": (190, 10, 18), "line": (15, 0, 0), "em_fill": (235, 230, 225), "em_line": (60, 0, 0), "glow": (120, 0, 0),
             "grad": ((235, 40, 40), (110, 0, 4)), "em_grad": ((255, 255, 255), (200, 190, 190)), "drip": True},
    "toxic": {"flat": True, "fill": (120, 230, 60), "line": (10, 40, 10), "em_fill": (220, 255, 60), "em_line": (20, 50, 0), "glow": None, "base": "impact", "em": "impact",
              "grad": ((190, 255, 90), (60, 170, 30)), "em_grad": ((240, 255, 120), (140, 210, 0)), "drip": True, "rough": True, "smoke": (40, 130, 20)},
    "deep": {"fill": (20, 40, 90), "line_k": 0.7, "line": (4, 12, 34), "em_fill": (120, 220, 255), "em_line": (4, 12, 34), "glow": None,
             "grad": ((120, 165, 225), (18, 40, 95)), "em_grad": ((220, 250, 255), (40, 150, 230)), "gloss": True},
}
FX_JA = {"default": "標準", "metal": "鈍い光沢の金属", "blood": "血の色で垂れる文字", "claw": "白文字に赤い爪痕", "grunge": "かすれた白＋赤", "gloss_claw": "光沢の黒文字＋赤縁＋爪痕", "gloss_black": "光沢の黒文字＋赤縁", "melt": "溶ける文字", "toxic": "毒・植物の緑", "deep": "海・空の青黒"}
_FX_KW = {"toxic": ["毒", "植物", "草木", "菌", "キノコ", "きのこ", "カビ", "樹海", "森", "薬", "寄生", "胞子", "ウイルス", "poison", "toxic", "plant", "forest", "venom", "fung", "virus"],
          "deep": ["海", "深海", "空", "雨", "水", "湖", "川", "船", "潜水", "鮫", "サメ", "飛行機", "宇宙", "雲", "sea", "ocean", "sky", "water", "lake", "ship", "shark", "flight", "space"]}

def pick_fx(mood_name: str, text: str, seed: str = "", recent: list[str] | None = None, hint: str | None = None) -> str:
    """文字の質感: 台本の指定 → 内容(毒・植物=緑 / 海・空=青黒) → ホラーは光沢黒+爪痕・溶ける文字などから直近と被らないもの。"""
    if hint in FX or hint == "default": return hint
    low = (text or "").lower()
    for k in ("toxic", "deep"):
        if any(w.lower() in low for w in _FX_KW[k]): return k
    if mood_name == "horror":
        pool = [v for v in ("claw", "blood", "grunge", "metal", "gloss_black", "default") if v not in (recent or [])[:2]] or ["claw"]
        return random.Random(f"fx:{seed}").choice(pool)
    return "default"

def _grad(size, box, top, bottom) -> Image.Image:
    import numpy as np
    W, H = size; y0, y1 = box[1], max(box[3], box[1] + 1); t = np.clip((np.arange(H) - y0) / (y1 - y0), 0, 1)[:, None, None]
    arr = (np.array(top) * (1 - t) + np.array(bottom) * t) * np.ones((1, W, 1)); return Image.fromarray(arr.astype("uint8"), "RGB")

def _grad_lines(size, spans, mask: Image.Image, top, bottom) -> Image.Image:
    """行ごとのグラデ(2行目以降も同じ明るさで始まる)。"""
    W, H = size; out = Image.new("RGB", (W, H), bottom)
    for t, b in (spans or [(0, H)]):
        t, b = int(max(t, 0)), int(min(b, H))
        if b <= t: continue
        band = mask.crop((0, t, W, b)).getbbox()
        if not band: continue
        g = _grad((W, H), (0, t + band[1], 0, t + band[3]), top, bottom); out.paste(g.crop((0, t, W, b)), (0, t))
    return out

def apply_fx(layer: Image.Image, mb: Image.Image, me: Image.Image, fx: str, mood: dict, spans=None, seed: str = "", size: float = 60, latin: bool = False) -> tuple[Image.Image, Image.Image | None]:
    """文字の中身に質感を流し込む(グラデ・光沢)。溶ける: 文字の下半分そのものを引き伸ばして垂らす。爪痕: 文字ごと裂き、裂け目の奥と背景に赤い傷。
    戻り値: (文字の層, 文字の下に敷く層 or None)"""
    f = FX[fx]; W, H = layer.size; out = layer.copy(); under = None
    if f.get("flat"): return _flat(layer, mb, me, fx, mood, spans, seed or fx, size, latin)
    if f.get("drip") and spans: return _melt(layer, mb, me, spans, mood, f, size, seed or fx), None
    for mask, key in ((mb, "grad"), (me, "em_grad")):
        bb = mask.getbbox()
        if not bb: continue
        fill = _grad_lines((W, H), spans, mask, *f[key]).convert("RGBA"); fill.putalpha(mask); out.alpha_composite(fill)
        if f.get("gloss"):                                                      # 光沢: 上側に白いハイライト(下に向かって消える)
            g = _grad((W, H), (0, bb[1], 0, bb[1] + (bb[3] - bb[1]) * 0.5), (255, 255, 255), (0, 0, 0)).convert("L").point(lambda v: int(v * 0.55))
            hl = Image.new("RGBA", (W, H), (255, 255, 255, 0)); hl.putalpha(Image.composite(g, Image.new("L", (W, H), 0), mask.filter(ImageFilter.MinFilter(5)))); out.alpha_composite(hl)
    if f.get("claw"):
        bb = me.getbbox() or mb.getbbox()
        if bb: out, under = _claw(out, bb, seed or fx)
    return out, under

def _flat(layer, mb, me, fx, mood, spans, seed, size, latin: bool = False) -> tuple[Image.Image, Image.Image]:
    """縁取りなしの質感(参考サムネの分析: docs/thumbnail-text-recipes.md)。順番:
    ①輪郭を筆のようにわずかに揺らす ②しずくを文字の形に足す ③塗り(ベタ/グラデ/金属) ④まだら・ひび割れ(穴は開けない)
    ⑤英語のセリフ体だけ細い黒縁 ⑥後ろにひび割れた色の煙 + 接地影 + 広い暗がり ⑦爪痕(文字の中だけ)"""
    f = FX[fx]; W, H = layer.size; ON, OFF = Image.new("L", (W, H), 255), Image.new("L", (W, H), 0); rnd = random.Random(seed)
    if f.get("bold"): mb, me = _dilate(mb, size * f["bold"]), _dilate(me, size * f["bold"])      # 参考の筆文字の重さに合わせて少し太らせる(字の中のすき間はつぶさない程度)
    if f.get("rough"): mb, me = roughen(mb, size, seed + "b"), roughen(me, size, seed + "e")
    fb, fe, dr = mb, me, OFF
    if f.get("drip") and spans:
        bd, ed = _drips(Image.composite(ON, mb, me), spans[-1], size, rnd, me); dr = Image.composite(ON, bd, ed)
        def join(m, d_):                                                        # 根元だけ少し丸く(文字の形はつぶさない)
            u = Image.composite(ON, m, d_); g = u.filter(ImageFilter.GaussianBlur(max(size * 0.01, 1))).point(lambda v: 255 if v > 110 else 0)
            root = Image.composite(OFF, _dilate(d_, size * 0.025), m.filter(ImageFilter.MinFilter(3)))
            return Image.composite(ON, u, Image.composite(g, OFF, root))
        fb, fe = join(mb, bd), join(me, ed)
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    tags = Image.composite(OFF, layer.getchannel("A"), _dilate(Image.composite(ON, mb, me), 4))      # 【】ラベルなど文字以外はそのまま残す
    keep = layer.copy(); keep.putalpha(tags); out.alpha_composite(keep)
    full = Image.composite(ON, fb, fe)
    if latin and f.get("latin_outline"):                                        # KILLER SMILE: 英語のセリフ体は細い黒縁(大文字の高さの約2%)
        e = Image.new("RGBA", (W, H), f["latin_outline"] + (255,)); e.putalpha(_dilate(full, max(size * 0.022, 1.5))); out.alpha_composite(e)
    sp = [*spans[:-1], (spans[-1][0], spans[-1][0] + (spans[-1][1] - spans[-1][0]) / 1.3)] if spans else None
    for m_, key in ((fb, "grad"), (fe, "em_grad")):
        if not m_.getbbox(): continue
        if f.get("metal"): g = metal(m_, size, spans, f[key], seed + key)
        else: g = _grad_lines((W, H), sp, Image.composite(OFF, m_, dr), *f[key]).convert("RGBA")
        g.putalpha(m_); out.alpha_composite(g)
    if f.get("mottle"): out.alpha_composite(mottle(full, size, f["mottle"], f.get("mottle_k", 0.45)))
    if f.get("crack"): out.alpha_composite(crack(full, size, seed, f["crack"]))
    under = Image.new("RGBA", (W, H), (0, 0, 0, 0)); a = out.getchannel("A")
    if f.get("smoke"): under.alpha_composite(smoke(a, size, seed, f["smoke"], f.get("smoke_k", 1.0)))
    sh = _shadows(a, size)
    if f.get("shadow_k"): sh.putalpha(sh.getchannel("A").point(lambda v: min(255, int(v * f["shadow_k"]))))
    under.alpha_composite(sh)
    if f.get("claw"):
        bb = me.getbbox() or mb.getbbox()
        if bb: out, cu = _claw(out, bb, seed); under.alpha_composite(cu)
    return out, under

def metal(mask: Image.Image, size: float, spans, colors, seed: str = "") -> Image.Image:
    """鈍い光沢の金属: 行ごとの金属の帯(暗→明→暗) + 面取り(左上から光) + ヘアライン(横の細かい筋) + くすみ・汚れ + 角の小さな照り。"""
    import numpy as np
    W, H = mask.size; top, bot = np.array(colors[0], float), np.array(colors[1], float); rng = np.random.default_rng(int(hashlib.md5(seed.encode()).hexdigest()[:8], 16))
    base = np.zeros((H, W, 3)); base[:] = bot
    for t, b in (spans or [(0, H)]):
        t, b = int(max(t, 0)), int(min(b, H)); bb = mask.crop((0, t, W, b)).getbbox()
        if not bb: continue
        y0, y1 = t + bb[1], t + bb[3]; u = np.clip((np.arange(t, b) - y0) / max(y1 - y0, 1), 0, 1)
        k = np.interp(u, [0, 0.18, 0.42, 0.5, 0.78, 1], [0.35, 0.95, 0.75, 0.45, 0.6, 0.25])       # 金属の映り込み(上が明るく、中ほどで一度暗くなる)
        base[t:b] = bot * 0.55 + (top * 1.25 - bot * 0.55) * k[:, None, None]
    m = np.asarray(mask, float) / 255; r = max(size * 0.022, 1.5)                # 面取りは縁だけ(面は平らな金属板)
    hgt = np.asarray(mask.filter(ImageFilter.GaussianBlur(r)), float) / 255                   # 面取り: なだらかな高さから光の当たり方を出す
    gy, gx = np.gradient(hgt); shade = np.clip(-(gx + gy) * r * 2.6, -1, 1)
    brush = np.asarray(Image.effect_noise((W // 24 + 1, H), 60).resize((W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(0.6)), float)      # ヘアライン(横に引き伸ばしたノイズ)
    brush = (brush - brush.mean()) / (brush.std() + 1e-6)
    blot = np.asarray(Image.effect_noise((W // 14 + 1, H // 14 + 1), 80).resize((W, H), Image.BICUBIC), float); blot = (blot - blot.mean()) / (blot.std() + 1e-6)
    col = base + shade[..., None] * 55 + brush[..., None] * 5 - np.clip(blot, 0, None)[..., None] * 9    # くすみ(まだらに暗く)
    spec = np.clip((shade - 0.62) * 4, 0, 1) * (rng.random((H, W)) > 0.2); col += spec[..., None] * 60      # 角の小さな照り
    col = col * 0.92 + np.array([18, 16, 14]) * 0.08                            # 少し黄ばんだ鈍さ(新品のピカピカにしない)
    return Image.fromarray(np.clip(col, 0, 255).astype(np.uint8), "RGB").convert("RGBA")

def integrate(canvas: Image.Image, layer: Image.Image, size: float, seed: str = "", rain: bool = True) -> Image.Image:
    """臨場感: 背景の光を文字に映す。①いちばん明るい光源の方向を背景から探し、その側の縁を光の色で照らす(リムライト)
    ②文字全体に背景の色を少しなじませる ③文字の手前に薄い雨・霧をかける(文字が場面の中にあるように)。"""
    import numpy as np
    W, H = layer.size; a = layer.getchannel("A"); bb = a.getbbox()
    if not bb: return layer
    bg = np.asarray(canvas.convert("RGB").resize((64, 36)), float); lum = bg.mean(axis=2)
    if lum.std() < 6: return layer                                              # 背景が無地なら何もしない
    thr = np.percentile(lum, 96); ys, xs = np.nonzero(lum >= thr); lx, ly = xs.mean() / 64 * W, ys.mean() / 36 * H
    lc = tuple(int(v) for v in np.clip(bg[lum >= thr].mean(axis=0) * 1.25 + 30, 0, 255))      # 光の色
    cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2; dx, dy = lx - cx, ly - cy; n = math.hypot(dx, dy) or 1; d = max(size * 0.025, 2)
    sh = Image.new("L", (W, H), 0); sh.paste(a, (int(-dx / n * d), int(-dy / n * d)))           # 光の側の縁だけ = 文字 − 光の反対へずらした文字
    rim = Image.composite(OFF_(W, H), a, sh).filter(ImageFilter.GaussianBlur(max(size * 0.006, 0.8))).point(lambda v: int(v * 0.85))
    out = layer.copy()
    avg = tuple(int(v) for v in bg.reshape(-1, 3).mean(axis=0)); tint = Image.new("RGBA", (W, H), avg + (0,)); tint.putalpha(a.point(lambda v: int(v * 0.04))); out.alpha_composite(tint)
    rl = Image.new("RGBA", (W, H), lc + (0,)); rl.putalpha(rim); out.alpha_composite(rl)
    if rain:                                                                    # 手前の雨(とても薄く、文字の上にだけ)
        rnd = random.Random(seed); rr = Image.new("L", (W, H), 0); dr_ = ImageDraw.Draw(rr)
        for _ in range(int((bb[2] - bb[0]) * (bb[3] - bb[1]) / (size * size) * 6)):
            x = rnd.uniform(bb[0], bb[2]); y = rnd.uniform(bb[1], bb[3]); L = size * rnd.uniform(0.2, 0.5)
            dr_.line([(x, y), (x - L * 0.12, y + L)], fill=rnd.randint(40, 90), width=1)
        rr = Image.composite(rr, OFF_(W, H), a); rw = Image.new("RGBA", (W, H), (220, 225, 235, 0)); rw.putalpha(rr); out.alpha_composite(rw)

    return out

def roughen(mask: Image.Image, size: float, seed: str = "") -> Image.Image:
    """筆で書いたような、わずかに不揃いな輪郭(参考: 存在しない駅・赤い部屋)。形は変えず縁だけを揺らす。"""
    W, H = mask.size; r = max(size * 0.007, 1.0)
    n = Image.effect_noise((W // 2 + 1, H // 2 + 1), 90).resize((W, H), Image.BICUBIC)
    b = mask.filter(ImageFilter.GaussianBlur(r))
    from PIL import ImageChops
    return ImageChops.add(b, n.point(lambda v: int((v - 128) * 0.16) + 128), scale=1.0, offset=-128).point(lambda v: 255 if v > 128 else 0)

def crack(mask: Image.Image, size: float, seed: str, color=(20, 14, 14), amount: float = 1.0) -> Image.Image:
    """使い古した印刷・ペンキのひび割れ(参考: KILLER・存在しない): 細いギザギザの線と小さな点。文字の中だけ。穴は開けない(読みやすさを保つ)。"""
    W, H = mask.size; rnd = random.Random(seed); bb = mask.getbbox(); out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if not bb: return out
    ln = Image.new("L", (W, H), 0); d = ImageDraw.Draw(ln); area = (bb[2] - bb[0]) * (bb[3] - bb[1]); n = int(area / (size * size) * 4 * amount)
    for _ in range(n):                                                          # ひび: 短い折れ線(枝分かれ)
        x, y = rnd.uniform(bb[0], bb[2]), rnd.uniform(bb[1], bb[3]); a = rnd.uniform(0, math.pi * 2); pts = [(x, y)]
        for _ in range(rnd.randint(2, 6)):
            a += rnd.uniform(-0.9, 0.9); L = size * rnd.uniform(0.02, 0.07); x, y = x + L * math.cos(a), y + L * math.sin(a); pts.append((x, y))
        d.line(pts, fill=rnd.randint(110, 220), width=max(1, int(size * rnd.uniform(0.004, 0.009))))
    for _ in range(int(n * 7)):                                                 # 点(汚れ・擦れ)
        x, y = rnd.uniform(bb[0], bb[2]), rnd.uniform(bb[1], bb[3]); r = size * rnd.uniform(0.003, 0.012); d.ellipse([x - r, y - r, x + r, y + r], fill=rnd.randint(120, 230))
    ln = Image.composite(ln, Image.new("L", (W, H), 0), mask.filter(ImageFilter.MinFilter(3)))
    out = Image.new("RGBA", (W, H), color + (0,)); out.putalpha(ln); return out

def mottle(mask: Image.Image, size: float, color=(70, 0, 0), amount: float = 0.45) -> Image.Image:
    """古びたペンキのまだら(参考: 赤い部屋): 暗い色の不規則な斑と細かい擦れ。文字の中だけ。"""
    W, H = mask.size
    big = Image.effect_noise((W // max(int(size * 0.06), 2) + 1, H // max(int(size * 0.06), 2) + 1), 90).resize((W, H), Image.BICUBIC)
    fine = Image.effect_noise((W // 2 + 1, H // 2 + 1), 100).resize((W, H), Image.BICUBIC)
    from PIL import ImageChops
    m = ImageChops.multiply(big.point(lambda v: max(0, min(255, (v - 120) * 3))), fine.point(lambda v: max(0, min(255, (v - 100) * 2))))
    m = Image.composite(m.point(lambda v: int(v * amount)), Image.new("L", (W, H), 0), mask)
    out = Image.new("RGBA", (W, H), color + (0,)); out.putalpha(m); return out

def smoke(alpha: Image.Image, size: float, seed: str, color=(170, 10, 14), strength: float = 1.0) -> Image.Image:
    """文字の後ろの赤い煙・血しぶき(参考: 人面犬・存在しない駅): なめらかな光ではなく、ひび割れたまだらの赤。文字のまわり(特に下側)に濃い。"""
    W, H = alpha.size; bb = alpha.getbbox(); out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if not bb: return out
    area = alpha.filter(ImageFilter.GaussianBlur(size * 0.32)).point(lambda v: min(255, int(v * 2.2)))
    cloud = Image.effect_noise((W // max(int(size * 0.25), 2) + 1, H // max(int(size * 0.25), 2) + 1), 80).resize((W, H), Image.BICUBIC)
    vein = Image.effect_noise((W // 3 + 1, H // 3 + 1), 110).resize((W, H), Image.BICUBIC).filter(ImageFilter.FIND_EDGES).point(lambda v: min(255, v * 3))
    from PIL import ImageChops
    m = ImageChops.multiply(cloud.point(lambda v: max(0, min(255, (v - 105) * 3))), area)
    m = ImageChops.multiply(m, ImageChops.add(vein, Image.new("L", (W, H), 150))).filter(ImageFilter.GaussianBlur(max(size * 0.012, 1)))  # ひび割れの筋で少しだけ割る
    m = m.point(lambda v: min(255, int(v * 1.1 * strength)))
    dark = Image.new("RGBA", (W, H), tuple(int(c * 0.45) for c in color) + (0,)); dark.putalpha(m.filter(ImageFilter.GaussianBlur(size * 0.04)).point(lambda v: int(v * 0.7))); out.alpha_composite(dark)
    c = Image.new("RGBA", (W, H), color + (0,)); c.putalpha(m); out.alpha_composite(c); return out

def _shadows(a: Image.Image, size: float) -> Image.Image:
    """縁取りの代わりに文字を浮かせる影: ①すぐ下のくっきりした接地影 ②広くぼんやりした暗がり(背景を少し沈めて読みやすく)。"""
    W, H = a.size; out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    amb = Image.new("RGBA", (W, H), (0, 0, 0, 0)); amb.putalpha(a.filter(ImageFilter.GaussianBlur(size * 0.22)).point(lambda v: int(min(255, v * 1.6) * 0.5))); out.alpha_composite(amb)
    c = Image.new("RGBA", (W, H), (0, 0, 0, 0)); c.putalpha(a.filter(ImageFilter.GaussianBlur(max(size * 0.018, 1))).point(lambda v: int(v * 0.8)))
    out.alpha_composite(c, (int(size * 0.012), int(size * 0.03))); return out

def grunge(layer: Image.Image, amount: float, seed: str = "") -> Image.Image:
    """かすれ: 細かい欠け + 濃淡のまだら(印刷・ペンキの古びた感じ)。読みやすさは保つ程度に。"""
    W, H = layer.size; fine = Image.effect_noise((W // 2 + 1, H // 2 + 1), 100).resize((W, H), Image.NEAREST)
    holes = fine.point(lambda v: 0 if v > 255 - 26 * amount else 255)
    blot = Image.effect_noise((W // 10 + 1, H // 10 + 1), 90).resize((W, H), Image.BICUBIC)
    blot_h = blot.point(lambda v: 0 if v > 255 - 22 * amount else 255).filter(ImageFilter.GaussianBlur(1))
    a = layer.getchannel("A")
    if amount >= 0.1: a = Image.composite(a, Image.new("L", (W, H), 0), blot_h)        # 細かい点の穴は開けない(読みにくくなるので)。まだらな欠けと濃淡だけ
    out = layer.copy(); out.putalpha(a)
    shade = blot.point(lambda v: int(255 - (v / 255) * 90 * amount))            # 濃淡
    from PIL import ImageChops
    rgb = Image.merge("RGB", [ImageChops.multiply(ch, shade) for ch in out.convert("RGB").split()]).convert("RGBA"); rgb.putalpha(a); return rgb

def _dilate(m: Image.Image, r: float) -> Image.Image:
    """丸く太らせる(ぼかし→しきい値)。大きな半径でも速い。"""
    if r < 1: return m
    return m.filter(ImageFilter.GaussianBlur(r * 0.55)).point(lambda v: 255 if v > 18 else int(v * 14))

def _drips(mask: Image.Image, span, size: float, rnd: random.Random, em: Image.Image | None = None) -> tuple[Image.Image, Image.Image]:
    """文字の下端(最後の行)から、太さ・長さ・間隔が不規則なしずくの形を作る。根元は文字の線の太さ、先は丸く膨らむ。"""
    import numpy as np
    a = np.asarray(mask) > 128; H, W = a.shape; t, b = int(max(span[0], 0)), int(min(span[1], H)); out = Image.new("L", (W, H), 0); oe = Image.new("L", (W, H), 0)
    ea = (np.asarray(em) > 128) if em is not None else np.zeros_like(a)
    cols = np.nonzero(a[t:b].any(axis=0))[0]
    if not len(cols): return out, oe
    x, last = int(cols.min()), -10 ** 6
    while x <= cols.max():
        colv = a[t:b, x]; ends = np.nonzero(colv[:-1] & ~colv[1:])[0]            # この列の「線の下端」すべて(参考: 部・屋の中の横線からも垂れる)
        col = np.nonzero(colv)[0]
        if len(ends) > 1 and x - last > size * 0.09 and rnd.random() < 0.12:     # 内側の横線の下端: 短めに
            yb = t + int(rnd.choice(list(ends[:-1]))); row = np.nonzero(a[max(yb - 3, 0)])[0]; near = row[np.abs(row - x) < size * 0.1]
            if len(near) >= 3:
                d = ImageDraw.Draw(oe if ea[max(yb - 3, 0), x] else out); w = float(min(max((near.max() - near.min()) * 0.35, size * 0.022), size * 0.045)); cx = (near.max() + near.min()) / 2
                ln = size * rnd.uniform(0.08, 0.3); L_, R_ = [], []
                for i in range(25):
                    t_ = i / 24; ww = w * (1 - 0.62 * t_ ** 0.7) / 2; yy_ = yb - w * 0.5 + (ln + w * 0.5) * t_; L_.append((cx - ww, yy_)); R_.append((cx + ww, yy_))
                d.polygon(L_ + R_[::-1], fill=255); r = w * 0.34; d.ellipse([cx - r, yb + ln - r, cx + r, yb + ln + r * 1.3], fill=255); last = x
        if len(col) and x - last > size * 0.09 and rnd.random() < 0.55:
            yb = t + int(col.max()); row = np.nonzero(a[max(yb - 3, 0)])[0]; near = row[np.abs(row - x) < size * 0.12]
            if len(near) >= 3:
                d = ImageDraw.Draw(oe if ea[max(yb - 3, 0), x] else out)          # 強調語から垂れるしずくは強調語の色
                w = float(min(max((near.max() - near.min()) * 0.55, size * 0.035), size * 0.08)); cx = (near.max() + near.min()) / 2 + rnd.uniform(-w * 0.3, w * 0.3)
                ln = size * (rnd.uniform(0.5, 0.85) if rnd.random() < 0.2 else rnd.uniform(0.1, 0.42))       # 多くは短め、ときどき長く
                L_, R_ = [], []
                for i in range(25):                                             # 根元は太く、先へ細く(先端は小さな玉)
                    t_ = i / 24; ww = w * (1 - 0.62 * t_ ** 0.7) / 2; yy_ = yb - w * 0.5 + (ln + w * 0.5) * t_
                    L_.append((cx - ww, yy_)); R_.append((cx + ww, yy_))
                d.polygon(L_ + R_[::-1], fill=255); r = w * 0.42; d.ellipse([cx - r, yb + ln - r * 1.2, cx + r, yb + ln + r * 1.1], fill=255)   # 先は涙形
                last = x
        x += max(int(size * 0.05), 2)
    return out, oe

def _melt(layer: Image.Image, mb: Image.Image, me: Image.Image, spans, mood: dict, f: dict, size: float, seed: str) -> Image.Image:
    """溶ける文字: 文字の形(塗りの形)にしずくを足してから、縁取り・塗りを描き直す → しずくも文字と同じ縁取り・色・光沢で一体になる。
    垂れるのは最後の行だけ(上の行は読みやすさ優先)。"""
    rnd = random.Random(seed); W, H = layer.size; out = layer.copy()
    allm = Image.composite(Image.new("L", (W, H), 255), mb, me)
    base_dr, em_dr = _drips(allm, spans[-1], size, rnd, me); dr = Image.composite(Image.new("L", (W, H), 255), base_dr, em_dr)
    ON, OFF = Image.new("L", (W, H), 255), Image.new("L", (W, H), 0)
    def join(m, d_):                                                            # 文字としずくの境目だけをなめらかに(文字の他の部分はくっきりのまま)
        u = Image.composite(ON, m, d_); g = u.filter(ImageFilter.GaussianBlur(max(size * 0.025, 1.5))).point(lambda v: 255 if v > 105 else 0)
        near = _dilate(d_, size * 0.06); return Image.composite(ON, u, Image.composite(g, OFF, near))
    fb, fe = join(mb, base_dr), join(me, em_dr); full = Image.composite(ON, fb, fe)
    sw = max(size / 10 * f.get("line_k", 1.0), 3); ow = sw * 1.9; dep = max(size * 0.06, 3)
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); o = _dilate(full, ow)
    for k in range(int(dep), 0, -2): sh.paste(Image.new("RGBA", (W, H), (0, 0, 0, 200)), (int(k * 0.6), k), o)        # 立体の影
    out.alpha_composite(sh); blk = Image.new("RGBA", (W, H), (10, 10, 14, 255)); blk.putalpha(o); out.alpha_composite(blk)
    for m_, key, lk in ((fb, "grad", "line"), (fe, "em_grad", "em_line")):
        if not m_.getbbox(): continue
        ln = Image.new("RGBA", (W, H), mood[lk] + (255,)); ln.putalpha(_dilate(m_, sw)); out.alpha_composite(ln)
    for m_, key in ((fb, "grad"), (fe, "em_grad")):
        bb = m_.getbbox()
        if not bb: continue
        sp = [*spans[:-1], (spans[-1][0], spans[-1][0] + (spans[-1][1] - spans[-1][0]) / 1.3)]       # しずくは最後の行の下の色のまま
        fill = _grad_lines((W, H), sp, Image.composite(OFF, m_, dr), *f[key]); fill.paste(_grad_lines((W, H), sp, Image.composite(OFF, m_, dr), *f[key]).crop((0, 0, W, H)))
        fill = fill.convert("RGBA"); fill.putalpha(m_); out.alpha_composite(fill)
        hl = Image.new("RGBA", (W, H), (255, 255, 255, 0))                       # しずくにもツヤ(左上に細いハイライト)
        hl.putalpha(Image.composite(m_.filter(ImageFilter.MinFilter(5)).point(lambda v: 70 if v > 0 else 0), Image.new("L", (W, H), 0), dr)); out.alpha_composite(hl, (-max(int(size * 0.012), 1), 0))
    return out

def _gash(W: int, H: int, p0, p1, wmax: float, bend: float, ss: int = 3) -> Image.Image:
    """先が細く中央が太い、少し弧を描く裂け目の形(なめらかにするため大きく描いて縮める)。"""
    m = Image.new("L", (W * ss, H * ss), 0); d = ImageDraw.Draw(m); n = 48
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]; ln = math.hypot(dx, dy) or 1; nx, ny = -dy / ln, dx / ln; L, R = [], []
    for i in range(n + 1):
        t = i / n; bx = p0[0] + dx * t + nx * bend * math.sin(math.pi * t); by = p0[1] + dy * t + ny * bend * math.sin(math.pi * t)
        w = wmax * (math.sin(math.pi * min(max(t * 1.05 - 0.02, 0), 1)) ** 0.8)
        L.append(((bx + nx * w) * ss, (by + ny * w) * ss)); R.append(((bx - nx * w * 0.55) * ss, (by - ny * w * 0.55) * ss))
    d.polygon(L + R[::-1], fill=255); return m.resize((W, H), Image.LANCZOS)

def _rip(W: int, H: int, p0, p1, wmax: float, bend: float, rnd: random.Random, ss: int = 3) -> Image.Image:
    """裂け目の形: 両端が鋭く尖り、中央が太い。縁はギザギザに裂けている(片側は大きめの欠け、反対側は細かい)。"""
    m = Image.new("L", (W * ss, H * ss), 0); d = ImageDraw.Draw(m); n = 90
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]; ln = math.hypot(dx, dy) or 1; nx, ny = -dy / ln, dx / ln; L, R = [], []
    jl = [0.0] * (n + 1); jr = [0.0] * (n + 1); k = 0
    while k <= n:                                                               # のこぎり状の欠け(間隔・大きさは不規則)
        span = rnd.randint(3, 7); amp = rnd.uniform(0.15, 0.55)
        for q in range(span):
            if k + q <= n: jl[k + q] = amp * (q / span)
        k += span
    for k in range(n + 1): jr[k] = rnd.uniform(0, 0.18)
    for i in range(n + 1):
        t = i / n; w = wmax * math.sin(math.pi * t) ** 0.9; bx = p0[0] + dx * t + nx * bend * math.sin(math.pi * t); by = p0[1] + dy * t + ny * bend * math.sin(math.pi * t)
        L.append(((bx + nx * w * (0.55 + jl[i])) * ss, (by + ny * w * (0.55 + jl[i])) * ss)); R.append(((bx - nx * w * (0.45 + jr[i])) * ss, (by - ny * w * (0.45 + jr[i])) * ss))
    d.polygon(L + R[::-1], fill=255); return m.resize((W, H), Image.LANCZOS)

def _claw(layer: Image.Image, bb, seed: str) -> tuple[Image.Image, Image.Image]:
    """獣の爪痕(参考: 人面犬): 強調語の最後の1文字を、上から下まで斜めの3本の裂け目が通る。
    裂け目は両端が鋭く尖り、縁はギザギザ。中はベタの赤、縁に細い黒線。文字の輪郭の内側だけに描く。"""
    W, H = layer.size; rnd = random.Random(seed); hgt = bb[3] - bb[1]
    if bb[2] - bb[0] > hgt * 1.3: bb = (bb[2] - int(hgt * 1.05), bb[1], bb[2], bb[3])     # 強調語が長い時は最後の1文字だけ(参考: 人面「犬」)
    cx, cy = (bb[0] + bb[2]) / 2 + hgt * 0.04, (bb[1] + bb[3]) / 2
    a = layer.getchannel("A"); inside = a.point(lambda v: 255 if v > 128 else 0)
    box = Image.new("L", (W, H), 0); ImageDraw.Draw(box).rectangle([bb[0] - hgt * 0.05, bb[1] - hgt * 0.05, bb[2] + hgt * 0.05, bb[3] + hgt * 0.05], fill=255)
    inside = Image.composite(inside, Image.new("L", (W, H), 0), box)
    ang = math.radians(rnd.uniform(60, 66)); ux, uy = math.cos(ang), math.sin(ang); px, py = -uy, ux
    cut = Image.new("L", (W, H), 0); gap = hgt * 0.2
    for k, (lk, wk) in zip((-1, 0, 1), ((0.8, 0.8), (1.0, 1.0), (0.72, 0.75))):
        l = hgt * 1.45 * lk; ox, oy = cx + px * gap * k + ux * hgt * rnd.uniform(-0.06, 0.06), cy + py * gap * k + uy * hgt * rnd.uniform(-0.06, 0.06)
        p0 = (ox - ux * l / 2, oy - uy * l / 2); p1 = (ox + ux * l / 2, oy + uy * l / 2)
        g = _rip(W, H, p0, p1, hgt * 0.1 * wk, hgt * rnd.uniform(0.02, 0.05), rnd); cut = Image.composite(Image.new("L", (W, H), 255), cut, g)
    edge = Image.composite(_dilate(cut, max(hgt * 0.012, 1.5)), Image.new("L", (W, H), 0), inside)     # 縁の細い黒線(文字の中だけ)
    fill = Image.composite(cut, Image.new("L", (W, H), 0), inside)
    out = layer.copy(); e = Image.new("RGBA", (W, H), (12, 6, 6, 255)); e.putalpha(edge); out.alpha_composite(e)
    r = _grad((W, H), bb, (205, 22, 24), (160, 10, 14)).convert("RGBA"); r.putalpha(fill); out.alpha_composite(r)
    return out, Image.new("RGBA", (W, H), (0, 0, 0, 0))

def distress(layer: Image.Image, amount: float = 0.22, seed: int = 7) -> Image.Image:
    """文字をかすれさせる(ホラーの定番)。細かい斑点状に透明にする。"""
    W, H = layer.size
    n = Image.effect_noise((W // 3 + 1, H // 3 + 1), 90).resize((W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(1))
    cut = int(255 - 255 * amount * 0.9); m = n.point(lambda v: 0 if v > cut else 255)
    a = layer.getchannel("A"); layer = layer.copy(); layer.putalpha(Image.composite(a, Image.new("L", (W, H), 0), m)); return layer

def draw_sub(canvas: Image.Image, sub: str, mood_name: str, box: tuple[int, int, int, int], style: str = "lines", fx: str = "default") -> tuple[int, int, int, int] | None:
    """サブ見出し(例: ―― きさらぎ駅 ――): 中央に文字、左右に色の線。"""
    from .subtitles import is_latin
    sub = (sub or "").strip()
    if not sub: return None
    mood = {**MOODS.get(mood_name, MOODS["info"]), **{k: v for k, v in (FX.get(fx) or {}).items() if k in ("em_fill", "glow")}}; x0, y0, x1, y1 = box; bw, bh = x1 - x0, y1 - y0; lat = is_latin(sub)
    if lat: sub = sub.upper()
    kind = "latin" if lat else ("tokumin" if mood_name in ("horror", "emotional") else mood["base"]); d = ImageDraw.Draw(layer := Image.new("RGBA", canvas.size, (0, 0, 0, 0)))
    size = int(bh * 0.86)
    while size > 18 and d.textlength(sub, font=font(kind, size)) > bw * 0.74: size -= 2
    f = font(kind, size); tw = d.textlength(sub, font=f); cx = (x0 + x1) / 2; cy = (y0 + y1) / 2; sw = max(size // 9, 3)
    col = mood["em_fill"]; gap = size * 0.4; lw = max(size // 9, 4)
    if style == "label":                                                        # 色の帯に白文字(ラベル風)
        pad = size * 0.45; d.rectangle([cx - tw / 2 - pad, cy - size * 0.62, cx + tw / 2 + pad, cy + size * 0.62], fill=col + (240,), outline=(10, 10, 14, 255), width=max(size // 14, 3))
    elif mood_name == "horror" or (FX.get(fx) or {}).get("flat"):              # 参考(きさらぎ駅・口裂け女): 文字の左右に、外へ向かって細く消えていく赤い線(光る)
        W_, H_ = canvas.size; lm = Image.new("L", (W_, H_), 0); dl = ImageDraw.Draw(lm); th = max(size * 0.11, 3); span = max(bw * 0.5 - tw / 2 - gap, size)
        for side in (-1, 1):
            xa = cx + side * (tw / 2 + gap); xb = xa + side * span; n = 40
            for i in range(n):                                                  # 内側が太く明るく、外へ細く薄く
                t0, t1 = i / n, (i + 1) / n; w_ = th * (1 - t0 * 0.75); v = int(255 * (1 - t0) ** 1.4)
                dl.rectangle([min(xa + (xb - xa) * t0, xa + (xb - xa) * t1), cy - w_ / 2, max(xa + (xb - xa) * t0, xa + (xb - xa) * t1), cy + w_ / 2], fill=v)
        gl = Image.new("RGBA", (W_, H_), col + (0,)); gl.putalpha(lm.filter(ImageFilter.GaussianBlur(th * 1.2)).point(lambda v: int(v * 0.8))); canvas.alpha_composite(gl)
        ln = Image.new("RGBA", (W_, H_), col + (0,)); ln.putalpha(lm); layer.alpha_composite(ln)
    else:
        for a, b in ((x0, cx - tw / 2 - gap), (cx + tw / 2 + gap, x1)):
            if b - a > size * 0.5: d.line([(a, cy), (b, cy)], fill=col + (255,), width=lw)
    hor = mood_name == "horror" or (FX.get(fx) or {}).get("flat")
    tl = Image.new("RGBA", canvas.size, (0, 0, 0, 0)); ImageDraw.Draw(tl).text((cx, cy), sub, font=f, anchor="mm", fill=(255, 255, 255, 255),
                                                                              stroke_width=max(int(size * 0.018), 1) if hor else 0, stroke_fill=(255, 255, 255, 255))   # 参考の副題は太め
    if hor:                                                                     # 白い文字のまわりに赤い光(参考: きさらぎ駅・口裂け女)
        g = Image.new("RGBA", canvas.size, col + (0,)); g.putalpha(tl.getchannel("A").filter(ImageFilter.GaussianBlur(size * 0.16)).point(lambda v: min(255, int(v * 2.4)))); canvas.alpha_composite(g)
        g2 = Image.new("RGBA", canvas.size, col + (0,)); g2.putalpha(tl.getchannel("A").filter(ImageFilter.GaussianBlur(size * 0.45)).point(lambda v: min(255, int(v * 1.4)))); canvas.alpha_composite(g2)
    canvas.alpha_composite(_shadows(tl.getchannel("A"), size)); layer.alpha_composite(tl)
    canvas.alpha_composite(layer); return layer.getchannel("A").getbbox()

# ------------------------------------------------------------------ 背景・キャラ
def _cover(im: Image.Image, size) -> Image.Image:
    r = max(size[0] / im.width, size[1] / im.height); im = im.resize((int(im.width * r) + 1, int(im.height * r) + 1), Image.LANCZOS)
    x, y = (im.width - size[0]) // 2, (im.height - size[1]) // 2; return im.crop((x, y, x + size[0], y + size[1]))

def grade(bg: Image.Image, mood_name: str, seed: str = "") -> Image.Image:
    """ムードに合わせた色調。"""
    im = bg.convert("RGB"); W, H = im.size; rnd = random.Random(seed)
    if mood_name == "horror":
        im = ImageEnhance.Color(im).enhance(0.35); im = ImageEnhance.Brightness(im).enhance(0.55); im = ImageEnhance.Contrast(im).enhance(1.35)
        red = Image.new("RGB", (W, H), (120, 0, 0)); im = Image.blend(im, red, 0.18)
        noise = Image.effect_noise((W // 2, H // 2), 40).resize((W, H)).convert("RGB"); im = Image.blend(im, noise, 0.07)
    elif mood_name in ("funny", "thread"):
        im = ImageEnhance.Color(im).enhance(1.35); im = ImageEnhance.Brightness(im).enhance(0.9)
        rays = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(rays); cx, cy = W * 0.72, H * 0.5
        for i in range(24):                                                     # 集中線(放射状の光)
            a0 = i * 2 * math.pi / 24 + rnd.random() * 0.05; a1 = a0 + math.pi / 48; R = max(W, H) * 1.2
            d.polygon([(cx, cy), (cx + R * math.cos(a0), cy + R * math.sin(a0)), (cx + R * math.cos(a1), cy + R * math.sin(a1))], fill=(255, 235, 120, 46))
        im = Image.alpha_composite(im.convert("RGBA"), rays).convert("RGB")
    elif mood_name == "emotional":
        im = im.filter(ImageFilter.GaussianBlur(2)); im = Image.blend(im, Image.new("RGB", (W, H), (255, 190, 170)), 0.15)
    else: im = ImageEnhance.Brightness(im).enhance(0.8); im = ImageEnhance.Contrast(im).enhance(1.1)
    vig = Image.new("L", (W, H), 0); ImageDraw.Draw(vig).ellipse([-W * 0.25, -H * 0.25, W * 1.25, H * 1.25], fill=255)       # 周辺減光
    vig = vig.filter(ImageFilter.GaussianBlur(max(W, H) * 0.08)); dark = Image.new("RGB", (W, H), (0, 0, 0) if mood_name != "horror" else (25, 0, 0))
    return Image.composite(im, dark, vig.point(lambda v: int(90 + v * 0.65)))

def light_grade(im: Image.Image, land: bool = True) -> Image.Image:
    """AIイラスト用の軽い補正: 彩度・コントラストを少し上げ、文字が乗る側(横長は左、縦長は上)だけ少し暗くする。"""
    im = ImageEnhance.Contrast(ImageEnhance.Color(im).enhance(1.08)).enhance(1.05); W, H = im.size
    g = Image.linear_gradient("L").rotate(90 if land else 180).resize((W, H)) if land else Image.linear_gradient("L").resize((W, H))
    shade = g.point(lambda v: int(max(0, 255 - v * 1.6) * 0.35)) if land else g.point(lambda v: int(max(0, 255 - v * 1.8) * 0.35))
    return Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), im, shade)

def sticker(char: Image.Image, outline: int = 10) -> Image.Image:
    """キャラをステッカー風に: 白フチ + 黒い細フチ + 影。"""
    a = char.getchannel("A"); pad = outline * 3; W, H = char.width + pad * 2, char.height + pad * 2
    base = Image.new("RGBA", (W, H), (0, 0, 0, 0)); A = Image.new("L", (W, H), 0); A.paste(a, (pad, pad))
    white = A.filter(ImageFilter.MaxFilter(outline * 2 + 1)); black = white.filter(ImageFilter.MaxFilter(5))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); sh.putalpha(black.filter(ImageFilter.GaussianBlur(outline)).point(lambda v: int(v * 0.6)))
    base.alpha_composite(sh, (outline // 2, outline)); bl = Image.new("RGBA", (W, H), (15, 15, 20, 255)); bl.putalpha(black); base.alpha_composite(bl)
    wh = Image.new("RGBA", (W, H), (255, 255, 255, 255)); wh.putalpha(white); base.alpha_composite(wh); base.alpha_composite(char, (pad, pad))
    return base

BACK = {   # ムードごとの背景の色(中心の明るい色, 外側の色, 模様の色)
    "funny": ((255, 214, 40), (255, 96, 20), (255, 245, 170)), "thread": ((255, 226, 60), (232, 60, 40), (255, 250, 190)),
    "info": ((40, 170, 255), (20, 40, 140), (140, 220, 255)), "emotional": ((255, 170, 200), (120, 60, 170), (255, 220, 235)),
    "horror": ((120, 10, 14), (6, 0, 2), (200, 20, 30))}

def backdrop(size, mood_name: str, seed: str = "", focus=(0.72, 0.5)) -> Image.Image:
    """無地にしない背景: 中心から放射状の光(サンバースト)+集中線+網点(ハーフトーン)+周辺減光。ホラーは赤い霧とひっかき傷。"""
    W, H = size; c0, c1, pc = BACK.get(mood_name, BACK["info"]); rnd = random.Random(seed or "bg"); fx, fy = W * focus[0], H * focus[1]
    yy, xx = __import__("numpy").mgrid[0:H, 0:W]; np = __import__("numpy")
    r = np.sqrt(((xx - fx) / W) ** 2 + ((yy - fy) / H) ** 2) / 0.75; r = np.clip(r, 0, 1)[..., None]
    base = (np.array(c0) * (1 - r) + np.array(c1) * r).astype(np.uint8); img = Image.fromarray(base, "RGB").convert("RGBA")
    d = ImageDraw.Draw(ov := Image.new("RGBA", (W, H), (0, 0, 0, 0))); R = max(W, H) * 1.5
    if mood_name != "horror":
        n = 18; off = rnd.random()
        for k in range(n):                                                     # サンバースト(交互の帯)
            a0 = (k + off) * 2 * math.pi / n; a1 = a0 + math.pi / n
            d.polygon([(fx, fy), (fx + R * math.cos(a0), fy + R * math.sin(a0)), (fx + R * math.cos(a1), fy + R * math.sin(a1))], fill=pc + (60,))
        img.alpha_composite(ov)
        dots = Image.new("RGBA", (W, H), (0, 0, 0, 0)); dd = ImageDraw.Draw(dots); step = max(W, H) // 48
        for y in range(0, H, step):                                            # 網点: 左下ほど大きい(漫画っぽい)
            for x in range(0, W, step):
                k = max(0.0, 1 - (x / W) * 0.9 - (1 - y / H) * 0.9)
                if k > 0.05: rr = step * 0.45 * k; dd.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(255, 255, 255, 70))
        img.alpha_composite(dots)
        sp = Image.new("RGBA", (W, H), (0, 0, 0, 0)); sd = ImageDraw.Draw(sp)
        for _ in range(70):                                                    # 集中線(外側だけ)
            a = rnd.random() * 2 * math.pi; r0 = max(W, H) * rnd.uniform(0.42, 0.6)
            sd.line([(fx + r0 * math.cos(a), fy + r0 * math.sin(a)), (fx + R * math.cos(a), fy + R * math.sin(a))], fill=(255, 255, 255, 90), width=max(2, W // 400))
        img.alpha_composite(sp)
    else:
        fog = Image.effect_noise((W // 8 + 1, H // 8 + 1), 80).resize((W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(W // 60))
        red = Image.new("RGBA", (W, H), pc + (0,)); red.putalpha(fog.point(lambda v: max(0, v - 110))); img.alpha_composite(red)
        for _ in range(9):                                                     # ひっかき傷
            x = rnd.uniform(0, W); d.line([(x, rnd.uniform(0, H * 0.3)), (x + rnd.uniform(-W * 0.05, W * 0.05), rnd.uniform(H * 0.6, H))], fill=(0, 0, 0, 120), width=max(2, W // 300))
        img.alpha_composite(ov)
    vig = Image.new("L", (W, H), 0); ImageDraw.Draw(vig).ellipse([-W * 0.2, -H * 0.2, W * 1.2, H * 1.2], fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(max(W, H) * 0.07))
    return Image.composite(img.convert("RGB"), Image.new("RGB", (W, H), tuple(v // 4 for v in c1)), vig.point(lambda v: int(70 + v * 0.73)))

def _fit_char(st: Image.Image, max_w: int, max_h: int, bust: bool) -> Image.Image:
    """キャラを枠に収める(見切れ防止)。全身の縦長キャラは顔が大きく見えるよう胸から上で切る(下だけを切るので頭や手は欠けない)。"""
    bb = st.getbbox() or (0, 0, st.width, st.height); st = st.crop(bb)
    if bust and st.height > st.width * 1.35: st = st.crop((0, 0, st.width, int(max(st.width * 1.35, st.height * 0.62))))
    k = min(max_w / st.width, max_h / st.height); return st.resize((max(int(st.width * k), 1), max(int(st.height * k), 1)), Image.LANCZOS)

def _bang(img: Image.Image, x: int, y: int, size: int, mood_name: str):
    """キャラの頭の横に漫画の「!?」。"""
    if mood_name in ("emotional",): return
    f = font("pop" if mood_name != "horror" else "mincho", size); d = ImageDraw.Draw(img); t = "!?" if mood_name != "info" else "!"
    col = (255, 40, 40) if mood_name != "info" else (255, 220, 40)
    d.text((x, y), t, font=f, fill=col + (255,), stroke_width=max(size // 9, 4), stroke_fill=(255, 255, 255, 255), anchor="mm")

def compose(size: tuple[int, int], title: str, mood_name: str, bg: Image.Image | None = None, char=None, emphasis: str | None = None,
            palette: list[str] | None = None, seed: str = "", art: bool = False, art_chars: bool = False, sub: str | None = None, variant: str = "classic", fx: str = "default", censor: list[str] | None = None, warp: str | None = None) -> Image.Image:
    """サムネ/タイトル画面を1枚に。横長: 左に文字・右にキャラ。縦長: 上に文字・下にキャラ。
    char: 1枚か、2キャラなら[メイン, サブ]。bg: art=True(AIイラストなど)はそのまま主役に、それ以外(動画の1コマ)は模様の背景に薄く混ぜるだけ。"""
    W, H = size; land = W >= H; chars = [c for c in (char if isinstance(char, (list, tuple)) else [char]) if c is not None][:2]
    variant = variant if variant in VARIANTS else "classic"
    if variant == "flip" and not land and chars: variant = "box"                 # 縦長で登録キャラを上に置くと宙に浮くので、反転はAIイラストの時だけ
    flip = variant == "flip"
    focus = ((0.26 if flip else 0.74), 0.55) if land else (0.5, 0.3 if flip else 0.74)
    deco = backdrop((W, H), mood_name, seed, focus)
    if bg is not None and art: img = light_grade(_cover(bg.convert("RGB"), (W, H)), land)     # AIイラストは作り込まれているので、文字側を少し落とすだけ(参考は鮮やか)
    elif bg is not None: img = Image.blend(deco, grade(_cover(bg.convert("RGB"), (W, H)), mood_name, seed), 0.28)
    else: img = deco
    img = img.convert("RGBA"); m = int(min(W, H) * 0.03)
    if chars:
        sts = [sticker(c, max(int(H * 0.012), 6)) for c in chars]
        if land: area = (m, int(H * 0.04), int(W * 0.5), H) if flip else (int(W * 0.5), int(H * 0.04), W - m, H)
        else: area = (m, int(H * 0.04), W - m, int(H * 0.62)) if flip else (m, int(H * 0.36), W - m, H)      # 縦長: 文字のすぐ下からキャラ(間を空けない)
        aw, ah = area[2] - area[0], area[3] - area[1]; H0 = H; H = area[3] if (flip and not land) else H        # 縦長の反転: キャラは上半分(下端を文字の上に)
        if len(sts) == 1:
            st = _fit_char(sts[0], int(aw * 0.95), ah, bust=True); x = (area[0] + area[2] - st.width) // 2
            x = max(m, min(x, W - st.width - m)); img.alpha_composite(st, (x, H - st.height)); heads = [(x + st.width // 2, H - st.height)]
            rects = [(x, H - st.height, x + st.width, H)]
        else:                                                                    # 2キャラ: 左右に並べて少し重ねる(メインを手前・大きく)
            a = _fit_char(sts[0], int(aw * 0.6), ah, bust=True); b = _fit_char(sts[1], int(aw * 0.52), int(ah * 0.88), bust=True)
            bx = area[2] - b.width; ax = area[0]
            bx, ax = max(m, bx), max(m, ax); img.alpha_composite(b, (bx, H - b.height)); img.alpha_composite(a, (ax, H - a.height))
            rects = [(ax, H - a.height, ax + a.width, H), (bx, H - b.height, bx + b.width, H)]
            heads = [(ax + a.width // 2, H - a.height), (bx + b.width // 2, H - b.height)]
        H = H0; hx, hy = heads[0]; _bang(img, int(min(max(hx + W * 0.14, m * 4), W - m * 4)), int(max(hy + H * 0.06, H * 0.08)), int(min(W, H) * 0.13), mood_name)
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); sd = ImageDraw.Draw(sh)     # 文字側を少し暗く(読みやすく)
    if land:
        for x in range(int(W * 0.6)): xx = W - 1 - x if flip else x; sd.line([(xx, 0), (xx, H)], fill=(0, 0, 0, int(130 * (1 - x / (W * 0.6)) ** 1.4)))
    else:
        for y in range(int(H * 0.5)): yy = H - 1 - y if flip else y; sd.line([(0, yy), (W, yy)], fill=(0, 0, 0, int(130 * (1 - y / (H * 0.5)) ** 1.4)))
    img.alpha_composite(sh)
    narrow = chars or art_chars
    if land: box = (int(W * (0.42 if narrow else 0.06)), int(H * 0.07), int(W * 0.975), int(H * 0.9)) if flip else (int(W * 0.025), int(H * 0.07), int(W * (0.565 if narrow else 0.94)), int(H * 0.9))
    else: box = (int(W * 0.04), int(H * 0.64), int(W * 0.96), int(H * 0.96)) if flip else (int(W * 0.04), int(H * 0.04), int(W * 0.96), int(H * 0.34))
    plain = float(__import__("numpy").asarray(img.convert("L").resize((64, 64))).std())         # 背景(キャラ込み・文字前)の変化の大きさ
    sub_h = int((box[3] - box[1]) * (0.2 if land else 0.22)) if (sub or "").strip() else 0
    tbox = (box[0], box[1], box[2], box[3] - sub_h)
    if warp is None: warp = "bulge" if variant == "giant" or (mood_name in ("funny", "thread") and random.Random(f"warp:{seed}").random() < 0.4) else "none"
    if variant in ("band", "box"):                                              # 文字を別の層に組んで、後ろに帯/箱を敷く
        tl = draw_title(Image.new("RGBA", (W, H), (0, 0, 0, 0)), title, mood_name, tbox, emphasis, align="left" if land else "center", max_lines=3 if land else 4, fx=fx, censor=censor, valign="top" if land else "center", warp=warp)
        tb = tl.info.get("title_bbox"); out = img
        if tb:
            mood = MOODS.get(mood_name, MOODS["info"]); pad = int(min(W, H) * 0.035); bk = Image.new("RGBA", (W, H), (0, 0, 0, 0)); bd = ImageDraw.Draw(bk)
            if variant == "band":                                               # 斜めの色帯(勢い)
                sk = (tb[3] - tb[1]) * 0.12
                bd.polygon([(tb[0] - pad * 2, tb[1] - pad + sk), (tb[2] + pad * 2, tb[1] - pad - sk), (tb[2] + pad * 2, tb[3] + pad - sk), (tb[0] - pad * 2, tb[3] + pad + sk)],
                           fill=(mood["tag"] if mood_name != "horror" else (110, 0, 8)) + (225,))
            else:                                                               # 黒い箱 + 色の枠(落ち着いた・ニュース風)
                bd.rounded_rectangle([tb[0] - pad, tb[1] - pad, tb[2] + pad, tb[3] + pad], radius=pad, fill=(8, 8, 12, 185), outline=mood["em_fill"] + (255,), width=max(pad // 4, 4))
            out.alpha_composite(bk)
        out.alpha_composite(tl); out.info["title_bbox"] = tl.info.get("title_bbox"); out.info["min_font"] = tl.info.get("min_font")
    else:
        out = draw_title(img, title, mood_name, tbox, emphasis, align="left" if land else "center", max_lines=3 if land else 4, em_line=variant == "giant", fx=fx, censor=censor, valign="top" if land else "center", warp=warp)
    if sub_h:                                                                   # サブ見出しはタイトルのすぐ下(タイトルの幅にそろえる)
        tb = out.info.get("title_bbox") or tbox; sy = tb[3] + int(sub_h * (0.45 if variant in ("band", "box") else 0.12))
        sh_ = min(sub_h, int((out.info.get("min_font") or sub_h) * 0.72))         # 副題は本題の6割ほどの大きさ(参考: きさらぎ駅)
        sb = draw_sub(out, sub, mood_name, (tb[0] if land else box[0], sy, min(box[2], max(tb[2], tb[0] + int((box[2] - box[0]) * 0.6))) if land else box[2], sy + sh_),
                      style="label" if variant in ("band", "box", "flip") else "lines", fx=fx)
        if sb and out.info.get("title_bbox"): t0 = out.info["title_bbox"]; out.info["title_bbox"] = (min(t0[0], sb[0]), min(t0[1], sb[1]), max(t0[2], sb[2]), max(t0[3], sb[3]))
    if art_chars and not chars:                                                 # AIイラストのキャラ位置(パターンに合わせて描かせている)
        rects = ([(0, int(H * 0.08), int(W * 0.5), H)] if flip else [(int(W * 0.5), int(H * 0.08), W, H)]) if land else ([(0, 0, W, int(H * 0.6))] if flip else [(0, int(H * 0.37), W, H)])
    out.info.update({"char_rects": rects if chars or art_chars else [], "plain_std": plain, "size": (W, H)})
    fr = ImageDraw.Draw(out); bw = max(int(min(W, H) * 0.012), 5)                # 外枠(サムネらしい締まり)。AIイラストの時は絵を広く見せるため枠なし
    if not art: fr.rectangle([bw // 2, bw // 2, W - bw // 2 - 1, H - bw // 2 - 1], outline=MOODS.get(mood_name, MOODS["info"])["em_fill"] + (255,), width=bw)
    out.info["variant"] = variant; out.info["fx"] = fx if fx in FX else "default"
    res = out.convert("RGB"); res.info.update({k: out.info.get(k) for k in ("char_rects", "plain_std", "size", "title_bbox", "min_font", "variant", "fx")}); return res

VARIANTS = ["classic", "giant", "band", "box", "flip"]                           # 毎回同じ見た目にしない(どの動画か見分けやすく)
VARIANT_JA = {"classic": "標準", "giant": "強調語を特大", "band": "斜めの帯", "box": "黒い箱", "flip": "左右(上下)反転"}

def pick_variant(seed: str, recent: list[str] | None = None) -> str:
    """直近の同じジャンルの動画と被らないパターンを選ぶ。"""
    pool = [v for v in VARIANTS if v not in (recent or [])[:3]] or VARIANTS
    return random.Random(f"variant:{seed}").choice(pool)

def check_thumb(img: Image.Image) -> dict:
    """サムネの品質確認: ①キャラが見切れていない(下以外) ②文字が小さすぎない ③文字とキャラの顔が重ならない ④背景が単調でない ⑤タイトルが入っている。"""
    W, H = img.info.get("size") or img.size; i = img.info; checks = []
    rects = i.get("char_rects") or []
    cut = [r for r in rects if r[0] < 0 or r[2] > W or r[1] < 0]
    checks.append(("キャラが見切れていない", not cut))
    mf = i.get("min_font") or 0; checks.append(("文字の大きさ", mf >= (H * 0.13 if W >= H else W * 0.11)))    # 一覧の小さな表示でも読める大きさ(横長94px・縦長119px以上)
    tb = i.get("title_bbox"); bad = False
    if tb:
        for r in rects:
            face = (r[0] + (r[2] - r[0]) * 0.15, r[1], r[2] - (r[2] - r[0]) * 0.15, r[1] + (r[3] - r[1]) * 0.4)
            ox = max(0, min(tb[2], face[2]) - max(tb[0], face[0])) * max(0, min(tb[3], face[3]) - max(tb[1], face[1]))
            if ox > (face[2] - face[0]) * (face[3] - face[1]) * 0.08: bad = True
    checks.append(("文字とキャラの顔が重ならない", not bad))
    checks.append(("背景が単調でない", (i.get("plain_std") or 0) >= 28))
    checks.append(("タイトルが入っている", bool(tb)))
    score = sum(1 for _, ok in checks if ok) + min(mf / max(H, 1) * 5, 1)
    return {"passed": all(ok for _, ok in checks), "score": round(score, 2), "checks": [{"name": n, "passed": ok} for n, ok in checks]}

def short_text(title: str, limit: int = 12) -> str:
    """サムネに載せる短い一言(AIが作らなかった時の予備): 【】ラベルを外し、「」の中→最初の語句のかたまり、の順で limit 字以内に。"""
    tags, body = split_title(title or ""); body = body.strip()
    if len(body) <= limit: return body
    m = re.search(r"「([^」]{2,%d})」" % limit, body)
    if m: return m.group(1)
    from .subtitles import phrases
    out = ""
    for ph in (phrases(body) or [body]):
        if len(out + ph) > limit: break
        out += ph
    return (out or body[:limit]).rstrip("、。・ のがはをにでと")

def compose_checked(size, title: str, mood_name: str, chars=None, tries: int = 4, **kw) -> tuple[Image.Image, dict]:
    """品質確認つき: 合格するまで配置を変えて作り直し(2人→1人、背景の模様、強調語なし)、一番良いものを返す。"""
    chars = [c for c in (chars if isinstance(chars, (list, tuple)) else [chars]) if c is not None]; seed = kw.pop("seed", "") or "s"
    plans = [(chars, seed, kw.get("emphasis"), title), (chars[:1], seed, kw.get("emphasis"), title), (chars[:1], seed + "b", kw.get("emphasis"), title), (chars, seed + "c", None, title)][:tries]
    st = short_text(title)
    if st != title and len(split_title(title)[1]) > 14: plans.insert(0, (chars[:1] or chars, seed + "s", kw.get("emphasis") if kw.get("emphasis") and kw["emphasis"] in st else None, st))   # 長い題名は最初から短い一言で大きく
    elif st != title: plans.append((chars[:1], seed + "s", kw.get("emphasis") if kw.get("emphasis") and kw["emphasis"] in st else None, st))     # 文字が小さくなる長い文は、短い一言にして大きく
    best = None
    for k, (ch, sd, em, tt) in enumerate(plans):
        im = compose(size, tt, mood_name, char=ch or None, seed=sd, **{**kw, "emphasis": em}); rep = check_thumb(im); rep["try"] = k + 1; rep["variant"] = im.info.get("variant"); rep["fx"] = im.info.get("fx"); rep["text"] = tt
        if best is None or rep["score"] > best[1]["score"] + 0.5: best = (im, rep)        # 文字の大きさの差だけなら最初の案(強調語つき)を優先
        if rep["passed"]: break
    return best

# ------------------------------------------------------------------ キャラの表情つき画像
SECOND_EXPR = {"horror": "panic", "funny": "surprise", "thread": "smug", "info": "smile", "emotional": "sad"}

EXPRS = {"neutral", "smile", "surprise", "confused", "serious", "sad", "angry", "cry", "depressed", "panic", "smug", "mock"}

def character_images(ctx, p: dict, mood_name: str, thumb: dict | None = None) -> list[Image.Image]:
    """サムネ用: 出演キャラ(最大2人)を、それぞれ違う表情で。表情は台本が内容に合わせて選んだもの(thumb.expr/expr_b)、無ければムードの表情。"""
    thumb = thumb or {}; e1 = thumb.get("expr") if thumb.get("expr") in EXPRS else None; e2 = thumb.get("expr_b") if thumb.get("expr_b") in EXPRS else None
    out = []; first = character_image(ctx, p, mood_name, e1)
    if first is not None: out.append(first)
    cm = [m for m in (p.get("cast_members") or []) if m.get("version_id") and str(m.get("version_id")) != str(p.get("character_version_id"))]
    if cm and out:
        try:
            from .character import service as cs, track as T
            ver = ctx.db.get("character_versions", cm[0]["version_id"])
            if ver:
                model, d = cs.load_version(ctx, ver); out.append(T.Puppet(model, d, work_h=1400).compose(None, 0.0, e2 or SECOND_EXPR.get(mood_name, "surprise"), None, fx_t=0.6))
        except Exception: pass
    return out

def character_image(ctx, p: dict, mood_name: str, expr_override: str | None = None) -> Image.Image | None:
    """その動画のメインキャラを、ムードに合う表情(+ポーズ・漫符)で1枚に。使えなければ None。"""
    try:
        from .character import service as cs, track as T
        ver_id = p.get("character_version_id") or ((p.get("cast_members") or [{}])[0] or {}).get("version_id")
        if not ver_id: return None
        ver = ctx.db.get("character_versions", ver_id)
        if not ver: return None
        model, d = cs.load_version(ctx, ver); pup = T.Puppet(model, d, work_h=1400); mood = MOODS.get(mood_name, MOODS["info"])
        expr = expr_override or mood["expr"]                                    # 表情差分が無くても漫符(汗・涙・キラッなど)は付く
        pose = (mood["pose"], 1.0) if mood.get("pose") and mood["pose"] in (model.get("poses") or {}) else None
        return pup.compose(None, 0.0, expr, pose, fx_t=0.6)
    except Exception:
        return None

def emphasis_seed(title: str) -> str: return hashlib.md5(title.encode()).hexdigest()[:8]
