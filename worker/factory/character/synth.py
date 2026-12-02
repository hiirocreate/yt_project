"""手描き差分が無い場合の合成(procedural)。口形5種・まぶた。source='synth' として元画像と明確に区別して管理する。"""
from __future__ import annotations
from PIL import Image, ImageDraw, ImageFilter
from .imaging import skin_color

SHAPES = ("closed", "small", "open", "wide", "round")

def _ss(w, h, k=4): return Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0)), k

def mouth_patch(shape: str, box: tuple, skin: tuple, lip=(170, 70, 80), inner=(70, 20, 30), style: dict | None = None) -> Image.Image:
    """アニメ調の口(キャラの線の色・太さで描く)。boxは口アンカー。元の口を肌色で小さく隠してから、形ごとの口を描く。
    口の中は線の色を基にした暗い赤、舌は少し明るい赤。大きな唇の輪郭は描かない(イラストの口らしく)。"""
    st = style or {}; line = tuple(st.get("line_rgb") or (60, 30, 35)); lw = max(float(st.get("line_w", 3.0)) * 0.8, 1.5)
    inner = tuple(int(min(255, line[i] * 0.45 + (110, 25, 40)[i] * 0.55)) for i in range(3)); tongue = (226, 112, 120)
    w, h = box[2] - box[0], box[3] - box[1]; pad = max(w // 5, 4); W, H = w + 2 * pad, h + 2 * pad
    im, k = _ss(W, H); d = ImageDraw.Draw(im); cx, cy = W * k / 2, H * k / 2; mw, mh = w * k, h * k; L = int(lw * k)
    d.ellipse([cx - mw * 0.42, cy - mh * 0.32, cx + mw * 0.42, cy + mh * 0.32], fill=skin + (255,))          # 元の口を隠す(小さめ)
    def dshape(rw, rh, top_flat=True):
        box_ = [cx - rw, cy - rh, cx + rw, cy + rh]
        if top_flat: d.chord([box_[0], cy - rh * 2.2, box_[2], cy + rh], 0, 180, fill=inner + (255,), outline=line + (255,), width=L)   # 上が平らな「D」型(アニメの開いた口)
        else: d.ellipse(box_, fill=inner + (255,), outline=line + (255,), width=L)
    if shape == "closed":
        d.arc([cx - mw * 0.3, cy - mh * 0.3, cx + mw * 0.3, cy + mh * 0.2], 20, 160, fill=line + (255,), width=L)
    elif shape == "small":
        dshape(mw * 0.16, mh * 0.16)
    elif shape == "open":
        dshape(mw * 0.24, mh * 0.34)
        d.chord([cx - mw * 0.14, cy + mh * 0.02, cx + mw * 0.14, cy + mh * 0.3], 180, 360, fill=tongue + (255,))       # 舌
    elif shape == "wide":
        dshape(mw * 0.34, mh * 0.18)
    elif shape == "round":
        r = min(mw, mh) * 0.17; d.ellipse([cx - r, cy - r * 1.15, cx + r, cy + r * 1.15], fill=inner + (255,), outline=line + (255,), width=L)
    else: raise ValueError(shape)
    im = im.resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.4)); return im

def eyelid_patch(box: tuple, skin: tuple, lash=(40, 30, 40), style: dict | None = None) -> Image.Image:
    """閉じた目: 目を肌色でぼかして隠し、キャラの線の色・太さで「︶」の線を描く。"""
    st = style or {}; line = tuple(st.get("line_rgb") or lash); lw = max(float(st.get("line_w", 3.0)), 1.5)
    w, h = box[2] - box[0], box[3] - box[1]; pad = max(w // 8, 3); W, H = w + 2 * pad, h + 2 * pad; im, k = _ss(W, H); d = ImageDraw.Draw(im)
    fill = Image.new("RGBA", (W * k, H * k), (0, 0, 0, 0)); ImageDraw.Draw(fill).ellipse([pad * k * 0.3, pad * k * 0.3, (W - pad * 0.3) * k, (H - pad * 0.3) * k], fill=skin + (255,))
    im.alpha_composite(fill.filter(ImageFilter.GaussianBlur(pad * k * 0.35)))
    d.arc([pad * k, H * k * 0.15, (W - pad) * k, H * k * 0.75], 15, 165, fill=line + (255,), width=max(int(lw * k), 3))
    return im.resize((W, H), Image.LANCZOS)

def pads(box: tuple, kind: str) -> int:
    w = box[2] - box[0]; return max(w // 5, 4) if kind == "mouth" else max(w // 8, 3)
