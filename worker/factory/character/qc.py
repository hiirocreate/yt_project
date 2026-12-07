"""キャラクター品質チェック(書き出し前)。異常があれば動画を公開待ちにせず修正対象として記録する。"""
from __future__ import annotations
from pathlib import Path
import numpy as np
from . import layout as L, lipsync, motion

def _c(name, ok, detail="", sev="error"): return {"name": name, "passed": bool(ok), "detail": detail, "severity": sev}

def check_track(tr, model: dict, d: Path, wav: Path, events: list[dict], fps: int, puppet_level: str = "full") -> dict:
    checks = []; W, H = L.W, L.H; p = tr.p; face = model.get("anchors", {}).get("face"); cw, ch = model["canvas"]
    # 1) 設計一致: パーツを当てない状態が登録済みの基本デザインと一致
    base_diff = float(np.abs(np.asarray(p.compose(None, 0.0, None, None)).astype(np.int16) - np.asarray(p.base).astype(np.int16)).mean())
    checks.append(_c("キャラクターデザインの一致", base_diff < 1.0, f"基本画像との差 {base_diff:.2f}"))
    # 2) パーツのずれ・目や口の不自然な変形(アンカーに対する大きさ/位置)
    bad = []
    if puppet_level == "full":
        ma = model["anchors"].get("mouth")
        for s, m in model.get("mouths", {}).items():
            if not m.get("file"): continue
            b = m["box"]; aw, ah = ma[2] - ma[0], ma[3] - ma[1]; r = ((b[2] - b[0]) / max(aw, 1), (b[3] - b[1]) / max(ah, 1))
            cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2; acx, acy = (ma[0] + ma[2]) / 2, (ma[1] + ma[3]) / 2
            if not (0.8 <= r[0] <= 2.2 and 0.8 <= r[1] <= 2.6) or abs(cx - acx) > aw * 0.7 or abs(cy - acy) > ah * 0.9: bad.append(f"口:{s}")
        for e in model.get("eyes_closed", []):
            b = e["box"]
            if face and not (face[0] - 40 <= b[0] and b[2] <= face[2] + 40 and face[1] - 40 <= b[1] and b[3] <= face[3] + 40): bad.append("目")
    checks.append(_c("パーツのずれ・目や口の変形", not bad, ", ".join(bad) or "OK"))
    # 3) 口パクと音声の同期(音量との相互相関)
    if puppet_level == "full" and len(tr.mw) > 10:
        open_amt = 1 - tr.mw[:, 0]; env = lipsync.envelope(wav, fps); n = min(len(open_amt), len(env)); a, b = open_amt[:n] - open_amt[:n].mean(), env[:n] - env[:n].mean()
        best, lag = -2.0, 0
        for k in range(-10, 11):
            x, y = (a[max(k, 0):n + min(k, 0)], b[max(-k, 0):n - max(k, 0)]); den = (np.linalg.norm(x) * np.linalg.norm(y)) or 1; r = float((x * y).sum() / den)
            if r > best: best, lag = r, k
        speech = float((env > 0.2).mean()) > 0.2
        checks.append(_c("口パクと音声の同期", (not speech) or (best >= 0.45 and abs(lag) <= 4), f"相関{best:.2f} ずれ{lag}フレーム({lag / fps * 1000:.0f}ms)"))
    # 4) 瞬き
    iv = [b[0] - a[0] for a, b in zip(tr.blinks, tr.blinks[1:])]
    checks.append(_c("瞬きの自然さ", all(x >= 1.5 for x in iv) and (not tr.blinks or len(tr.blinks) / max(tr.dur, 1) * 10 <= 5), f"{len(tr.blinks)}回 最短間隔{min(iv, default=99):.1f}s"))
    # 5) 表情変更が過剰でない
    sc = [s for s in tr.scenes if s.visible]; ch_t = [b.start for a, b in zip(sc, sc[1:]) if a.emotion != b.emotion]; flip = any(sc[i].emotion == sc[i + 2].emotion != sc[i + 1].emotion and sc[i + 2].start - sc[i].start < 3.0 for i in range(len(sc) - 2))
    checks.append(_c("表情変更の頻度", all(b - a >= motion.MIN_EXPR_GAP - 1e-6 for a, b in zip(ch_t, ch_t[1:])) and not flip, f"変更{len(ch_t)}回"))
    # 6) 画面外・字幕/図解との重なり
    out = overlap_sub = 0
    for st in tr.plan:
        if not st["visible"] or st.get("entering") or st.get("exiting") or st.get("peek"): continue      # 顔だけ出している配置は画面外が正常
        r = st["rect"]
        if r[0] < -2 or r[2] > W + 2 or r[3] > H + 2 or r[1] < -2: out += 1
        if L.overlap_ratio(r, L.SUB_RECT) > 0.06: overlap_sub += 1
    checks.append(_c("画面内に収まっている", out == 0, f"はみ出しフレーム{out}"))
    ov_card = 0
    for st in tr.plan:
        if not st["visible"] or st.get("entering") or st.get("exiting"): continue
        cb = (getattr(tr, "cards", None) or [None] * len(tr.scenes))[st["scene"]] if st["scene"] < len(getattr(tr, "cards", []) or []) else None
        if cb and L.overlap_ratio(st["rect"], cb) > 0.06: ov_card += 1
    checks.append(_c("字幕・図解と重なっていない", overlap_sub == 0 and ov_card == 0, f"字幕重なり{overlap_sub} 図解重なり{ov_card}"))
    # 7) タイムライン同期
    checks.append(_c("音声・映像・字幕のタイムライン一致", abs(tr.n - round(tr.dur * fps)) <= 1 and len(tr.mw) >= tr.n - 1, f"frames={tr.n} weights={len(tr.mw)}"))
    return {"passed": all(c["passed"] or c["severity"] == "warning" for c in checks), "checks": checks, "level": puppet_level}
