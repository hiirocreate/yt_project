"""キャラクターのモデル化ジョブ(character_model)と、動画制作側の読み込み/描画。生成工程と制作工程は分離:
モデル化は登録時/再生成時のみ実行し、通常の動画制作は承認済みの『版』を読み込むだけ(毎回の再生成・再分離はしない)。版は不変で、動画は使用版を固定して保存する。"""
from __future__ import annotations
import json, shutil, subprocess
from pathlib import Path
import numpy as np
from PIL import Image
from . import imaging, layout as L, lipsync, model as M, motion, track as T
from ..errors import HoldForReview, PermanentError

SUBS = ["Original", "Parts", "Expressions", "Mouth", "Motions", "Model", "Preview", "License", "Metadata"]
PLACE = {"base": "Parts", "eye": "Parts", "mouth": "Mouth", "expr": "Expressions", "pose": "Motions"}

def folders(drive, code: str) -> dict[str, str]:
    base = drive.ensure_path(f"06_Characters/{code}"); return {s: drive.ensure_folder(base, s) for s in SUBS} | {"base": base}

def pick_for_project(db, genre_id: str, media: list[str] | None = None) -> tuple[dict, dict] | None:
    """ジャンルに割り当てられた承認済みキャラ(現行版)。無ければ None(=キャラ無しで制作継続)。"""
    for c in db.q("select * from characters where status='approved' and archived_at is null and %s = any(genre_ids) and current_version_id is not null order by created_at", [genre_id]):
        if media and not set(media) & set(c["media"]): continue
        v = db.get("character_versions", c["current_version_id"])
        if v and v["status"] == "approved": return c, v
    return None

def pick_cast(db, genre_id: str, media: list[str] | None = None, n: int = 2, lead_id: str | None = None) -> list[tuple[dict, dict]]:
    """掛け合い用: ジャンルに割り当てられた承認済みキャラを最大n人。lead_id(解説役)を先頭(A)に、それ以外は登録順。"""
    out = []; rows = db.q("select * from characters where status='approved' and archived_at is null and %s = any(genre_ids) and current_version_id is not null order by created_at", [genre_id])
    rows.sort(key=lambda c: 0 if lead_id and str(c["id"]) == str(lead_id) else 1)
    for c in rows:
        if media and not set(media) & set(c["media"]): continue
        v = db.get("character_versions", c["current_version_id"])
        if v and v["status"] == "approved": out.append((c, v))
        if len(out) >= n: break
    return out

def load_version(ctx, version: dict) -> tuple[dict, Path]:
    """承認済み版の画像群をDriveからキャッシュへ取得(版IDごと。同じ版は再ダウンロードしない)。"""
    d = ctx.tmp("char_cache") / str(version["id"])
    if (d / "model.json").exists(): return json.loads((d / "model.json").read_text()), d
    d.mkdir(parents=True, exist_ok=True)
    for a in ctx.db.q("select * from character_assets where version_id=%s and kind in ('part','expression','mouth','pose','model')", [version["id"]]): ctx.drive.download(a["drive_file_id"], d / a["name"])
    if not (d / "model.json").exists(): (d / "model.json").write_text(json.dumps(version["model"]))
    return json.loads((d / "model.json").read_text()), d

# ----------------------------------------------------------------------------- モデル化ジョブ
def _save(files: dict[str, Image.Image], d: Path) -> dict[str, Path]:
    out = {}
    for n, im in files.items(): p = d / n; im.save(p); out[n] = p
    return out

def _folder_for(name: str) -> str:
    for k, v in PLACE.items():
        if name.startswith(k): return v
    return "Parts"

def h_character_model(ctx, job: dict) -> dict:
    """元イラスト(+差分)→背景透過→パーツ/口/まぶた/表情/ポーズ→モデルJSON→プレビュー動画→Drive保存。成功したら版を review にする(承認は管理画面で人が行う)。"""
    db = ctx.db; ver = db.get("character_versions", job["payload"]["version_id"]); ch = db.get("characters", ver["character_id"]); work = ctx.tmp(f"char_{ver['id']}")
    originals = db.q("select * from character_assets where character_id=%s and kind in ('original','variant') order by created_at", [ch["id"]])
    base_row = next((a for a in originals if a["label"] == "base"), None) or next((a for a in originals if a["kind"] == "original"), None)
    if not base_row: raise PermanentError("元イラストが登録されていません")
    db.update("characters", ch["id"], {"status": "modeling"}); db.update("character_versions", ver["id"], {"status": "building"})
    base_path = ctx.drive.download(base_row["drive_file_id"], work / "in_base.png"); info = imaging.inspect(base_path)       # 検査: 形式/解像度
    variants = {}
    for a in originals:
        if a is base_row or not a["label"] or a["label"] == "base": continue
        p = ctx.drive.download(a["drive_file_id"], work / f"in_{a['id']}.png")
        try: imaging.inspect(p); variants[a["label"]] = imaging.load_rgba(p)
        except imaging.ImageRejected as e: db.log_error("character_model", f"差分{a['label']}を除外: {e}", None, job["id"])
    base_img = imaging.load_rgba(base_path); opts = dict(ver["build_opts"] or {}); notes: list[str] = []; aic = db.setting("ai_image")
    from . import vision
    # ① AIで本人の顔・目・口の位置を特定(お面・帽子等は除外)。手動指定があればそちらを優先
    if not opts.get("face_box"):
        keys = [ctx.env.gemini_key, ctx.env.gemini_paid_key]
        lm, errs = vision.detect_any(keys, base_img, vision.vision_candidates(keys, [aic.get("vision_model"), db.setting("models").get("text")])[:5])
        if lm: opts["landmarks"] = lm
        else: notes.append("AIによる顔の位置の特定に失敗したため、推定位置を使いました: " + " / ".join(errs[:3]))
        print("face detect:", "ok" if lm else errs)
    # ② 差分が足りなければ、基本イラスト1枚から画像編集AIで自動生成(有料キー・AI予算の再生成枠を使用)。生成した差分は原本として保存し、次回は再利用
    if opts.get("regen_variants"):                   # モデル変更などでAI差分を作り直す: 前回AIで作った差分は使わない(Driveのファイルは残る)
        old = [a for a in originals if a.get("source") == "inpainted"]
        for a in old: variants.pop(a["label"], None)
        if old and hasattr(ctx.drive, "trash"): ctx.drive.trash([a["drive_file_id"] for a in old])            # 前回のAI差分はDriveからも削除
        if old: db.q("delete from character_assets where id = any(%s)", [[a["id"] for a in old]]); originals = [a for a in originals if a.get("source") != "inpainted"]; notes.append(f"前回AIで作った差分{len(old)}枚を作り直します")
    ikey = ctx.env.gemini_paid_key or ctx.env.gemini_key            # 請求設定済みのプロジェクトのキーで画像編集AIを使う
    if aic.get("auto_variants", True) and ikey and opts.get("auto_variants", True):
        missing = [lb for lb in vision.VARIANTS if lb not in variants]
        if missing:
            gen = vision.make_variants(db, ikey, base_img, missing, aic, log=notes.append); fo0 = folders(ctx.drive, ch["code"]); print("ai variants:", sorted(gen), notes[-3:])
            for lb, im in gen.items():
                f = work / f"ai_{lb}.png"; im.save(f); up = ctx.drive.upload(f, fo0["Original"], f"ai_{lb}.png", "image/png")
                db.insert("character_assets", {"character_id": ch["id"], "kind": "variant", "name": f"ai_{lb}.png", "label": lb, "drive_file_id": up["id"], "sha256": up["sha256"], "width": im.width, "height": im.height, "source": "inpainted", "meta": {"generator": aic.get("model")}})
                variants[lb] = im
            if gen: notes.append(f"差分{len(gen)}枚をAIで自動生成しました（モデル: {aic.get('used_model') or aic.get('model')}）")
    elif not ikey: notes.append("差分の自動生成にはGeminiのキー(請求設定済みのもの)が必要です。口と瞬きは元の絵から自動で作りました")
    opts["ai_labels"] = sorted({a["label"] for a in originals if a.get("source") == "inpainted" and a.get("label")} | set(locals().get("gen", {}) or {}))
    try: model, files, report = M.build(base_img, variants, opts=opts)
    except Exception as e:
        model, files, report = M.static_model(base_img); report["warnings"].append(f"自動モデル化に失敗({type(e).__name__}: {e})。静止画キャラクターとして保存")    # 静止画フォールバック
    errs = M.validate(model)
    if errs: model, files, report2 = M.static_model(base_img); report["warnings"] += errs + ["モデル検証に失敗したため静止画キャラクターにしました"]
    report["info"] = info; report["warnings"] = notes + report.get("warnings", []); report["landmarks"] = opts.get("landmarks"); d = work / "out"; d.mkdir(); paths = _save(files, d); (d / "model.json").write_text(json.dumps(model, ensure_ascii=False)); fo = folders(ctx.drive, ch["code"])
    db.q("delete from character_assets where version_id=%s", [ver["id"]])
    for n, p in paths.items():
        up = ctx.drive.upload(p, fo[_folder_for(n)], f"v{ver['version']}_{n}", "image/png"); kind = "part" if n.startswith(("base", "eye")) else "mouth" if n.startswith("mouth") else "expression" if n.startswith("expr") else "pose"
        spec = next((s for grp in (model["mouths"].values(), model["expressions"].values(), model["eyes_closed"], model["poses"].values()) for s in grp if isinstance(s, dict) and s.get("file") == n), {})
        im = files[n]; db.insert("character_assets", {"character_id": ch["id"], "version_id": ver["id"], "kind": kind, "name": n, "label": n.rsplit(".", 1)[0], "drive_file_id": up["id"], "sha256": up["sha256"], "width": im.width, "height": im.height,
                                                      "source": {"variant": "user", "synth": "synth"}.get(spec.get("source"), "auto"), "meta": {"drive_name": f"v{ver['version']}_{n}", "box": spec.get("box")}})
    mu = ctx.drive.upload(d / "model.json", fo["Model"], f"v{ver['version']}_model.json", "application/json")
    db.insert("character_assets", {"character_id": ch["id"], "version_id": ver["id"], "kind": "model", "name": "model.json", "drive_file_id": mu["id"], "sha256": mu["sha256"]})
    (d / "report.json").write_text(json.dumps(report, ensure_ascii=False, default=str)); ctx.drive.upload(d / "report.json", fo["Metadata"], f"v{ver['version']}_report.json", "application/json")
    if opts.get("landmarks"):                        # 顔認識の結果を画像で保存(管理画面で確認できるように)
        try:
            from PIL import ImageDraw
            dbg = base_img.convert("RGBA").copy(); dd = ImageDraw.Draw(dbg); lmk = opts["landmarks"]; lw = max(base_img.width // 250, 3)
            dd.rectangle(lmk["face"], outline=(0, 200, 255, 255), width=lw)
            for e in lmk.get("eyes") or []: dd.rectangle(e, outline=(0, 230, 0, 255), width=lw)
            if lmk.get("mouth"): dd.rectangle(lmk["mouth"], outline=(255, 40, 80, 255), width=lw)
            dp = d / "detect.png"; dbg.save(dp); report["detect_file_id"] = ctx.drive.upload(dp, fo["Preview"], f"v{ver['version']}_detect.png", "image/png")["id"]
        except Exception: pass
    from .preview import render_preview
    pv = d / "preview.mp4"; ok = True
    try: render_preview(model, d, pv)
    except Exception as e: ok = False; report["warnings"].append(f"プレビュー生成に失敗: {type(e).__name__}")
    pid = None
    if ok: pid = ctx.drive.upload(pv, fo["Preview"], f"v{ver['version']}_preview.mp4", "video/mp4")["id"]; db.insert("character_assets", {"character_id": ch["id"], "version_id": ver["id"], "kind": "preview", "name": "preview.mp4", "drive_file_id": pid})
    db.update("character_versions", ver["id"], {"model": model, "report": report, "status": "review", "preview_drive_file_id": pid, "fallback_level": model["meta"]["fallback_level"], "model_kind": "static" if model["meta"]["fallback_level"] == "static" else "puppet2d"})
    db.update("characters", ch["id"], {"status": "review"}); shutil.rmtree(work, ignore_errors=True)
    return {"version": ver["version"], "fallback": model["meta"]["fallback_level"], "estimated": report["estimated"], "warnings": report["warnings"]}

# ----------------------------------------------------------------------------- 動画制作側
def mouth_events_for(narr_meta: dict, wav_path: Path | None) -> tuple[list[dict], str]:
    """音素(モーラ)情報があればそれを使用、無ければ音量ベースの簡易口パク。"""
    ev = narr_meta.get("mouth_events") or []
    if ev: return ev, "phoneme"
    return (lipsync.amplitude_events(wav_path) if wav_path else []), "amplitude"

def card_bbox(card_png: Path | None) -> tuple | None:
    if not card_png or not card_png.exists(): return None
    b = Image.open(card_png).getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox(); return b

def prepare(ctx, project: dict, scenes: list[dict], durs: list[float], narr_meta: dict, wav: Path, cards: list[Path | None], fps: int = 30, level: str = "full") -> dict:
    """描画前のキャラクタートラックを作成し、品質チェックを実施。level='static'は口パク/瞬き無しの静止画キャラ。"""
    ver = ctx.db.get("character_versions", project["character_version_id"]); ch = ctx.db.get("characters", project["character_id"]); model, d = load_version(ctx, ver)
    puppet = T.Puppet(model, d); puppet.static = puppet.static or level == "static"
    events, src = mouth_events_for(narr_meta, wav); total = sum(durs); mw = lipsync.weights(events, fps, total)
    tl = T.build_timeline(scenes, durs, ch["layout_default"], tuple(model["canvas"]), [card_bbox(c) for c in cards])
    tr = T.Track(puppet, tl, mw, fps, total, seed=int(str(project["id"]).replace("-", "")[:6], 16)); tr.cards = [card_bbox(c) for c in cards]
    from .qc import check_track
    rep = check_track(tr, model, d, wav, events, fps, puppet_level=level); rep["lipsync_source"] = src; rep["layouts"] = [(s.layout, s.visible, round(s.scale, 2)) for s in tl]
    return {"track": tr, "report": rep, "model": model, "character": ch, "version": ver}


def prepare_member(ctx, char_id: str, ver_id: str, seed: int, scenes: list[dict], durs: list[float], events: list[dict], wav: Path, cards: list[Path | None],
                   layout: str, fps: int = 30, level: str = "full") -> dict:
    """掛け合いの1人ぶんのトラック(立ち位置を固定)。wav はこの話者の声だけを残した音声(口パク同期の検査用)。"""
    ver = ctx.db.get("character_versions", ver_id); ch = ctx.db.get("characters", char_id); model, d = load_version(ctx, ver)
    puppet = T.Puppet(model, d); puppet.static = puppet.static or level == "static" or ver["fallback_level"] != "full"
    total = sum(durs)
    if not events: events = lipsync.amplitude_events(wav)               # 音素情報が無ければ、この話者の声だけの音量から口パク
    mw = lipsync.weights(events, fps, total)
    sc = [{**s, "char_layout": s.get("char_layout") if s.get("char_layout") in L.LAYOUTS else layout, "char_visible": s.get("char_visible", True) is not False} for s in scenes]; cb = [card_bbox(c) for c in cards]
    tl = T.build_timeline(sc, durs, layout, tuple(model["canvas"]), cb)
    tr = T.Track(puppet, tl, mw, fps, total, seed=seed); tr.cards = cb
    from .qc import check_track
    rep = check_track(tr, model, d, wav, events, fps, puppet_level=level)
    return {"track": tr, "report": rep, "name": ch["name"]}

def h_character_preview(ctx, job: dict) -> dict:
    """管理画面で編集した版(モデルJSONのみ変更・画像は共有)のプレビュー動画を生成し、レビュー待ちにする。再モデル化(画像処理)はしない。"""
    from .preview import render_preview
    db = ctx.db; ver = db.get("character_versions", job["payload"]["version_id"]); ch = db.get("characters", ver["character_id"]); work = ctx.tmp(f"cprev_{ver['id']}"); d = work / "m"; d.mkdir()
    for a in db.q("select * from character_assets where version_id=%s and kind in ('part','expression','mouth','pose')", [ver["id"]]): ctx.drive.download(a["drive_file_id"], d / a["name"])
    errs = M.validate(ver["model"])
    if errs: raise PermanentError("モデルの検証に失敗: " + ", ".join(errs))
    pv = work / "preview.mp4"; render_preview(ver["model"], d, pv); fo = folders(ctx.drive, ch["code"])
    up = ctx.drive.upload(pv, fo["Preview"], f"v{ver['version']}_preview.mp4", "video/mp4")
    db.update("character_versions", ver["id"], {"preview_drive_file_id": up["id"], "status": "review"}); db.update("characters", ch["id"], {"status": "review"}); shutil.rmtree(work, ignore_errors=True)
    return {"version": ver["version"]}
