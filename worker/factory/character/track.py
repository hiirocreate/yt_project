"""キャラクタートラックの描画(RGBAフレーム列)。モデルデータ(model.json+画像)から独立した描画側。フレームは1080x1920上の「使用領域(viewport)」だけを出力し、ffmpegのoverlayで合成する。"""
from __future__ import annotations
import math
from dataclasses import dataclass
from pathlib import Path
import numpy as np
from PIL import Image
from . import layout as L, lipsync, motion

W, H = L.W, L.H

SWAP_OUT, SWAP_IN = 0.28, 0.38        # 配置替え: 出ていく時間(前の場面の最後) / 入ってくる時間(次の場面の最初)
W_CANVAS = 1080

class Puppet:
    """モデルを読み込み、表示サイズに合わせて縮小して保持(毎フレームの重い処理を避ける)。"""
    def __init__(self, model: dict, d: Path, work_h: int = 1100):
        self.model = model; cw, ch = model["canvas"]; self.k = min(work_h / ch, 1.0); self.size = (max(int(cw * self.k), 1), max(int(ch * self.k), 1)); self.d = d
        self.base = self._img(model["base"]); self.pivot = (model["pivot"][0] * self.k, model["pivot"][1] * self.k)
        self.mouth = {s: self._patch(m) for s, m in model.get("mouths", {}).items() if m.get("file")}
        self.eyes = [self._patch(e) for e in model.get("eyes_closed", [])]
        self.expr = {n: self._patch(e) for n, e in model.get("expressions", {}).items()}
        self.pose = {n: self._img(p["file"]) for n, p in model.get("poses", {}).items()}
        self.parts = sorted([(p.get("z", 10), self._patch(p)) for p in model.get("parts", [])], key=lambda t: t[0])
        self.static = model.get("meta", {}).get("fallback_level") == "static"
        from .fx import Effects
        face = model.get("anchors", {}).get("face"); eyes = [[v * self.k for v in e["box"]] for e in model.get("eyes_closed", []) if e.get("box")]
        self.fx = Effects(self.size, [v * self.k for v in face] if face else None, self.base, eyes, style=model.get("meta", {}).get("fx_style"), scale=self.k)
        self.fx_baked = {n for n, e in model.get("expressions", {}).items() if e.get("fx_baked")}; self.fx_enabled = True

    def _img(self, name: str) -> Image.Image:
        im = Image.open(self.d / name).convert("RGBA"); return im.resize(self.size, Image.LANCZOS) if self.k < 1 else im
    def _patch(self, spec: dict):
        im = Image.open(self.d / spec["file"]).convert("RGBA"); b = spec["box"]; sc = float(spec.get("scale", 1.0)) or 1.0     # 管理画面で調整したサイズ(倍率)
        w, h = max(int(im.width * self.k * sc), 1), max(int(im.height * self.k * sc), 1)
        return (im.resize((w, h), Image.LANCZOS) if (self.k < 1 or sc != 1.0) else im, (int(b[0] * self.k), int(b[1] * self.k)))

    @staticmethod
    def _paste(dst: Image.Image, patch: tuple, alpha: float = 1.0):
        im, (x, y) = patch
        if alpha < 0.999: im = im.copy(); im.putalpha(im.getchannel("A").point(lambda v, a=alpha: int(v * a)))
        dst.alpha_composite(im, (max(x, 0), max(y, 0))) if x >= 0 and y >= 0 and x + im.width <= dst.width and y + im.height <= dst.height else dst.paste(im, (x, y), im)

    def compose(self, mouth_w: np.ndarray | None, blink: float, expr: str | None, pose: tuple | None, fx_t: float | None = None) -> Image.Image:
        f = self._compose(mouth_w, blink, expr, pose)
        if fx_t is not None and self.fx_enabled and expr not in self.fx_baked:    # 漫符(顔色・怒りマーク・汗など)。AIが画風どおり描いた表情ならそちらを使う
            f = self.fx.apply(f, expr, fx_t)
        return f

    def _compose(self, mouth_w: np.ndarray | None, blink: float, expr: str | None, pose: tuple | None) -> Image.Image:
        f = self.base.copy()
        if pose and pose[0] in self.pose and pose[1] >= 0.5: f = self.pose[pose[0]].copy()       # ポーズ差分はフェードせずパッと切り替える
        if self.static: return f
        if expr and expr not in self.expr:
            from .motion import EXPR_FALLBACK
            expr = next((x for x in EXPR_FALLBACK.get(expr, []) if x in self.expr), None)
        if expr and expr in self.expr: self._paste(f, self.expr[expr])
        if blink > 0.15 and self.eyes:
            for e in self.eyes: self._paste(f, e, min(blink * 1.6, 1.0))
        if mouth_w is not None:
            for i, s in enumerate(lipsync.SHAPES):
                w = float(mouth_w[i])
                if w > 0.06 and s in self.mouth: self._paste(f, self.mouth[s], w)
        for _, p in self.parts: self._paste(f, p)
        return f

@dataclass
class SceneTL:
    start: float; end: float; emotion: str = "neutral"; gesture: str = "idle"; layout: str = "left"; visible: bool = True; scale: float = 1.0

def _affine(rot_deg: float, scale: float, pivot, dest):
    """出力座標→入力座標のPIL affine係数。入力→出力: 平行移動(dest) ∘ 回転 ∘ 拡大 (pivot基準)。"""
    th = math.radians(rot_deg); c, s = math.cos(th), math.sin(th); inv = 1 / scale
    a, b, d_, e = c * inv, s * inv, -s * inv, c * inv
    return (a, b, pivot[0] - (a * dest[0] + b * dest[1]), d_, e, pivot[1] - (d_ * dest[0] + e * dest[1]))

class Track:
    def __init__(self, puppet: Puppet, scenes: list[SceneTL], mouth_w: np.ndarray, fps: int, duration: float, seed: int = 1):
        self.p, self.scenes, self.mw, self.fps, self.dur = puppet, scenes, mouth_w, fps, duration; self.n = int(round(duration * fps)); self.blinks = motion.blink_schedule(duration, seed)
        self.target_h = {k: v["target_h"] for k, v in L.LAYOUTS.items()}; self.plan = [self._state(f) for f in range(self.n)]
        rects = [r for r in (st["rect"] for st in self.plan) if r]
        if rects:
            x0 = max(int(min(r[0] for r in rects)) - 4, 0); y0 = max(int(min(r[1] for r in rects)) - 4, 0); x1 = min(int(max(r[2] for r in rects)) + 4, W); y1 = min(int(max(r[3] for r in rects)) + 4, H)
            self.view = (x0, y0, x1 - x0 + (x1 - x0) % 2, y1 - y0 + (y1 - y0) % 2)
        else: self.view = None

    def _scene_at(self, t: float) -> tuple[int, SceneTL]:
        for i, s in enumerate(self.scenes):
            if s.start <= t < s.end: return i, s
        return len(self.scenes) - 1, self.scenes[-1]

    def _state(self, f: int) -> dict:
        t = (f + 0.5) / self.fps; i, s = self._scene_at(t)
        if not s.visible: return {"t": t, "visible": False, "rect": None, "scene": i}
        prev_vis = i > 0 and self.scenes[i - 1].visible; next_vis = i + 1 < len(self.scenes) and self.scenes[i + 1].visible
        m = motion.gesture(s.gesture, min(max((t - s.start - 0.25) / min(max(s.end - s.start - 0.3, 0.4), 1.6), 0), 1) if s.gesture != "idle" and t - s.start >= 0.25 and (t - s.start - 0.25) < 1.6 else -1, t) if s.gesture != "idle" and 0 <= (t - s.start - 0.25) < 1.6 else motion.idle(t)
        alpha, ed, es = 1.0, 0.0, 1.0
        if not prev_vis and t - s.start < 0.45: a = motion.enter((t - s.start) / 0.45); alpha, ed, es = a["alpha"], a["dy_frac"], a["scale"]
        elif not next_vis and s.end - t < 0.35: a = motion.exit_(1 - (s.end - t) / 0.35); alpha, ed, es = a["alpha"], a["dy_frac"], a["scale"]
        th = self.target_h[s.layout] * s.scale; lay = L.LAYOUTS[s.layout]; cx0, by0 = lay["cx"], lay["bottom"]; moving = False
        side = -1 if lay["cx"] < W_CANVAS / 2 else 1
        nxt = self.scenes[i + 1] if next_vis else None
        if nxt is not None and nxt.layout != s.layout and s.end - t < SWAP_OUT:              # 配置が変わる直前: 今の場所から画面外へ出ていく
            q = 1 - (s.end - t) / SWAP_OUT; moving = True
            if lay.get("wait"):                                                               # 待機(下の端) → ぴょんと跳ねて下へ消える
                by0 = lay["bottom"] - th * 0.25 * math.sin(math.pi * min(q * 1.6, 1)) + max(q - 0.55, 0) / 0.45 * (th * 1.15); cx0 += side * 40 * q
            else: cx0 += side * (q * q) * (th * 0.75 + 300)                                   # 喋り終わり → 横へ画面外に出ていく
        elif prev_vis and self.scenes[i - 1].layout != s.layout and t - s.start < SWAP_IN:   # 配置が変わった直後: 画面外から入ってくる
            q = (t - s.start) / SWAP_IN; e = motion._ease_out_back(q); moving = True
            if lay.get("wait"): by0 = lay["bottom"] + (1 - e) * (th * 1.1)                    # 下の端から、小さくなってぴょんと跳ねて戻ってくる
            else: cx0 += side * (1 - e) * (th * 0.75 + 300)                                  # 画面中段の左右の端から飛び込んでくる
        sc = th / self.p.size[1] * m["scale"] * es
        cx = cx0 + m["dx"]; by = by0 + m["dy"] + ed * th
        w, h = self.p.size; px, py = self.p.pivot
        corners = [(-px, -py), (w - px, -py), (w - px, h - py), (-px, h - py)]; th_r = math.radians(m["rot"]); c, sn = math.cos(th_r), math.sin(th_r)
        pts = [(cx + (x * c - y * sn) * sc, by + (x * sn + y * c) * sc) for x, y in corners]
        rect = (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
        return {"t": t, "visible": True, "rect": rect, "scene": i, "cx": cx, "by": by, "scale": sc, "rot": m["rot"], "alpha": alpha, "pose": (m["pose"], m["pose_alpha"]) if m["pose"] else None,
                "expr": None if s.emotion in ("neutral",) else s.emotion, "entering": (not prev_vis and t - s.start < 0.45) or moving, "exiting": (not next_vis and s.end - t < 0.35) or moving, "peek": False}

    def frames(self):
        """viewport(x0,y0,w,h)サイズのRGBAフレームのバイト列を順に返す。キャラ非表示のフレームは透明。"""
        if not self.view: return
        vx, vy, vw, vh = self.view; blank = bytes(vw * vh * 4); last_key, last = None, None
        for f, st in enumerate(self.plan):
            if not st["visible"]: yield blank; continue
            mw = self.mw[f] if f < len(self.mw) else None; bl = motion.blink_amount(self.blinks, st["t"])
            key = (None if mw is None else tuple(np.round(mw, 1).tolist()), round(bl, 1), st["expr"], st["pose"] and (st["pose"][0], round(st["pose"][1], 2)),
                   round(st["t"] - self.scenes[st["scene"]].start, 1) if st["expr"] else 0, round(st["rot"], 2), round(st["scale"], 3), round(st["cx"], 1), round(st["by"], 1), round(st["alpha"], 2))
            if key == last_key: yield last; continue                      # 前のフレームと同じ見た目なら描き直さない(待機中・口を保っている間など。横長の長い動画で大幅に速くなる)
            sprite = self.p.compose(self.mw[f] if f < len(self.mw) else None, motion.blink_amount(self.blinks, st["t"]), st["expr"], st["pose"], fx_t=st["t"] - self.scenes[st["scene"]].start)
            coef = _affine(st["rot"], st["scale"], self.p.pivot, (st["cx"] - vx, st["by"] - vy))
            out = sprite.transform((vw, vh), Image.AFFINE, coef, resample=Image.BICUBIC)
            if st["alpha"] < 0.999: out.putalpha(out.getchannel("A").point(lambda v, a=st["alpha"]: int(v * a)))
            last_key, last = key, out.tobytes(); yield last

def build_timeline(scenes_in: list[dict], durs: list[float], default_layout: str, canvas: tuple[int, int], cards: list[tuple | None], xf: float = 0.0) -> list[SceneTL]:
    """scenes_in: 台本の scene(emotion/gesture/char_layout/char_visible/on_screen)。カード領域とのかぶりで縮小/非表示を決める。"""
    t = 0.0; raw = []
    for s, d in zip(scenes_in, durs): raw.append({"start": t, "end": t + d, "emotion": s.get("emotion"), "gesture": s.get("gesture"), "char_layout": s.get("char_layout"), "visible": s.get("char_visible", True), "on_screen": s.get("on_screen")}); t += d
    planned = motion.plan_scenes(raw); out = []
    for i, (p, card) in enumerate(zip(planned, cards)):
        lay = L.pick_layout(p, default_layout, bool(card), i, len(planned)); res = L.resolve_any(lay, canvas, card); lay = res["layout"]
        out.append(SceneTL(p["start"], p["end"], p["emotion"], p["gesture"], lay, bool(p["visible"]) and res["visible"], res["scale"] or 1.0))
    return out


class MultiTrack:
    """掛け合い: 複数キャラのトラックを1つの透過映像に合成。話していないキャラは少し暗く・小さく見せ、話し手を目立たせる。"""
    def __init__(self, tracks: list[tuple[str, "Track"]], speaking: list[tuple[float, float, str]], fps: int):
        self.tracks = [(r, t) for r, t in tracks if t.view]; self.speaking, self.fps = speaking, fps
        if not self.tracks: self.view = None; return
        xs = [t.view for _, t in self.tracks]; x0 = min(v[0] for v in xs); y0 = min(v[1] for v in xs); x1 = max(v[0] + v[2] for v in xs); y1 = max(v[1] + v[3] for v in xs)
        self.view = (x0, y0, x1 - x0 + (x1 - x0) % 2, y1 - y0 + (y1 - y0) % 2); self.n = max(t.n for _, t in self.tracks)

    def who(self, t: float) -> str | None:
        for a, b, r in self.speaking:
            if a - 0.05 <= t <= b + 0.15: return r
        return None

    def frames(self):
        if not self.view: return
        vx, vy, vw, vh = self.view; gens = [(r, t, t.frames()) for r, t in self.tracks]; last_key, last = None, None
        for f in range(self.n):
            active = self.who((f + 0.5) / self.fps); raws = []
            for r, t, g in gens:
                try: raws.append(next(g))
                except StopIteration: raws.append(None)
            same = last is not None and last_key[0] == active and all(a is b for a, b in zip(raws, last_key[1]))   # 各キャラのフレームが前と同じオブジェクト=同じ見た目
            if same: yield last; continue
            canvas = Image.new("RGBA", (vw, vh), (0, 0, 0, 0))
            for (r, t, g), raw in zip(gens, raws):
                if raw is None: continue
                tvx, tvy, tvw, tvh = t.view; im = Image.frombytes("RGBA", (tvw, tvh), raw)
                if active and r != active:                      # 聞き役は少し暗く
                    rgb = im.convert("RGB").point(lambda v: int(v * 0.78)); im = Image.merge("RGBA", (*rgb.split(), im.getchannel("A")))
                canvas.alpha_composite(im, (tvx - vx, tvy - vy))
            last_key, last = (active, raws), canvas.tobytes(); yield last
