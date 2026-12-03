"""キャラクター機能の結合テスト: 取り込み→モデル化ジョブ→承認→動画制作(口パク/表情/モーション合成)→版の固定。実PostgreSQL+実FFmpeg。"""
import datetime as dt, subprocess, sys
from pathlib import Path
import numpy as np, psycopg, pytest
from PIL import Image
sys.path.insert(0, str(Path(__file__).parent))
from charfix import draw
from test_e2e import ctx, drain, FakeLLM, FakeVoicevox, ff   # noqa: F401  (fixtures)
from factory import runner, stages

JST = dt.timezone(dt.timedelta(hours=9)); T0 = dt.datetime(2026, 12, 1, 8, 0, tzinfo=JST)

def register(ctx, tmp_path, base=None, variants=True, code="Character_001", genre="genre-a"):
    db = ctx.db; g = db.where("genres", slug=genre)[0]; fo = ctx.drive.ensure_path(f"06_Characters/{code}/Original")
    c = db.insert("characters", {"code": code, "name": "テストちゃん", "genre_ids": [g["id"]], "personality": "元気で親しみやすい"})
    v = db.insert("character_versions", {"character_id": c["id"], "version": 1})
    imgs = {"base": base or draw()}
    if variants: imgs |= {"mouth_open": draw(mouth="open", scale=0.97, shift=(14, -9)), "mouth_wide": draw(mouth="wide", scale=1.02, shift=(-8, 6)), "eyes_closed": draw(eyes="closed", scale=0.99, shift=(5, 5)), "expr_surprise": draw(expr="surprise", shift=(3, -3))}
    for label, im in imgs.items():
        f = tmp_path / f"{code}_{label}.png"; im.save(f); up = ctx.drive.upload(f, fo, f.name, "image/png")
        db.insert("character_assets", {"character_id": c["id"], "kind": "original" if label == "base" else "variant", "name": f.name, "label": label, "drive_file_id": up["id"], "sha256": up["sha256"], "source": "chatgpt"})
    return c, v

def approve(db, c, v):
    db.update("character_versions", v["id"], {"status": "approved", "approved_at": dt.datetime.now(dt.timezone.utc)}); db.update("characters", c["id"], {"status": "approved", "current_version_id": v["id"]})

def frame(video: Path, t: float, dest: Path):
    ff("-ss", str(t), "-i", str(video), "-frames:v", "1", str(dest)); return np.asarray(Image.open(dest).convert("RGB")).astype(int)

def test_model_job_then_video_with_character(ctx, tmp_path):
    db = ctx.db; c, v = register(ctx, tmp_path)
    db.enqueue("character_model", None, {"character_id": str(c["id"]), "version_id": str(v["id"])}, idem="cm1", max_attempts=2); drain(ctx)
    v = db.get("character_versions", v["id"]); assert v["status"] == "review" and v["fallback_level"] == "full" and v["preview_drive_file_id"]
    assert (ctx.drive.root_path / "06_Characters/Character_001").is_dir() and all((ctx.drive.root_path / f"06_Characters/Character_001/{s}").is_dir() for s in ("Original", "Parts", "Expressions", "Mouth", "Motions", "Model", "Preview", "License", "Metadata"))
    srcs = {a["source"] for a in db.where("character_assets", version_id=v["id"])}; assert {"synth", "user"} <= srcs        # 合成部分と元画像由来を区別
    assert Path(ctx.drive.ids[v["preview_drive_file_id"]]).exists()
    # 承認後、モデルは不変(変更は新しい版として追加)
    approve(db, c, v)
    with pytest.raises(psycopg.errors.RaiseException): db.update("character_versions", v["id"], {"model": {"x": 1}})
    # 動画制作: 保存済みモデルを読み込むだけ(再モデル化しない)
    before = db.one("select count(*) c from video_jobs where kind='character_model'")["c"]
    ctx.drive.init_tree(["02_Genre_A"]); stages.plan_daily(db, T0); drain(ctx)
    assert db.one("select count(*) c from video_jobs where kind='character_model'")["c"] == before
    assert db.q("select kind,status,error from video_jobs where status in ('FAILED','HOLD')") == [], db.q("select message, detail from error_logs")
    p = db.where("video_projects")[0]; assert p["status"] == "published" and p["character_version_id"] == v["id"] and p["character_fallback"] is None
    sc = sorted(db.where("video_scenes", project_id=p["id"]), key=lambda r: r["idx"]); assert sc[2]["emotion"] == "surprise" and sc[5]["gesture"] == "joy"
    fin = db.one("select * from generated_files where project_id=%s and kind='final'", [p["id"]]); ci = fin["meta"]["character"]
    assert ci["level"] == "full" and ci["report"]["passed"] and ci["report"]["lipsync_source"] == "amplitude"
    names = {c_["name"] for c_ in db.one("select checks from quality_reports where project_id=%s", [p["id"]])["checks"]}; assert "キャラ: 口パクと音声の同期" in names and "キャラ: 字幕・図解と重なっていない" in names
    # 最終動画にキャラクターが合成されている(キャラの衣装の青色が画面に現れる)
    video = Path(ctx.drive.ids[p["final_drive_file_id"]]); px = frame(video, 4.0, tmp_path / "f.png"); blue = (abs(px[..., 0] - 60) < 25) & (abs(px[..., 1] - 90) < 25) & (abs(px[..., 2] - 200) < 30)
    assert blue.sum() > 15000, int(blue.sum())
    # 版の固定: 新しい版を承認しても過去動画の使用版は変わらない
    v2 = db.insert("character_versions", {"character_id": c["id"], "version": 2}); db.enqueue("character_model", None, {"character_id": str(c["id"]), "version_id": str(v2["id"])}, idem="cm2", max_attempts=2); drain(ctx)
    approve(db, c, db.get("character_versions", v2["id"])); assert db.get("video_projects", p["id"])["character_version_id"] == v["id"]
    ver = dict(db.get("video_projects", p["id"])); from factory.character import service as cs; pick = cs.pick_for_project(db, str(db.where("genres", slug="genre-a")[0]["id"])); assert pick[1]["version"] == 2
    # 描述(クレジット)・権利情報が説明欄に入る
    db.insert("character_rights", {"character_id": c["id"], "kind": "illustration", "holder": "me", "credit_text": "キャラクターデザイン: テスト作者", "commercial_ok": True, "originality_checked": True})

def test_character_credits_in_metadata(ctx, tmp_path):
    db = ctx.db; c, v = register(ctx, tmp_path)
    db.insert("character_rights", {"character_id": c["id"], "kind": "illustration", "credit_text": "キャラクターデザイン: テスト作者", "commercial_ok": True})
    db.update("characters", c["id"], {"voice": {**c["voice"], "credit": "VOICEVOX:四国めたん"}})
    db.enqueue("character_model", None, {"character_id": str(c["id"]), "version_id": str(v["id"])}, idem="cm", max_attempts=2); drain(ctx); approve(db, c, db.get("character_versions", v["id"]))
    ctx.drive.init_tree([]); stages.plan_daily(db, T0); drain(ctx)
    m = db.one("select description from metadata where platform='youtube'"); assert "キャラクターデザイン: テスト作者" in m["description"] and "VOICEVOX:四国めたん" in m["description"]

def test_invalid_original_fails_without_endless_retry(ctx, tmp_path):
    db = ctx.db; c, v = register(ctx, tmp_path, base=Image.new("RGBA", (200, 200), (255, 255, 255, 255)), variants=False)
    j = db.enqueue("character_model", None, {"character_id": str(c["id"]), "version_id": str(v["id"])}, idem="bad", max_attempts=2); drain(ctx)
    j = db.get("video_jobs", j["id"]); assert j["status"] == "FAILED" and j["attempts"] == 1 and "解像度" in j["error"]       # 再試行しても直らない入力は即停止
    assert db.get("character_versions", v["id"])["status"] == "failed" and db.get("characters", c["id"])["status"] == "draft"

def test_no_variants_still_produces_working_character(ctx, tmp_path):
    db = ctx.db; c, v = register(ctx, tmp_path, variants=False)
    db.enqueue("character_model", None, {"character_id": str(c["id"]), "version_id": str(v["id"])}, idem="nv", max_attempts=2); drain(ctx); v = db.get("character_versions", v["id"])
    assert v["status"] == "review" and "mouth_shapes" in v["report"]["estimated"]           # 推定/合成であることが報告される(人が確認・調整)
    approve(db, c, v); ctx.drive.init_tree([]); stages.plan_daily(db, T0); drain(ctx); assert db.where("video_projects")[0]["status"] == "published"

def test_static_character_fallback_when_model_is_still_image(ctx, tmp_path):
    db = ctx.db; c, v = register(ctx, tmp_path, variants=False)
    from factory.character import model as M, imaging
    mdl, files, rep = M.static_model(draw()); d = tmp_path / "st"; d.mkdir(); files["base.png"].save(d / "base.png")
    fo = ctx.drive.ensure_path("06_Characters/Character_001/Parts"); up = ctx.drive.upload(d / "base.png", fo, "base.png", "image/png")
    db.insert("character_assets", {"character_id": c["id"], "version_id": v["id"], "kind": "part", "name": "base.png", "drive_file_id": up["id"]})
    db.update("character_versions", v["id"], {"model": mdl, "fallback_level": "static", "model_kind": "static", "status": "review"}); approve(db, c, db.get("character_versions", v["id"]))
    ctx.drive.init_tree([]); stages.plan_daily(db, T0); drain(ctx); p = db.where("video_projects")[0]
    assert p["status"] == "published"; fin = db.one("select meta from generated_files where project_id=%s and kind='final'", [p["id"]]); assert fin["meta"]["character"]["level"] == "static"

def test_pipeline_without_character_unaffected(ctx):
    db = ctx.db; ctx.drive.init_tree([]); stages.plan_daily(db, T0); drain(ctx); p = db.where("video_projects")[0]
    assert p["status"] == "published" and p["character_id"] is None


def test_dialogue_two_characters_with_two_voices(ctx, tmp_path):
    """2体のキャラが承認済みなら掛け合い台本になり、セリフごとに話者の声で合成、2体とも動画に登場する。"""
    db = ctx.db; seen = []
    orig = ctx.voicevox.synth
    def synth(text, v): seen.append(v.get("speaker")); return orig(text, v)
    ctx.voicevox.synth = synth
    cs_ = []
    for i, code in enumerate(("Character_001", "Character_002")):
        c, v = register(ctx, tmp_path, code=code); db.update("characters", c["id"], {"name": ["ずんだ", "めたん"][i], "voice": {"speaker": [3, 2][i], "speed": 1.0}})
        db.enqueue("character_model", None, {"character_id": str(c["id"]), "version_id": str(v["id"])}, idem=f"cm{i}", max_attempts=2); drain(ctx); approve(db, c, db.get("character_versions", v["id"])); cs_.append(c)
    ctx.drive.init_tree(["02_Genre_A"]); stages.plan_daily(db, T0); drain(ctx)
    assert db.q("select kind,status,error from video_jobs where status in ('FAILED','HOLD')") == [], db.q("select message, detail from error_logs")
    p = db.where("video_projects")[0]; assert [m["role"] for m in p["cast_members"]] == ["A", "B"]
    sc = stages._latest_script(db, str(p["id"])); assert all({l["speaker"] for l in s["lines"]} == {"A", "B"} for s in sc["scenes"])
    nar = db.one("select meta from generated_files where project_id=%s and kind='narration'", [p["id"]])["meta"]; assert nar["dialogue"] and {s["speaker"] for s in nar["sentences"]} == {"A", "B"}
    assert {3, 2} <= set(seen)                                          # 2人ぶんの声で合成
    ass = Path(ctx.drive.ids[db.one("select drive_file_id from generated_files where project_id=%s and kind='subtitles'", [p["id"]])["drive_file_id"]]).read_text()
    assert "ずんだ" in ass and "めたん" in ass                           # 話者名タグ
    info = db.one("select meta from generated_files where project_id=%s and kind='final'", [p["id"]])["meta"]["character"]
    assert info["level"] == "dialogue" and all(info["dialogue"][r]["level"] != "none" for r in ("A", "B")), info

def test_thread_with_characters_banter_after_each_view(ctx, tmp_path):
    """まとめ風+キャラ2体: 各ビューの小オチの後にキャラの掛け合い、最後の大オチの後にリアクション。キャラは掛け合いの場面だけ登場し、字幕もその部分だけ。"""
    db = ctx.db
    for i, code in enumerate(("Character_001", "Character_002")):
        c, v = register(ctx, tmp_path, code=code); db.update("characters", c["id"], {"name": ["ずんだ", "めたん"][i], "voice": {"speaker": [3, 2][i], "speed": 1.0}})
        db.enqueue("character_model", None, {"character_id": str(c["id"]), "version_id": str(v["id"])}, idem=f"cm{i}", max_attempts=2); drain(ctx); approve(db, c, db.get("character_versions", v["id"]))
    g = db.where("genres", slug="genre-a")[0]; db.update("genres", g["id"], {"style": {**(g.get("style") or {}), "format": "thread", "thread_voices": [8, 10, 13]}})
    ctx.drive.init_tree(["02_Genre_A"]); stages.plan_daily(db, T0); drain(ctx)
    assert db.q("select kind,status,error from video_jobs where status in ('FAILED','HOLD')") == [], db.q("select message, detail from error_logs")
    p = db.where("video_projects")[0]; sc = sorted(db.where("video_scenes", project_id=p["id"]), key=lambda r: r["idx"])
    kinds = ["post" if x["on_screen"].get("post") else "chara" for x in sc]
    assert kinds == (["post"] * 4 + ["chara"] * 2) * 3 and [x["char_visible"] for x in sc] == [k == "chara" for k in kinds]
    ass = Path(ctx.drive.ids[db.one("select drive_file_id from generated_files where project_id=%s and kind='subtitles'", [p["id"]])["drive_file_id"]]).read_text()
    assert ass.count("これは草") >= 3 and "ずんだ" in ass and "富士山は日本一" not in ass         # 字幕はキャラの掛け合いだけ
    info = db.one("select meta from generated_files where project_id=%s and kind='final'", [p["id"]])["meta"]["character"]
    assert info["level"] == "dialogue" and all(v_["level"] != "none" for v_ in info["dialogue"].values()), info
