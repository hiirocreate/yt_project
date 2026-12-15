"""総集編(横長 1920x1080): 作った動画をつないで1本にする。
- ショートの総集編: 同じジャンルのショートを8分以上になるまで集める(月1〜2本)。縦長の映像は中央に置き、左右はぼかした映像+章の見出し
- 通常動画のテーマ別総集編: 前月の通常動画をテーマごとにまとめる(月1回・「●●総集編」)
- 各動画の最後の「高評価・チャンネル登録」画面は切り落とし、総集編の最後に1回だけ入れる(話の間に挟まない)
- 概要欄に章(チャプター)の時刻を入れる。サムネイルは専用(AIイラスト or 元動画のサムネを並べたもの)"""
from __future__ import annotations
import datetime as dt, json, shutil, subprocess
from pathlib import Path
from PIL import Image, ImageDraw
from . import cards, canvas, render
from .config import JST

MIN_TOTAL = 480                 # 8分以上
SEG = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", "30", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "192k"]

def _ff(args: list[str], what: str):
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", *args], capture_output=True, text=True)
    if r.returncode: raise RuntimeError(f"{what}: {r.stderr[-300:]}")

def _dur(p: Path) -> float: return float(render.probe(p)["format"]["duration"])

def ts(sec: float) -> str:
    sec = int(sec); h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"

# ------------------------------------------------------------------ 元動画の選び方
def pick_shorts(db, genre_id, min_total: int = MIN_TOTAL, max_n: int = 15) -> list[dict]:
    """まだ総集編に入っていない、完成済みのショートを古い順に。合計が min_total 秒に届かなければ空(まだ作らない)。"""
    used = {str(x) for r in db.q("select source_ids from video_projects where format='compilation' and genre_id=%s and status not in ('cancelled','failed')", [genre_id]) for x in (r["source_ids"] or [])}
    rows = db.q("""select id, title, duration_sec, final_drive_file_id, thumbnail_drive_file_id, topic from video_projects
                   where genre_id=%s and format='short' and status in ('ready','published') and final_drive_file_id is not null order by created_at""", [genre_id])
    out, total = [], 0.0
    for r in rows:
        if str(r["id"]) in used: continue
        out.append(r); total += float(r["duration_sec"] or 0)
        if total >= min_total + 120 or len(out) >= max_n: break
    return out if total >= min_total else []

def pick_long_themes(db, genre_id, month: str) -> dict[str, list[dict]]:
    """前月の通常動画をテーマ(企画の大分類)ごとに。2本以上あるテーマだけ。"""
    used = {str(x) for r in db.q("select source_ids from video_projects where format='compilation' and genre_id=%s and status not in ('cancelled','failed')", [genre_id]) for x in (r["source_ids"] or [])}
    rows = db.q("""select id, title, duration_sec, final_drive_file_id, thumbnail_drive_file_id, topic from video_projects
                   where genre_id=%s and format='long' and month=%s and status in ('ready','published') and final_drive_file_id is not null order by created_at""", [genre_id, month])
    by: dict[str, list] = {}
    for r in rows:
        if str(r["id"]) in used: continue
        by.setdefault(((r["topic"] or {}).get("theme") or "まとめ").strip(), []).append(r)
    return {k: v for k, v in by.items() if len(v) >= 2}

def create(db, genre: dict, kind: str, sources: list[dict], theme: str | None = None, now: dt.datetime | None = None) -> dict:
    """総集編のプロジェクトを作って compile ジョブを入れる。"""
    now = (now or dt.datetime.now(JST)).astimezone(JST)
    title = (f"【{theme}総集編】{genre['name']} 一気見まとめ" if kind == "long" else f"【総集編】{genre['name']}まとめ{len(sources)}本 一気見【{now.year}年{now.month}月】")
    from . import lang as L
    code = L.of(genre)
    if code != "ja":                                                               # 外国語チャンネル: タイトルもその言語(元動画のタイトルは既にその言語)
        title = f"[{L.t(code, 'compilation')}] {theme + ' — ' if kind == 'long' and theme else ''}{len(sources)} videos in one go ({now:%Y-%m})" if code.startswith("en") else f"[{L.t(code, 'compilation')}] {theme or ''} ({now:%Y-%m})".replace(" ()", "")
    p = db.insert("video_projects", {"genre_id": genre["id"], "month": now.strftime("%Y-%m"), "title": title[:100], "format": "compilation", "source_ids": [s["id"] for s in sources],
                                     "topic": {"title": title, "compilation": kind, "theme": theme}, "status": "render", "stage": "render",
                                     "duration_target": int(min(sum(float(s["duration_sec"] or 60) for s in sources), 3600)), "idempotency_key": f"compile:{genre['id']}:{kind}:{theme or ''}:{now.date()}"})
    db.enqueue("compile", str(p["id"]), {}, idem=f"compile:{p['id']}")
    return p

# ------------------------------------------------------------------ 映像
def chapter_overlay(n: int, title: str, dest: Path, portrait_src: bool) -> Path:
    """章の見出し(左上)。縦長の元動画なら左の空きに大きく、横長なら左上に小さく。"""
    W, H = cards.W, cards.H; img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    if portrait_src:
        f1 = cards.font(96, "impact"); d.text((60, 90), f"#{n}", font=f1, fill=(255, 204, 51, 255), stroke_width=6, stroke_fill=(10, 10, 16, 255))
        lines, f2 = cards.fit_lines(d, title, 52, 520, max_lines=4, min_size=34)
        for i, l in enumerate(lines): d.text((60, 230 + i * int(f2.size * 1.3)), l, font=f2, fill=(255, 255, 255, 255), stroke_width=5, stroke_fill=(10, 10, 16, 255))
    else:
        f = cards.font(40); w = d.textlength(f"#{n} {title}"[:40], font=f); d.rounded_rectangle([30, 26, 30 + w + 40, 92], radius=18, fill=(10, 10, 16, 190))
        d.text((50, 59), f"#{n} {title}"[:40], font=f, fill=(255, 255, 255, 255), anchor="lm")
    dest.parent.mkdir(parents=True, exist_ok=True); img.save(dest); return dest

def segment(src: Path, out: Path, trim_end: float, overlay: Path) -> Path:
    """元動画1本 → 横長の区間。最後の「高評価・チャンネル登録」(trim_end秒)は切る。"""
    pr = render.probe(src); v = next(s for s in pr["streams"] if s["codec_type"] == "video"); dur = max(float(pr["format"]["duration"]) - trim_end, 1.0)
    W, H = cards.W, cards.H; portrait = int(v["height"]) > int(v["width"])
    if portrait:
        vf = (f"[0:v]split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=28:3,eq=brightness=-0.18:saturation=0.8[bg];"
              f"[b]scale=-2:{H}[fg];[bg][fg]overlay=(W-w)/2:0[v0];[v0][1:v]overlay=0:0,fps=30,format=yuv420p,setsar=1[v]")
    else: vf = f"[0:v]scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2[v0];[v0][1:v]overlay=0:0:enable='lt(t,5)',fps=30,format=yuv420p,setsar=1[v]"
    has_a = any(s["codec_type"] == "audio" for s in pr["streams"])
    args = ["-i", str(src), "-loop", "1", "-i", str(overlay)] + ([] if has_a else ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"])
    _ff(args + ["-filter_complex", vf, "-map", "[v]", "-map", "0:a" if has_a else "2:a", "-t", f"{dur:.3f}", *SEG, str(out)], "segment"); return out

def still(png: Path, sec: float, out: Path) -> Path:
    _ff(["-loop", "1", "-framerate", "30", "-t", f"{sec:.3f}", "-i", str(png), "-f", "lavfi", "-t", f"{sec:.3f}", "-i", "anullsrc=r=44100:cl=stereo",
         "-vf", f"scale={cards.W}:{cards.H},format=yuv420p,setsar=1", "-shortest", *SEG, str(out)], "still"); return out

def concat(parts: list[Path], out: Path) -> Path:
    lst = out.with_suffix(".txt"); lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    _ff(["-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(out)], "concat"); return out

def collage_thumb(thumbs: list[Path], title: str, style: dict, dest: Path, text: bool = True) -> Path:
    """元動画のサムネを並べ、大きなタイトルを乗せた総集編専用サムネ(1280x720)。"""
    W, H = 1280, 720; img = cards.gradient("#141a2e", "#05070d", (W, H)).convert("RGB"); n = min(len(thumbs), 4) or 1; cw = W // n
    for i, t in enumerate(thumbs[:4]):
        im = Image.open(t).convert("RGB"); r = max(cw / im.width, H / im.height); im = im.resize((int(im.width * r) + 1, int(im.height * r) + 1))
        img.paste(im.crop(((im.width - cw) // 2, (im.height - H) // 2, (im.width - cw) // 2 + cw, (im.height - H) // 2 + H)), (i * cw, 0))
    if not text: dest.parent.mkdir(parents=True, exist_ok=True); img.save(dest, quality=90); return dest
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov); acc = cards.hex_rgb(style.get("accent", "#ffcc33"))
    d.rectangle([0, int(H * 0.52), W, H], fill=(0, 0, 0, 175)); d.rectangle([0, int(H * 0.52), W, int(H * 0.52) + 8], fill=acc + (255,))
    lines, f = cards.fit_lines(d, title, 88, W - 80, kind="impact", max_lines=2, min_size=52)
    for i, l in enumerate(lines): cards.headline(d, (W / 2, int(H * 0.52) + 40 + i * int(f.size * 1.2)), l, f, anchor="ma")
    img = Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB"); dest.parent.mkdir(parents=True, exist_ok=True); img.save(dest, quality=90); return dest

# ------------------------------------------------------------------ ジョブ
def h_compile(ctx, job: dict) -> dict:
    from .stages import genre_dir, set_project, channel_genre_id
    from .publishing import ensure_publishing_job, assign_slots
    db = ctx.db; pid = str(job["project_id"]); p = db.get("video_projects", pid); g = db.get("genres", p["genre_id"]); style = {**(g.get("style") or {}), **((g.get("long_settings") or {}).get("style") or {})}
    srcs = [db.get("video_projects", s) for s in (p["source_ids"] or [])]; srcs = [s for s in srcs if s and s.get("final_drive_file_id")]
    if len(srcs) < 2: set_project(db, pid, status="failed", hold_reason="総集編の元動画が足りません"); return {"skipped": "not enough sources"}
    work = ctx.tmp(f"compile_{pid}"); parts: list[Path] = []; chapters: list[tuple[float, str]] = []; t = 0.0
    with canvas.use("landscape"):
        from . import thumbstyle as TS
        from .longform import illustration
        mood = TS.mood_of(g, p["title"], p.get("topic")); chimg = TS.character_image(ctx, srcs[0], mood)                 # 元動画のメインキャラ
        ill = illustration(ctx, g, (p["topic"] or {}).get("theme") or g["name"], work / "illustration.jpg")
        thumbs = []
        for i, s in enumerate(srcs[:4], 1):
            if s.get("thumbnail_drive_file_id"):
                try: thumbs.append(ctx.drive.download(s["thumbnail_drive_file_id"], work / f"th_{i}.jpg"))
                except Exception: pass
        bgimg = Image.open(ill) if ill else (Image.open(collage_thumb(thumbs, "", style, work / "collage.jpg", text=False)) if thumbs else None)
        op = work / "title.png"; TS.compose((cards.W, cards.H), p["title"], mood, bg=bgimg, char=chimg, palette=style.get("bg"), seed=pid, art=bool(ill)).save(op)
        parts.append(still(op, 3.0, work / "p_000.mp4")); chapters.append((0.0, __import__("factory.lang", fromlist=["t"]).t(__import__("factory.lang", fromlist=["of"]).of(g), "opening"))); t = 3.0
        for i, s in enumerate(srcs, 1):
            src = ctx.drive.download(s["final_drive_file_id"], work / f"src_{i}.mp4")
            fin = db.one("select meta from generated_files where project_id=%s and kind='final' order by created_at desc limit 1", [s["id"]])
            trim = float(((fin or {}).get("meta") or {}).get("endcard_sec") or 0)              # 元動画の最後の高評価・登録画面は切る
            pr = render.probe(src); v = next(x for x in pr["streams"] if x["codec_type"] == "video")
            seg = segment(src, work / f"p_{i:03d}.mp4", trim, chapter_overlay(i, s["title"] or "", work / f"ch_{i}.png", int(v["height"]) > int(v["width"])))
            chapters.append((t, f"#{i} {s['title'] or ''}")); t += _dur(seg); parts.append(seg)
        parts.append(still(cards.endcard(code=__import__("factory.lang", fromlist=["of"]).of(g)), cards.ENDCARD_SEC, work / "p_end.mp4"))     # 高評価・チャンネル登録は最後に1回だけ
        out = concat(parts, work / f"{pid}_v{p['version']}.mp4")
    dur = _dur(out)
    thumb = work / "thumbnail.jpg"; TS.compose_checked((1280, 720), p["title"], mood, chars=chimg, bg=bgimg, seed=pid, art=bool(ill))[0].save(thumb, quality=90)       # 総集編専用サムネ
    folders = ctx.drive.project_folders(genre_dir(db, g), p["month"], pid)
    fu = ctx.drive.upload(out, folders["Final"], out.name, "video/mp4"); tu = ctx.drive.upload(thumb, folders["Final"], "thumbnail.jpg", "image/jpeg")
    db.insert("generated_files", {"project_id": pid, "kind": "final", "name": out.name, "drive_file_id": fu["id"], "sha256": fu["sha256"], "size_bytes": fu["size"], "version": p["version"], "meta": {"duration": dur, "chapters": chapters}})
    db.insert("generated_files", {"project_id": pid, "kind": "thumbnail", "name": "thumbnail.jpg", "drive_file_id": tu["id"], "sha256": tu["sha256"], "size_bytes": tu["size"], "version": p["version"]})
    # 概要欄: 章(チャプター)+ 元動画のクレジット
    credits = []
    for s in srcs:
        m = db.one("select credits from metadata where project_id=%s and platform='youtube'", [s["id"]])
        for line in ((m or {}).get("credits") or "").splitlines():
            if line.strip() and line not in credits: credits.append(line)
    chap = "\n".join(f"{ts(a)} {b}" for a, b in chapters)
    from .crosspromo import youtube_block
    yb = youtube_block(db, g["id"])
    from . import lang as L
    code = L.of(g); chl = "【チャプター】" if code == "ja" else f"[{L.t(code, 'chapters')}]"
    desc = (f"{p['title']}\n\n{chl}\n{chap}\n\n" + (yb + "\n\n" if yb else "") + "\n".join(credits))[:5000]
    tags = [f"#{g['name']}", "#総集編", "#まとめ"] if code == "ja" else ["#" + L.t(code, "compilation").replace(" ", ""), "#shorts"]
    db.q("""insert into metadata(project_id,platform,title,caption,description,hashtags,credits) values(%s,'youtube',%s,%s,%s,%s,%s)
            on conflict (project_id,platform) do update set title=excluded.title,caption=excluded.caption,description=excluded.description,hashtags=excluded.hashtags,credits=excluded.credits""",
         [pid, p["title"], p["title"], desc, tags, "\n".join(credits)])
    set_project(db, pid, final_drive_file_id=fu["id"], thumbnail_drive_file_id=tu["id"], duration_sec=round(dur, 2), status="ready", stage=None)
    for ch in db.q("select * from channels where genre_id=%s and platform='youtube' and archived_at is null and status in ('connected','expiring')", [channel_genre_id(db, g["id"])]):   # 横長はYouTubeだけ
        ensure_publishing_job(db, pid, ch)
    assign_slots(ctx); shutil.rmtree(work, ignore_errors=True)
    return {"duration": round(dur, 1), "sources": len(srcs), "chapters": len(chapters)}

def h_compile_request(ctx, job: dict) -> dict:
    """管理画面の「総集編を作る」: まだ総集編に入っていないショートを集めて総集編を作る(足りなければ作らない)。"""
    from .errors import PermanentError
    from .longform import settings
    db = ctx.db; g = db.get("genres", job["payload"]["genre_id"]); need = int(settings(g).get("compilation_min_sec") or MIN_TOTAL)
    srcs = pick_shorts(db, g["id"], need)
    if not srcs:
        have = db.one("select coalesce(sum(duration_sec),0) s, count(*) c from video_projects where genre_id=%s and format='short' and status in ('ready','published')", [g["id"]])
        raise PermanentError(f"総集編にできるショートが足りません（未収録の完成済みショートの合計が{need // 60}分に届いていません。完成済み{have['c']}本）")
    p = create(db, g, "shorts", srcs); return {"project_id": str(p["id"]), "sources": len(srcs)}
