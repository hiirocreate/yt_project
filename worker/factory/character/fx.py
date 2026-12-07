"""漫符(感情エフェクト): 表情に合わせて顔色や記号を重ねる。どのキャラでも使えるよう、顔の位置(face box)から手続き的に描く。
- 落ち込み/悲しみ/ショック: 顔の上半分が青ざめ、縦線(ガーン)
- 怒り: 顔が赤くなり、頭の横に怒りマーク(脈打つ)
- 焦り: 冷や汗のしずく + 少し青ざめ
- 照れ・笑顔: ほっぺの赤み(+ 斜線)
- 驚き: 頭の横に「ピッ」とした線
- 泣き: 涙のすじ
品質のための工夫:
- 顔色は「肌の部分」だけに乗せる(肌の色をサンプルして肌マスクを作り、目・口の穴は埋め、髪・お面・服・背景には乗せない)
- 境目は滑らかなグラデーション(四角い枠・ぼかしのモヤが出ない)。色は乗算で重ね、線画はつぶさない
- 記号は2倍で描いて縮小(アンチエイリアス)。線の色・太さ・彩度はキャラの画風に合わせる"""
from __future__ import annotations
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

EFFECTS = {"depressed": ["gloom"], "sad": ["gloom_light"], "cry": ["gloom_light", "tears"], "angry": ["red", "anger"], "panic": ["sweat", "gloom_light"],
           "smile": ["blush"], "smug": ["sparkle"], "mock": ["shade"], "surprise": ["surprise"], "confused": ["sweat_small"]}
SS = 2              # 記号のスーパーサンプリング倍率

def _smooth(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)

class Effects:
    def __init__(self, size: tuple[int, int], face: tuple | None, base: Image.Image, eyes: list | None = None, style: dict | None = None, scale: float = 1.0):
        self.size = size; W, H = size
        st = style or {}; self.line = tuple(st.get("line_rgb") or (40, 30, 30))            # 線の色・太さ・彩度をキャラの画風に合わせる
        self.lw = max(float(st.get("line_w", 3.0)) * scale, 1.5); self.sat = min(max(float(st.get("saturation", 0.4)) / 0.4, 0.5), 1.2)
        self.face = tuple(face) if face else (int(W * 0.25), int(H * 0.05), int(W * 0.75), int(H * 0.4))
        self.base = base.convert("RGBA"); self.cache: dict[str, Image.Image] = {}
        x0, y0, x1, y1 = self.face; fh = y1 - y0
        ey = [((e[1] + e[3]) / 2, e[3]) for e in (eyes or [])]                       # 目の位置(あれば)を基準に頬・涙の位置を決める
        self.eye_mid = sum(c for c, _ in ey) / len(ey) if ey else y0 + fh * 0.5
        self.eye_bot = max(b for _, b in ey) if ey else y0 + fh * 0.58
        self.eye_x = sorted(((e[0] + e[2]) / 2) for e in (eyes or []))[:2] if eyes and len(eyes) >= 2 else [x0 + (x1 - x0) * 0.3, x1 - (x1 - x0) * 0.3]
        self._skin: np.ndarray | None = None

    # ------------------------------------------------------------ 肌マスク
    def skin(self) -> np.ndarray:
        """顔の肌(0〜1, 滑らか)。肌色に近い画素を顔の楕円の中で拾い、目・口などの穴は埋める。髪・お面・服には乗らない。"""
        if self._skin is not None: return self._skin
        W, H = self.size; x0, y0, x1, y1 = self.face; fw, fh = x1 - x0, y1 - y0
        arr = np.asarray(self.base).astype(np.float32); rgb, a = arr[..., :3], arr[..., 3]
        sx0, sx1 = int(max(min(self.eye_x) - fw * 0.05, 0)), int(min(max(self.eye_x) + fw * 0.05, W))          # 頬〜鼻のあたりで肌色をサンプル
        sy0, sy1 = int(min(self.eye_bot + fh * 0.03, H - 1)), int(min(self.eye_bot + fh * 0.2, H))
        patch = rgb[sy0:sy1, sx0:sx1].reshape(-1, 3); pa = a[sy0:sy1, sx0:sx1].reshape(-1)
        lum = patch.mean(axis=1); ok = (pa > 200) & (lum > 110)
        if ok.sum() < 20: ok = pa > 200
        if ok.sum() < 5: self._skin = np.zeros((H, W), np.float32); return self._skin
        tone = np.median(patch[ok], axis=0)
        dist = np.sqrt(((rgb - tone) ** 2).sum(axis=2)); near = _smooth((70 - dist) / 30)                   # 肌色からの距離(境目は滑らか)
        yy, xx = np.mgrid[0:H, 0:W]; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2 + fh * 0.04
        ell = ((xx - cx) / (fw * 0.62)) ** 2 + ((yy - cy) / (fh * 0.62)) ** 2
        m = near * _smooth((1.15 - ell) / 0.25) * (a / 255.0)
        bm = Image.fromarray((m > 0.5).astype(np.uint8) * 255)                                                # 目・口・眉などの「穴」を埋める(外側から塗って届かない所=穴)
        pad = Image.new("L", (W + 2, H + 2), 0); pad.paste(bm, (1, 1)); ImageDraw.floodfill(pad, (0, 0), 128)
        holes = (np.asarray(pad)[1:-1, 1:-1] == 0) & (ell < 1.0)
        m = np.maximum(m, holes.astype(np.float32) * (a / 255.0))
        m = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(max(fw * 0.006, 0.8)))).astype(np.float32) / 255.0
        self._skin = m * (a / 255.0); return self._skin

    def _tint(self, color: tuple, weight: np.ndarray, strength: float) -> np.ndarray:
        """乗算の係数(H,W,3)。実際のフレームに掛けるので、表情差分で目や口が変わっても正しく色づく。線画は暗いまま・肌だけが色づく。"""
        c = np.array(self._sat(color), np.float32) / 255.0; a = np.clip(weight * self.skin() * strength, 0, 1)[..., None]
        return (1 - a * (1 - (0.35 + 0.65 * c))).astype(np.float32)

    def _grid(self):
        W, H = self.size; yy, xx = np.mgrid[0:H, 0:W]; return xx.astype(np.float32), yy.astype(np.float32)

    def _mix(self, c: tuple, k: float) -> tuple:
        return tuple(int(a * (1 - k) + b * k) for a, b in zip(c, self.line))

    def _sat(self, c: tuple) -> tuple:
        """色の鮮やかさをキャラの塗りに合わせる(淡い塗りのキャラには淡い漫符)。"""
        g = sum(c) / 3; return tuple(int(max(0, min(255, g + (v - g) * self.sat))) for v in c)

    def _aa(self, draw_fn) -> Image.Image:
        """記号を2倍の大きさで描いてから縮小(ギザギザを消す)。"""
        W, H = self.size; big = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0)); draw_fn(ImageDraw.Draw(big), SS)
        return big.resize((W, H), Image.LANCZOS)

    # ------------------------------------------------------------ 顔色・記号
    def _static(self, name: str) -> list:
        """[("mul", 係数) | ("img", 透過レイヤー)] のリスト(キャッシュ)。"""
        if name in self.cache: return self.cache[name]   # type: ignore[return-value]
        W, H = self.size; x0, y0, x1, y1 = self.face; fw, fh = x1 - x0, y1 - y0; xx, yy = self._grid()
        if name in ("gloom", "gloom_light"):
            strong = name == "gloom"; top = y0 + fh * 0.02; mid = self.eye_bot + (fh * 0.1 if strong else -fh * 0.02)
            w = _smooth((mid - yy) / max(mid - top, 1)) ** (0.8 if strong else 1.2)                             # 上ほど濃く、下へ滑らかに消える
            L = [("mul", self._tint((95, 105, 210) if strong else (115, 130, 215), w, 0.95 if strong else 0.8))]
            if strong:                                                                                          # ガーン(縦線): 肌の上だけ・先細り
                lines = self._aa(lambda d, k: [d.line([((x0 + fw * (0.16 + i * 0.115)) * k, (y0 + fh * 0.06) * k), ((x0 + fw * (0.16 + i * 0.115)) * k, (y0 + (self.eye_mid - y0) * (0.55 + 0.15 * (i % 3))) * k)],
                                                     fill=self._mix((50, 50, 130), 0.4) + (200,), width=max(int(self.lw * 0.8 * k), 2)) for i in range(7)])
                la = np.asarray(lines).astype(np.float32); la[..., 3] *= np.clip(self.skin() * 1.3, 0, 1); L.append(("img", Image.fromarray(la.astype(np.uint8), "RGBA")))
        elif name == "red":                                                                                     # 怒り: 頬〜顔の下半分がじわっと赤く
            cx, cy = (x0 + x1) / 2, self.eye_bot + fh * 0.08
            w = _smooth((1 - np.sqrt(((xx - cx) / (fw * 0.6)) ** 2 + ((yy - cy) / (fh * 0.5)) ** 2)) * 1.8) ** 0.7   # 顔全体がほんのり均一に赤い(中心だけの赤いモヤにしない)
            L = [("mul", self._tint((240, 105, 100), w, 0.5))]
        elif name == "blush":                                                                                   # 照れ: 頬に丸い赤み + 細い斜線
            cy = self.eye_bot + fh * 0.07; w = np.zeros_like(xx)
            for cx in self.eye_x: w = np.maximum(w, _smooth(1 - np.sqrt(((xx - cx) / (fw * 0.13)) ** 2 + ((yy - cy) / (fh * 0.055)) ** 2)))
            L = [("mul", self._tint((255, 120, 150), w, 0.8))]
            hatch = self._aa(lambda d, k: [d.line([((cx - fw * 0.06 + j * fw * 0.04) * k, (cy + fh * 0.025) * k), ((cx - fw * 0.035 + j * fw * 0.04) * k, (cy - fh * 0.025) * k)],
                                                  fill=self._mix((225, 80, 110), 0.25) + (170,), width=max(int(self.lw * 0.5 * k), 2)) for cx in self.eye_x for j in range(3)])
            ha = np.asarray(hatch).astype(np.float32); ha[..., 3] *= np.clip(self.skin() * 1.5, 0, 1); L.append(("img", Image.fromarray(ha.astype(np.uint8), "RGBA")))
        elif name == "shade":                                                                                   # 嘲り: 目元より上に薄い影(じわっと)
            w = _smooth((self.eye_mid + fh * 0.02 - yy) / max(fh * 0.25, 1)) * _smooth((yy - y0) / max(fh * 0.15, 1))
            L = [("mul", self._tint((110, 95, 140), w, 0.55))]
        elif name == "sparkle":                                                                                 # ドヤ顔: 頭の横にキラッ
            cx, cy, r = min(x1 + fw * 0.05, W - fw * 0.12), max(y0 + fh * 0.05, fw * 0.12), fw * 0.1
            def dr(d, k):
                pts = [(cx, cy - r), (cx + r * 0.22, cy - r * 0.22), (cx + r, cy), (cx + r * 0.22, cy + r * 0.22), (cx, cy + r), (cx - r * 0.22, cy + r * 0.22), (cx - r, cy), (cx - r * 0.22, cy - r * 0.22)]
                d.polygon([(x * k, y * k) for x, y in pts], fill=self._sat((255, 232, 110)) + (255,), outline=self.line + (255,), width=max(int(self.lw * 0.6 * k), 2))
                s = r * 0.45; d.polygon([((cx + r * 0.9 + dx) * k, (cy + r * 0.8 + dy) * k) for dx, dy in [(0, -s), (s * 0.25, 0), (0, s), (-s * 0.25, 0)]], fill=self._sat((255, 245, 170)) + (255,))
            L = [("img", self._aa(dr))]
        elif name == "tears":                                                                                   # 涙: 目の下から頬をつたう、先が丸いすじ(半透明の水色+ハイライト)
            def dr(d, k):
                for cx in self.eye_x:
                    tw = fw * 0.028; ya, yb = self.eye_bot - fh * 0.01, self.eye_bot + fh * 0.32
                    d.rounded_rectangle([(cx - tw) * k, ya * k, (cx + tw) * k, yb * k], radius=int(tw * k), fill=(140, 200, 255, 165), outline=self._mix((90, 150, 220), 0.3) + (200,), width=max(int(self.lw * 0.4 * k), 1))
                    d.line([((cx - tw * 0.3) * k, (ya + fh * 0.03) * k), ((cx - tw * 0.3) * k, (yb - fh * 0.05) * k)], fill=(255, 255, 255, 190), width=max(int(tw * 0.35 * k), 1))
            L = [("img", self._aa(dr))]
        elif name in ("sweat", "sweat_small"):
            k_ = 1.0 if name == "sweat" else 0.7; cx, cy = x1 - fw * 0.04, max(self.eye_mid - fh * 0.12, fw * 0.25); r = fw * 0.09 * k_
            def dr(d, k):
                body = [(cx, cy - r * 2.3)] + [(cx + r * math.cos(t), cy + r * math.sin(t)) for t in np.linspace(-0.25 * math.pi, 1.25 * math.pi, 24)]
                d.polygon([(x * k, y * k) for x, y in body], fill=(150, 205, 255, 235), outline=self.line + (255,), width=max(int(self.lw * 0.7 * k), 2))
                d.ellipse([(cx - r * 0.45) * k, (cy - r * 0.55) * k, (cx - r * 0.08) * k, (cy - r * 0.12) * k], fill=(255, 255, 255, 225))
            L = [("img", self._aa(dr))]
        else: L = []
        self.cache[name] = L; return L

    def _anger_sprite(self) -> tuple[Image.Image, float]:
        """怒りマーク(💢)の元絵を1回だけ描く(4つの「く」を十字に)。毎フレームはこれを拡大縮小するだけ。"""
        if "anger_sprite" in self.cache: return self.cache["anger_sprite"], self.cache["anger_s"]   # type: ignore[return-value]
        x0, _, x1, _ = self.face; s = (x1 - x0) * 0.2; size = int(s * 2.6) + 8; w = max(s * 0.16, 3); g = s * 0.22
        def dr(d, k):
            c = size / 2
            for dx, dy in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
                ox, oy = c + dx * g, c + dy * g; pts = [((ox + dx * s * 0.75) * k, oy * k), ((ox + dx * s * 0.2) * k, (oy + dy * s * 0.2) * k), (ox * k, (oy + dy * s * 0.75) * k)]
                d.line(pts, fill=self.line + (255,), width=int((w + self.lw * 1.6) * k), joint="curve"); d.line(pts, fill=self._sat((240, 40, 55)) + (255,), width=int(w * k), joint="curve")
        big = Image.new("RGBA", (size * SS, size * SS), (0, 0, 0, 0)); dr(ImageDraw.Draw(big), SS); sp = big.resize((size, size), Image.LANCZOS)
        self.cache["anger_sprite"] = sp; self.cache["anger_s"] = s; return sp, s     # type: ignore[assignment]

    def _anger(self, pulse: float) -> Image.Image:
        W, H = self.size; x0, y0, x1, y1 = self.face; fw = x1 - x0; sp, s = self._anger_sprite(); k = 1 + 0.12 * pulse
        q = round(k * 50) / 50; key = f"anger_{q}"
        if key in self.cache: return self.cache[key]
        im = sp.resize((max(int(sp.width * q), 1), max(int(sp.height * q), 1)), Image.BICUBIC)
        cx = min(x1 + fw * 0.02, W - s * 1.2); cy = max(y0 + fw * 0.05, s * 1.2); L = Image.new("RGBA", (W, H), (0, 0, 0, 0)); L.alpha_composite(im, (int(cx - im.width / 2), int(cy - im.height / 2)))
        self.cache[key] = L; return L

    def _surprise(self, t: float) -> Image.Image:
        grow = round(min(t / 0.2, 1.0), 1); key = f"surprise_{grow}"
        if key in self.cache: return self.cache[key]
        x0, y0, x1, y1 = self.face; fw = x1 - x0
        def dr(d, k):
            for side in (-1, 1):                                                       # 顔の左右上に「ピッ」とした驚き線
                cx, cy = (x0 if side < 0 else x1), max(y0 + fw * 0.1, fw * 0.5)
                for ang in ((-150, -175, -125) if side < 0 else (-30, -5, -55)):
                    a = math.radians(ang); r0, r1 = fw * 0.08, fw * (0.08 + 0.2 * max(grow, 0.05))
                    d.line([((cx + math.cos(a) * r0) * k, (cy + math.sin(a) * r0) * k), ((cx + math.cos(a) * r1) * k, (cy + math.sin(a) * r1) * k)], fill=self.line + (255,), width=max(int(self.lw * 1.1 * k), 2))
        L = self._aa(dr); self.cache[key] = L; return L

    def apply(self, frame: Image.Image, emotion: str | None, t: float) -> Image.Image:
        """フレームに漫符を適用: 顔色は乗算(実際の絵に掛ける)、記号は上に重ねる。"""
        names = EFFECTS.get(emotion or "", [])
        if not names: return frame
        parts: list = []
        for n in names:
            if n == "anger": parts.append(("img", self._anger(math.sin(t * 2 * math.pi * 2.2))))
            elif n == "surprise": parts.append(("img", self._surprise(t)))
            else: parts += self._static(n)
        muls = [m for k, m in parts if k == "mul"]
        if muls:
            arr = np.asarray(frame.convert("RGBA")).astype(np.float32); f = muls[0]
            for m in muls[1:]: f = f * m
            arr[..., :3] *= f; frame = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")
        for k, im in parts:
            if k == "img": frame.alpha_composite(im)
        return frame

    def layer(self, emotion: str | None, t: float) -> Image.Image | None:
        """記号だけの透過レイヤー(顔色の乗算は apply で行う)。"""
        names = EFFECTS.get(emotion or "", [])
        if not names: return None
        return self.apply(Image.new("RGBA", self.size, (0, 0, 0, 0)), emotion, t)
