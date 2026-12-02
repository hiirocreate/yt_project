"""2Dパペットのモデルデータ構築。モデルデータ(JSON+画像群)は描画処理(track.py)から独立しており、将来Live2D/Spine等を追加しても差し替え可能。
入力: 基本イラスト(必須) + 任意の差分(ChatGPT生成/手動登録)。差分があればその差分領域をパーツとして切り出し、無ければ口形/まぶたを合成する(合成部分はsource='synth'で明示)。"""
from __future__ import annotations
from PIL import Image
from . import imaging, synth

MOUTHS = ("small", "open", "wide", "round")
RESIDUAL_MAX = 25.0
FACE_MOVE_MAX = 22.0
EXPRESSIONS = ("smile", "surprise", "confused", "serious", "sad", "angry", "cry", "depressed", "panic", "smug", "mock")
SCHEMA = 1

def head_guess(size: tuple[int, int]) -> tuple[int, int, int, int]:
    """差分が無い場合の顔位置の推定。全身(縦長)は上部~30%、腰上は上部~55%。推定値は管理画面で手動調整する前提。"""
    w, h = size; ratio = h / w; hh = 0.30 if ratio > 1.6 else 0.42 if ratio > 1.2 else 0.62; ww = 0.62 if ratio > 1.2 else 0.7
    return int(w * (1 - ww) / 2), int(h * 0.04), int(w * (1 + ww) / 2), int(h * (0.04 + hh))

def build(base_raw: Image.Image, variants: dict[str, Image.Image], matte_ok: bool = True, opts: dict | None = None) -> tuple[dict, dict[str, Image.Image], dict]:
    """戻り値: (model, files{name: RGBA画像}, report)。失敗しても base だけで static モデルを返す(静止画でも動画制作を継続できる)。"""
    base, mrep = imaging.matte(base_raw) if matte_ok else (base_raw.convert("RGBA"), {"method": "skip", "ok": True})
    canvas, bbox = imaging.normalize(base); W, H = canvas.size; files: dict[str, Image.Image] = {"base.png": canvas}
    report: dict = {"matte": mrep, "alignment": {}, "estimated": [], "warnings": []}
    if not mrep.get("ok", True): report["warnings"].append(mrep.get("note") or "背景透過が不完全な可能性があります")
    model: dict = {"schema": SCHEMA, "canvas": [W, H], "pivot": [W / 2, H * 0.97], "base": "base.png", "anchors": {}, "mouths": {}, "eyes_closed": [], "expressions": {}, "poses": {}, "parts": [],
                   "motion": {"bob": 3.0, "sway_deg": 0.6, "breath": 0.004}, "meta": {"fallback_level": "full", "source_bbox": list(bbox)}}
    opts = opts or {}
    # AIで検出した顔・目・口(元画像座標)をキャンバス座標へ。お面・帽子などの「顔」に惑わされないよう、本人の顔だけをROIにする
    pad = int(max(bbox[2] - bbox[0], bbox[3] - bbox[1]) * 0.04)
    to_c = lambda b: (int(b[0] - bbox[0] + pad), int(b[1] - bbox[1] + pad), int(b[2] - bbox[0] + pad), int(b[3] - bbox[1] + pad)) if b else None
    lm = opts.get("landmarks") or {}; lm_face, lm_mouth = to_c(lm.get("face")), to_c(lm.get("mouth")); lm_eyes = [to_c(e) for e in lm.get("eyes") or []]
    fb = tuple(opts["face_box"]) if opts.get("face_box") else lm_face or head_guess((W, H))
    roi = imaging.pad_box(fb, int(max(fb[2] - fb[0], fb[3] - fb[1]) * 0.12), (W, H)); report["face_box_source"] = "manual" if opts.get("face_box") else "ai" if lm_face else "estimated"
    aligned: dict[str, Image.Image] = {}
    for label, raw in variants.items():
        try:
            m, _ = imaging.matte(raw)
            sf = imaging.same_frame(canvas, m, base_raw.size, bbox, int(max(bbox[2] - bbox[0], bbox[3] - bbox[1]) * 0.04))
            if sf and label.startswith("pose_"): a, info = sf                       # ポーズは腕の分だけ外枠が変わるので拡大縮小しない
            else:
                a, info = imaging.align_to(canvas, m)
                if sf and sf[1]["residual"] < info["residual"]: a, info = sf        # 同じ構図ならそのまま重ねた方が正確
            report["alignment"][label] = info
            if label.startswith("pose_"):                # ポーズは腕が変わるので全体の残差ではなく「顔が動いていないか」で判定
                fd = imaging.region_diff(canvas, a, roi)
                if fd > FACE_MOVE_MAX:
                    report["warnings"].append(f"{label}: ポーズ差分で顔の位置や形が変わっているため使用しませんでした(顔の差{fd:.1f})"); report.setdefault("skipped", []).append(label); continue
                aligned[label] = a; continue
            if info["residual"] > RESIDUAL_MAX:            # 構図・デザインがずれた差分は使わない(使うと顔が二重になったり口がずれる)
                report["warnings"].append(f"{label}: 基本イラストと構図がずれているため使用しませんでした(残差{info['residual']})。ChatGPTの部分編集で作り直すと使えます"); report.setdefault("skipped", []).append(label); continue
            aligned[label] = a
        except Exception as e: report["warnings"].append(f"{label}: 取り込み失敗({type(e).__name__}: {e})")
    # --- 口 ---
    mouth_boxes = []
    for s in MOUTHS:
        v = aligned.get(f"mouth_{s}")
        if v:
            bs = imaging.diff_boxes(canvas, v, roi=roi)[:1]
            if bs: mouth_boxes.append(bs[0])
    mouth_anchor = None
    if mouth_boxes:
        cand = imaging.pad_box(imaging.union(mouth_boxes), 4, (W, H)); fx0, fy0, fx1, fy1 = fb; cw_, ch_ = cand[2] - cand[0], cand[3] - cand[1]
        cy = (cand[1] + cand[3]) / 2; ok = fy0 + (fy1 - fy0) * 0.35 <= cy <= fy1 + (fy1 - fy0) * 0.15 and cw_ * ch_ <= (fx1 - fx0) * (fy1 - fy0) * 0.25 and cw_ < (fx1 - fx0) * 0.7
        if ok: mouth_anchor = cand
        else: report["warnings"].append("口の差分から求めた位置が顔の範囲として不自然なため、推定位置を使いました")
    if not mouth_anchor and lm_mouth:              # AIが見つけた口(線だけの口も、口形を描ける大きさに広げる)
        mx0, my0, mx1, my1 = lm_mouth; fw = fb[2] - fb[0]; mw = max(mx1 - mx0, int(fw * 0.22)); mh = max(my1 - my0, int(mw * 0.55)); cx, cy = (mx0 + mx1) / 2, (my0 + my1) / 2
        mouth_anchor = imaging.pad_box((int(cx - mw / 2), int(cy - mh / 2), int(cx + mw / 2), int(cy + mh / 2)), 2, (W, H)); report["estimated"].append("mouth_anchor_ai")
    if not mouth_anchor:
        fx0, fy0, fx1, fy1 = fb; fw, fh = fx1 - fx0, fy1 - fy0; mouth_anchor = (int(fx0 + fw * 0.36), int(fy0 + fh * 0.66), int(fx0 + fw * 0.64), int(fy0 + fh * 0.84)); report["estimated"].append("mouth_anchor")
    model["anchors"]["mouth"] = list(mouth_anchor); skin = imaging.skin_color(canvas, mouth_anchor)
    try: lstyle = imaging.line_style(canvas, fb)
    except Exception: lstyle = None
    for s in MOUTHS + ("closed",):
        v = aligned.get(f"mouth_{s}")
        if v:
            patch = imaging.feather_patch(v, canvas, mouth_anchor); name = f"mouth_{s}.png"; files[name] = patch
            model["mouths"][s] = {"file": name, "box": list(mouth_anchor), "source": "variant"}
        elif s != "closed":
            patch = synth.mouth_patch(s, mouth_anchor, skin, style=lstyle); name = f"mouth_{s}.png"; files[name] = patch; p = synth.pads(mouth_anchor, "mouth")
            x0 = min(max(mouth_anchor[0] - p, 0), max(W - patch.width, 0)); y0 = min(max(mouth_anchor[1] - p, 0), max(H - patch.height, 0))     # キャンバス内に収める
            model["mouths"][s] = {"file": name, "box": [x0, y0, x0 + patch.width, y0 + patch.height], "source": "synth"}
            if "mouth_shapes" not in report["estimated"]: report["estimated"].append("mouth_shapes")
    # 「閉じ口」: 差分が無ければ元絵そのまま(パッチ無し)。元絵の口が開いている/笑顔等で不自然なら closed 差分を登録する
    model["mouths"].setdefault("closed", {"file": None, "box": list(mouth_anchor), "source": "base"})
    # --- 目(瞬き) ---
    ec = aligned.get("eyes_closed"); eye_boxes = []
    if ec:
        eye_boxes = imaging.diff_boxes(canvas, ec, roi=(roi[0], roi[1], roi[2], mouth_anchor[1]))[:2]
    if eye_boxes:
        for i, b in enumerate(sorted(eye_boxes, key=lambda b: b[0])):
            b = imaging.pad_box(b, 3, (W, H)); name = f"eye_closed_{i}.png"; files[name] = imaging.feather_patch(ec, canvas, b); model["eyes_closed"].append({"file": name, "box": list(b), "source": "variant"})
    else:
        fx0, fy0, fx1, fy1 = fb; fw, fh = fx1 - fx0, fy1 - fy0; ey = int(fy0 + fh * 0.40); ew, eh = int(fw * 0.18), int(fh * 0.13)
        guess = [(int(cx - ew / 2), ey, int(cx + ew / 2), ey + eh) for cx in (fx0 + fw * 0.33, fx0 + fw * 0.67)]
        for i, b in enumerate(lm_eyes if len(lm_eyes) == 2 else guess):        # AIが見つけた目の位置を優先
            b = tuple(b); patch = synth.eyelid_patch(b, imaging.skin_color(canvas, (b[0], b[3], b[2], b[3] + (b[3] - b[1]))), style=lstyle); p = synth.pads(b, "eye"); name = f"eye_closed_{i}.png"; files[name] = patch
            model["eyes_closed"].append({"file": name, "box": [b[0] - p, b[1] - p, b[0] - p + patch.width, b[1] - p + patch.height], "source": "synth"})
        report["estimated"].append("eyelids")
    # --- 表情(目・眉などの上半分のみ差し替え。口は口パク側が担当) ---
    ai_labels = set(opts.get("ai_labels") or []); fw_ = fb[2] - fb[0]
    for e in EXPRESSIONS:
        v = aligned.get(f"expr_{e}")
        if not v: continue
        baked = f"expr_{e}" in ai_labels                 # AIが同じ画風で漫符(怒りマーク等)まで描いた差分 → 頭の周りまで切り出す
        r_ = imaging.pad_box(fb, int(fw_ * 0.35), (W, H)) if baked else roi
        bs = imaging.diff_boxes(canvas, v, roi=(r_[0], r_[1], r_[2], mouth_anchor[1] - 2))
        if not bs: continue
        u = imaging.union(bs[:5] if baked else bs[:3]); b = (u[0], u[1], u[2], min(u[3], mouth_anchor[1] - 2))
        if b[3] - b[1] < 8: continue
        b = imaging.pad_box(b, 3, (W, H)); name = f"expr_{e}.png"; files[name] = imaging.feather_patch(v, canvas, b); model["expressions"][e] = {"file": name, "box": list(b), "source": "variant", "fx_baked": baked}
    # --- ポーズ(全体差し替え。位置合わせ済み) ---
    for label, v in aligned.items():
        if label.startswith("pose_"): name = f"{label}.png"; files[name] = v; model["poses"][label[5:]] = {"file": name, "source": "variant"}
    model["anchors"]["face"] = list(fb)
    try: model["meta"]["fx_style"] = imaging.line_style(canvas, fb)             # 漫符を画風(線の色・太さ・彩度)に合わせる
    except Exception: pass
    model["meta"]["fallback_level"] = "full"; report["variants_used"] = sorted(aligned); report["parts"] = len(files)
    return model, files, report

def static_model(base_raw: Image.Image) -> tuple[dict, dict[str, Image.Image], dict]:
    """自動モデル化に失敗した場合のフォールバック: 静止画キャラ(口パク/瞬き無し)。動画制作は継続できる。"""
    base, mrep = imaging.matte(base_raw); canvas, bbox = imaging.normalize(base); W, H = canvas.size
    model = {"schema": SCHEMA, "canvas": [W, H], "pivot": [W / 2, H * 0.97], "base": "base.png", "anchors": {}, "mouths": {}, "eyes_closed": [], "expressions": {}, "poses": {}, "parts": [],
             "motion": {"bob": 3.0, "sway_deg": 0.6, "breath": 0.004}, "meta": {"fallback_level": "static", "source_bbox": list(bbox)}}
    return model, {"base.png": canvas}, {"matte": mrep, "alignment": {}, "estimated": ["static_fallback"], "warnings": ["自動モデル化に失敗したため静止画キャラクターとして保存しました"]}

def validate(model: dict) -> list[str]:
    errs = []
    if model.get("schema") != SCHEMA: errs.append("schemaが不正")
    W, H = model.get("canvas", [0, 0])
    if not model.get("base"): errs.append("baseがありません")
    for k, m in (model.get("mouths") or {}).items():
        b = m.get("box")
        if b and not (0 <= b[0] < b[2] <= W + 64 and 0 <= b[1] < b[3] <= H + 64): errs.append(f"口パーツ{k}がキャンバス外です")
    for p in model.get("parts", []):
        if not (0 < p.get("z", 0) < 100): errs.append(f"パーツ{p.get('id')}の重なり順が不正")
    return errs
