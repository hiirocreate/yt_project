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

def gradient(c1: str, c2: str, size=(W, H)) -> Image.Image:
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

def overlay_card(on_screen: dict, style: dict, dest: Path, hook: bool = False, y_frac: float | None = None) -> Path | None:
    """on_screen: {headline, sub, number, unit, bullets[], label}。透過PNG(1080x1920)。何も無ければ None。
    半透明の箱を並べる「スライド風」ではなく、テロップ(二重縁取りの太字)と数字の大写しで見せる。"""
    import re as _re
    if not any(on_screen.get(k) for k in ("headline", "number", "bullets", "sub")) or (not any(on_screen.get(k) for k in ("number", "bullets", "sub")) and _re.fullmatch(r"(ポイント|point|POINT)\s*\d*", (on_screen.get("headline") or "").strip())): return None
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img); acc = hex_rgb(style.get("accent", "#ffcc33")); txt = hex_rgb(style.get("text", "#ffffff"))
    y = int(H * (y_frac if y_frac is not None else (0.14 if not hook else 0.24))); maxw = W - 2 * 90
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
        d.rounded_rectangle([110, y + 6, W - 110, y + h + 6], radius=24, fill=(0, 0, 0, 90))
        d.rounded_rectangle([110, y, W - 110, y + h], radius=24, fill=(255, 255, 255, 240))
        d.ellipse([132, y + h / 2 - 34, 200, y + h / 2 + 34], fill=acc + (255,)); d.text((166, y + h / 2), str(k + 1), font=font(44, "impact"), fill=(20, 20, 24, 255), anchor="mm")
        for i, l in enumerate(lines): d.text((228, y + 18 + i * 74), l, font=bf, fill=(24, 26, 34, 255))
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
