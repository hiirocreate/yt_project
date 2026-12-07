"""キャラクターの配置テンプレート(1080x1920)。字幕帯・図解カードと重ならないよう自動で縮小/非表示。"""
from __future__ import annotations

W, H = 1080, 1920
SUB_RECT = (90, 1270, 990, 1470)       # 字幕帯(ASS: 下端マージン24%付近)。キャラはこの上に収める
LAYOUTS = {   # target_h: キャラの高さ / cx: 水平中心 / bottom: 足元のy
    "left":   {"target_h": 820, "cx": 300, "bottom": 1262},
    "right":  {"target_h": 820, "cx": 780, "bottom": 1262},
    "bottom": {"target_h": 900, "cx": 540, "bottom": 1264},
    "center": {"target_h": 1000, "cx": 540, "bottom": 1266},
    "small":  {"target_h": 520, "cx": 840, "bottom": 1262},
    "duo_left":  {"target_h": 620, "cx": 285, "bottom": 1262},      # 掛け合い: 2人並び(上部は図解用に空ける)
    "duo_right": {"target_h": 620, "cx": 795, "bottom": 1262},
    "thread_left":  {"target_h": 400, "cx": 135, "bottom": 1890, "wait": True},   # まとめ風: レスを読んでいる間は両端の下に小さく全身で待機
    "thread_right": {"target_h": 400, "cx": 945, "bottom": 1890, "wait": True},
    "talk_left":  {"target_h": 930, "cx": 285, "bottom": 1262, "side": -1},       # まとめ風: 喋る時は画面中段に大きく(左右の端から飛び込んでくる)
    "talk_right": {"target_h": 930, "cx": 795, "bottom": 1262, "side": 1},
}
FALLBACK = {"center": ["bottom", "small"], "bottom": ["small"], "left": ["small", "right"], "right": ["small", "left"], "small": ["left", "right"],
            "duo_left": ["thread_left"], "duo_right": ["thread_right"], "talk_left": ["duo_left"], "talk_right": ["duo_right"]}
MIN_SCALE = 0.55

def rect_for(layout: str, canvas: tuple[int, int], scale: float = 1.0) -> tuple[float, float, float, float]:
    L = LAYOUTS[layout]; ch = L["target_h"] * scale; cw = ch * canvas[0] / canvas[1]
    return (L["cx"] - cw / 2, L["bottom"] - ch, L["cx"] + cw / 2, L["bottom"])

def overlap_ratio(a, b) -> float:
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0, min(a[3], b[3]) - max(a[1], b[1])); area = (a[2] - a[0]) * (a[3] - a[1])
    return (ix * iy) / area if area > 0 else 0.0

def resolve(layout: str, canvas: tuple[int, int], card_bbox: tuple | None, limit: float = 0.03) -> dict:
    """字幕帯/カードと重なる場合は8%ずつ縮小。MIN_SCALEでも重なるなら非表示(visible=False)で動画の可読性を優先。"""
    s = 1.0
    while s >= MIN_SCALE - 1e-6:
        r = rect_for(layout, canvas, s)
        if (layout.startswith(("thread_", "talk_")) or overlap_ratio(r, SUB_RECT) <= limit) and (card_bbox is None or max(overlap_ratio(r, card_bbox), overlap_ratio(card_bbox, r)) <= limit): return {"visible": True, "scale": s, "rect": r, "layout": layout}
        s -= 0.08
    return {"visible": False, "scale": 0.0, "rect": rect_for(layout, canvas, MIN_SCALE), "layout": layout}

def pick_layout(scene: dict, default: str, has_card: bool, idx: int, total: int) -> str:
    """指定が無ければ既定の位置。箇条書きなど図解が大きい場面だけ small。"""
    if scene.get("char_layout") in LAYOUTS: return scene["char_layout"]
    if has_card and (scene.get("on_screen") or {}).get("bullets"): return "small"
    return default                    # 基本は同じ位置に居続ける(場面ごとに左右へ飛ばない)

def resolve_any(layout: str, canvas: tuple[int, int], card_bbox: tuple | None) -> dict:
    """指定の配置で重なるなら、別の配置(小さめ・反対側)を試してからでないと消さない(キャラは基本いつも画面に居る)。"""
    for lay in [layout] + FALLBACK.get(layout, []):
        r = resolve(lay, canvas, card_bbox)
        if r["visible"]: return r
    return resolve(layout, canvas, card_bbox)
