"""手描き差分が無い場合の合成(procedural)。口形5種・まぶた。source='synth' として元画像と明確に区別して管理する。"""
from __future__ import annotations
from PIL import Image, ImageDraw, ImageFilter
from .imaging import skin_color

SHAPES = ("closed", "small", "open", "wide", "round")

def _ss(w, h, k=4): return Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0)), k

def mouth_patch(shape: str, box: tuple, skin: tuple, lip=(170, 70, 80), inner=(70, 20, 30)) -> Image.Image:
    """boxは口アンカー(x0,y0,x1,y1)。パッチは余白付きで肌色の下地(元の口を隠す)の上に口形を描く。"""
    w, h = box[2] - box[0], box[3] - box[1]; pad = max(w // 5, 4); W, H = w + 2 * pad, h + 2 * pad
    im, k = _ss(W, H); d = ImageDraw.Draw(im); cx, cy = W * k / 2, H * k / 2
    d.ellipse([pad * k * 0.4, pad * k * 0.4, (W - pad * 0.4) * k, (H - pad * 0.4) * k], fill=skin + (255,))     # 下地
    mw, mh = w * k, h * k
    if shape == "closed":
        d.arc([cx - mw * 0.42, cy - mh * 0.35, cx + mw * 0.42, cy + mh * 0.45], 15, 165, fill=lip + (255,), width=max(int(mh * 0.1), 3))
    elif shape == "small":
        rw, rh = mw * 0.22, mh * 0.2; d.ellipse([cx - rw, cy - rh, cx + rw, cy + rh], fill=inner + (255,), outline=lip + (255,), width=max(int(mh * 0.05), 2))
    elif shape == "open":
        rw, rh = mw * 0.32, mh * 0.46; d.ellipse([cx - rw, cy - rh, cx + rw, cy + rh], fill=inner + (255,), outline=lip + (255,), width=max(int(mh * 0.05), 2))
        d.ellipse([cx - rw * 0.6, cy + rh * 0.1, cx + rw * 0.6, cy + rh * 0.85], fill=(200, 90, 100, 255))        # 舌
    elif shape == "wide":
        rw, rh = mw * 0.46, mh * 0.2; d.ellipse([cx - rw, cy - rh, cx + rw, cy + rh], fill=inner + (255,), outline=lip + (255,), width=max(int(mh * 0.05), 2))
        d.rectangle([cx - rw * 0.8, cy - rh * 0.55, cx + rw * 0.8, cy - rh * 0.05], fill=(245, 245, 245, 255))      # 歯
    elif shape == "round":
        r = min(mw, mh) * 0.26; d.ellipse([cx - r, cy - r * 1.1, cx + r, cy + r * 1.1], fill=inner + (255,), outline=lip + (255,), width=max(int(mh * 0.05), 2))
    else: raise ValueError(shape)
    im = im.resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.6)); return im

def eyelid_patch(box: tuple, skin: tuple, lash=(40, 30, 40)) -> Image.Image:
    """閉じた目(まぶた): 肌色で目を覆い、まつげのラインを描く。"""
    w, h = box[2] - box[0], box[3] - box[1]; pad = max(w // 8, 3); W, H = w + 2 * pad, h + 2 * pad; im, k = _ss(W, H); d = ImageDraw.Draw(im)
    d.ellipse([pad * k * 0.5, pad * k * 0.5, (W - pad * 0.5) * k, (H - pad * 0.5) * k], fill=skin + (255,))
    d.arc([pad * k, H * k * 0.2, (W - pad) * k, H * k * 0.85], 200, 340, fill=lash + (255,), width=max(int(h * 0.12 * k), 4))
    return im.resize((W, H), Image.LANCZOS)

def pads(box: tuple, kind: str) -> int:
    w = box[2] - box[0]; return max(w // 5, 4) if kind == "mouth" else max(w // 8, 3)
