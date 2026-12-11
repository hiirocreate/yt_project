"""画面の向きの切り替え(縦長ショート 1080x1920 / 横長の通常動画・総集編 1920x1080)。
描画モジュール(cards/render/キャラの配置)は画面サイズをモジュール変数で持つので、横長の動画を作る間だけ差し替え、終わったら戻す。"""
from __future__ import annotations
from contextlib import contextmanager

PORTRAIT, LANDSCAPE = (1080, 1920), (1920, 1080)

# 横長のキャラ配置: 左右の空き(レスの列の外側)に立つ。字幕帯は下部中央
LAND_LAYOUTS = {
    "left":   {"target_h": 760, "cx": 240, "bottom": 1060},
    "right":  {"target_h": 760, "cx": 1680, "bottom": 1060},
    "bottom": {"target_h": 760, "cx": 240, "bottom": 1060},
    "center": {"target_h": 820, "cx": 240, "bottom": 1066},
    "small":  {"target_h": 520, "cx": 1700, "bottom": 1060},
    "duo_left":  {"target_h": 700, "cx": 240, "bottom": 1060},
    "duo_right": {"target_h": 700, "cx": 1680, "bottom": 1060},
    "thread_left":  {"target_h": 520, "cx": 170, "bottom": 1070, "wait": True},    # まとめ風: レスの列の外側に全身で待機
    "thread_right": {"target_h": 520, "cx": 1750, "bottom": 1070, "wait": True},
    "talk_left":  {"target_h": 820, "cx": 330, "bottom": 1070, "side": -1},        # 喋る時は大きく(左右の端から飛び込む)
    "talk_right": {"target_h": 820, "cx": 1590, "bottom": 1070, "side": 1},
}
LAND_SUB_RECT = (420, 860, 1500, 1040)

def is_landscape() -> bool:
    from . import cards
    return cards.W > cards.H

@contextmanager
def use(kind: str):
    """kind: "portrait" | "landscape"。with の中だけ画面サイズと配置を切り替える。"""
    from . import cards, render
    from .character import layout as L, track as T
    saved = (cards.W, cards.H, render.W, render.H, L.W, L.H, dict(L.LAYOUTS), L.SUB_RECT, T.W, T.H, T.W_CANVAS)
    w, h = LANDSCAPE if kind == "landscape" else PORTRAIT
    try:
        cards.W, cards.H = w, h; render.W, render.H = w, h; L.W, L.H = w, h; T.W, T.H = w, h; T.W_CANVAS = w
        if kind == "landscape": L.LAYOUTS.clear(); L.LAYOUTS.update(LAND_LAYOUTS); L.SUB_RECT = LAND_SUB_RECT
        yield (w, h)
    finally:
        cards.W, cards.H, render.W, render.H, L.W, L.H, lay, L.SUB_RECT, T.W, T.H, T.W_CANVAS = saved
        L.LAYOUTS.clear(); L.LAYOUTS.update(lay)
