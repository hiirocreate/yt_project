import base64, datetime as dt, io, json, math, os, struct, subprocess, sys, wave
from pathlib import Path
import numpy as np, pytest
from PIL import Image
sys.path.insert(0, str(Path(__file__).parent))
from charfix import draw
from factory.character import imaging, layout, lipsync, model as M, motion, preview, service as cs, track as T
from factory.character.qc import check_track

def vars_(): return {"mouth_open": draw(mouth="open", scale=0.97, shift=(14, -9)), "mouth_wide": draw(mouth="wide", scale=1.02, shift=(-8, 6)), "eyes_closed": draw(eyes="closed", scale=0.99, shift=(5, 5)), "expr_surprise": draw(expr="surprise", shift=(3, -3))}

def test_inspect_rejects_bad_images(tmp_path):
    small = tmp_path / "s.png"; Image.new("RGB", (300, 300)).save(small)
    with pytest.raises(imaging.ImageRejected, match="解像度"): imaging.inspect(small)
    junk = tmp_path / "j.png"; junk.write_bytes(b"not an image")
    with pytest.raises(imaging.ImageRejected): imaging.inspect(junk)
    ok = tmp_path / "ok.png"; draw().save(ok); assert imaging.inspect(ok)["width"] == 900

def test_matte_removes_flat_background_keeps_interior():
    out, rep = imaging.matte(draw()); a = np.asarray(out.getchannel("A")); assert rep["method"] == "flood_bg" and rep["ok"]
    assert a[5, 5] == 0 and a[750, 450] == 255                   # 背景は透明・胴体(内部)は不透明
    again, rep2 = imaging.matte(out); assert rep2["method"] == "existing_alpha"       # 透過PNGはそのまま

def test_matte_flags_complex_background():
    rng = np.random.default_rng(1); noise = Image.fromarray(rng.integers(0, 255, (900, 900, 4), dtype=np.uint8)).convert("RGBA"); noise.paste(draw().convert("RGBA").resize((900, 900)), (0, 0))
    _, rep = imaging.matte(Image.fromarray(rng.integers(0, 255, (900, 900, 3), dtype=np.uint8)).convert("RGBA")); assert rep["ok"] is False and rep["note"]

def test_alignment_and_part_extraction():
    mdl, files, rep = M.build(draw(), vars_())
    assert all(v["residual"] < 6 for v in rep["alignment"].values())                       # 位置/倍率ずれを補正
    ma = mdl["anchors"]["mouth"]; assert 150 < ma[0] < 260 and 330 < ma[1] < 400              # 口の位置を差分から特定(合成画像の口は約(225-275, 440-490))
    assert mdl["mouths"]["open"]["source"] == "variant" and mdl["mouths"]["small"]["source"] == "synth"   # 合成部分は明示
    assert len(mdl["eyes_closed"]) == 2 and all(e["source"] == "variant" for e in mdl["eyes_closed"]) and "surprise" in mdl["expressions"]
    assert "mouth_shapes" in rep["estimated"] and M.validate(mdl) == []

def test_model_without_variants_uses_synth_and_flags_estimated():
    mdl, files, rep = M.build(draw(), {})
    assert {"mouth_anchor", "mouth_shapes", "eyelids"} <= set(rep["estimated"]) and all(m["source"] in ("synth", "base") for m in mdl["mouths"].values())

def test_static_fallback_and_manual_face_box():
    mdl, files, rep = M.static_model(draw()); assert mdl["meta"]["fallback_level"] == "static" and list(files) == ["base.png"]
    mdl2, _, rep2 = M.build(draw(), {}, opts={"face_box": [100, 60, 420, 470]}); assert rep2["face_box_source"] == "manual" and mdl2["anchors"]["face"] == [100, 60, 420, 470]

def test_lipsync_weights_suppress_flutter_and_close_on_silence():
    ev = [{"t0": 0.1, "t1": 0.13, "shape": "open"}, {"t0": 0.13, "t1": 0.16, "shape": "wide"}, {"t0": 0.16, "t1": 0.5, "shape": "round"}]
    w = lipsync.weights(ev, 30, 1.0); assert w.shape == (30, 5) and w[0].argmax() == 0 and w[29].argmax() == 0         # 無音は閉じ口
    shapes = list(w.argmax(axis=1)); changes = sum(1 for a, b in zip(shapes, shapes[1:]) if a != b); assert changes <= 4      # 高速開閉を抑制

def test_amplitude_fallback_follows_loudness(tmp_path):
    p = tmp_path / "a.wav"; rate = 24000; t = np.arange(rate * 2) / rate; sig = (np.sin(2 * np.pi * 220 * t) * np.where((t > 0.5) & (t < 1.2), 9000, 0)).astype(np.int16)
    with wave.open(str(p), "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(sig.tobytes())
    ev = lipsync.amplitude_events(p); sh = {round(e["t0"], 2): e["shape"] for e in ev}; assert sh[0.1] == "closed" and sh[0.8] in ("open", "wide") and sh[1.7] == "closed"

def test_mora_events_use_speed():
    ev = lipsync.moras_to_events([{"consonant": "k", "consonant_length": 0.1, "vowel": "a", "vowel_length": 0.2}, {"pause": True, "vowel": "pau", "vowel_length": 0.3}], speed=2.0, offset=1.0)
    assert ev[0] == {"t0": 1.0, "t1": 1.05, "shape": "small"} and ev[1]["shape"] == "open" and abs(ev[1]["t1"] - 1.15) < 1e-9 and ev[2]["shape"] == "closed"

def test_motion_limits_expression_changes_and_defaults():
    pl = motion.plan_scenes([{"start": 0, "emotion": "smile"}, {"start": 1.0, "emotion": "angry"}, {"start": 4.0, "emotion": "???"}, {"start": 8, "emotion": None}])
    assert [p["emotion"] for p in pl] == ["smile", "smile", "neutral", "neutral"]       # 2.5秒未満の変更は無視・不明は通常表情
    assert sum(1 for p in pl if p["gesture"] != "idle") <= 3
    b = motion.blink_schedule(30, 1); assert all(y - x >= 2.5 for (x, _), (y, _) in zip(b, b[1:])) and b == motion.blink_schedule(30, 1)

def test_layout_avoids_subtitles_and_cards():
    assert layout.resolve("left", (526, 1366), None)["visible"]
    assert layout.overlap_ratio(layout.resolve("center", (526, 1366), None)["rect"], layout.SUB_RECT) <= 0.03
    assert layout.resolve("left", (526, 1366), (0, 300, 1080, 1100))["visible"] is False       # 大きな図解と重なる場合は非表示

def mk_track(tmp_path, level="full", seconds=4.0):
    mdl, files, rep = M.build(draw(), vars_()) if level == "full" else M.static_model(draw()); d = tmp_path / f"m_{level}"; d.mkdir()
    for n, im in files.items(): im.save(d / n)
    p = T.Puppet(mdl, d); ev = [{"t0": 0.3 + i * 0.25, "t1": 0.3 + (i + 1) * 0.25, "shape": s} for i, s in enumerate(["open", "wide", "round", "closed"] * 4)]
    sc = T.build_timeline([{"emotion": "smile", "gesture": "explain"}, {"emotion": "surprise", "gesture": "surprise"}], [seconds / 2] * 2, "left", tuple(mdl["canvas"]), [None, None])
    return mdl, d, T.Track(p, sc, lipsync.weights(ev, 30, seconds), 30, seconds, seed=3), ev

def test_track_renders_frames_and_mouth_changes(tmp_path):
    mdl, d, tr, ev = mk_track(tmp_path); frames = list(tr.frames()); assert len(frames) == 120 and len(frames[0]) == tr.view[2] * tr.view[3] * 4
    assert len({hash(f) for f in frames}) > 30                       # 口パク/揺れでフレームが変化
    st = mk_track(tmp_path, "static")[2]; fr = list(st.frames()); assert len(fr) == 120                  # 静止画キャラでも描画できる

def test_character_qc_passes_good_and_catches_bad(tmp_path):
    mdl, d, tr, ev = mk_track(tmp_path)
    wav = tmp_path / "t.wav"; rate = 24000; t = np.arange(int(rate * 4)) / rate; env = np.zeros_like(t)
    for e in ev: env[(t >= e["t0"]) & (t < e["t1"])] = {"open": 1.0, "wide": 0.7, "round": 0.6, "closed": 0.0}[e["shape"]]
    with wave.open(str(wav), "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes((np.sin(2 * np.pi * 200 * t) * env * 12000).astype(np.int16).tobytes())
    rep = check_track(tr, mdl, d, wav, ev, 30); assert rep["passed"], [c for c in rep["checks"] if not c["passed"]]
    names = {c["name"] for c in rep["checks"]}; assert {"口パクと音声の同期", "瞬きの自然さ", "画面内に収まっている", "字幕・図解と重なっていない", "キャラクターデザインの一致"} <= names
    # 音声と口が大きくずれているケースを検出
    shifted = np.roll(tr.mw, 12, axis=0); tr.mw = shifted; bad = check_track(tr, mdl, d, wav, ev, 30)
    assert next(c for c in bad["checks"] if c["name"] == "口パクと音声の同期")["passed"] is False
    # パーツが大きくずれたモデルを検出
    mdl2 = json.loads(json.dumps(mdl)); mdl2["mouths"]["open"]["box"] = [0, 0, 400, 400]; assert check_track(tr, mdl2, d, wav, ev, 30)["passed"] is False

def test_preview_video(tmp_path):
    mdl, d, tr, _ = mk_track(tmp_path); out = tmp_path / "pv.mp4"; preview.render_preview(mdl, d, out, seconds=3.0)
    p = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(out)], capture_output=True, text=True).stdout); v = p["streams"][0]
    assert v["width"] == 1080 and v["height"] == 1920 and float(v["duration"]) > 2.5

def test_misaligned_variants_are_skipped_and_mouth_stays_on_canvas():
    import sys; sys.path.insert(0, str(Path(__file__).parent))
    from charfix import draw
    from factory.character import model as M
    vs = {"mouth_open": draw(mouth="open", scale=0.97, shift=(14, -9)), "expr_smile": draw(expr="smile", scale=1.3, shift=(160, -200))}
    m, files, rep = M.build(draw(), vs)
    assert "expr_smile" in rep.get("skipped", []) and "smile" not in m["expressions"] and M.validate(m) == []
    W, H = m["canvas"]; assert all(0 <= b["box"][0] and 0 <= b["box"][1] and b["box"][2] <= W and b["box"][3] <= H for b in m["mouths"].values() if b.get("file"))

def test_ai_landmarks_detect_and_use():
    """AIの顔検出(2段階): お面(mask)ではなく本人の顔を選び、拡大画像で目と口を探す。モデル化はその位置を使う。"""
    import sys; sys.path.insert(0, str(Path(__file__).parent))
    from charfix import draw
    from factory.character import vision, model as M
    img = draw(); W, H = img.size
    class Hf:
        def __init__(self, parts): self.parts, self.calls = parts, 0
        def json(self, m, u, **kw):
            self.calls += 1; prompt = kw["json"]["contents"][0]["parts"][1]["text"]
            j = '{"faces":[{"label":"mask","box_2d":[10,350,120,650]},{"label":"character_face","box_2d":[150,300,450,700]}]}' if "顔のようなもの" in prompt else self.parts
            return {"candidates": [{"content": {"parts": [{"text": j}]}}]}
    good = '{"left_eye":[350,250,450,420],"right_eye":[350,580,450,750],"mouth":[680,450,740,550]}'
    lm = vision.detect("k", img, http=Hf(good)); f = lm["face"]
    assert f == (int(300 / 1000 * W), int(150 / 1000 * H), int(700 / 1000 * W), int(450 / 1000 * H))         # お面ではなく本人の顔
    assert len(lm["eyes"]) == 2 and lm["mouth"] and all(f[0] <= e[0] and e[2] <= f[2] for e in lm["eyes"]) and lm["mouth"][1] > lm["eyes"][0][3]
    bad = '{"left_eye":[350,250,450,420],"right_eye":[350,580,450,750],"mouth":[100,450,150,550]}'               # 口が目より上 → 採用しない
    assert vision.detect("k", img, http=Hf(bad))["mouth"] is None
    class Broken:
        def json(self, *a, **k): return {"candidates": [{"content": {"parts": [{"text": "not json"}]}}]}
    assert vision.detect("k", img, http=Broken()) == {}
    m, files, rep = M.build(img, {}, opts={"landmarks": lm})
    assert rep["face_box_source"] == "ai" and "mouth_anchor_ai" in rep["estimated"] and M.validate(m) == []

def test_pose_variants_accept_arm_changes_but_reject_moved_face():
    import sys; sys.path.insert(0, str(Path(__file__).parent))
    from charfix import draw
    from PIL import ImageDraw
    from factory.character import model as M
    base = draw(); W, H = base.size
    ok = base.copy(); ImageDraw.Draw(ok).rectangle([W * 0.1, H * 0.62, W * 0.35, H * 0.75], fill=(240, 200, 170, 255))     # 腕だけ変化
    bad = base.copy(); ImageDraw.Draw(bad).ellipse([0, 0, W, H * 0.5], fill=(30, 160, 60, 255))                         # 顔が変わってしまった
    m, files, rep = M.build(base, {"pose_point": ok, "pose_joy": bad})
    assert "point" in m["poses"] and "joy" not in m["poses"] and "pose_joy" in rep.get("skipped", [])

def test_variant_model_is_configurable():
    from factory.character import vision
    from PIL import Image
    seen = []
    class H:
        def json(self, m, u, **kw):
            seen.append(u); import base64, io
            buf = io.BytesIO(); Image.new("RGBA", (64, 64), (255, 0, 0, 255)).save(buf, "PNG")
            return {"candidates": [{"content": {"parts": [{"inlineData": {"data": base64.b64encode(buf.getvalue()).decode()}}]}}]}
    out = vision.edit_one("k", "gemini-3.1-flash-image", Image.new("RGBA", (64, 64)), "笑顔", H())
    assert out is not None and "models/gemini-3.1-flash-image:generateContent" in seen[0]

def test_models_are_discovered_and_image_model_falls_back():
    from factory.character import vision
    from PIL import Image
    import base64, io
    vision._MODELS.clear()
    buf = io.BytesIO(); Image.new("RGBA", (32, 32), (0, 255, 0, 255)).save(buf, "PNG"); png = base64.b64encode(buf.getvalue()).decode()
    class H:
        calls = []
        def json(self, m, u, **kw):
            H.calls.append(u)
            if u.endswith("/models"): return {"models": [{"name": f"models/{n}", "supportedGenerationMethods": ["generateContent"]} for n in ("gemini-3.1-flash-image", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-embedding-2", "gemini-3.6-flash-tts")]}
            if "gemini-2.5-flash-image" in u: raise Exception('gemini-image 404: {"message": "This model is no longer available to new users"}')
            return {"candidates": [{"content": {"parts": [{"inlineData": {"data": png}}]}}]}
    assert vision.vision_candidates(["k"], [], H())[:2] == ["gemini-3.6-flash", "gemini-3.5-flash-lite"]
    class DB:
        def __init__(self): self.rows = []
        def one(self, *a, **k): return {"category": "regen"}
        def q(self, *a, **k): return []
        def setting(self, k): return {"total": 20}
        def insert(self, t, row): self.rows.append(row); return row
    import factory.budget as B
    orig = (B.reserve, B.commit, B.log_usage); B.reserve = lambda *a, **k: ("2026-12", "regen"); B.commit = lambda *a, **k: None; B.log_usage = lambda *a, **k: None
    try:
        cfg = {"model": "gemini-2.5-flash-image"}; logs = []
        out = vision.make_variants(DB(), "k", Image.new("RGBA", (32, 32)), ["expr_smile"], cfg, H(), log=logs.append, sleep=lambda s: None)
    finally: B.reserve, B.commit, B.log_usage = orig
    assert "expr_smile" in out and cfg["used_model"] == "gemini-3.1-flash-image" and any("切り替え" in l for l in logs)

def test_matte_white_character_on_white_background():
    from PIL import ImageDraw
    im = Image.new("RGB", (1200, 1200), (255, 255, 255)); d = ImageDraw.Draw(im)
    d.ellipse([350, 150, 850, 650], fill=(255, 255, 255), outline=(60, 60, 60), width=2)      # 白い顔・細い輪郭線(2px)
    d.rectangle([420, 640, 780, 1100], fill=(250, 250, 250), outline=(60, 60, 60), width=2)  # 白い胴体
    d.line([(600, 640), (600, 645)], fill=(255, 255, 255), width=3)                          # 線の小さな隙間
    out, rep = imaging.matte(im.convert("RGBA")); a = np.asarray(out.getchannel("A"))
    assert a[5, 5] == 0 and a[400, 600] == 255 and a[900, 600] == 255                         # 背景は透明、白い顔・胴体は残る

def test_fx_tint_only_on_skin_and_no_box():
    from factory.character import fx
    base, _ = imaging.matte(draw()); E = fx.Effects(base.size, (290, 170, 610, 540), base, [(348, 350, 412, 410), (488, 350, 552, 410)])
    a0 = np.asarray(base).astype(int)
    for emo in ("depressed", "angry", "smile", "mock", "sad"):
        out = np.asarray(E.apply(base.copy(), emo, 0.5)).astype(int); diff = np.abs(out - a0).sum(axis=2)
        assert diff[300, 450] == 0 if emo in ("smile",) else True
        assert diff[200, 300] == 0 and diff[150, 450] < 3 and diff[700, 450] == 0          # 髪・後ろ髪・服(胴体)には色が乗らない(四角い枠もモヤも出ない)
        assert diff[5, 5] == 0                                                             # 背景(透明)にも出ない
    assert np.abs(np.asarray(E.apply(base.copy(), "angry", 0.5)).astype(int) - a0)[480, 450].sum() > 10        # 顔の肌には乗る

def test_name_reading_dictionary():
    from factory.stages import name_readings
    assert name_readings([{"name": "紫苑", "voice": {"reading": "しおん"}}, None, {"name": "ずんだ", "voice": {}}]) == {"紫苑": "しおん"}

def test_matte_enclosed_background_inside_white_hair():
    from PIL import ImageDraw
    im = Image.new("RGB", (1000, 1000), (254, 254, 254)); d = ImageDraw.Draw(im)
    d.ellipse([200, 100, 800, 700], fill=(250, 247, 248), outline=(70, 60, 60), width=2)        # 白っぽい髪(細い線)
    d.ellipse([235, 300, 335, 460], fill=(254, 254, 254), outline=(70, 60, 60), width=2)        # 髪に囲まれた背景(縁とつながらない・輪郭の近く)
    d.ellipse([440, 380, 560, 470], fill=(254, 254, 254), outline=(70, 60, 60), width=2)        # 白目のような白(顔の奥)は残す
    d.ellipse([480, 250, 495, 265], fill=(254, 254, 254))                                         # 髪のハイライト(小さい白)は残す
    d.ellipse([700, 300, 730, 370], fill=(254, 254, 254))                                         # 輪郭近くの大きめのハイライト(線で囲まれていない)も残す
    d.rectangle([380, 650, 620, 950], fill=(247, 241, 238), outline=(70, 60, 60), width=2)       # 白い服
    out, rep = imaging.matte(im.convert("RGBA")); a = np.asarray(out.getchannel("A"))
    assert a[380, 285] == 0 and rep["enclosed_bg"] == 1 and a[425, 500] == 255                    # 囲まれた背景は透明、顔の奥の白は残る
    assert a[200, 500] == 255 and a[257, 487] == 255 and a[335, 715] == 255 and a[800, 500] == 255 and a[5, 5] == 0   # 髪・ハイライト・服は残る
    assert np.asarray(out)[150, 500, :3].tolist() == [250, 247, 248]                               # 髪の色は変わらない


def test_existing_alpha_png_clears_white_gaps_in_hair():
    from PIL import ImageDraw
    im = Image.new("RGBA", (1000, 1000), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.ellipse([200, 100, 800, 700], fill=(120, 90, 80, 255), outline=(40, 30, 30, 255), width=3)  # 髪(透過PNG)
    d.ellipse([235, 300, 335, 460], fill=(255, 255, 255, 255), outline=(40, 30, 30, 255), width=3) # 髪のすき間が白く塗られている
    d.ellipse([440, 380, 560, 470], fill=(255, 255, 255, 255))                                     # 白目は残す
    d.ellipse([700, 300, 730, 370], fill=(255, 255, 255, 255))                                     # 茶髪の白いハイライト(線なし)は残す
    out, rep = imaging.matte(im); a = np.asarray(out.getchannel("A"))
    assert rep["method"] == "existing_alpha" and rep["enclosed_bg"] == 1 and a[380, 285] == 0 and a[425, 500] == 255 and a[200, 500] == 255 and a[335, 715] == 255


def test_white_eyes_with_pupils_are_not_background():
    """お面・ぬいぐるみの白い目(中に黒目)は、輪郭の近くにあっても背景のすき間として抜かない。"""
    from PIL import ImageDraw
    im = Image.new("RGBA", (1000, 1000), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.ellipse([200, 200, 800, 900], fill=(240, 200, 80, 255), outline=(40, 30, 30, 255), width=4)     # 頭(透過PNG)
    d.ellipse([300, 210, 420, 330], fill=(255, 255, 255, 255), outline=(30, 30, 30, 255), width=4)     # 白い目(輪郭の近く)
    d.ellipse([318, 240, 352, 274], fill=(20, 20, 20, 255))                                             # 黒目(白目の端に寄っている)
    d.ellipse([235, 450, 335, 610], fill=(255, 255, 255, 255), outline=(40, 30, 30, 255), width=3)     # 本物のすき間(白く塗られた背景)
    out, rep = imaging.matte(im); a = np.asarray(out.getchannel("A"))
    assert a[290, 380] == 255 and a[530, 285] == 0 and rep["enclosed_bg"] == 1

def test_ai_thumbnail_art_uses_reference_character_and_is_verified(monkeypatch, tmp_path):
    """サムネのAIイラスト: 登録キャラを参照画像で渡し、表情・ポーズ・背景を指示。確認で文字入りなら描き直す。"""
    from factory import thumbart, thumbstyle as TS, budget as B
    from factory.character import vision
    import factory.http as FH, base64, io, json, numpy as np
    vision._MODELS.clear()
    rng = np.random.default_rng(0); buf = io.BytesIO(); Image.fromarray((np.indices((360, 640))[1] % 160 * 1.5).astype(np.uint8)).convert("RGB").save(buf, "PNG"); png = base64.b64encode(buf.getvalue()).decode()
    sent = []; verdicts = iter([{"same_character": True, "has_text": True, "face_cropped": False}, {"same_character": True, "has_text": False, "face_cropped": False}])
    class H:
        def json(self, m, u, **kw):
            if u.endswith("/models"): return {"models": [{"name": f"models/{n}", "supportedGenerationMethods": ["generateContent"]} for n in ("gemini-3.1-flash-image", "gemini-3.6-flash")]}
            sent.append((u, kw.get("json")))
            if "image" in u: return {"candidates": [{"content": {"parts": [{"inlineData": {"data": png}}]}}]}
            return {"candidates": [{"content": {"parts": [{"text": json.dumps(next(verdicts))}]}}]}
    monkeypatch.setattr(FH, "Http", H)
    monkeypatch.setattr(B, "reserve", lambda *a, **k: ("2026-12", "regen")); monkeypatch.setattr(B, "commit", lambda *a, **k: None)
    monkeypatch.setattr(B, "release", lambda *a, **k: None); monkeypatch.setattr(B, "log_usage", lambda *a, **k: None)
    class Env: gemini_key = "k"; gemini_paid_key = ""
    class DB:
        def setting(self, k): return {}
    class Ctx: env = Env(); db = DB()
    ref = Image.new("RGBA", (200, 400), (255, 80, 80, 255))
    p = {"title": "【悲報】冷蔵庫が爆発", "topic": {"theme": "冷蔵庫の事故"}}
    th = {"expr": "panic", "pose": "running away from an exploding fridge", "scene": "a kitchen with a smoking fridge"}
    out, meta = thumbart.make(Ctx(), {}, p, "funny", th, [ref], (1280, 720), tmp_path / "a.jpg", names=["ずんだ"])
    gens = [j for u, j in sent if "image" in u]
    assert out, (meta, [u for u, _ in sent])
    assert meta["ai"] and meta["tries"] == 2 and len(gens) == 2
    parts = gens[0]["contents"][0]["parts"]; txt = parts[-1]["text"]
    assert parts[0].get("inlineData") and "panicking" in txt and "exploding fridge" in txt and "smoking fridge" in txt and "NO text" in txt and "ずんだ" in txt
    assert gens[0]["generationConfig"]["imageConfig"]["aspectRatio"] == "16:9"
    im = TS.compose((1280, 720), p["title"], "funny", bg=Image.open(out), art=True, art_chars=True)
    assert im.info["title_bbox"][2] <= 1280 * 0.6 and TS.check_thumb(im)["checks"][2]["passed"]
    assert thumbart.make(Ctx(), {"style": {"ai_thumb": False}}, p, "funny", th, [ref], (1280, 720), tmp_path / "b.jpg")[0] is None

def test_thumbnail_short_text_sub_and_latin():
    """サムネ: 短い一言は1行に(強調語だけ赤)、小見出しは左右に線。英語は大文字の極太。全文を強調にはしない。"""
    from factory import thumbstyle as TS
    assert TS.pick_emphasis("存在しない駅") == ""
    im = TS.compose((1080, 1920), "存在しない駅", "horror", art_chars=True, emphasis="駅", sub="きさらぎ駅")
    tb = im.info["title_bbox"]; assert tb[3] < 1920 * 0.5 and TS.check_thumb(im)["checks"][1]["passed"]
    assert len(TS._latin_tokens("THIS STATION DOESN'T EXIST", "DOESN'T EXIST")) == 4 and TS._latin_tokens("A B", "B")[1] == ("B", True)
    en = TS.compose((1080, 1920), "This station doesn't exist", "horror", art_chars=True, emphasis="doesn't exist")
    assert en.info["min_font"] >= 1080 * 0.06

def test_thumbnail_variants_differ_and_avoid_recent():
    """サムネの見た目のパターン: 直近と被らない。どのパターンでも品質確認(文字の大きさ・顔と重ならない)を満たす。"""
    from factory import thumbstyle as TS
    assert TS.pick_variant("x", ["classic", "giant", "band"]) in ("box", "flip")
    seen = set()
    for v in TS.VARIANTS:
        for size in ((1080, 1920), (1280, 720)):
            im = TS.compose(size, "存在しない駅", "horror", art_chars=True, emphasis="駅", sub="きさらぎ駅", variant=v); rep = TS.check_thumb(im)
            assert rep["checks"][1]["passed"] and rep["checks"][2]["passed"] and im.info["variant"] == v, (v, size, rep)
            seen.add(im.info["title_bbox"])
    assert len(seen) >= 6

def test_thumbnail_text_fx_by_content_and_shots():
    """文字の質感: 毒・植物=緑、海・空=青黒、ホラーは光沢黒+爪痕/溶ける文字などを直近と被らないように。絵の撮り方も変える。"""
    from factory import thumbstyle as TS, thumbart
    assert TS.pick_fx("horror", "猛毒キノコの森") == "toxic" and TS.pick_fx("info", "深海に沈んだ村") == "deep" and TS.pick_fx("horror", "x", hint="blood") == "blood"
    assert TS.pick_fx("horror", "存在しない駅", "s", ["claw", "blood"]) in ("grunge", "metal", "gloss_black", "default") and TS.pick_fx("funny", "爆笑") == "default"
    for fx in TS.FX:
        for size in ((1280, 720), (1080, 1920)):
            im = TS.compose(size, "存在しない駅", "horror", art_chars=True, emphasis="駅", sub="きさらぎ駅", fx=fx); rep = TS.check_thumb(im)
            assert im.info["fx"] == fx and rep["checks"][1]["passed"] and rep["checks"][4]["passed"], (fx, size, rep)
    assert thumbart.pick_shot("a", ["immersive"]) in ("scene", "closeup") and thumbart.pick_shot("a", hint="closeup") == "closeup"
    assert "IMMERSIVE" in thumbart.prompt({"title": "t"}, "horror", {}, 1, True, [], shot="immersive")


def test_censor_scribble_and_flat_fx():
    """伏字: 文字を書いた上からペンで塗りつぶす(英語は1文字だけ)。縁取りなしの質感でも文字が十分大きく、影・霧は文字の下。"""
    from factory import thumbstyle as TS
    import numpy as np
    a = TS.compose((1280, 720), "一家殺害事件", "info", art_chars=True, emphasis="事件", censor=TS.CENSOR, seed="a")
    b = TS.compose((1280, 720), "一家殺害事件", "info", art_chars=True, emphasis="事件", seed="a")
    diff = np.abs(np.asarray(a).astype(int) - np.asarray(b).astype(int)).sum(axis=2) > 60
    ys, xs = np.nonzero(diff); tb = a.info["title_bbox"]
    assert len(xs) > 500 and tb[0] <= xs.min() and xs.max() <= tb[2] and (xs.max() - xs.min()) < (tb[2] - tb[0]) * 0.45
    for fx in ("blood", "claw", "grunge", "toxic"):
        im = TS.compose((1080, 1920), "赤い部屋", "horror", art_chars=True, emphasis="部屋", fx=fx); assert TS.check_thumb(im)["checks"][1]["passed"], fx

def test_ai_full_thumbnail_text_is_read_back_and_checked(monkeypatch, tmp_path):
    """文字まで含めた完成サムネ: 最上位の画像AI(Pro)を先に使い、描かれた文字を読み取って一字一句確認。違えば描き直し、だめなら使わない。"""
    from factory import thumbart, budget as B
    from factory.character import vision
    import factory.http as FH, base64, io, json, numpy as np
    vision._MODELS.clear()
    buf = io.BytesIO(); Image.fromarray((np.indices((720, 1280))[1] % 160 * 1.5).astype(np.uint8)).convert("RGB").save(buf, "PNG"); png = base64.b64encode(buf.getvalue()).decode()
    reads = iter([{"text": ["存在しない駄", "きさらぎ駅"], "same_character": True, "face_cropped": False}, {"text": ["存在しない駅", "きさらぎ駅"], "same_character": True, "face_cropped": False}])
    used = []
    class H:
        def json(self, m, u, **kw):
            if u.endswith("/models"): return {"models": [{"name": f"models/{n}", "supportedGenerationMethods": ["generateContent"]} for n in ("gemini-3.1-flash-image", "gemini-3-pro-image", "gemini-3.6-flash")]}
            if "image" in u: used.append((u, kw["json"])); return {"candidates": [{"content": {"parts": [{"inlineData": {"data": png}}]}}]}
            return {"candidates": [{"content": {"parts": [{"text": json.dumps(next(reads))}]}}]}
    monkeypatch.setattr(FH, "Http", H)
    for n, f in (("reserve", lambda *a, **k: ("2026-12", "regen")), ("commit", lambda *a, **k: None), ("release", lambda *a, **k: None), ("log_usage", lambda *a, **k: None)): monkeypatch.setattr(B, n, f)
    class Env: gemini_key = "k"; gemini_paid_key = ""
    class DB:
        def setting(self, k): return {}
    class Ctx: env = Env(); db = DB()
    out, meta = thumbart.make_full(Ctx(), {}, {"title": "t", "topic": {"theme": "きさらぎ駅"}}, "horror", {}, [Image.new("RGBA", (100, 200), (255, 0, 0, 255))], (1280, 720),
                                   tmp_path / "f.jpg", "存在しない駅", sub="きさらぎ駅", em="駅", fx="grunge")
    assert out and meta["ai_full"] and meta["tries"] == 2 and "pro-image" in used[0][0]
    pr = used[0][1]["contents"][0]["parts"][-1]["text"]; assert "存在しない駅" in pr and "きさらぎ駅" in pr and "mincho" in pr and "no other text" in pr
    assert Image.open(out).size == (1280, 720)
    assert thumbart.check_text(["一家", "害事件"], "一家殺害事件", None, ["殺"])[0] and not thumbart.check_text(["一家殺害事件"], "一家殺害事件", None, ["殺"])[0]
    assert not thumbart.check_text(["存在しない駅", "おまけの文字いっぱい"], "存在しない駅", None, [])[0]

def test_free_background_waits_once_on_free_limit(monkeypatch, tmp_path):
    """Gemini で画像が作れない時の予備: 無料の画像生成で背景絵。無料の間隔制限で断られたら1回だけ待って再試行。理由は記録。"""
    from factory import thumbart
    import factory.http as FH, io, numpy as np, time
    buf = io.BytesIO(); Image.fromarray((np.indices((720, 1280))[1] % 160 * 1.5).astype(np.uint8)).convert("RGB").save(buf, "JPEG")
    calls = []
    class R:
        def __init__(self, code, body, ct): self.status_code, self.content, self.headers, self.text = code, body, {"content-type": ct}, body.decode("latin1")[:50]
    class H:
        def request(self, m, url, **kw):
            calls.append(url); return R(402, b'{"error":"FREE_LIMIT"}', "application/json") if len(calls) == 1 else R(200, buf.getvalue(), "image/jpeg")
    monkeypatch.setattr(FH, "Http", H); monkeypatch.setattr(time, "sleep", lambda s: None)
    class DB:
        def setting(self, k): return {}
    class Ctx: db = DB()
    out, meta = thumbart.free_background(Ctx(), {"id": "p1", "topic": {"theme": "きさらぎ駅"}}, "horror", {"scene": "a deserted station at night"}, (1080, 1920), tmp_path / "bg.jpg")
    assert out and meta["free_bg"] and len(calls) == 2 and "deserted%20station" in calls[0] and "No%20people" in calls[0] and Image.open(out).size == (1080, 1920)
    assert "402" in meta["errors"][0]
