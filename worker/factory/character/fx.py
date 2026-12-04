"""漫符(感情エフェクト): 表情に合わせて顔色や記号を重ねる。どのキャラでも使えるよう、顔の位置(face box)から手続き的に描く。
- 落ち込み/悲しみ/ショック: 顔の上半分が青ざめ、縦線(ガーン)
- 怒り: 顔が赤くなり、頭の横に怒りマーク(脈打つ)
- 焦り: 冷や汗のしずく + 少し青ざめ
- 照れ・笑顔: ほっぺの赤み
- 驚き: 頭の上に「!」の集中線
- 泣き: 涙のすじ
重ねる色はキャラの塗り(不透明部分)の内側だけにかけ、背景にははみ出さない。"""
from __future__ import annotations
import math
from PIL import Image, ImageDraw, ImageFilter

EFFECTS = {"depressed": ["gloom"], "sad": ["gloom_light"], "cry": ["gloom_light", "tears"], "angry": ["red", "anger"], "panic": ["sweat", "gloom_light"],
           "smile": ["blush"], "smug": ["sparkle"], "mock": ["shade"], "surprise": ["surprise"], "confused": ["sweat_small"]}
FADE = 0.0          # 漫符もパッと出す

def _clip(layer: Image.Image, mask: Image.Image) -> Image.Image:
    a = layer.getchannel("A"); m = mask.point(lambda v: 255 if v > 40 else 0)
    from PIL import ImageChops
    layer.putalpha(ImageChops.multiply(a, m)); return layer

class Effects:
    def __init__(self, size: tuple[int, int], face: tuple | None, base: Image.Image, eyes: list | None = None, style: dict | None = None, scale: float = 1.0):
        self.size = size; W, H = size
        st = style or {}; self.line = tuple(st.get("line_rgb") or (40, 30, 30))            # 線の色・太さ・彩度をキャラの画風に合わせる
        self.lw = max(float(st.get("line_w", 3.0)) * scale, 1.5); self.sat = min(max(float(st.get("saturation", 0.4)) / 0.4, 0.5), 1.2)
        self.face = tuple(face) if face else (int(W * 0.25), int(H * 0.05), int(W * 0.75), int(H * 0.4))
        self.mask = base.getchannel("A"); self.cache: dict[str, Image.Image] = {}
        x0, y0, x1, y1 = self.face; fh = y1 - y0
        ey = [((e[1] + e[3]) / 2, e[3]) for e in (eyes or [])]                       # 目の位置(あれば)を基準に頬・涙の位置を決める
        self.eye_mid = sum(c for c, _ in ey) / len(ey) if ey else y0 + fh * 0.5
        self.eye_bot = max(b for _, b in ey) if ey else y0 + fh * 0.58
        self.eye_x = sorted(((e[0] + e[2]) / 2) for e in (eyes or []))[:2] if eyes and len(eyes) >= 2 else [x0 + (x1 - x0) * 0.3, x1 - (x1 - x0) * 0.3]

    def _mix(self, c: tuple, k: float) -> tuple:
        return tuple(int(a * (1 - k) + b * k) for a, b in zip(c, self.line))

    def _sat(self, c: tuple) -> tuple:
        """色の鮮やかさをキャラの塗りに合わせる(淡い塗りのキャラには淡い漫符)。"""
        g = sum(c) / 3; return tuple(int(max(0, min(255, g + (v - g) * self.sat))) for v in c)

    def _static(self, name: str) -> Image.Image:
        if name in self.cache: return self.cache[name]
        W, H = self.size; x0, y0, x1, y1 = self.face; fw, fh = x1 - x0, y1 - y0; L = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(L)
        if name in ("gloom", "gloom_light"):
            strong = name == "gloom"; top = y0 - fh * 0.05; mid = self.eye_bot + (fh * 0.08 if strong else -fh * 0.05)
            for yy in range(int(top), int(mid)):                                    # 上ほど濃い青
                t = 1 - (yy - top) / max(mid - top, 1); d.line([(x0 - fw * 0.1, yy), (x1 + fw * 0.1, yy)], fill=self._sat((60, 70, 190)) + (int((150 if strong else 95) * t),))
            L = _clip(L, self.mask); d = ImageDraw.Draw(L)
            if strong:                                                              # ガーン(縦線)
                for i in range(7):
                    lx = x0 + fw * (0.12 + i * 0.125); ly = y0 + (self.eye_mid - y0) * 0.15; d.line([(lx, ly), (lx, ly + (self.eye_mid - y0) * (0.45 + 0.12 * (i % 3)))], fill=self._mix((40, 40, 120), 0.5) + (190,), width=max(int(self.lw * 0.9), 2))
        elif name == "red":
            d.ellipse([x0 + fw * 0.08, self.eye_mid - fh * 0.05, x1 - fw * 0.08, y1], fill=self._sat((235, 50, 50)) + (80,)); L = _clip(L.filter(ImageFilter.GaussianBlur(fw * 0.08)), self.mask)
        elif name == "blush":
            cy = self.eye_bot + fh * 0.07
            for cx in self.eye_x:
                d.ellipse([cx - fw * 0.1, cy - fh * 0.04, cx + fw * 0.1, cy + fh * 0.04], fill=self._sat((255, 110, 140)) + (120,))
            L = _clip(L.filter(ImageFilter.GaussianBlur(fw * 0.025)), self.mask)
        elif name == "sparkle":                                                    # ドヤ顔: 頭の横にキラッ
            cx, cy, r = min(x1 + fw * 0.05, W - fw * 0.12), max(y0 + fh * 0.05, fw * 0.12), fw * 0.1
            pts = [(cx, cy - r), (cx + r * 0.25, cy - r * 0.25), (cx + r, cy), (cx + r * 0.25, cy + r * 0.25), (cx, cy + r), (cx - r * 0.25, cy + r * 0.25), (cx - r, cy), (cx - r * 0.25, cy - r * 0.25)]
            d.polygon(pts, fill=self._sat((255, 230, 90)) + (255,), outline=self.line + (255,), width=max(int(self.lw * 0.6), 1))
        elif name == "shade":                                                      # 嘲り: 目元に薄い影
            d.rectangle([x0, y0 + (self.eye_mid - y0) * 0.55, x1, self.eye_mid], fill=self._mix((60, 50, 80), 0.3) + (70,)); L = _clip(L.filter(ImageFilter.GaussianBlur(fw * 0.04)), self.mask)
        elif name == "tears":
            for cx in self.eye_x:
                d.rounded_rectangle([cx - fw * 0.025, self.eye_bot - fh * 0.01, cx + fw * 0.025, y1 + fh * 0.05], radius=int(fw * 0.02), fill=(120, 190, 255, 170))
        elif name in ("sweat", "sweat_small"):
            k = 1.0 if name == "sweat" else 0.7; cx, cy = x1 - fw * 0.04, max(self.eye_mid - fh * 0.12, fw * 0.25); r = fw * 0.09 * k
            d.polygon([(cx, cy - r * 2.2), (cx - r, cy), (cx + r, cy)], fill=(140, 200, 255, 235)); d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(140, 200, 255, 235))
            d.ellipse([cx - r * 0.4, cy - r * 0.6, cx - r * 0.05, cy - r * 0.1], fill=(255, 255, 255, 220)); d.line([(cx + r, cy), (cx, cy - r * 2.2)], fill=self.line + (255,), width=max(int(self.lw * 0.8), 2)); d.arc([cx - r, cy - r, cx + r, cy + r], 0, 180, fill=self.line + (255,), width=max(int(self.lw * 0.8), 2))
        self.cache[name] = L; return L

    def _anger(self, pulse: float) -> Image.Image:
        """怒りマーク(💢): 4つの「く」の字を十字に並べた形。頭の右上に、脈打つように拡大縮小。"""
        W, H = self.size; x0, y0, x1, y1 = self.face; fw = x1 - x0; s = fw * 0.2 * (1 + 0.12 * pulse); cx = min(x1 + fw * 0.02, W - s * 1.2); cy = max(y0 + fw * 0.05, s * 1.2)
        L = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(L); w = max(int(s * 0.16), 3); g = s * 0.22
        for dx, dy in ((1, 1), (-1, 1), (-1, -1), (1, -1)):        # 各象限に、中心へ向かって開いた「く」
            ox, oy = cx + dx * g, cy + dy * g; pts = [(ox + dx * s * 0.75, oy), (ox + dx * s * 0.2, oy + dy * s * 0.2), (ox, oy + dy * s * 0.75)]
            d.line(pts, fill=self.line + (255,), width=w + int(self.lw * 1.6), joint="curve"); d.line(pts, fill=self._sat((240, 30, 45)) + (255,), width=w, joint="curve")
        return L

    def _surprise(self, t: float) -> Image.Image:
        W, H = self.size; x0, y0, x1, y1 = self.face; fw = x1 - x0; L = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(L)
        grow = min(t / 0.2, 1.0)
        for side in (-1, 1):                                                      # 顔の左右上に「ピッ」とした驚き線
          cx, cy = (x0 if side < 0 else x1), max(y0 + fw * 0.1, fw * 0.5)
          for ang in ((-150, -175, -125) if side < 0 else (-30, -5, -55)):
            a = math.radians(ang); r0, r1 = fw * 0.08, fw * (0.08 + 0.2 * grow)
            d.line([(cx + math.cos(a) * r0, cy + math.sin(a) * r0), (cx + math.cos(a) * r1, cy + math.sin(a) * r1)], fill=self.line + (255,), width=max(int(self.lw * 1.1), 2))
        return L

    def layer(self, emotion: str | None, t: float) -> Image.Image | None:
        """emotion の漫符を、表情が出てからの経過 t 秒に合わせて(フェードイン/脈動)返す。無ければ None。"""
        names = EFFECTS.get(emotion or "", [])
        if not names: return None
        out = Image.new("RGBA", self.size, (0, 0, 0, 0)); fade = 1.0 if FADE <= 0 else min(max(t / FADE, 0.0), 1.0)
        for n in names:
            if n == "anger": im = self._anger(math.sin(t * 2 * math.pi * 2.2))
            elif n == "surprise": im = self._surprise(t)
            else: im = self._static(n)
            out.alpha_composite(im)
        if fade < 1: out.putalpha(out.getchannel("A").point(lambda v: int(v * fade)))
        return out
