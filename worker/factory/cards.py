"""独自図解・テキストカード(Pillow)。ストック映像/AI映像の上に重ねる「解説の見せ場」と、背景モーション・サムネイルを生成する。"""
from __future__ import annotations
import os, glob
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H = 1080, 1920
_FONTS = ["/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
          "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]

ASSET_FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
FONT_FILES = {"main": "MPLUSRounded1c-ExtraBold.ttf", "impact": "DelaGothicOne-Regular.ttf"}     # SIL OFL 1.1

def find_font(kind: str = "main") -> str:
    f = ASSET_FONTS / FONT_FILES.get(kind, FONT_FILES["main"])
    if f.exists(): return str(f)
    p = os.environ.get("FONT_PATH")
    if p and os.path.exists(p): return p
    for f in _FONTS:
        if os.path.exists(f): return f
    g = glob.glob("/usr/share/fonts/**/*.[ot]t[fc]", recursive=True)
    if g: return g[0]
    raise FileNotFoundError("日本語フォントが見つかりません。fonts-noto-cjk をインストールしてください")

def font(size: int, kind: str = "main") -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(find_font(kind), size, index=0)

def telop(d: ImageDraw.ImageDraw, xy, text: str, f, fill, ring, inner=(16, 16, 20), ring_w: int = 16, inner_w: int = 7, shadow: bool = True, anchor: str = "la"):
    """テロップ風の二重縁取り(外側=色、内側=黒)+落ち影。"""
    x, y = xy
    if shadow: d.text((x + 6, y + 8), text, font=f, fill=(0, 0, 0, 110), stroke_width=ring_w, stroke_fill=(0, 0, 0, 110), anchor=anchor)
    d.text((x, y), text, font=f, fill=ring, stroke_width=ring_w, stroke_fill=ring, anchor=anchor)
    d.text((x, y), text, font=f, fill=fill, stroke_width=inner_w, stroke_fill=inner + (255,), anchor=anchor)

def hex_rgb(h: str, a: int | None = None) -> tuple:
    h = h.lstrip("#"); c = tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)); return c + ((a,) if a is not None else ())

def wrap(draw: ImageDraw.ImageDraw, text: str, f, max_w: int) -> list[str]:
    lines, cur = [], ""
    for ch in text:
        if draw.textlength(cur + ch, font=f) > max_w and cur: lines.append(cur); cur = ch
        else: cur += ch
    return lines + ([cur] if cur else [])

def fit_lines(d: ImageDraw.ImageDraw, text: str, size: int, max_w: int, kind: str = "main", max_lines: int = 2, min_size: int = 56):
    """文節単位で改行(語の途中で切らない)。収まらなければ文字を小さくする。行の長さはなるべく均等に。"""
    from .subtitles import phrases
    ps = phrases(text) or [text]
    while True:
        f = font(size, kind)
        def width(t): return d.textlength(t, font=f)
        best = None
        for n in range(1, max_lines + 1):                       # n行に分ける最も均等な切り方
            if n == 1: cands = [[ "".join(ps) ]]
            else:
                cands = [["".join(ps[:i]), "".join(ps[i:])] for i in range(1, len(ps))] if n == 2 else \
                        [["".join(ps[:i]), "".join(ps[i:j]), "".join(ps[j:])] for i in range(1, len(ps)) for j in range(i + 1, len(ps))]
            ok = [c for c in cands if all(width(x) <= max_w for x in c)]
            if ok: best = min(ok, key=lambda c: max(width(x) for x in c) - min(width(x) for x in c)); break
        if best or size <= min_size: return (best or wrap(d, text, f, max_w)), f
        size -= 6

def gradient(c1: str, c2: str, size=None) -> Image.Image:
    size = size or (W, H)
    a, b = hex_rgb(c1), hex_rgb(c2); img = Image.new("RGB", size); px = img.load()
    for y in range(size[1]):
        t = y / (size[1] - 1); row = tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
        for x in range(size[0]): px[x, y] = row
    return img

def motion_background(palette: list[str], accent: str, dest: Path, seed: int = 0) -> Path:
    """AI/素材なしでも単調にならない背景: グラデーション＋ぼかした光の玉＋細いグリッド。ffmpeg側でゆっくりズーム/ドリフトさせる。"""
    import random
    r = random.Random(seed); base = gradient(palette[0], palette[-1], (W, H)).convert("RGBA")
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(glow)
    for _ in range(7):
        cx, cy, rad = r.randint(0, W), r.randint(200, H - 200), r.randint(160, 420); d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=hex_rgb(accent, r.randint(26, 60)))
    base = Image.alpha_composite(base, glow.filter(ImageFilter.GaussianBlur(120)))
    grid = Image.new("RGBA", (W, H), (0, 0, 0, 0)); g = ImageDraw.Draw(grid)
    for x in range(0, W, 120): g.line([(x, 0), (x, H)], fill=(255, 255, 255, 9), width=1)
    for y in range(0, H, 120): g.line([(0, y), (W, y)], fill=(255, 255, 255, 9), width=1)
    base = Image.alpha_composite(base, grid)
    dest.parent.mkdir(parents=True, exist_ok=True); base.convert("RGB").save(dest); return dest

def simple_background(palette: list[str], dest: Path) -> Path:
    """まとめ風などの「シンプルな背景」: 落ち着いたグラデーションだけ(光の玉・格子・動きなし)。"""
    base = gradient(palette[0], palette[-1], (W, H)); dest.parent.mkdir(parents=True, exist_ok=True); base.save(dest); return dest

def overlay_card(on_screen: dict, style: dict, dest: Path, hook: bool = False, y_frac: float | None = None) -> Path | None:
    """on_screen: {headline, sub, number, unit, bullets[], label}。透過PNG(1080x1920)。何も無ければ None。
    半透明の箱を並べる「スライド風」ではなく、テロップ(二重縁取りの太字)と数字の大写しで見せる。"""
    import re as _re
    if not any(on_screen.get(k) for k in ("headline", "number", "bullets", "sub")) or (not any(on_screen.get(k) for k in ("number", "bullets", "sub")) and _re.fullmatch(r"(ポイント|point|POINT)\s*\d*", (on_screen.get("headline") or "").strip())): return None
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img); acc = hex_rgb(style.get("accent", "#ffcc33")); txt = hex_rgb(style.get("text", "#ffffff"))
    y = int(H * (y_frac if y_frac is not None else (0.14 if not hook else 0.24))); maxw = W - 2 * 90 if W < H else 1000          # 横長: 中央の列だけ(左右はキャラの立ち位置)
    label = (on_screen.get("label") or "").strip()
    if label and not _re.fullmatch(r"(ポイント|point|POINT)\s*\d*", label):          # 「ポイント1」のような定型ラベルは出さない
        lf = font(46); w = d.textlength(label, font=lf); x0 = (W - w) / 2 - 28
        d.rounded_rectangle([x0, y, x0 + w + 56, y + 76], radius=38, fill=acc + (255,)); d.text((W / 2, y + 38), label, font=lf, fill=(20, 20, 24, 255), anchor="mm"); y += 104
    if on_screen.get("number"):
        n = str(on_screen["number"]); unit = on_screen.get("unit") or ""; nf = font(250 if len(n) <= 4 else 190 if len(n) <= 6 else 150, "impact"); uf = font(92)
        nw = d.textlength(n, font=nf); uw = d.textlength(unit, font=uf) + (14 if unit else 0); x = (W - nw - uw) / 2
        telop(d, (x, y), n, nf, acc + (255,), (255, 255, 255, 255), ring_w=14, inner_w=8)
        if unit: telop(d, (x + nw + 14, y + nf.size * 0.62), unit, uf, (255, 255, 255, 255), acc + (255,), ring_w=12, inner_w=6)
        y += int(nf.size * 1.12)
    headline = (on_screen.get("headline") or "").strip()
    if headline and _re.fullmatch(r"(ポイント|point|POINT)\s*\d*", headline): headline = ""
    if headline:
        lines, hf = fit_lines(d, headline, 112 if hook else 96, maxw); lh = int(hf.size * 1.22)
        for i, l in enumerate(lines[:3]):
            telop(d, (W / 2, y + i * lh), l, hf, txt + (255,), acc + (255,), anchor="ma")
        y += lh * min(len(lines), 3) + 26
    if on_screen.get("sub"):
        lines, sf = fit_lines(d, on_screen["sub"], 56, maxw, min_size=40)
        for i, l in enumerate(lines[:2]): telop(d, (W / 2, y + i * 74), l, sf, (255, 255, 255, 255), (16, 16, 20, 255), ring_w=8, inner_w=0, shadow=False, anchor="ma")
        y += 74 * min(len(lines), 2) + 30
    for k, b in enumerate((on_screen.get("bullets") or [])[:4]):
        bf = font(58); lines = wrap(d, b, bf, maxw - 140); h = 74 * len(lines) + 36
        bx = 110 if W < H else (W - maxw) // 2
        d.rounded_rectangle([bx, y + 6, W - bx, y + h + 6], radius=24, fill=(0, 0, 0, 90))
        d.rounded_rectangle([bx, y, W - bx, y + h], radius=24, fill=(255, 255, 255, 240))
        ox = bx - 110                                     # 横長では箱の位置に合わせて番号と文字もずらす
        d.ellipse([ox + 132, y + h / 2 - 34, ox + 200, y + h / 2 + 34], fill=acc + (255,)); d.text((ox + 166, y + h / 2), str(k + 1), font=font(44, "impact"), fill=(20, 20, 24, 255), anchor="mm")
        for i, l in enumerate(lines): d.text((ox + 228, y + 18 + i * 74), l, font=bf, fill=(24, 26, 34, 255))
        y += h + 22
    dest.parent.mkdir(parents=True, exist_ok=True); img.save(dest); return dest

def source_label(text: str, dest: Path) -> Path:
    """出典・クレジット表示用の小さなラベル(画面下の安全領域より上)。"""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img); f = font(34); w = d.textlength(text, font=f)
    d.rounded_rectangle([60, H - 520, 60 + w + 40, H - 520 + 58], radius=16, fill=(0, 0, 0, 120)); d.text((80, H - 512), text, font=f, fill=(255, 255, 255, 220))
    img.save(dest); return dest

def thumbnail(frame: Path, title: str, style: dict, dest: Path) -> Path:
    """動画フレーム＋タイトル文字(縦長)。YouTube用に1080x1920のまま保存。"""
    img = Image.open(frame).convert("RGB").resize((W, H)); ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    d.rectangle([0, int(H * 0.55), W, H], fill=(0, 0, 0, 150)); f = font(120); lines = wrap(d, title, f, W - 160); y = int(H * 0.60)
    acc = hex_rgb(style.get("accent", "#ffcc33"))
    for i, l in enumerate(lines[:4]): telop(d, (80, y + i * 150), l, f, (acc if i == 0 else (255, 255, 255)) + (255,), (16, 16, 20, 255), ring_w=12, inner_w=0)
    Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB").save(dest, quality=92); return dest


# ---------------------------------------------------------------- 2chまとめ風(スレッド形式)
THREAD_TOP, THREAD_BOTTOM = 300, 1480          # レスを並べる範囲(下はShorts/TikTokのUIを避ける)

def thread_geo() -> dict:
    """レスを並べる範囲。縦長: 画面幅いっぱい。横長: 中央の列(左右はキャラの立ち位置)。"""
    if W > H: cw = 1240; return {"top": 170, "bottom": H - 24, "x": (W - cw) // 2, "w": cw, "title_y0": 0, "title_y1": 140, "title_c": 70, "title_size": 56}
    return {"top": THREAD_TOP, "bottom": THREAD_BOTTOM, "x": 60, "w": W - 120, "title_y0": 110, "title_y1": 270, "title_c": 190, "title_size": 64}
THREAD_BOTTOM_CHARS = 1100                      # キャラが画面下(thread_left/right: 高さ360・足元1480)に居る時
_POST_STYLE = {"normal": ((30, 30, 36), 1.0), "big": ((30, 30, 36), 1.45), "red": ((214, 30, 40), 1.25), "blue": ((30, 90, 210), 1.15)}

def _plain(size: int) -> ImageFont.FreeTypeFont:
    for f in _FONTS:                                    # 掲示板らしい素朴なゴシック(Noto Sans CJK)
        if os.path.exists(f): return ImageFont.truetype(f, size, index=0)
    return font(size)

def _post_layout(d: ImageDraw.ImageDraw, post: dict, width: int) -> tuple[list[str], ImageFont.FreeTypeFont, int]:
    col, k = _POST_STYLE.get(post.get("style") or "normal", _POST_STYLE["normal"]); bf = _plain(int(50 * k))
    body = ("".join(f">>{r} " for r in post.get("reply_to") or []) + "\n" if post.get("reply_to") else "") + post["text"]
    lines = [l2 for para in body.split("\n") for l2 in (wrap_phrases(d, para, bf, width) or [""])]
    return lines, bf, 64 + int(bf.size * 1.32) * len(lines) + 30

def wrap_phrases(d: ImageDraw.ImageDraw, text: str, f, max_w: int) -> list[str]:
    """文節単位で折り返す(数字や語の途中で切らない)。1文節が長すぎる時だけ文字単位。"""
    from .subtitles import phrases
    out, cur = [], ""
    for ph in phrases(text) or [text]:
        if d.textlength(cur + ph, font=f) <= max_w: cur += ph; continue
        if cur: out.append(cur); cur = ""
        if d.textlength(ph, font=f) <= max_w: cur = ph
        else: parts = wrap(d, ph, f, max_w); out += parts[:-1]; cur = parts[-1] if parts else ""
    return out + ([cur] if cur else [])

def thread_pages(posts: list[dict], bottom: int | None = None) -> list[int]:
    """各レスの画面に表示する最初のレス(インデックス)。最新のレスを一番下に置き、収まる範囲で直前のレスを上に並べる(タイムラインのように流れる)。"""
    g = thread_geo(); bottom = g["bottom"] if bottom is None or W > H else bottom; top = g["top"]
    d = ImageDraw.Draw(Image.new("RGBA", (10, 10))); hs = [_post_layout(d, p, g["w"] - 100)[2] + 22 for p in posts]; starts = []
    for i in range(len(posts)):
        j, used = i, hs[i]
        while j > 0 and used + hs[j - 1] <= bottom - top: j -= 1; used += hs[j]
        starts.append(j)
    return starts

def post_time(date0, no: int):
    """レス番号ごとの投稿時刻: スレ立てから、番号が進むほど少しずつ間隔が開く(数十秒〜数分)。同じ番号は毎回同じ時刻。"""
    import datetime as _dt
    sec = sum(25 + (k * 53) % 140 + k * 4 for k in range(max(no - 1, 0))); return date0 + _dt.timedelta(seconds=sec, milliseconds=(no * 370) % 1000)

def thread_date0(seed: str, given: str | None = None, today=None):
    """スレ立て日時: 台本が指定した日時(内容が日時に関わる時)を優先。無ければ過去の適当な日時(2010年〜制作日の半年前・夜が多め)。半年以内・未来・制作日にはしない。"""
    import datetime as _dt, hashlib, re as _re
    today = today or _dt.datetime.now()
    m = _re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T](\d{1,2}):(\d{2}))?", given or "")
    if m:
        try:
            d = _dt.datetime(int(m[1]), int(m[2]), int(m[3]), int(m[4] or 21), int(m[5] or 0), 7)
            if d <= today - _dt.timedelta(days=183): return d                 # 半年以上前の日時だけ使う
        except ValueError: pass
    h = int(hashlib.md5(seed.encode()).hexdigest(), 16)
    lo = _dt.datetime(2010, 1, 1); span = max((today - _dt.timedelta(days=183) - lo).days, 1)   # 2010年〜制作日の半年前まで
    day = lo + _dt.timedelta(days=h % span); hour = [20, 21, 22, 23, 0, 1, 18, 19, 12, 15][h // 7 % 10]
    return day.replace(hour=hour, minute=h // 11 % 60, second=h // 13 % 60)

def thread_card(posts: list[dict], idx: int, start: int, thread_title: str, style: dict, dest: Path, date0=None, dim: bool = False, show_date: bool = True) -> Path:
    """スレタイ(上部)+ページ内のレスを上から順に。最新のレスは枠を強調、古いレスは少し薄く。"""
    import datetime as _dt
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img); acc = hex_rgb(style.get("accent", "#ffcc33")); g = thread_geo()
    d.rectangle([0, g["title_y0"], W, g["title_y1"]], fill=(18, 18, 24, 225)); d.rectangle([0, g["title_y1"] - 4, W, g["title_y1"] + 4], fill=acc + (255,))
    tl, tf = fit_lines(d, thread_title, g["title_size"], W - 120, max_lines=2, min_size=40)
    for i, l in enumerate(tl): d.text((W / 2, g["title_c"] - (len(tl) - 1) * tf.size * 0.6 + i * tf.size * 1.2), l, font=tf, fill=(255, 255, 255, 255), anchor="mm")
    date0 = date0 or thread_date0(thread_title); wd = "月火水木金土日"; y = g["top"]
    for j in range(start, idx + 1):
        p = posts[j]; lines, bf, h = _post_layout(d, p, g["w"] - 100); newest = j == idx and not dim
        box = Image.new("RGBA", (g["w"], h), (0, 0, 0, 0)); bd = ImageDraw.Draw(box)
        bd.rounded_rectangle([0, 0, g["w"] - 1, h - 1], radius=22, fill=(255, 255, 255, 246 if newest else 225), outline=acc + (255,) if newest else (210, 210, 215, 255), width=6 if newest else 2)
        t = post_time(date0, int(p.get("no") or j + 1)); hf = _plain(30)
        head = (f"{p['no']} ： {p['name']} ： {t:%Y/%m/%d}({wd[t.weekday()]}) {t:%H:%M:%S}.{t.microsecond // 10000:02d}  ID:{p['id']}" if show_date
                else f"{p['no']} ： {p['name']}  ID:{p['id']}")
        bd.text((26, 18), head, font=hf, fill=(17, 119, 67, 255) if not p.get("op") else (200, 40, 40, 255))
        col = _POST_STYLE.get(p.get("style") or "normal", _POST_STYLE["normal"])[0]
        for i, l in enumerate(lines):
            bd.text((40, 64 + i * int(bf.size * 1.32)), l, font=bf, fill=((30, 90, 210) if l.startswith(">>") else col) + (255,))
        if not newest: box.putalpha(box.getchannel("A").point(lambda v: int(v * (0.55 if dim else 0.9))))
        img.alpha_composite(box, (g["x"], y)); y += h + 22
    dest.parent.mkdir(parents=True, exist_ok=True); img.save(dest); return dest

def headline(d: ImageDraw.ImageDraw, xy, text: str, f, anchor: str = "mm", fill=(255, 255, 255, 255)):
    """見出し文字(タイトル画面・サムネ・終わりの画面): 白い文字 + 黒い縁取り + 下に落ちる影。強調色は文字ではなく帯や線に使う(読みやすさ優先)。"""
    sw = max(f.size // 11, 3); x, y = xy
    d.text((x + sw * 0.6, y + sw * 0.9), text, font=f, fill=(0, 0, 0, 150), anchor=anchor, stroke_width=sw, stroke_fill=(0, 0, 0, 150))
    d.text((x, y), text, font=f, fill=fill, anchor=anchor, stroke_width=sw, stroke_fill=(16, 16, 22, 255))

def title_card(title: str, style: dict, dest: Path) -> Path:
    """動画冒頭のタイトル画面。背景ごと不透明(動画の中身は見せない)。中央の帯に太い文字+強調色の縁取り。最初の約1.8秒だけ表示し、フェードで本編へ。"""
    acc = hex_rgb(style.get("accent", "#ffcc33")); pal = style.get("palette") or ["#141a2e", "#05070d"]
    img = gradient(pal[0], pal[-1], (W, H)).convert("RGBA"); d = ImageDraw.Draw(img)                  # 画面全体を不透明に(後ろのレスや映像は見せない)
    lines, f = fit_lines(d, title, 96, W - 140, kind="impact", max_lines=3, min_size=60)
    lh = int(f.size * 1.25); bh = lh * len(lines) + 120; y0 = int(H * 0.40) - bh // 2
    d.rectangle([0, y0, W, y0 + bh], fill=(10, 10, 16, 255)); d.rectangle([0, y0, W, y0 + 10], fill=acc + (255,)); d.rectangle([0, y0 + bh - 10, W, y0 + bh], fill=acc + (255,))
    for i, l in enumerate(lines):
        headline(d, (W / 2, y0 + 60 + lh * i + lh / 2), l, f)
    dest.parent.mkdir(parents=True, exist_ok=True); img.save(dest); return dest

ENDCARD_SEC = 3.0
ENDCARD_FILE = Path(__file__).resolve().parent.parent / "assets" / "endcard.png"
ENDCARD_FILE_LAND = Path(__file__).resolve().parent.parent / "assets" / "endcard_landscape.png"      # 横長動画用(1920x1080)

def endcard(dest: Path | None = None, code: str = "ja") -> Path:
    """動画の最後の「高評価・チャンネル登録」画面(読み上げなし・3秒)。全動画で同じ画像を使う(assets/endcard.png)。
    ファイルが無い時だけ、ここで1回作って保存する。差し替えたい時は assets/endcard.png を置き換える(1080x1920)。"""
    land = W > H; p = dest or (ENDCARD_FILE_LAND if land else ENDCARD_FILE)
    if code != "ja" and not dest: p = p.with_name(p.stem + f"_{code}.png")       # 外国語チャンネルは言語ごとの画像(初回に作って保存)
    if p.exists(): return p
    from .lang import t as _t
    Y = {"t1": 230, "t2": 330, "p1": 450, "p2": 630, "ft": 870, "px": 560} if land else {"t1": 560, "t2": 680, "p1": 860, "p2": 1060, "ft": 1300, "px": 170}
    img = gradient("#141a2e", "#05070d", (W, H)).convert("RGBA"); d = ImageDraw.Draw(img)
    f1 = font(84, "impact"); f2 = font(64); f3 = font(46)
    headline(d, (W / 2, Y["t1"]), _t(code, "thanks1"), f1)
    headline(d, (W / 2, Y["t2"]), _t(code, "thanks2"), f1)
    def pill(y, label, bg, fg, icon):                                     # YouTubeのボタン風(角丸)+手描きアイコン
        x0, x1 = Y["px"], W - Y["px"]; d.rounded_rectangle([x0, y, x1, y + 150], radius=75, fill=bg + (255,))
        cx, cy = x0 + 110, y + 75; icon(cx, cy, fg)
        d.text(((x0 + 190 + x1) / 2, cy), label, font=f2, fill=fg + (255,), anchor="mm")
    def thumb(cx, cy, c):                                                 # 高評価(親指)
        d.rounded_rectangle([cx - 38, cy - 8, cx - 18, cy + 40], radius=5, fill=c + (255,))
        d.polygon([(cx - 12, cy - 6), (cx + 2, cy - 44), (cx + 16, cy - 44), (cx + 12, cy - 10), (cx + 40, cy - 10), (cx + 44, cy - 2), (cx + 34, cy + 40), (cx - 12, cy + 40)], fill=c + (255,))
    def bell(cx, cy, c):                                                  # 通知(ベル)
        d.pieslice([cx - 36, cy - 44, cx + 36, cy + 28], 180, 360, fill=c + (255,)); d.rectangle([cx - 36, cy - 9, cx + 36, cy + 22], fill=c + (255,))
        d.rounded_rectangle([cx - 46, cy + 18, cx + 46, cy + 30], radius=6, fill=c + (255,)); d.ellipse([cx - 11, cy + 30, cx + 11, cy + 48], fill=c + (255,))
    pill(Y["p1"], _t(code, "like"), (255, 255, 255), (20, 20, 28), thumb)
    pill(Y["p2"], _t(code, "sub"), (230, 33, 23), (255, 255, 255), bell)
    d.text((W / 2, Y["ft"]), "次の動画もお楽しみに" if code == "ja" else _t(code, "follow"), font=f3, fill=(200, 208, 230, 255), anchor="mm")
    p.parent.mkdir(parents=True, exist_ok=True); img.convert("RGB").save(p); return p
