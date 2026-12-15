"""画像処理: 検査・背景透過・正規化・位置合わせ・差分領域の抽出。Pillow+numpyのみ（追加ライセンス不要）。"""
from __future__ import annotations
from collections import deque
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

MIN_SIDE, MAX_SIDE, MAX_BYTES = 640, 8192, 40 * 1024 * 1024
OK_FORMATS = {"PNG", "WEBP", "JPEG"}

class ImageRejected(ValueError):
    retryable = False     # 入力画像の問題は再試行しても直らない（即停止して管理画面へ通知）

def inspect(path: Path) -> dict:
    """取り込み画像の検査。ChatGPT生成画像を含むユーザー登録画像が正式入力。解像度不足/形式不正は拒否。"""
    if path.stat().st_size > MAX_BYTES: raise ImageRejected("ファイルが大きすぎます(40MB超)")
    try: im = Image.open(path); im.verify()
    except Exception as e: raise ImageRejected(f"画像として読み込めません: {type(e).__name__}")
    im = Image.open(path)
    if im.format not in OK_FORMATS: raise ImageRejected(f"未対応の形式です: {im.format}")
    w, h = im.size
    if min(w, h) < MIN_SIDE: raise ImageRejected(f"解像度が不足しています({w}x{h})。短辺{MIN_SIDE}px以上にしてください")
    if max(w, h) > MAX_SIDE: raise ImageRejected("画像が大きすぎます(8192px超)")
    return {"width": w, "height": h, "format": im.format, "has_alpha": has_transparency(im.convert("RGBA"))}

def load_rgba(path: Path) -> Image.Image:
    return Image.open(path).convert("RGBA")

def has_transparency(im: Image.Image) -> bool:
    a = np.asarray(im.getchannel("A")); return float((a < 250).mean()) > 0.02

def _border_bg(arr: np.ndarray) -> np.ndarray:
    edge = np.concatenate([arr[:8].reshape(-1, 3), arr[-8:].reshape(-1, 3), arr[:, :8].reshape(-1, 3), arr[:, -8:].reshape(-1, 3)])
    return np.median(edge, axis=0)

def _ringed_by_line(ys, xs, lum: np.ndarray, s: int) -> bool:
    """本物のすき間は髪の輪郭線(周りの髪より濃い線)に囲まれている。ハイライトは周りが髪の色だけで線が無い。周囲16方向のうち8割以上で線が見つかるか。"""
    h, w = lum.shape; d = max(3, int(max(h, w) / 200))
    y0, y1 = max(min(ys) * s - d, 0), min((max(ys) + 1) * s + d, h); x0, x1 = max(min(xs) * s - d, 0), min((max(xs) + 1) * s + d, w)
    m = np.zeros((y1 - y0, x1 - x0), bool)
    for y, x in zip(ys, xs): m[y * s - y0:(y + 1) * s - y0, x * s - x0:(x + 1) * s - x0] = True
    ring = (np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(2 * d + 1))) > 0) & ~m
    if not ring.any(): return False
    sub = lum[y0:y1, x0:x1]; ry, rx = np.where(ring & (sub <= min(175.0, float(np.median(sub[ring])) - 40)))
    if not len(ry): return False
    cy, cx = np.mean(ys) * s + s / 2 - y0, np.mean(xs) * s + s / 2 - x0
    sec = ((np.arctan2(ry - cy, rx - cx) + np.pi) / (2 * np.pi) * 16).astype(int) % 16
    return len(set(sec.tolist())) >= 13

def _hull(pts):
    pts = sorted(set(pts))
    if len(pts) < 3: return pts
    def half(seq):
        h = []
        for p in seq:
            while len(h) >= 2 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0: h.pop()
            h.append(p)
        return h
    lo, up = half(pts), half(pts[::-1]); return lo[:-1] + up[:-1]

def _has_inner_object(ys, xs, lum: np.ndarray | None, s: int) -> bool:
    """白い領域の中や、くぼみの中に黒いかたまり(黒目など)がある=キャラの一部(お面の目・白目など)。背景のすき間は髪に囲まれているだけで、中に黒い塊は無い。"""
    if lum is None: return False
    y0, x0 = min(ys), min(xs); hh, ww = max(ys) - y0 + 1, max(xs) - x0 + 1
    hull = Image.new("L", (ww, hh), 0); pts = [(x - x0, y - y0) for y, x in zip(ys, xs)]
    hp = _hull(pts)
    if len(hp) >= 3: ImageDraw.Draw(hull).polygon(hp, fill=255, outline=255)
    hm = np.asarray(hull) > 0; m = np.zeros((hh, ww), bool)
    for x, y in pts: m[y, x] = True
    H, W = lum.shape; blk = lum[y0 * s:(y0 + hh) * s, x0 * s:(x0 + ww) * s]
    bh, bw = blk.shape[0] // s, blk.shape[1] // s
    if not bh or not bw: return False
    mean = blk[:bh * s, :bw * s].reshape(bh, s, bw, s).mean(axis=(1, 3)); notch = (hm & ~m)[:bh, :bw]
    dark = int((notch & (mean < 70)).sum())
    return dark >= max(3, len(ys) * 0.025)

def _pocket_cells(cand: np.ndarray, outside: np.ndarray, s: int, h: int, w: int, lum: np.ndarray | None = None) -> tuple[np.ndarray, int]:
    """囲まれた背景(縮小グリッド上の候補)を選ぶ: ある程度の広さがあり(小さな白=ハイライトは残す)、大きすぎず(白い服の全面は残す)、
    外側の背景の近くにあるもの(髪の毛の束のすき間は輪郭の近く。白目のように顔の奥にある白は残す)。"""
    sh, sw = cand.shape; lab = np.zeros_like(cand); out = np.zeros_like(cand); n = 0; dq: deque = deque()
    r = max(int(np.ceil(max(h, w) * 0.08 / s)), 1)
    near = np.asarray(Image.fromarray((outside * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(2 * r + 1))) > 0
    for y0, x0 in zip(*np.where(cand)):
        if lab[y0, x0]: continue
        comp = [(y0, x0)]; lab[y0, x0] = True; dq.append((y0, x0))
        while dq:
            y, x = dq.popleft()
            for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= ny < sh and 0 <= nx < sw and cand[ny, nx] and not lab[ny, nx]: lab[ny, nx] = True; dq.append((ny, nx)); comp.append((ny, nx))
        area = len(comp) * s * s; ys, xs = zip(*comp)
        if h * w * 0.0003 <= area <= h * w * 0.03 and near[list(ys), list(xs)].any() and not _has_inner_object(ys, xs, lum, s) and (lum is None or _ringed_by_line(ys, xs, lum, s)):
            out[list(ys), list(xs)] = True; n += 1
    return out, n

def clear_enclosed_white(im: Image.Image) -> tuple[Image.Image, int]:
    """もともと透過PNGの絵でも、髪のすき間などが白いまま塗られていたら透明にする(白い背景が残っているだけの所)。"""
    arr = np.asarray(im.convert("RGBA")); rgb = arr[..., :3].astype(np.int16); a = arr[..., 3]; h, w = a.shape; s = max(1, int(max(h, w) / 360))
    white = (a > 200) & (rgb.min(axis=2) >= 245) & ((rgb.max(axis=2) - rgb.min(axis=2)) <= 8)
    ph, pw = -h % s, -w % s
    blk = lambda m, f: getattr(np.pad(m, ((0, ph), (0, pw)), constant_values=False).reshape((h + ph) // s, s, (w + pw) // s, s), f)(axis=(1, 3))
    pockets, n = _pocket_cells(blk(white, "all"), blk(a < 40, "any"), s, h, w, np.where(a > 200, rgb.mean(axis=2), 255.0))
    if not n: return im, 0
    m = np.kron(pockets, np.ones((s, s), bool))[:h, :w]
    m = (np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 0) & white      # 白い所だけ縁まで広げる
    na = np.where(m, 0, a).astype(np.uint8); out = im.convert("RGBA").copy(); out.putalpha(Image.fromarray(na).filter(ImageFilter.GaussianBlur(0.5)))
    return out, n

def matte(im: Image.Image, tol: float = 34.0, soft: float = 18.0) -> tuple[Image.Image, dict]:
    """背景透過。既に透過PNGならそのまま。単色/ほぼ単色背景は『縁から連結する背景色領域』を透過(キャラ内部の同色は残す)。複雑な背景は rembg(任意) か手動補正が必要。"""
    im = im.convert("RGBA")
    if has_transparency(im):                                    # 透過PNG: そのまま使う。ただし髪のすき間などに残った白い背景は抜く
        im2, n = clear_enclosed_white(im); return im2, {"method": "existing_alpha", "ok": True, "enclosed_bg": n}
    rgb = np.asarray(im.convert("RGB")).astype(np.float32); bg = _border_bg(rgb)
    # 縁の色のばらつきが大きい=単色背景ではない
    edge_std = float(np.std(np.concatenate([rgb[:6].reshape(-1, 3), rgb[-6:].reshape(-1, 3)]), axis=0).mean())
    dist = np.sqrt(((rgb - bg) ** 2).sum(axis=2)); h, w = dist.shape; s = max(1, int(max(h, w) / 360))
    # 輪郭線を「壁」にして縁から塗りつぶす。白いキャラ×白背景でも線で止まるよう、①線を少し太らせて隙間を塞ぎ ②縮小時は1画素でも線があれば壁(間引きで細い線を見落とさない)
    k = max(3, int(max(h, w) / 300)) | 1
    wall = np.asarray(Image.fromarray(((dist >= tol) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(k))) > 0
    ph, pw = -h % s, -w % s; wp = np.pad(wall, ((0, ph), (0, pw)), constant_values=False)
    small = ~wp.reshape(wp.shape[0] // s, s, wp.shape[1] // s, s).any(axis=(1, 3)); sh, sw = small.shape; seen = np.zeros_like(small, bool); dq: deque = deque()
    for x in range(sw):
        for y in (0, sh - 1):
            if small[y, x] and not seen[y, x]: seen[y, x] = True; dq.append((y, x))
    for y in range(sh):
        for x in (0, sw - 1):
            if small[y, x] and not seen[y, x]: seen[y, x] = True; dq.append((y, x))
    while dq:                                                  # 縮小画像上でBFS（高速）
        y, x = dq.popleft()
        for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
            if 0 <= ny < sh and 0 <= nx < sw and small[ny, nx] and not seen[ny, nx]: seen[ny, nx] = True; dq.append((ny, nx))
    bgmask = np.kron(seen, np.ones((s, s), bool))[:h, :w]
    # 髪の毛の内側などに閉じ込められた背景(縁とつながらない背景)も拾う: 背景色とほぼ完全に同じ色で、ある程度の広さがある領域。
    # キャラ自身の白(髪・服・ハイライト)は背景色ぴったりにはならないか、ごく小さいので残る。大きすぎる領域(白い服の全面など)は念のため残す。
    exact = ~wp.reshape(wp.shape[0] // s, s, wp.shape[1] // s, s).any(axis=(1, 3)) & np.pad(dist < 4.0, ((0, ph), (0, pw)), constant_values=False).reshape(sh, s, sw, s).all(axis=(1, 3))
    pockets, n_pockets = _pocket_cells(exact & ~seen, seen, s, h, w, rgb.mean(axis=2))
    bgmask |= np.kron(pockets, np.ones((s, s), bool))[:h, :w]
    # 線の所まで背景を戻す: 太らせる前の本当の線(raw)を越えないように1画素ずつ広げる(白っぽい髪の中まで食い込まない)
    raw = dist >= tol * 0.6
    for _ in range(k + 2 * s):
        g = bgmask.copy(); g[1:] |= bgmask[:-1]; g[:-1] |= bgmask[1:]; g[:, 1:] |= bgmask[:, :-1]; g[:, :-1] |= bgmask[:, 1:]
        g &= ~raw; 
        if (g == bgmask).all(): break
        bgmask = g
    edge = np.asarray(Image.fromarray((bgmask * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 0       # 線の外側1画素(アンチエイリアスの半透明部分)
    near = np.asarray(Image.fromarray(np.clip(dist, 0, 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))).astype(np.float32)   # 近くの線(前景)の濃さ
    a_est = np.clip(dist / np.maximum(near, tol), 0, 1)                                                          # 背景とその線の混ざり具合 = 不透明度
    alpha = np.where(bgmask, np.clip((dist - 2.0) / np.maximum(near, tol), 0, 1) ** 1.2, np.where(edge, np.maximum(a_est, 0.0), 1.0))
    alpha = np.where(bgmask & (dist < 3.0), 0.0, alpha)
    # 色の「混ざり」を戻す(白いフリンジを消す): 前景色 = 背景 + (観測色 - 背景) / 不透明度
    part = (alpha > 0.02) & (alpha < 0.98)
    un = rgb.copy(); un[part] = np.clip(bg + (rgb[part] - bg) / alpha[part, None], 0, 255)
    a_img = Image.fromarray((alpha * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.5))
    out = Image.fromarray(un.astype(np.uint8), "RGB").convert("RGBA"); out.putalpha(a_img)
    fg = float((np.asarray(a_img) > 128).mean())
    ok = edge_std < 18 and 0.05 < fg < 0.95                    # 背景が単色で、前景が適正な割合
    return out, {"method": "flood_bg", "ok": ok, "bg": [int(v) for v in bg], "foreground_ratio": round(fg, 3), "edge_std": round(edge_std, 1), "enclosed_bg": n_pockets,
                 "note": "" if ok else "背景が複雑な可能性があります。透過PNGで再登録するか、ChatGPTで『背景透過』を指定して再生成してください"}

def alpha_bbox(im: Image.Image, thr: int = 24) -> tuple[int, int, int, int]:
    a = np.asarray(im.getchannel("A")) > thr
    if not a.any(): raise ImageRejected("キャラクター領域を検出できません（全面透明）")
    ys, xs = np.where(a); return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1

def normalize(im: Image.Image, pad_frac: float = 0.04) -> tuple[Image.Image, tuple]:
    """キャラ領域で切り出し、余白を付けた基準キャンバスにする。戻り値の bbox は元画像上の位置。"""
    x0, y0, x1, y1 = alpha_bbox(im); w, h = x1 - x0, y1 - y0; p = int(max(w, h) * pad_frac)
    canvas = Image.new("RGBA", (w + 2 * p, h + 2 * p), (0, 0, 0, 0)); canvas.paste(im.crop((x0, y0, x1, y1)), (p, p)); return canvas, (x0, y0, x1, y1)

def _gray_small(im: Image.Image, size: int = 256) -> np.ndarray:
    bg = Image.new("RGBA", im.size, (128, 128, 128, 255)); bg.alpha_composite(im)
    return np.asarray(bg.convert("L").resize((size, size), Image.BILINEAR)).astype(np.float32)

def align_to(base: Image.Image, variant: Image.Image) -> tuple[Image.Image, dict]:
    """差分画像をbaseキャンバスへ位置合わせ。①透過領域のbbox同士でスケール/平行移動 ②位相相関で平行移動を微調整。ChatGPTの差分は位置・倍率が微妙にずれるため必須。"""
    bx0, by0, bx1, by1 = alpha_bbox(base); vx0, vy0, vx1, vy1 = alpha_bbox(variant)
    s = ((bx1 - bx0) / (vx1 - vx0) + (by1 - by0) / (vy1 - vy0)) / 2
    v = variant.resize((max(1, round(variant.width * s)), max(1, round(variant.height * s))), Image.LANCZOS)
    ox = round(bx0 - vx0 * s); oy = round(by0 - vy0 * s)
    out = Image.new("RGBA", base.size, (0, 0, 0, 0)); out.paste(v, (ox, oy), v)
    # 位相相関で微調整（±12px）
    a, b = _gray_small(base), _gray_small(out)
    F = np.fft.fft2(a - a.mean()) * np.conj(np.fft.fft2(b - b.mean())); r = np.fft.ifft2(F / (np.abs(F) + 1e-6)).real
    py, px = np.unravel_index(np.argmax(r), r.shape); n = a.shape[0]
    sy = py if py < n // 2 else py - n; sx = px if px < n // 2 else px - n
    dx = int(round(sx * base.width / n)); dy = int(round(sy * base.height / n))
    if abs(dx) <= 12 and abs(dy) <= 12 and (dx or dy):
        shifted = Image.new("RGBA", base.size, (0, 0, 0, 0)); shifted.paste(out, (dx, dy), out); out = shifted
    else: dx = dy = 0
    res = float(np.abs(_gray_small(base, 400) - _gray_small(out, 400)).mean())          # 透過部は同一灰色で合成して比較
    return out, {"scale": round(s, 4), "dx": ox + dx, "dy": oy + dy, "residual": round(res, 2)}

def label_boxes(mask: np.ndarray, min_area: int = 40) -> list[tuple[int, int, int, int]]:
    """二値マスクの連結成分のbbox(x0,y0,x1,y1)。縮小して数えるため高速。"""
    h, w = mask.shape; s = max(1, max(h, w) // 300); m = mask[::s, ::s]; sh, sw = m.shape; seen = np.zeros_like(m, bool); out = []
    for y in range(sh):
        for x in range(sw):
            if m[y, x] and not seen[y, x]:
                dq = deque([(y, x)]); seen[y, x] = True; x0 = x1 = x; y0 = y1 = y; cnt = 0
                while dq:
                    cy, cx = dq.popleft(); cnt += 1; x0, x1, y0, y1 = min(x0, cx), max(x1, cx), min(y0, cy), max(y1, cy)
                    for ny, nx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                        if 0 <= ny < sh and 0 <= nx < sw and m[ny, nx] and not seen[ny, nx]: seen[ny, nx] = True; dq.append((ny, nx))
                if cnt * s * s >= min_area: out.append((x0 * s, y0 * s, min((x1 + 1) * s, w), min((y1 + 1) * s, h)))
    return out

def diff_boxes(base: Image.Image, variant: Image.Image, thr: float = 30.0, grow: int = 9, roi: tuple | None = None, open_k: int = 5) -> list[tuple[int, int, int, int]]:
    """baseとの差分領域(口/目/表情が変わった箇所)。ROI(顔の範囲)に限定し、細い輪郭ズレ(opening)を除去してから近接クラスタをまとめる。"""
    def comp(im):
        bg = Image.new("RGBA", im.size, (128, 128, 128, 255)); bg.alpha_composite(im.convert("RGBA")); return np.asarray(bg.convert("RGB")).astype(np.int16)
    d = np.abs(comp(base) - comp(variant)).max(axis=2); m = d > thr
    if roi:
        r = np.zeros_like(m); r[roi[1]:roi[3], roi[0]:roi[2]] = True; m &= r
    mimg = Image.fromarray((m * 255).astype(np.uint8))
    if open_k > 1: mimg = mimg.filter(ImageFilter.MinFilter(open_k)).filter(ImageFilter.MaxFilter(open_k))
    mimg = mimg.filter(ImageFilter.MaxFilter(grow if grow % 2 else grow + 1))
    boxes = label_boxes(np.asarray(mimg) > 0, min_area=30)
    return sorted(boxes, key=lambda b: -(b[2] - b[0]) * (b[3] - b[1]))

def union(boxes) -> tuple[int, int, int, int]:
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)

def pad_box(b, p: int, size) -> tuple[int, int, int, int]:
    return max(b[0] - p, 0), max(b[1] - p, 0), min(b[2] + p, size[0]), min(b[3] + p, size[1])

def feather_patch(variant: Image.Image, base: Image.Image, box, feather: int = 6) -> Image.Image:
    """variantのboxを切り出し、周囲を羽根状に透明化したパッチ(RGBA)。差分の無い画素は透明にして、下絵(base)になじませる。"""
    crop = variant.crop(box).convert("RGBA"); bc = base.crop(box).convert("RGBA")
    d = np.abs(np.asarray(crop).astype(np.int16)[..., :3] - np.asarray(bc).astype(np.int16)[..., :3]).max(axis=2)
    m = Image.fromarray(((d > 10) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(feather / 2))
    edge = Image.new("L", crop.size, 0); w, h = crop.size; inner = Image.new("L", (max(w - 2 * feather, 1), max(h - 2 * feather, 1)), 255); edge.paste(inner, (feather, feather)); edge = edge.filter(ImageFilter.GaussianBlur(feather / 2))
    alpha = np.minimum(np.asarray(m), np.asarray(edge)); crop.putalpha(Image.fromarray(alpha)); return crop

def skin_color(base: Image.Image, box) -> tuple[int, int, int]:
    """box周辺(リング)の中央値色。口/まぶたの合成で肌色を作る。"""
    x0, y0, x1, y1 = pad_box(box, max((box[2] - box[0]) // 2, 6), base.size); arr = np.asarray(base.convert("RGBA").crop((x0, y0, x1, y1))).reshape(-1, 4)
    arr = arr[arr[:, 3] > 200]
    return tuple(int(v) for v in np.median(arr[:, :3], axis=0)) if len(arr) else (240, 200, 180)


def region_diff(base: Image.Image, other: Image.Image, box: tuple) -> float:
    """box内の平均色差(0〜255)。ポーズ差分で顔が動いていないかの判定に使う。"""
    def arr(im):
        bg = Image.new("RGBA", im.size, (128, 128, 128, 255)); bg.alpha_composite(im.convert("RGBA")); return np.asarray(bg.convert("RGB").crop(box)).astype(np.int16)
    a, b = arr(base), arr(other); return float(np.abs(a - b).mean()) if a.size else 999.0


def same_frame(base_canvas: Image.Image, variant_raw: Image.Image, base_raw_size: tuple, bbox: tuple, pad: int) -> tuple[Image.Image, dict] | None:
    """差分が基本イラストと同じ画像サイズ(=AI編集や同じ構図で書き出したもの)なら、基本と同じ切り出しを当てる(腕が広がっても拡大縮小しない)。"""
    if variant_raw.size != tuple(base_raw_size): return None
    out = Image.new("RGBA", base_canvas.size, (0, 0, 0, 0)); out.paste(variant_raw.crop(tuple(bbox)), (pad, pad))
    res = float(np.abs(_gray_small(base_canvas, 400) - _gray_small(out, 400)).mean())
    return out, {"scale": 1.0, "dx": 0, "dy": 0, "residual": round(res, 2), "method": "same_frame"}


def line_style(canvas: Image.Image, face: tuple | None = None) -> dict:
    """キャラの線画の色と太さ(漫符を画風に合わせるため)。線=不透明で暗い画素。太さは顔付近の暗い画素の連続長の中央値。"""
    a = np.asarray(canvas.convert("RGBA")).astype(np.int16); rgb, al = a[..., :3], a[..., 3]
    lum = rgb.mean(axis=2); dark = (al > 200) & (lum < 90)
    col = tuple(int(x) for x in np.median(rgb[dark], axis=0)) if dark.sum() > 50 else (40, 30, 30)
    reg = dark[face[1]:face[3], face[0]:face[2]] if face else dark
    runs = []
    for row in reg[:: max(reg.shape[0] // 60, 1)]:
        n = 0
        for v in row:
            if v: n += 1
            elif n: runs.append(n); n = 0
    w = float(np.median([r for r in runs if r < 40])) if runs else 3.0
    sat = float(np.mean(np.max(rgb[al > 200], axis=1) - np.min(rgb[al > 200], axis=1))) / 255 if (al > 200).any() else 0.4
    return {"line_rgb": list(col), "line_w": max(w, 1.5), "saturation": round(sat, 3)}
