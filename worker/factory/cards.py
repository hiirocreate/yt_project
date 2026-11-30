"""独自図解・テキストカード(Pillow)。ストック映像/AI映像の上に重ねる「解説の見せ場」と、背景モーション・サムネイルを生成する。"""
from __future__ import annotations
import os, glob
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H = 1080, 1920
_FONTS = ["/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
          "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]

def find_font() -> str:
    p = os.environ.get("FONT_PATH")
    if p and os.path.exists(p): return p
    for f in _FONTS:
        if os.path.exists(f): return f
    g = glob.glob("/usr/share/fonts/**/*.[ot]t[fc]", recursive=True)
    if g: return g[0]
    raise FileNotFoundError("日本語フォントが見つかりません。fonts-noto-cjk をインストールしてください")

def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(find_font(), size, index=0)

def hex_rgb(h: str, a: int | None = None) -> tuple:
    h = h.lstrip("#"); c = tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)); return c + ((a,) if a is not None else ())

def wrap(draw: ImageDraw.ImageDraw, text: str, f, max_w: int) -> list[str]:
    lines, cur = [], ""
    for ch in text:
        if draw.textlength(cur + ch, font=f) > max_w and cur: lines.append(cur); cur = ch
        else: cur += ch
    return lines + ([cur] if cur else [])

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
    """on_screen: {headline, sub, number, unit, bullets[], label}。透過PNG(1080x1920)。何も無ければ None。"""
    if not any(on_screen.get(k) for k in ("headline", "number", "bullets", "sub")): return None
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img); acc = hex_rgb(style.get("accent", "#ffcc33")); txt = hex_rgb(style.get("text", "#ffffff"))
    y = int(H * (y_frac if y_frac is not None else (0.18 if not hook else 0.30))); pad = 56; maxw = W - 2 * 120
    if on_screen.get("number"):
        nf = font(260 if len(str(on_screen["number"])) <= 5 else 190); n = str(on_screen["number"]); w = d.textlength(n, font=nf)
        d.text(((W - w) / 2 - (30 if on_screen.get("unit") else 0), y), n, font=nf, fill=acc + (255,), stroke_width=6, stroke_fill=(0, 0, 0, 200))
        if on_screen.get("unit"):
            uf = font(84); d.text(((W + w) / 2 - 20, y + 150), on_screen["unit"], font=uf, fill=txt + (255,), stroke_width=4, stroke_fill=(0, 0, 0, 200))
        y += 330
    if on_screen.get("headline"):
        hf = font(104 if hook else 88); lines = wrap(d, on_screen["headline"], hf, maxw); lh = int(hf.size * 1.28); bh = lh * len(lines) + pad
        d.rounded_rectangle([90, y - pad // 2, W - 90, y - pad // 2 + bh + pad // 2], radius=36, fill=(8, 12, 28, 170))
        d.rounded_rectangle([90, y - pad // 2, 106, y - pad // 2 + bh + pad // 2], radius=8, fill=acc + (255,))
        for i, l in enumerate(lines): d.text((150, y + i * lh), l, font=hf, fill=txt + (255,), stroke_width=3, stroke_fill=(0, 0, 0, 160))
        y += bh + 40
    if on_screen.get("sub"):
        sf = font(52); lines = wrap(d, on_screen["sub"], sf, maxw)
        for i, l in enumerate(lines[:3]): d.text((130, y + i * 70), l, font=sf, fill=txt + (230,), stroke_width=2, stroke_fill=(0, 0, 0, 150))
        y += 70 * min(len(lines), 3) + 30
    for b in (on_screen.get("bullets") or [])[:4]:
        bf = font(60); lines = wrap(d, b, bf, maxw - 80); h = 78 * len(lines) + 30
        d.rounded_rectangle([110, y, W - 110, y + h], radius=28, fill=(255, 255, 255, 36)); d.ellipse([140, y + 34, 170, y + 64], fill=acc + (255,))
        for i, l in enumerate(lines): d.text((200, y + 16 + i * 78), l, font=bf, fill=txt + (255,))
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
    for i, l in enumerate(lines[:4]): d.text((80, y + i * 150), l, font=f, fill=(acc if i == 0 else (255, 255, 255)) + (255,), stroke_width=8, stroke_fill=(0, 0, 0, 255))
    Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB").save(dest, quality=92); return dest
