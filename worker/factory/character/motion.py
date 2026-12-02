"""表情・モーション制御。台本の感情/ジェスチャーに合わせて選択し、過剰な動きと頻繁な表情変更を抑える。感情推定に失敗した場合は通常表情。"""
from __future__ import annotations
import math, random

EMOTIONS = ("neutral", "smile", "surprise", "confused", "serious", "sad", "angry", "cry", "depressed", "panic", "smug", "mock")
# 差分が未登録のときに代わりに使う表情（無ければ通常顔）
EXPR_FALLBACK = {"cry": ["sad"], "depressed": ["sad", "confused"], "panic": ["surprise", "confused"], "smug": ["smile"], "mock": ["smug", "smile"], "sad": ["depressed"], "surprise": ["panic"]}
GESTURES = ("idle", "explain", "point", "think", "surprise", "joy", "trouble")
EMOTION_ALIAS = {"通常": "neutral", "笑顔": "smile", "驚き": "surprise", "困惑": "confused", "真剣": "serious", "悲しみ": "sad", "怒り": "angry", "泣き": "cry", "泣き顔": "cry", "落ち込み": "depressed", "焦り": "panic", "ドヤ顔": "smug", "ドヤ": "smug", "得意げ": "smug", "嘲り": "mock", "あざけり": "mock", "馬鹿にする": "mock", "煽り": "mock", "smirk": "smug", "proud": "smug", "mocking": "mock", "crying": "cry", "sadness": "sad", "nervous": "panic", "anxious": "panic", "down": "depressed", "normal": "neutral", "happy": "smile", "surprised": "surprise"}
DEFAULT_GESTURE = {"neutral": "explain", "smile": "joy", "surprise": "surprise", "confused": "trouble", "serious": "explain", "sad": "trouble", "angry": "explain", "cry": "trouble", "depressed": "trouble", "panic": "surprise", "smug": "joy", "mock": "point"}
MIN_EXPR_GAP = 2.5          # 表情変更の最短間隔(秒)
MIN_GESTURE_GAP = 4.0       # ジェスチャーの最短間隔(秒)

def norm_emotion(e) -> str:
    e = EMOTION_ALIAS.get(str(e or "").strip(), str(e or "").strip().lower()); return e if e in EMOTIONS else "neutral"

def norm_gesture(g, emotion: str = "neutral") -> str:
    g = str(g or "").strip().lower(); return g if g in GESTURES else DEFAULT_GESTURE.get(emotion, "idle")

def plan_scenes(scenes: list[dict]) -> list[dict]:
    """scenes: [{start,end,emotion?,gesture?}] → ヒステリシス付き。表情は最短間隔未満なら前を維持、ジェスチャーは間隔を空け、それ以外は idle。"""
    out = []; last_expr, last_expr_t = "neutral", -99.0; last_ges_t = -99.0
    for s in scenes:
        emo = norm_emotion(s.get("emotion")); t = s["start"]
        if emo != last_expr and t - last_expr_t < MIN_EXPR_GAP and last_expr_t > -90: emo = last_expr
        elif emo != last_expr: last_expr, last_expr_t = emo, t
        g = norm_gesture(s.get("gesture"), emo)
        if g != "idle" and t - last_ges_t < MIN_GESTURE_GAP: g = "idle"
        elif g != "idle": last_ges_t = t
        out.append({**s, "emotion": emo, "gesture": g})
    return out

def blink_schedule(duration: float, seed: int, closed_dur: float = 0.16) -> list[tuple[float, float]]:
    """2.6〜5.4秒間隔のランダム(再現可能)な瞬き。"""
    r = random.Random(seed); t = r.uniform(1.2, 2.6); out = []
    while t < duration - 0.5: out.append((t, t + closed_dur)); t += r.uniform(2.6, 5.4)
    return out

def blink_amount(blinks: list[tuple[float, float]], t: float) -> float:
    """三角波(0→1→0)。閉じ切る瞬間が中央。"""
    for a, b in blinks:
        if a <= t <= b: return 1 - abs(2 * (t - a) / (b - a) - 1)
    return 0.0

def _ease_out_back(p: float) -> float:
    c1 = 1.4; c3 = c1 + 1; return 1 + c3 * (p - 1) ** 3 + c1 * (p - 1) ** 2

def idle(t: float) -> dict:
    return {"dx": 0.0, "dy": 3.0 * math.sin(2 * math.pi * t / 3.2), "rot": 0.6 * math.sin(2 * math.pi * t / 4.1), "scale": 1 + 0.004 * math.sin(2 * math.pi * t / 3.6), "pose": None, "pose_alpha": 0.0}

def gesture(name: str, p: float, t: float) -> dict:
    """p: ジェスチャー内の進行度(0-1)。基本ポーズ画像が無くても、全身の変形だけで見える程度に動く(控えめ)。"""
    base = idle(t); env = math.sin(math.pi * min(max(p, 0), 1))          # 山型(0→1→0)
    if name == "explain": base["dy"] -= 6 * env; base["rot"] += 0.8 * env
    elif name == "point": base["dx"] += 14 * env; base["rot"] += 1.6 * env; base["pose"], base["pose_alpha"] = "point", env
    elif name == "think": base["rot"] -= 2.4 * env; base["dy"] += 3 * env; base["pose"], base["pose_alpha"] = "think", env
    elif name == "surprise": base["scale"] *= 1 + 0.05 * env; base["dy"] -= 14 * env; base["pose"], base["pose_alpha"] = "surprise", env
    elif name == "joy": base["dy"] -= 26 * abs(math.sin(math.pi * p * 2)) * (1 - p * 0.5); base["scale"] *= 1 + 0.015 * env; base["pose"], base["pose_alpha"] = "joy", env
    elif name == "trouble": base["rot"] += 1.4 * math.sin(2 * math.pi * p * 2) * env; base["dx"] += 6 * math.sin(2 * math.pi * p * 2) * env; base["pose"], base["pose_alpha"] = "trouble", env
    return base

def enter(p: float) -> dict:        # 登場: 下からポップアップ(ease-out-back)
    e = _ease_out_back(min(max(p, 0), 1)); return {"dy_frac": (1 - e) * 0.35, "alpha": min(p * 2.5, 1.0), "scale": 0.92 + 0.08 * e}
def exit_(p: float) -> dict:        # 退場: 下へスライドアウト
    e = min(max(p, 0), 1) ** 2; return {"dy_frac": e * 0.35, "alpha": max(1 - p * 1.6, 0.0), "scale": 1 - 0.06 * e}
