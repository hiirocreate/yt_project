"""制作ジョブ: plan → script → assets → voice(+字幕) → render → qc。各工程の成果物はDriveに保存し、次の工程(別ランナー)がDriveから取得する。"""
from __future__ import annotations
import datetime as dt, hashlib, json, math, random, re, shutil, uuid
from pathlib import Path
from . import budget, bgm as bgmgen, cards, factcheck, licensing, planner, qc as qcmod, render, scriptgen, sources, subtitles
from .config import month_key
from .context import Ctx
from .db import Repo
from .drive import sha256_file
from .errors import HoldForReview, PermanentError, BudgetExceeded
from .reading import normalize
from .voice import build_narration, split_sentences, build_dialogue
from .character import service as cs

STAGE_KIND = {"scripting": "script", "assets": "assets", "voice": "voice", "render": "render", "qc": "qc", "upload": "drive_upload"}

def enqueue_next(db: Repo, kind: str, pid: str, tag: str = "", payload: dict | None = None):
    p = db.get("video_projects", pid); return db.enqueue(kind, pid, payload or {}, idem=f"{kind}:{pid}:v{p['version']}{tag}")

def set_project(db: Repo, pid: str, **kw): return db.update("video_projects", pid, kw)

def genre_dir(db: Repo, genre: dict) -> str:
    """Drive上のジャンルフォルダ名（02_Genre_A / 03_Genre_B …）。追加ジャンルも自動採番し固定する。"""
    m = db.setting("genre_dirs") if db.one("select 1 from system_settings where key='genre_dirs'") else {}
    gid = str(genre["id"])
    if gid in m: return m[gid]
    n = 2 + len(m); label = "".join(c for c in genre["slug"].replace("genre-", "Genre_").title() if c.isalnum() or c == "_") or "Genre"
    m[gid] = f"{n:02d}_{label}"; db.set_setting("genre_dirs", m); return m[gid]

def resume_project(db: Repo, pid: str) -> dict | None:
    """人間が問題を解消した後、保留した工程から再開（成功済み工程は再実行しない）。"""
    p = db.get("video_projects", pid)
    if p["status"] != "hold": return None
    stage = p["stage"] or "scripting"; set_project(db, pid, status=stage, hold_reason=None, hold_detail=None)
    return db.enqueue(STAGE_KIND[stage], pid, {"resumed": True}, idem=f"{STAGE_KIND[stage]}:{pid}:v{p['version']}:r{uuid.uuid4().hex[:6]}")

# ---------------------------------------------------------------- plan
def month_cap(db: Repo, g: dict) -> int:
    """そのジャンルで月に作るショートの上限 = 月の投稿数(目標) + 予備(既定5本)。ここまで作ったら、その月はもう自動では作らない。"""
    t = int(g.get("monthly_target") or 0)
    return t + int(db.setting("automation").get("monthly_buffer", 5)) if t > 0 else 0     # 目標0本(止めているジャンル)は予備も作らない

def made_this_month(db: Repo, gid, m: str) -> int:
    only_short = " and format='short'" if _has_col(db, "video_projects", "format") else ""
    return db.one("select count(*) c from video_projects where genre_id=%s and month=%s and status not in ('cancelled','failed')" + only_short, [gid, m])["c"]

def plan_daily(db: Repo, now: dt.datetime | None = None) -> list[dict]:
    """月間目標に対して、今日作るべき本数分の plan ジョブを投入（目標は「以上」: 残日数で均等割り+切り上げ）。"""
    from .config import JST
    now = (now or dt.datetime.now(JST)).astimezone(JST); m = now.strftime("%Y-%m"); out = []
    cfg = db.setting("automation")
    if cfg.get("paused"): return out
    days_left = (dt.date(now.year + (now.month == 12), now.month % 12 + 1, 1) - now.date()).days
    lf = _has_col(db, "video_projects", "format"); only_short = " and format='short'" if lf else ""
    for g in db.q("select * from genres where enabled and archived_at is null"):
        made = made_this_month(db, g["id"], m)
        per_day = max(math.ceil(max(month_cap(db, g) - made, 0) / max(days_left, 1)), 0)      # 投稿数+予備5本に届いたら、その月はもう作らない
        for i in range(per_day):
            j = db.enqueue("plan", None, {"genre_id": str(g["id"])}, idem=f"plan:{g['id']}:{now.date()}:{i}")
            if j: out.append(j)
        if lf: out += plan_long(db, g, now)
    return out

def plan_long(db: Repo, g: dict, now: dt.datetime) -> list[dict]:
    """横長の動画(ショートとは別の本数): 通常動画(8分以上)・ショートの総集編(月1〜2本)・通常動画のテーマ別総集編(月初に前月分)。"""
    from .longform import settings
    from . import compile as comp
    ls = settings(g); out: list = []; m = now.strftime("%Y-%m")
    if not ls.get("enabled"): return out
    dim = (dt.date(now.year + (now.month == 12), now.month % 12 + 1, 1) - dt.timedelta(days=1)).day; frac = now.day / dim
    cnt = lambda fmt, extra="": db.one(f"select count(*) c from video_projects where genre_id=%s and month=%s and format=%s and status not in ('cancelled','failed'){extra}", [g["id"], m, fmt])["c"]
    want = math.ceil(int(ls.get("long_per_month") or 0) * frac)                     # 通常動画: 月の本数を日割りで(早めに)
    if cnt("long") < want:
        j = db.enqueue("plan", None, {"genre_id": str(g["id"]), "format": "long"}, idem=f"plan_long:{g['id']}:{now.date()}")
        if j: out.append(j)
    want_c = math.floor(int(ls.get("compilations_per_month") or 0) * frac)          # ショートの総集編: 月の後半に(ショートがたまってから)
    if cnt("compilation", " and topic->>'compilation'='shorts'") < want_c:
        srcs = comp.pick_shorts(db, g["id"], int(ls.get("compilation_min_sec") or comp.MIN_TOTAL))
        if srcs: out.append(comp.create(db, g, "shorts", srcs, now=now))
    if ls.get("long_compilation", True) and now.day <= 3:                            # 通常動画のテーマ別総集編: 月初に前月分
        prev = (now.replace(day=1) - dt.timedelta(days=1)).strftime("%Y-%m")
        for theme, srcs in comp.pick_long_themes(db, g["id"], prev).items():
            if sum(float(s["duration_sec"] or 0) for s in srcs) >= comp.MIN_TOTAL: out.append(comp.create(db, g, "long", srcs, theme=theme, now=now))
    return out

def is_long(p: dict) -> bool: return (p.get("format") or "short") == "long"

def genre_for(db: Repo, p: dict) -> dict:
    """通常動画(横長)はジャンルの「通常動画用の設定」で上書きしたものを使う(ショートとは別の設定)。"""
    g = db.get("genres", p["genre_id"])
    if is_long(p):
        from .longform import genre_view
        g = genre_view(g)
    from . import lang as L
    if not L.is_ja(g) and (g.get("style") or {}).get("format") == "thread":     # まとめ風(2ch/なんJ)は日本語だけ。外国語は通常の構成で作る
        g = {**g, "style": {**(g.get("style") or {}), "format": "standard"}}
    return g

_COLS: dict[tuple, bool] = {}
def _has_col(db: Repo, table: str, col: str) -> bool:
    k = (id(db), table, col)
    if k not in _COLS: _COLS[k] = bool(db.one("select 1 from information_schema.columns where table_name=%s and column_name=%s", [table, col]))
    return _COLS[k]

def channel_genre_id(db: Repo, genre_id) -> str:
    """投稿先チャンネルを持つジャンル。ジャンル設定で「他のジャンルのチャンネルを使う」にしていればそのジャンル(1段だけたどる)。"""
    if genre_id and _has_col(db, "genres", "publish_genre_id"):
        r = db.one("select publish_genre_id from genres where id=%s", [genre_id])
        if r and r["publish_genre_id"]: return str(r["publish_genre_id"])
    return str(genre_id)

def cast_of(db: Repo, p: dict) -> list[dict]:
    """出演キャラ(2人以上なら掛け合い)。[{id,version_id,role,name,row}]"""
    out = []
    for m in (p.get("cast_members") or []):
        row = db.get("characters", m["id"])
        if row: out.append({**m, "row": row})
    return out

def h_plan(ctx: Ctx, job: dict) -> dict:
    db = ctx.db; g = db.get("genres", job["payload"]["genre_id"]); cfg = db.setting("storage")
    pre = db.get("video_projects", job["project_id"]) if job.get("project_id") else None
    fmt = (job.get("payload") or {}).get("format") or (pre or {}).get("format") or "short"
    if fmt == "long":
        from .longform import genre_view, settings as lset
        ls = lset(g); g = genre_view(g)
    if db.setting("automation").get("paused"): raise HoldForReview("自動処理が一時停止中です")
    if not pre and fmt == "short" and made_this_month(db, g["id"], ctx.now().astimezone(__import__("factory.config", fromlist=["JST"]).JST).strftime("%Y-%m")) >= month_cap(db, g):
        return {"skipped": "今月の上限(投稿数+予備)に達したので作りません"}        # 自動の予約が重なっても上限を超えない(手動の「異例で作る」は別)
    budget.ensure_month(db); ctx.drive.ensure_space(300 * 1024 * 1024, cfg["min_free_gb"])    # 容量不足なら新規制作を停止
    st0 = g.get("style") or {}; rng = random.Random(f"news:{job['id']}"); ratio = float(st0.get("news_ratio") or 0)
    news_mode = "theme" if fmt == "short" and ratio > 0 and rng.random() < ratio else "weave" if st0.get("news_weave") else None     # 時事ネタ: テーマにする回 / いつもの題材に一言絡める
    news = planner.recent_news(getattr(ctx, "grounded", None), g, ctx.now()) if news_mode else []
    try:                                                    # 類似ジャンルでYouTubeで伸びている動画(1日キャッシュ)。取れなければいつも通り
        from . import trends as TR
        trend_items = TR.fetch(ctx, g, "long" if fmt == "long" else "short") if (g.get("style") or {}).get("use_trends", True) else []
    except Exception: trend_items = []
    try: topic = planner.plan_topic(db, ctx.llm, g, news=news, news_mode=news_mode, trends=trend_items)
    except ValueError: raise HoldForReview("重複しない企画を生成できませんでした。ジャンル設定(テーマ)を見直してください", {"genre": g["name"]})
    target = (random.Random(str(job["id"])).randint(int(ls["min_sec"]), int(max(ls["max_sec"], ls["min_sec"]))) if fmt == "long"         # 通常動画: 8分以上
              else random.Random(str(job["id"])).randint(db.setting("video")["min_sec"], db.setting("video")["max_sec"]))
    st = g.get("style") or {}
    cast = cs.pick_cast(db, g["id"], ["youtube"] if fmt == "long" else ["youtube", "tiktok"], int(st.get("cast_max", 2)), lead_id=st.get("cast_lead_id"))   # 承認済みキャラクターの現行版を固定(後の更新で過去動画が変わらない)
    pick = cast[0] if cast else None
    fields = {"title": topic["title"], "topic": topic, "status": "scripting", "stage": "scripting", "duration_target": target, **({"format": "long"} if fmt == "long" else {}),
              "character_id": pick[0]["id"] if pick else None, "character_version_id": pick[1]["id"] if pick else None}
    if _has_col(db, "video_projects", "cast_members"):
        fields["cast_members"] = [{"id": str(c["id"]), "version_id": str(v["id"]), "role": "AB"[i], "name": c["name"]} for i, (c, v) in enumerate(cast[:2])]
    if job.get("project_id"):                       # 管理画面から作成: 先に作られた(企画中の)プロジェクトを更新する
        p = set_project(db, job["project_id"], **fields) or db.get("video_projects", job["project_id"])
    else:
        p = db.insert("video_projects", {"genre_id": g["id"], "month": month_key(), "idempotency_key": f"project:{job['id']}", **fields})
    enqueue_next(db, "script", p["id"]); return {"project_id": str(p["id"]), "title": topic["title"]}

# ---------------------------------------------------------------- script
def h_script(ctx: Ctx, job: dict) -> dict:
    db = ctx.db; p = db.get("video_projects", job["project_id"]); g = genre_for(db, p); topic = p["topic"]
    import time as _t
    t0 = _t.time(); marks: list = []
    def lap(name: str): marks.append(f"{name} {_t.time() - t0:.0f}s"); print(f"[script] {p['id']} {name}: {_t.time() - t0:.0f}s", flush=True)
    got = sources.gather(topic, ctx.grounded, ctx.wiki, getattr(ctx, "web", None)); lap(f"資料集め({len(got.get('sources') or [])}件)")
    if (topic or {}).get("news"):                             # 時事ネタ: 確認したニュースを資料と出典に足す
        nw = topic["news"]; got["material"] = f"【ニュース({nw.get('date')})】{nw.get('headline')}: {nw.get('summary')}\n\n" + (got.get("material") or "")
        got["sources"] = [*got.get("sources", []), *[{"url": s["url"], "title": s.get("title", ""), "rank": sources.rank_of(s["url"])} for s in nw.get("sources") or [] if s.get("url") not in {x["url"] for x in got.get("sources", [])}]]
    structure = scriptgen.choose_structure(db, g["id"], random.Random(str(p["id"])))
    chrow = db.get("characters", p["character_id"]) if p["character_id"] else None
    cast = cast_of(db, p); pl = job.get("payload") or {}; target = int(p["duration_target"]); feedback = (pl.get("feedback") or "").strip()
    prev = pl.get("prev_duration"); vcfg = db.setting("video")
    if prev and any("尺" in f for f in pl.get("failed") or []):              # 前回の尺の過不足を補正(文字数の目標を実測に合わせて増減)
        lo, hi = (480, 1200) if is_long(p) else (vcfg["min_sec"], 180)
        target = int(min(max(target * target / float(prev), lo), hi)) if float(prev) > 0 else target
    gen = scriptgen.generate
    if is_long(p):                                        # 通常動画(横長・8分以上): 章立てして章ごとに作る
        from . import longform; gen = longform.generate
    script = gen(ctx.llm, db, topic, g, target, got["material"], got["sources"], structure, character=chrow, feedback=feedback,
                                cast=[{"role": m["role"], "name": m["name"], "personality": m["row"].get("personality")} for m in cast] if len(cast) >= 2 else None,
                                relation={k: (g.get("style") or {}).get(k) for k in ("cast_relation", "cast_call_ab", "cast_call_ba")})
    lap(f"台本{'(編集者チェック ' + str((script.get('review') or {}).get('score')) + '点)' if script.get('review') else ''}")
    fmode = factcheck.mode_of(g)
    report = factcheck.check(ctx.llm, script, got["material"], got["sources"], topic, g, final=fmode == "strict")
    if report.get("issues"):                              # 疑いがあれば、その箇所だけ自動で直して再検査(直してもダメな時だけ保留)
        script = factcheck.repair(ctx.llm, script, report["issues"])
        report = factcheck.check(ctx.llm, script, got["material"], got["sources"], topic, g, final=True); report["auto_repaired"] = 1
    from . import lang as _L
    if report.get("needs_hedge"): script = factcheck.hedge(ctx.llm, script, report["needs_hedge"], _L.of(g))        # 断定を避ける表現へ(台本の言語で)
    script = scriptgen.clean_foreign(script, _L.of(g))                          # 外国語の台本に日本語の言い回し・句読点が混ざっていたら取り除く
    lap("事実確認")
    sim = scriptgen.check_similarity(db, g["id"], script, topic, str(p["id"]), db.setting("quality")["similarity_block"])
    ver = (db.one("select coalesce(max(version),0)+1 v from video_scripts where project_id=%s", [p["id"]]) or {"v": 1})["v"]
    if script.get("bgm_mood") and script.get("scenes"): script["scenes"][0]["bgm_mood"] = script["bgm_mood"]       # 台本が選んだBGMの雰囲気を保存
    if script.get("title_emphasis") and script.get("scenes"): script["scenes"][0]["title_emphasis"] = script["title_emphasis"]     # サムネ・タイトル画面で目立たせる語
    script = scriptgen.ensure_thumb_text(ctx.llm, script, g)                       # サムネの一言を必ず用意(長い題名をそのまま載せると文字が小さくなる)
    if script.get("thumb") and script.get("scenes"): script["scenes"][0]["thumb"] = script["thumb"]                              # サムネの表情(内容に合わせて台本が選ぶ)
    db.insert("video_scripts", {"project_id": p["id"], "version": ver, "title": script["title"], "hook": script.get("hook"), "narration": script["narration"], "scenes": script["scenes"],
                                "captions": script.get("caption"), "hashtags": script.get("hashtags", []), "facts": report, "sources": got["sources"], "similarity": sim, "structure": structure})
    ja_note = {k: script[k] for k in ("title_ja", "summary_ja") if script.get(k)}   # 外国語の動画: 管理画面に出す日本語訳
    set_project(db, p["id"], title=script["title"], status="assets", stage="assets", **({"topic": {**(p.get("topic") or {}), **ja_note}} if ja_note else {}))
    enqueue_next(db, "assets", p["id"]); return {"title": script["title"], "structure": structure, "sources": len(got["sources"])}

# ---------------------------------------------------------------- assets
def _latest_script(db: Repo, pid: str) -> dict:
    return db.one("select * from video_scripts where project_id=%s order by version desc limit 1", [pid])

def register_asset(ctx: Ctx, path: Path, name: str, kind: str, parent: str, mime: str, lic: dict, **meta) -> dict:
    """SHA-256で重複検知。既存ならそのAsset IDを再利用し、再アップロードしない。"""
    db = ctx.db; sha = sha256_file(path); ex = db.one("select * from assets where sha256=%s", [sha])
    if ex: return ex
    up = ctx.drive.upload(path, parent, name, mime)
    a = db.insert("assets", {"name": name, "kind": kind, "drive_file_id": up["id"], "sha256": sha, "mime": mime, "size_bytes": path.stat().st_size, **meta})
    db.insert("asset_licenses", {"asset_id": a["id"], "license_name": lic["name"], "terms_url": lic.get("url"), "commercial_ok": lic.get("commercial"), "youtube_ok": lic.get("youtube"),
                                 "tiktok_ok": lic.get("tiktok"), "attribution_required": lic.get("attribution", False), "credit_text": lic.get("credit"), "checked_at": ctx.now()})
    db.insert("drive_files", {"drive_file_id": up["id"], "parent_id": parent, "name": name, "mime": mime, "size_bytes": a["size_bytes"], "sha256": sha})
    return a

def _usable_assets(db: Repo, kinds: list[str], genre_slug: str, now) -> list[dict]:
    rows = db.q("""select a.*, l.commercial_ok, l.youtube_ok, l.tiktok_ok, l.expires_at, l.attribution_required, l.credit_text from assets a join asset_licenses l on l.asset_id=a.id
                   where a.archived_at is null and a.kind = any(%s) and (cardinality(a.genres)=0 or %s = any(a.genres)) order by a.created_at desc""", [kinds, genre_slug])
    return [r for r in rows if licensing.usable(r, now)[0]]

def _recently_used(db: Repo, genre_id: str, n: int = 3) -> set[str]:
    return {str(r["asset_id"]) for r in db.q("""select u.asset_id from asset_usages u join video_projects p on p.id=u.project_id where p.genre_id=%s
                                               and p.id in (select id from video_projects where genre_id=%s order by created_at desc limit %s)""", [genre_id, genre_id, n])}

def h_assets(ctx: Ctx, job: dict) -> dict:
    db = ctx.db; pid = str(job["project_id"]); p = db.get("video_projects", pid); g = genre_for(db, p); sc = _latest_script(db, pid)
    ai = db.setting("ai_video"); work = ctx.tmp(f"assets_{pid}"); gd = genre_dir(db, g)
    folders = ctx.drive.project_folders(gd, p["month"], pid); set_project(db, pid, drive_folder_id=folders["base"])
    bg_folder = ctx.drive.ensure_path("01_CommonAssets/Backgrounds"); used_recent = _recently_used(db, str(g["id"]))
    scenes = sc["scenes"]; ai_idx = sorted([i for i, s in enumerate(scenes) if (s.get("visual") or {}).get("type") == "ai"], key=lambda i: -float(scenes[i].get("importance", 0.5)))[: int(ai.get("max_clips_per_video", 1))]
    db.q("delete from asset_usages where project_id=%s", [pid]); contains_ai = False; log = []
    thread = (g.get("style") or {}).get("format") == "thread" or any((x.get("on_screen") or {}).get("post") for x in scenes)
    if thread: ai_idx = []                           # まとめ風: 素材サイトの画像・動画やAI映像は使わず、シンプルな背景だけ
    if is_long(p): ai_idx = []                       # 通常動画(横長): AI映像は縦長なので使わない。素材は横長のものを探す
    if ctx.pexels is not None: ctx.pexels.orientation = "landscape" if is_long(p) else "portrait"
    for i, s in enumerate(scenes):
        vis = s.get("visual") or {}; kind, drive_id, asset_id, is_ai = "motion", None, None, False
        if thread: vis = {"type": "motion"}
        if i in ai_idx and ctx.omni:
            try:
                sec = int(ai["seconds_per_video"]); prior = db.one("select 1 x from ai_usage_logs where project_id=%s and kind in ('generate','regenerate') limit 1", [pid])          # 再生成は専用枠に計上
                res = ctx.omni.generate(vis.get("prompt") or vis.get("query") or s["narration"], sec, project_id=pid, dest=work / f"ai_{i}.mp4", kind="regenerate" if prior else "generate")
                up = ctx.drive.upload(res["path"], folders["GeneratedAssets"], f"scene{i}_ai.mp4", "video/mp4")
                db.insert("generated_files", {"project_id": pid, "kind": "ai_video", "name": f"scene{i}_ai.mp4", "drive_file_id": up["id"], "sha256": up["sha256"], "size_bytes": up["size"],
                                               "meta": {"prompt": vis.get("prompt"), "model": ai["model"], "seconds": res["seconds"], "resolution": res["resolution"], "cost": res["cost"], "interaction_id": res["interaction_id"]}})
                kind, drive_id, is_ai, contains_ai = "video", up["id"], True, True
            except BudgetExceeded: log.append(f"scene{i}: AI予算不足のためストック/モーションへ切替")
            except Exception as e: log.append(f"scene{i}: AI生成失敗→代替 ({type(e).__name__})")
        if kind == "motion" and vis.get("type") in ("stock", "ai"):
            lib = [a for a in _usable_assets(db, ["video", "background"], g["slug"], ctx.now()) if str(a["id"]) not in used_recent and any(w and w in " ".join(a.get("tags") or []) for w in (vis.get("query") or "").lower().split())]
            if lib: a = lib[0]; kind, drive_id, asset_id = "video", a["drive_file_id"], a["id"]
            elif ctx.pexels:
                try:
                    from .stock import relevance
                    q_ = vis.get("query") or ""; found = sorted(ctx.pexels.search(q_ or "abstract background", 10), key=lambda it: -relevance(q_, it))
                    found = [it for it in found if relevance(q_, it) >= 0.3]           # 内容と合わない素材は使わない(モーション背景にする)
                    if not found: log.append(f"scene{i}: 内容に合うストック素材が無いためモーション背景")
                    for item in found[:6]:
                        f = ctx.pexels.download(item, work / f"stock_{item['id']}.mp4"); sha = sha256_file(f); ex = db.one("select id from assets where sha256=%s", [sha])
                        if ex and str(ex["id"]) in used_recent: continue
                        src = getattr(ctx.pexels, "source", "pexels"); lic = getattr(ctx.pexels, "license", None) or __import__("factory.stock", fromlist=["LICENSE"]).LICENSE      # PexelsまたはPixabay
                        a = ex or register_asset(ctx, f, f"{src}_{item['id']}.mp4", "video", bg_folder, "video/mp4", lic, source=src, source_url=item["page"], creator=item["creator"],
                                                 tags=(vis.get("query") or "").lower().split(), genres=[], duration_sec=item.get("duration"))
                        kind, drive_id, asset_id = "video", a["drive_file_id"], a["id"]; break
                except Exception as e: log.append(f"scene{i}: ストック取得失敗→モーション背景 ({type(e).__name__})")
        if asset_id: db.insert("asset_usages", {"asset_id": asset_id, "project_id": pid, "scene_idx": i})
        db.q("""insert into video_scenes(project_id,idx,narration,on_screen,visual_kind,visual_prompt,importance,asset_id,drive_file_id,ai_generated,status,emotion,gesture,char_layout,char_visible)
                values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'ready',%s,%s,%s,%s)
                on conflict (project_id,idx) do update set narration=excluded.narration,on_screen=excluded.on_screen,visual_kind=excluded.visual_kind,visual_prompt=excluded.visual_prompt,
                asset_id=excluded.asset_id,drive_file_id=excluded.drive_file_id,ai_generated=excluded.ai_generated,status='ready',emotion=excluded.emotion,gesture=excluded.gesture,char_layout=excluded.char_layout,char_visible=excluded.char_visible""",
               [pid, i, s["narration"], json.dumps(s.get("on_screen") or {}), kind, vis.get("prompt") or vis.get("query"), s.get("importance", 0.5), asset_id, drive_id, is_ai,
                s.get("emotion"), s.get("gesture"), s.get("char_layout") if s.get("char_layout") in ("left", "right", "bottom", "center", "small") else None, s.get("char_visible", True) is not False])
    shutil.rmtree(work, ignore_errors=True)
    set_project(db, pid, contains_ai=contains_ai, status="voice", stage="voice"); enqueue_next(db, "voice", pid)
    return {"ai": contains_ai, "notes": log}

# ---------------------------------------------------------------- voice + subtitles
def name_readings(rows: list) -> dict:
    """キャラクターに設定した「名前の読み」→ 読み上げ辞書。名前の後ろに付く呼び方(ちゃん/さん/くん)もまとめて読めるよう名前単体で登録。"""
    out = {}
    for r in rows:
        if not r: continue
        y = ((r.get("voice") or {}).get("reading") or "").strip(); nm = (r.get("name") or "").strip()
        if y and nm and y != nm: out[nm] = y
    return out

# まとめ風の自動の声: 男性の声を中心に(掲示板の住人らしく)。先頭がイッチ。女性の声は少しだけ混ぜる
THREAD_AUTO_VOICES = [11, 13, 21, 12, 42, 40, 2, 39, 8, 34, 14]      # 玄野武宏/青山龍星/剣崎雌雄/白上虎太郎/ちび式じい/玄野(ツンギレ)/四国めたん/玄野(喜び)/春日部つむぎ/虎太郎(おこ)/冥鳴ひまり

def thread_voice_pool(st: dict, vset: dict, chara_voices: list) -> list[int]:
    """まとめ風の声: 先頭=イッチ、残り=住人に順に割り当て。manual=ジャンルで選んだ声、auto=男性中心の声から、キャラの声と被らないものを使う。"""
    ids = [int(x) for x in (st.get("thread_voices") or []) if str(x).lstrip("-").isdigit()]
    if (st.get("thread_voice_mode") or ("manual" if ids else "auto")) == "manual" and ids: return ids
    used = {int(v) for v in chara_voices if v is not None}
    return [v for v in THREAD_AUTO_VOICES if v not in used] or THREAD_AUTO_VOICES

def h_voice(ctx: Ctx, job: dict) -> dict:
    db = ctx.db; pid = str(job["project_id"]); p = db.get("video_projects", pid); g = genre_for(db, p); q = db.setting("quality")
    from . import lang as L
    code = L.of(g); ja = code == "ja"
    if ja:
        engine = ctx.voicevox
        if not engine or not engine.alive(): raise PermanentError("VOICEVOX Engineに接続できません（voice-generation.ymlのserviceコンテナを確認）")
    else:                                                                       # 外国語: Gemini 3.8 Flash TTS
        from .voice import GeminiTTS
        engine = getattr(ctx, "tts", None) or GeminiTTS(ctx.env.gemini_key or ctx.env.gemini_paid_key); ctx.tts = engine
        if not engine.alive(): raise PermanentError("外国語の読み上げ(Gemini TTS)に使うGeminiのAPIキーがありません（GitHubのSecretsにGEMINI_API_KEYを設定してください）")
    scenes = sorted(db.where("video_scenes", project_id=pid), key=lambda r: r["idx"]); work = ctx.tmp(f"voice_{pid}"); folders = ctx.drive.project_folders(genre_dir(db, g), p["month"], pid)
    dictionary = {**db.setting("reading_dict"), **(g.get("voice") or {}).get("dictionary", {})} if db.one("select 1 from system_settings where key='reading_dict'") else (g.get("voice") or {}).get("dictionary", {})
    narr = ("" if ja else " ").join(s["narration"] for s in scenes); wav = work / "narration.wav"      # 外国語は文の区切り(". ")が消えないようにスペースでつなぐ
    chrow = db.get("characters", p["character_id"]) if p["character_id"] else None
    vset = {**g["voice"], **({k: v for k, v in (chrow["voice"] or {}).items() if k != "credit"} if chrow else {})}      # キャラ設定(VOICEVOX話者等)を優先
    cast = cast_of(db, p); sc_script = _latest_script(db, pid)["scenes"] or []
    if ja:
        from . import reading
        dictionary = {**reading.llm_readings(ctx.llm, narr), **dictionary}            # 難読語・同形異音語の読み(LLM) < 登録辞書(優先)
        dictionary = {**dictionary, **name_readings([chrow] + [m["row"] for m in cast])}     # キャラ名の読み(設定があれば最優先)
    else: dictionary = {}; vset = L.voice_for(g, vset)
    thread = bool(sc_script) and any((x.get("on_screen") or {}).get("post") for x in sc_script) and all((x.get("on_screen") or {}).get("post") or "chara_view" in (x.get("on_screen") or {}) for x in sc_script) and len(sc_script) == len(scenes)
    dialogue = not thread and len(cast) >= 2 and all(isinstance(x.get("lines"), list) and x["lines"] for x in sc_script) and len(sc_script) == len(scenes)
    chars: dict = {}
    if thread:        # まとめ風: レスごとに声を変える(イッチは固定の声、他の住人は投稿者ごとに声を割り当て)
        st = g.get("style") or {}
        chars = {f"char_{m['role']}": m for m in cast} if cast else ({"char_A": {"role": "A", "name": chrow["name"], "row": chrow}} if chrow else {})
        pool = thread_voice_pool(st, vset, [(m["row"].get("voice") or {}).get("speaker") for m in chars.values()])
        posters = list(dict.fromkeys(x["lines"][0]["speaker"] for x in sc_script if x["lines"][0]["speaker"] not in chars)); others = [p_ for p_ in posters if p_ != "イッチ"]
        vmap = {"イッチ": pool[0]} | {p_: pool[1 + i % max(len(pool) - 1, 1)] if len(pool) > 1 else pool[0] for i, p_ in enumerate(others)}
        speed = float(st.get("thread_speed", 1.15))
        def voice_for(sp):
            if sp in chars: return {**g["voice"], **{k: v for k, v in (chars[sp]["row"].get("voice") or {}).items() if k != "credit"}, "pause": 0.25}      # キャラは自分の声
            return {**vset, "speaker": vmap.get(sp, pool[0]), "speed": speed, "pause": 0.22}
        from .voice import emotional_voice
        spk_list = ((db.setting("voicevox_speakers") or {}).get("list") or [])
        def vfor(x):                                   # キャラのセリフは感情に合わせて抑揚・スタイルを変える(住人のレスは一定のまま)
            l = x["lines"][0]; v = voice_for(l["speaker"])
            return emotional_voice(v, l.get("emotion"), l["text"], spk_list) if l["speaker"] in chars else v
        items = [{"text": x["lines"][0]["text"], "speaker": x["lines"][0]["speaker"], "voice": vfor(x)} for x in sc_script]
        az = [bool(x["lines"][0].get("aizuchi")) for x in sc_script]
        for i, it in enumerate(items):                    # 相づちレスは少し速く読み、前後の間を詰めてテンポよく流す
            if az[i]: it["voice"] = {**it["voice"], "speed": float(it["voice"].get("speed", 1.0)) + 0.1}
            if az[i] or (i + 1 < len(az) and az[i + 1]): it["voice"] = {**it["voice"], "pause": 0.06}
        res = build_dialogue(engine, items, wav, dictionary); counts = [1] * len(scenes)
    elif dialogue:    # 掛け合い: セリフごとに話者(キャラ)の声で合成
        voices = {m["role"]: {**g["voice"], **{k: v for k, v in (m["row"]["voice"] or {}).items() if k != "credit"}} for m in cast}
        if not ja:                                                              # 外国語: キャラごとにGemini TTSの声(同じ声にならないように)
            used: set = set()
            for r_ in list(voices):
                v_ = L.voice_for(g, voices[r_])
                if v_["tts_voice"] in used: v_["tts_voice"] = next((x for x in ("Puck", "Kore", "Charon", "Leda", "Fenrir", "Aoede") if x not in used), v_["tts_voice"])
                used.add(v_["tts_voice"]); voices[r_] = v_
        from .voice import emotional_voice
        spk_list = ((db.setting("voicevox_speakers") or {}).get("list") or [])
        items = [{"text": l["text"], "speaker": l["speaker"], "voice": emotional_voice(voices.get(l["speaker"], vset), l.get("emotion"), l["text"], spk_list) if ja else L.voice_for(g, voices.get(l["speaker"], vset), l.get("emotion"))} for x in sc_script for l in x["lines"]]
        res = build_dialogue(engine, items, wav, dictionary); counts = [len(x["lines"]) for x in sc_script]
    else:
        res = build_narration(engine, narr, vset, wav, dictionary); counts = [len(split_sentences(s["narration"])) for s in scenes]
    st_ = g.get("style") or {}; ttl = (p.get("title") or _latest_script(db, pid).get("title") or "").strip()
    if ttl and st_.get("title_intro", True) and st_.get("title_call", True):       # タイトルコール(メインキャラの声で。キャラがいなければナレーションの声)
        from .voice import prepend_title
        lead_v = (voice_for(next(iter(chars))) if thread and chars else voices.get(cast[0]["role"], vset) if dialogue and cast else vset)
        hook = (_latest_script(db, pid).get("hook") or "").strip()
        short_hook = not is_long(p) and 0 < len(hook) <= (22 if ja else 60)                     # ショート: 0秒目にフックの一言(1〜2秒)。長いタイトルを読むと冒頭の引きが弱くなる
        call = hook if short_hook else re.sub(r"[【】\[\]]", " ", ttl)
        try: res = prepend_title(engine, res, call, {**lead_v, "speed": float(lead_v.get("speed", 1.0)) * (1.12 if short_hook else 1.05)}, dictionary, **({"lead": 0.08, "gap": 0.12} if short_hook else {}))
        except Exception: pass
    # シーンごとの尺 = 所属する文(セリフ)の合計。先頭は導入の無音、最後は余韻を含める
    sents = res["sentences"]; k = 0; durs = []; t0 = 0.0
    for i, s in enumerate(scenes):
        n = counts[i]; grp = sents[k:k + n]; k += n
        end = (sents[k]["start"] if k < len(sents) else res["duration"]) if grp else t0; durs.append(round(max(end - t0, 0.5 if thread else 1.2), 3)); t0 = end
    asr_res = None
    if ctx.asr and ja:                                                          # 誤読の検査(日本語だけ)
        try:
            heard = ctx.asr(wav); from . import asr as asrmod
            crit = [w for s in (p["topic"].get("keywords") or []) for w in [s]] + list(factcheck.numbers_in(narr))[:8]
            asr_res = asrmod.compare(narr, heard["text"], crit)
            if asr_res["ratio"] < q["asr_min_ratio"] or asr_res["missing_terms"]: raise HoldForReview("音声の誤読の可能性があります（ASR照合で不一致）", asr_res)
        except HoldForReview: raise
        except Exception as e: asr_res = None
    emphasis = [e for s in (_latest_script(db, pid)["scenes"]) for e in (s.get("emphasis") or [])]
    # まとめ風: レス本文はカードに出すので字幕は出さない。キャラの掛け合いだけ字幕(話者名つき)
    screens = subtitles.timeline([x for x in sents if str(x.get("speaker", "")).startswith("char_")]) if thread else subtitles.timeline(sents)
    ass_text = subtitles.to_ass(screens, (g.get("subtitle") or {}).get("preset", "pop"), emphasis, **({"width": 1920, "height": 1080} if is_long(p) else {}), highlight=(g.get("subtitle") or {}).get("highlight"), size=(g.get("subtitle") or {}).get("size"),
                                accent=(g.get("style") or {}).get("accent"), mode=(g.get("subtitle") or {}).get("mode", "mix"),
                                speakers=({k: m["name"] for k, m in chars.items()} if thread else {m["role"]: m["name"] for m in cast} if dialogue else None),
                                center_free=not p["character_id"])
    ass = work / "subtitles.ass"; ass.write_text(ass_text, encoding="utf-8")
    meta = {"scene_durs": durs, "duration": res["duration"], "title_dur": res.get("title_dur"), "asr": asr_res, "voice": vset, "sentences": sents, "mouth_events": res.get("mouth_events", []), "mouth_events_by": res.get("mouth_events_by") if (dialogue or thread) else None, "dialogue": dialogue, "thread": thread, "thread_chars": sorted(chars) if thread else [], "sfx_cues": subtitles.sfx_cues(screens, emphasis)}
    wu = ctx.drive.upload(wav, folders["Audio"], "narration.wav", "audio/wav"); au = ctx.drive.upload(ass, folders["Subtitles"], "subtitles.ass", "text/plain")
    old = db.q("select drive_file_id from generated_files where project_id=%s and kind in ('narration','subtitles')", [pid])
    if hasattr(ctx.drive, "trash"): ctx.drive.trash([r["drive_file_id"] for r in old])          # 作り直し前の音声・字幕はDriveからも削除
    db.q("delete from generated_files where project_id=%s and kind in ('narration','subtitles')", [pid])
    db.insert("generated_files", {"project_id": pid, "kind": "narration", "name": "narration.wav", "drive_file_id": wu["id"], "sha256": wu["sha256"], "size_bytes": wu["size"], "meta": meta})
    db.insert("generated_files", {"project_id": pid, "kind": "subtitles", "name": "subtitles.ass", "drive_file_id": au["id"], "sha256": au["sha256"], "size_bytes": au["size"], "meta": {}})
    shutil.rmtree(work, ignore_errors=True); set_project(db, pid, status="render", stage="render"); enqueue_next(db, "render", pid)
    return {"duration": res["duration"], "asr": asr_res}

# ---------------------------------------------------------------- render
def _file(db: Repo, pid: str, kind: str) -> dict:
    return db.one("select * from generated_files where project_id=%s and kind=%s order by created_at desc limit 1", [pid, kind])

BGM_IDX = -1                                                  # asset_usages.scene_idx=-1 は「この動画のBGM」(分析でBGM別の伸びを見る)

def _bgm(ctx: Ctx, g: dict, mood: str, work: Path, pid: str | None = None) -> Path:
    path, aid = _bgm_pick(ctx, g, mood, work)
    if pid and aid:
        ctx.db.q("delete from asset_usages where project_id=%s and scene_idx=%s", [pid, BGM_IDX]); ctx.db.insert("asset_usages", {"asset_id": aid, "project_id": pid, "scene_idx": BGM_IDX})
    return path

def _bgm_pick(ctx: Ctx, g: dict, mood: str, work: Path) -> tuple[Path, str | None]:
    db = ctx.db; allb = _usable_assets(db, ["bgm"], g["slug"], ctx.now())
    lib = [a for a in allb if a.get("mood") == mood and a.get("source") != "generated"] or [a for a in allb if a.get("mood") in (None, mood)]
    if lib:                                                   # 同じBGMばかりにならないよう、候補からランダムに選ぶ
        a = random.Random(f"{g['id']}:{work.name}").choice(lib); return ctx.drive.download(a["drive_file_id"], work / f"bgm{Path(a['name']).suffix or '.wav'}"), str(a["id"])
    f = bgmgen.generate_bgm(mood or "calm", 120, work / "bgm_gen.wav")      # 自作(権利クリア)。共通素材として1回だけ登録
    a = register_asset(ctx, f, f"generated_bgm_{mood or 'calm'}.wav", "bgm", ctx.drive.ensure_path("01_CommonAssets/BGM"), "audio/wav", {"name": "自作(ffmpeg生成・CC0相当)", "commercial": True, "youtube": True, "tiktok": True}, source="generated", mood=mood or "calm", genres=[])
    return f, (str(a["id"]) if a and a.get("id") else None)

def _sfx(ctx: Ctx, work: Path) -> Path:
    db = ctx.db; lib = [a for a in _usable_assets(db, ["sfx"], "", ctx.now()) if any(w in (a["name"] or "").lower() for w in SFX_KEYWORDS["whoosh"])]
    if lib: a = random.Random(work.name).choice(lib); return ctx.drive.download(a["drive_file_id"], work / f"sfx{Path(a['name']).suffix or '.wav'}")
    f = bgmgen.generate_whoosh(work / "whoosh.wav")
    register_asset(ctx, f, "generated_whoosh.wav", "sfx", ctx.drive.ensure_path("01_CommonAssets/SoundEffects"), "audio/wav", {"name": "自作(ffmpeg生成・CC0相当)", "commercial": True, "youtube": True, "tiktok": True}, source="generated", genres=[])
    return f

SFX_PRIORITY = ["impact", "whoosh", "hit", "question", "ding", "coin", "rise", "tick", "pop"]
SCENE_SFX = {"reveal": "ding", "question": "question", "shock": "hit", "funny": "pop", "tension": "rise"}       # 台本の場面タグ → 効果音
SFX_KEYWORDS = {"whoosh": ["whoosh", "swish", "場面転換", "シュッ"], "impact": ["impact", "boom", "衝撃", "ドーン"], "hit": ["hit", "shock", "驚き", "ドン"],
                "ding": ["ding", "reveal", "bell", "決定", "キラーン", "ひらめき"], "question": ["question", "疑問", "はてな", "ピコン"], "pop": ["pop", "funny", "ポン", "コミカル", "笑い"],
                "rise": ["rise", "tension", "緊張", "上昇"], "coin": ["coin", "チャリン"], "tick": ["tick", "click", "カチ"]}

def _sfx_events(level: str, durs: list[float], scenes: list[dict], cues: dict, whoosh: Path, work: Path, library: list[dict] | None = None, fetch=None) -> list[tuple[float, Path, float]]:
    """効果音の配置(場面に合うものだけ)。level: off|light|normal|many|max。
    normal: 冒頭のドン・場面転換・台本が指定した場面の感情(驚き/疑問/ひらめき/コミカル/緊張)・強調語。
    素材ライブラリに名前で分類された効果音(例: 「驚き_xxx.mp3」)があれば、自作音より優先して使う。"""
    if level == "off": return []
    n = {"light": 1, "normal": 2, "many": 3, "max": 4}.get(level, 2); ev: list[tuple[str, float, float]] = [("impact", 0.05, 0.45)]
    cum = 0.0
    for d in durs[:-1]: cum += d; ev.append(("whoosh", max(cum - 0.12, 0), 0.22))
    if n >= 2:
        cum = 0.0
        for d, sc in zip(durs, scenes):
            k = SCENE_SFX.get((sc.get("sfx") or "none"))
            if k: ev.append((k, cum + min(0.25, d / 3), 0.3))
            cum += d
        ev += [("ding", t, 0.22) for t in cues.get("ding", [])[:3]]        # 強調語は最大3回
    if n >= 3:
        ev += [("question", t, 0.28) for t in cues.get("question", [])] + [("hit", t, 0.3) for t in cues.get("exclaim", [])]
        cum = 0.0
        for d, sc in zip(durs, scenes):
            if sc.get("on_screen"): ev.append(("tick", cum + 0.14, 0.18))
            cum += d
    if n >= 4:
        ev += [("pop", t, 0.12) for t in cues.get("pop", [])[1:]] + [("coin", t, 0.2) for t in cues.get("number", [])]
    gap = 0.18 if n >= 4 else 0.45
    ev.sort(key=lambda e: SFX_PRIORITY.index(e[0])); kept: list[tuple[str, float, float]] = []
    for e in ev:
        if all(abs(e[1] - k[1]) >= gap for k in kept): kept.append(e)
    paths: dict[str, Path] = {"whoosh": whoosh}
    for k in {e[0] for e in kept} - {"whoosh"}:
        cands = [a for a in (library or []) if any(w.lower() in (a.get("name") or "").lower() for w in SFX_KEYWORDS.get(k, []))]
        lib = random.Random(f"{work.name}:{k}").choice(cands) if cands else None        # 同じ音ばかりにならないよう候補から選ぶ
        if lib and fetch:
            try: paths[k] = fetch(lib, work / f"lib_{k}{Path(lib['name']).suffix or '.wav'}"); continue
            except Exception: pass
        paths[k] = bgmgen.generate_sfx(k, work / f"sfx_{k}.wav")
    return sorted([(t, paths[k], v) for k, t, v in kept], key=lambda x: x[0])

def _speaker_wav(wav: Path, intervals: list[tuple[float, float]], dest: Path) -> Path:
    """指定区間以外を無音にした音声(話者ごとの口パク検査用)。"""
    import wave as _w, numpy as np
    with _w.open(str(wav)) as r: prm = r.getparams(); a = np.frombuffer(r.readframes(r.getnframes()), dtype=np.int16).copy()
    keep = np.zeros(len(a), dtype=bool)
    for s, e in intervals: keep[int(s * prm.framerate):int(e * prm.framerate)] = True
    a[~keep] = 0
    with _w.open(str(dest), "wb") as w: w.setparams(prm); w.writeframes(a.tobytes())
    return dest

def _thread_cast(ctx: Ctx, p: dict) -> list[dict]:
    cast = cast_of(ctx.db, p)
    if cast: return cast
    if p["character_id"]: c = ctx.db.get("characters", p["character_id"]); return [{"id": str(c["id"]), "version_id": str(p["character_version_id"]), "role": "A", "name": c["name"], "row": c}]
    return []

SOFT_CHAR_CHECKS = {"口パクと音声の同期", "画面内に収まっている", "字幕・図解と重なっていない", "表情変更の頻度", "瞬きの自然さ"}   # 掛け合いでこれだけの不合格なら非表示にしない

def _dialogue_overlay(ctx: Ctx, p: dict, cast: list[dict], scenes: list[dict], durs: list[float], nar_meta: dict, wav: Path, cards: list[Path | None], prefix: str = ""):
    """掛け合い: Aを左・Bを右に固定配置し、各自の声に合わせて口パク。QCに通らないキャラは静止画→非表示へ縮退(動画は止めない)。"""
    from .character.track import MultiTrack
    sents = nar_meta.get("sentences") or []; by = nar_meta.get("mouth_events_by") or {}; script = _latest_script(ctx.db, str(p["id"]))["scenes"]
    speaking = [(s["start"], s["start"] + s["dur"], s.get("speaker")) for s in sents if s.get("speaker")]
    tracks, info = [], {}
    for i, m in enumerate(cast[:2]):
        role = prefix + m["role"]; layout = "duo_right" if len(cast) == 1 else "duo_left" if i == 0 else "duo_right"
        mscenes = []; held = "neutral"
        for k, s in enumerate(scenes):         # そのキャラの最初のセリフの表情を場面の表情にする(話していない場面は直前の表情を保つ=表情がちらつかない)
            mine = [l for l in (script[k].get("lines") or []) if l.get("speaker") == role] if k < len(script) else []
            if mine: held = mine[0].get("emotion") or held
            post = bool((s.get("on_screen") or {}).get("post"))     # まとめ風でレスを読んでいる間は、画面下の端に小さく居る
            mscenes.append({**s, "emotion": held, "gesture": "explain" if mine else "idle", "char_visible": s.get("char_visible", True) is not False,
                            "char_layout": (layout.replace("duo_", "thread_") if post else layout.replace("duo_", "talk_")) if prefix else layout})   # まとめ風: 待機は下の端に小さく・喋る時は中段に大きく
        sw = _speaker_wav(wav, [(a, b) for a, b, r in speaking if r == role], wav.with_name(f"narration_{role}.wav"))
        notes = []; soft = None
        for lv in ("full", "static"):
            try: prep = cs.prepare_member(ctx, m["id"], m["version_id"], int(str(p["id"]).replace("-", "")[:6], 16) + i, mscenes, durs, by.get(role, []), sw, cards, layout, level=lv)
            except Exception as e: notes.append(f"{lv}: 準備に失敗({type(e).__name__}: {str(e)[:80]})"); continue
            if prep["report"]["passed"]: tracks.append((role, prep["track"])); info[role] = {"name": m["name"], "level": lv, "notes": notes}; break
            bad = [c["name"] for c in prep["report"]["checks"] if not c["passed"]]; notes.append(f"{lv}: QC不合格 " + ", ".join(bad))
            if soft is None and set(bad) <= SOFT_CHAR_CHECKS: soft = (lv, prep)                  # 配置・同期のずれ程度なら、消すより出す方が良い
        else:
            if soft: tracks.append((role, soft[1]["track"])); info[role] = {"name": m["name"], "level": soft[0], "notes": notes, "warning": True}
            else: info[role] = {"name": m["name"], "level": "none", "notes": notes}
        print(f"[render] キャラ{m['name']}({role}): {info[role]['level']} {' / '.join(notes)}", flush=True)
    if not tracks: return None, {"dialogue": info}
    return MultiTrack(tracks, speaking, 30), {"dialogue": info, "level": "dialogue"}

def _character_overlay(ctx: Ctx, p: dict, scenes: list[dict], durs: list[float], nar_meta: dict, wav: Path, cards: list[Path | None]) -> tuple[object | None, dict]:
    """キャラクターの縮退: ①フル(口パク/瞬き/表情/モーション) → ②静止画キャラ → ③キャラ無し。QCで問題があれば縮退し、結果を記録する(動画制作は止めない)。
    ただし静止画でも画面外/重なり等の異常が残る場合は保留(公開待ちにしない)。"""
    cast = cast_of(ctx.db, p)
    if nar_meta.get("dialogue") and len(cast) >= 2: return _dialogue_overlay(ctx, p, cast, scenes, durs, nar_meta, wav, cards)
    if not p["character_id"]: return None, {}
    ver = ctx.db.get("character_versions", p["character_version_id"]); levels = ["full", "static"] if ver["fallback_level"] == "full" else ["static"]; notes = []
    for lv in levels:
        try: prep = cs.prepare(ctx, p, scenes, durs, nar_meta, wav, cards, level=lv)
        except Exception as e: notes.append(f"{lv}: 準備に失敗({type(e).__name__})"); continue
        rep = prep["report"]
        if rep["passed"]:
            if lv != levels[0] or notes: ctx.db.update("video_projects", p["id"], {"character_fallback": lv})
            return prep["track"], {"level": lv, "report": rep, "notes": notes}
        notes.append(f"{lv}: QC不合格 " + ", ".join(c["name"] for c in rep["checks"] if not c["passed"]))
    ctx.db.update("video_projects", p["id"], {"character_fallback": "none"})
    raise HoldForReview("キャラクターの品質チェックに失敗しました（修正対象として記録）", {"notes": notes})

def _thumb_asset(ctx: Ctx, mood: str, pid: str, work: Path, slug: str = "") -> Path | None:
    """管理画面で登録したサムネ素材(タグ thumbnail の背景画像)。雰囲気が合うものを優先。権利確認済みのものだけ。"""
    rows = [a for a in _usable_assets(ctx.db, ["background"], slug, ctx.now()) if "thumbnail" in (a.get("tags") or [])]
    pick = [a for a in rows if a.get("mood") == mood] or [a for a in rows if not a.get("mood")]
    if not pick: return None
    a = random.Random(f"tbg:{pid}").choice(pick)
    try: f = ctx.drive.download(a["drive_file_id"], work / f"thumb_bg{Path(a['name']).suffix or '.png'}")
    except Exception: return None
    ctx.db.q("delete from asset_usages where project_id=%s and scene_idx=-2", [pid]); ctx.db.insert("asset_usages", {"asset_id": a["id"], "project_id": pid, "scene_idx": -2})   # クレジット表記の対象にする
    return f

def h_render(ctx: Ctx, job: dict) -> dict:
    """通常動画(横長)は画面サイズ・配置を横長に切り替えて描画する。"""
    p = ctx.db.get("video_projects", str(job["project_id"]))
    if is_long(p):
        from . import canvas
        with canvas.use("landscape"): return _render(ctx, job)
    return _render(ctx, job)

def _render(ctx: Ctx, job: dict) -> dict:
    import time as _t; _t0 = _t.time(); lap = lambda what: print(f"[render] {pid} {what}: {_t.time() - _t0:.0f}s", flush=True)      # Actionsのログで時間のかかる所を見る
    db = ctx.db; pid = str(job["project_id"]); p = db.get("video_projects", pid); g = genre_for(db, p); work = ctx.tmp(f"render_{pid}"); sc = _latest_script(db, pid)
    scenes = sorted(db.where("video_scenes", project_id=pid), key=lambda r: r["idx"]); nar = _file(db, pid, "narration"); ass = _file(db, pid, "subtitles"); durs = nar["meta"]["scene_durs"]
    ctx.drive.download(nar["drive_file_id"], work / "narration.wav"); ctx.drive.download(ass["drive_file_id"], work / "subtitles.ass")
    style = {**(g.get("style") or {})}; xf = 0.3; clips = []; has_char = bool(p["character_id"])
    thread = bool(nar["meta"].get("thread")); posts = [s_["on_screen"].get("post") for s_ in scenes] if thread else []
    if thread:                                    # まとめ風: ビューごとにレスを積み上げるカードを事前に作る(背景は全シーン共通・切り替えは短く)
        xf = 0.08; title = (scenes[0]["on_screen"].get("thread_title") or p["title"] or "")
        dmode = style.get("thread_date", "past"); d0 = cards.thread_date0(pid, scenes[0]["on_screen"].get("thread_date"), ctx.now().replace(tzinfo=None))
        tc_kw = {"date0": d0, "show_date": dmode != "none"}           # レスの日時: 過去の適当な日時(制作日時にしない)/表示しない
        bottom = cards.THREAD_BOTTOM                  # キャラはレス中は画面の一番下から顔だけ出すので、レスの範囲は狭めない
        view_of = lambda s_: s_["on_screen"].get("view", s_["on_screen"].get("chara_view", 0))
        for i, s_ in enumerate(scenes):
            vposts = [x["on_screen"]["post"] for x in scenes if x["on_screen"].get("post") and view_of(x) == view_of(s_)]
            if s_["on_screen"].get("post"):          # そのビューの、このレスまで(新しいビューで画面をリセット)
                k_ = next(j for j, x in enumerate(vposts) if x is s_["on_screen"]["post"] or x == s_["on_screen"]["post"]); upto = vposts[:k_ + 1]; st = cards.thread_pages(upto, bottom)[-1]
                cards.thread_card(upto, len(upto) - 1, st, title, style, work / f"card{s_['idx']}.png", **tc_kw)
            else:                                    # キャラの掛け合い中: そのビューのレスを薄く残す
                st = cards.thread_pages(vposts, bottom)[-1] if vposts else 0
                cards.thread_card(vposts, len(vposts) - 1, st, title, style, work / f"card{s_['idx']}.png", dim=True, **tc_kw) if vposts else None
    end_on = style.get("endcard", True)                    # 最後に「高評価・チャンネル登録」(読み上げなし・3秒・全動画共通の画像)
    for s, d in zip(scenes, durs):
        kind, path = ("video", ctx.drive.download(s["drive_file_id"], work / f"in_{s['idx']}.mp4")) if s["drive_file_id"] else ("motion", None)
        clips.append(render.scene_clip({"idx": s["idx"], "dur": d, "kind": kind, "path": path, "on_screen": s["on_screen"],
                                        **({"card_path": work / f"card{s['idx']}.png", "card_anim": "none", "bg_seed": 0, "simple": True, "kind": "motion"} if thread else {})}, work / f"clip_{s['idx']}.mp4", work, style, xf if (s["idx"] < len(scenes) - 1 or end_on) else 0, hook=(s["idx"] == 0),
                                       card_y=(0.07 if has_char else None)))      # キャラがいる動画は図解を上部に寄せる
    lap(f"素材・クリップ準備 {len(clips)}本")
    if thread and nar["meta"].get("thread_chars"):          # まとめ風+キャラ: 常に表示(レス中は両端の一番下から顔だけ、喋る時にぴょんと出てくる)
        tc = _thread_cast(ctx, p); overlay, char_info = _dialogue_overlay(ctx, p, tc, [dict(s) for s in scenes], durs, nar["meta"], work / "narration.wav", [None] * len(scenes), prefix="char_") if tc else (None, {})
    else: overlay, char_info = (None, {}) if thread else _character_overlay(ctx, p, [dict(s) for s in scenes], durs, nar["meta"], work / "narration.wav", [work / f"card{s['idx']}.png" for s in scenes])
    lap("キャラ準備")
    smood = ((sc.get("scenes") or [{}])[0] or {}).get("bgm_mood")
    mood = smood if smood in ("calm", "upbeat", "tense", "cinematic") and (g.get("bgm") or {}).get("follow_script", True) else ((g.get("bgm") or {}).get("mood") or "calm")      # 台本の内容に合う雰囲気
    bgm_path = _bgm(ctx, g, mood, work, pid); sfx_path = _sfx(ctx, work)
    tpl = g.get("template") if g.get("template") in ("calm", "punchy", "standard") else ("calm" if mood == "calm" else "punchy" if mood in ("upbeat", "tense") else "standard")       # ジャンルのテンプレート優先
    tr = ["fade"] * (len(clips) - 1) if thread else render.pick_transitions(len(clips), int(uuid.UUID(pid).int % 10_000), tpl)
    script_scenes = sc.get("scenes") or []
    sfx_scenes = [{"on_screen": s["on_screen"], "sfx": (script_scenes[i] if i < len(script_scenes) else {}).get("sfx") if (i or not thread) else None} for i, s in enumerate(scenes)]
    sfx_events = _sfx_events(db.setting("video").get("sfx_level", "normal"), durs, sfx_scenes, nar["meta"].get("sfx_cues") or {}, sfx_path, work,
                             library=_usable_assets(db, ["sfx"], g["slug"], ctx.now()), fetch=lambda a, dest: ctx.drive.download(a["drive_file_id"], dest))
    rdurs = list(durs)
    if end_on:
        clips.append(render.still_clip(cards.endcard(code=__import__("factory.lang", fromlist=["of"]).of(g)), cards.ENDCARD_SEC, work / "clip_end.mp4")); tr = list(tr) + ["fade"]; rdurs.append(cards.ENDCARD_SEC)
    ver = int(p["version"]); out = work / f"{pid}_v{ver}.mp4"
    from . import thumbstyle as TS
    from PIL import Image as _Im
    ttl = p["title"] or sc.get("title") or ""; mood = TS.mood_of(g, ttl, p.get("topic")); emph = ((sc.get("scenes") or [{}])[0] or {}).get("title_emphasis")       # タイトルの雰囲気(書体・色)と強調語
    chimg = TS.character_image(ctx, p, mood); ill = None; tsize = (1280, 720) if is_long(p) else (1080, 1920)
    tmeta = ((sc.get("scenes") or [{}])[0] or {}).get("thumb"); tmeta = tmeta if isinstance(tmeta, dict) else {}
    cast_imgs = TS.character_images(ctx, p, mood, tmeta)                                   # サムネ: 2キャラの回は2人並べることもある(毎回ではない)
    two = len(cast_imgs) >= 2 and random.Random(f"thumb2:{pid}").random() < 0.6
    from . import thumbart                                  # 登録キャラを参照に、内容に合う表情・ポーズ・背景をAIで描く(確認つき・予算内のみ)
    try:                                                    # サムネの見た目のパターン: 同じジャンルの直近の動画と被らないように
        recent = [((r.get("meta") or {}).get("qc") or {}) for r in db.q("select gf.meta from generated_files gf join video_projects vp on vp.id = gf.project_id "
                  "where gf.kind = 'thumbnail' and vp.genre_id = %s and vp.id <> %s order by gf.created_at desc limit 3", [p["genre_id"], pid])]
    except Exception: recent = []
    variant = TS.pick_variant(f"{pid}:{p['version']}", [r.get("variant") for r in recent if r.get("variant")])
    fx = TS.pick_fx(mood, " ".join([ttl, str(tmeta.get("text") or ""), str((p.get("topic") or {}).get("theme") or ""), str(tmeta.get("scene") or "")]), f"{pid}:{p['version']}",
                    [r.get("fx") for r in recent if r.get("fx")], tmeta.get("fx"))                       # 文字の質感(毒・植物=緑、海・空=青黒、ホラーは光沢黒+爪痕/溶ける文字…)
    shot = thumbart.pick_shot(f"{pid}:{p['version']}", [((r.get("ai_art") or {}).get("shot")) for r in recent if (r.get("ai_art") or {}).get("shot")], tmeta.get("shot"))
    tt = str(tmeta.get("text") or "").strip(); short = tt if 2 <= len(tt) <= 40 else TS.short_text(ttl)            # サムネは短い一言(+小見出し)。無ければ題名を短くする
    refs_ = cast_imgs[:2] if two else (cast_imgs[:1] or [chimg]); names_ = [m.get("name") for m in (p.get("cast_members") or []) if m.get("name")][: 2 if two else 1]
    full = None; full_meta: dict = {}
    if short:                                                   # 最上位の画像AIに文字まで含めて描かせる(文字を読み取って一字一句確認。違えば従来の合成)
        full, full_meta = thumbart.make_full(ctx, g, p, mood, tmeta, refs_, tsize, work / "thumb_full.jpg", short, sub=str(tmeta.get("sub") or "")[:30] or None,
                                             em=tmeta.get("em"), fx=fx, names=names_, long=is_long(p), variant=variant, shot=shot, censor=TS.censor_terms(g, tmeta))
    art, art_meta = (None, {"skipped": "文字入りの完成サムネを使用"}) if full else thumbart.make(ctx, g, p, mood, tmeta, refs_, tsize, work / "thumb_art.jpg",
                                                                                         names=names_, long=is_long(p), variant=variant, shot=shot)
    fbg = None; fbg_meta: dict = {}
    if not art and not full:                                # 予備: 無料の画像生成で場面の背景絵だけ作り、登録キャラを上に重ねる
        fbg, fbg_meta = thumbart.free_background(ctx, p, mood, tmeta, tsize, work / "thumb_bg.jpg", variant)
        art_meta = {**art_meta, "free_bg": fbg_meta}
    if is_long(p) and not art and not full and not fbg:     # 通常動画: キャラ絵が作れない時はテーマのAIイラスト(タイトル画面とサムネに同じ絵)
        from . import longform
        ill = longform.illustration(ctx, g, (p["topic"] or {}).get("theme") or ttl, work / "illustration.jpg")
    title_png = None
    if ttl and style.get("title_intro", True) and full:     # 冒頭のタイトル画面: 完成サムネ(文字入り)をそのまま
        _Im.open(full).convert("RGB").resize((cards.W, cards.H)).save(work / "title.png"); title_png = work / "title.png"
    elif ttl and style.get("title_intro", True):            # 冒頭のタイトル画面(SEは冒頭のドン)
        tb = art or ill or fbg
        TS.compose((cards.W, cards.H), ttl, mood, bg=_Im.open(tb) if tb else None, char=None if art else chimg, emphasis=emph, art=bool(tb), art_chars=bool(art), variant=(variant if art else "classic"), fx=fx, censor=TS.censor_terms(g, tmeta),
                   palette=style.get("thread_bg") or style.get("bg"), seed=pid).save(work / "title.png"); title_png = work / "title.png"
    lap("合成開始")
    render.assemble(clips, rdurs, tr, xf, work / "subtitles.ass", work / "narration.wav", out, title_png=title_png, title_dur=float(nar["meta"].get("title_dur") or 1.8), bgm=bgm_path, bgm_volume=float((g.get("bgm") or {}).get("volume", 0.12)), sfx_events=sfx_events, fontsdir=ctx.fontsdir, overlay=overlay, preset=("veryfast" if is_long(p) else "medium"))
    lap(f"合成完了({sum(rdurs):.0f}秒の動画)")
    folders = ctx.drive.project_folders(genre_dir(db, g), p["month"], pid)
    t_title = float(nar["meta"].get("title_dur") or 0) if title_png else 0.0          # サムネはタイトル画面ではなく本編から
    frame = render.extract_frame(out, min(t_title + 1.5, sum(durs) * 0.6), work / "frame.png")       # サムネ: 本編の一コマ(ぼかす) or AIイラスト + キャラ + タイトル
    bgimg = _Im.open(ill) if ill else _Im.open(frame).filter(__import__("PIL.ImageFilter", fromlist=["x"]).GaussianBlur(6))
    thumb_chars = cast_imgs if two else (cast_imgs[:1] or chimg)
    if full:
        timg = _Im.open(full).convert("RGB"); thumb_qc = {"passed": True, "score": 6, "ai_full": True, "variant": variant, "fx": fx,
                                                           "checks": [{"name": "AIが描いた文字が指定どおり", "passed": True}, {"name": "同じキャラ・顔が切れていない", "passed": True}]}
    elif art:
        timg, thumb_qc = TS.compose_checked(tsize, short or ttl, mood, chars=None, bg=_Im.open(art), emphasis=(tmeta.get("em") if short else emph), seed=pid, art=True, art_chars=True,
                                            sub=(str(tmeta.get("sub") or "")[:30] if short else None), variant=variant, fx=fx, censor=TS.censor_terms(g, tmeta))
    else:
        tbg = fbg or (None if ill else _thumb_asset(ctx, mood, pid, work, g.get("slug") or ""))           # 無料の背景絵 / 登録したサムネ素材(背景画像)があれば使う
        timg, thumb_qc = TS.compose_checked(tsize, short or ttl, mood, chars=thumb_chars, bg=_Im.open(tbg) if tbg else bgimg, emphasis=(tmeta.get("em") if short else emph), seed=pid,
                                            art=bool(ill or tbg), sub=(str(tmeta.get("sub") or "")[:30] if short else None), variant=variant, fx=fx, censor=TS.censor_terms(g, tmeta))
    thumb_qc["ai_art"] = art_meta; thumb_qc["ai_full_meta"] = full_meta
    timg.save(work / "thumbnail.jpg", quality=90); print(f"[render] {pid} サムネ品質: {'合格' if thumb_qc['passed'] else '一部不合格'} {thumb_qc}", flush=True); thumb = work / "thumbnail.jpg"
    fu = ctx.drive.upload(out, folders["Final"], out.name, "video/mp4"); tu = ctx.drive.upload(thumb, folders["Final"], "thumbnail.jpg", "image/jpeg")
    probe = render.probe(out); dur = float(probe["format"]["duration"])
    olds = db.q("select id, drive_file_id from generated_files where project_id=%s and kind in ('final','thumbnail') and coalesce(version, 0) <> %s", [pid, ver])
    if olds and hasattr(ctx.drive, "trash"):                  # 再編集で古くなった完成動画・サムネイルはDriveからも削除(投稿済みの動画はYouTube側に残る)
        ctx.drive.trash([r["drive_file_id"] for r in olds]); db.q("delete from generated_files where id = any(%s)", [[r["id"] for r in olds]])
    db.insert("generated_files", {"project_id": pid, "kind": "final", "name": out.name, "drive_file_id": fu["id"], "sha256": fu["sha256"], "size_bytes": fu["size"], "version": ver, "meta": {"endcard_sec": cards.ENDCARD_SEC if end_on else 0.0, "duration": dur, "transitions": tr, "character": char_info}})
    db.insert("generated_files", {"project_id": pid, "kind": "thumbnail", "name": "thumbnail.jpg", "drive_file_id": tu["id"], "sha256": tu["sha256"], "size_bytes": tu["size"], "version": ver, "meta": {"qc": thumb_qc}})
    shutil.rmtree(work, ignore_errors=True)
    set_project(db, pid, final_drive_file_id=fu["id"], thumbnail_drive_file_id=tu["id"], duration_sec=round(dur, 2), status="qc", stage="qc"); enqueue_next(db, "qc", pid, tag=f":{job['id']}")
    return {"duration": dur, "size": fu["size"], "character": char_info.get("level")}

# ---------------------------------------------------------------- qc
def h_qc(ctx: Ctx, job: dict) -> dict:
    db = ctx.db; pid = str(job["project_id"]); p = db.get("video_projects", pid); g = genre_for(db, p); work = ctx.tmp(f"qc_{pid}"); nar = _file(db, pid, "narration"); ass = _file(db, pid, "subtitles")
    video = ctx.drive.download(p["final_drive_file_id"], work / "final.mp4"); ctx.drive.download(ass["drive_file_id"], work / "s.ass"); vc = db.setting("video")
    probs = []
    for r in db.q("""select a.name, l.* from asset_usages u join assets a on a.id=u.asset_id join asset_licenses l on l.asset_id=a.id where u.project_id=%s""", [pid]):
        ok, why = licensing.usable(r, ctx.now())
        if not ok: probs.append(f"{r['name']}: {why}")
    for r in db.q("select a.name from asset_usages u join assets a on a.id=u.asset_id left join asset_licenses l on l.asset_id=a.id where u.project_id=%s and l.id is null", [pid]): probs.append(f"{r['name']}: ライセンス未登録")
    rep = qcmod.run_checks(video, db.setting("quality"), {**({"min_sec": vc["min_sec"], "max_sec": vc["max_sec"]} if not is_long(p) else {"min_sec": int(g["long"]["min_sec"]), "max_sec": int(g["long"]["max_sec"]) + 240, "size": (1920, 1080)}), "narration_sec": nar["meta"]["duration"], "extra_sec": cards.ENDCARD_SEC if (g.get("style") or {}).get("endcard", True) else 0.0, "ass_path": str(work / "s.ass"), "no_subtitles": bool(nar["meta"].get("thread")), "license_problems": probs, "asr": nar["meta"].get("asr")})
    fin = _file(db, pid, "final"); ci = (fin["meta"] or {}).get("character") or {}
    for c in (ci.get("report") or {}).get("checks", []): rep["checks"].append({**c, "name": f"キャラ: {c['name']}"})
    if ci.get("level") == "static" and (ci.get("notes") or []): rep["checks"].append({"name": "キャラ: 静止画に縮退", "passed": True, "severity": "warning", "detail": "; ".join(ci["notes"])})
    rep["passed"] = all(c["passed"] or c["severity"] == "warning" for c in rep["checks"])
    shutil.rmtree(work, ignore_errors=True); ver = int(p["version"]); failed = [c for c in rep["checks"] if not c["passed"]]
    db.insert("quality_reports", {"project_id": pid, "version": ver, "passed": rep["passed"], "checks": rep["checks"], "summary": "; ".join(f"{c['name']}: {c['detail']}" for c in failed)[:500]})
    if rep["passed"]:
        set_project(db, pid, status="upload", stage="upload"); enqueue_next(db, "drive_upload", pid); return {"passed": True}
    retry_names = {"映像と音声の同期", "字幕の欠落", "映像の破損(デコード)", "音量(LUFS)"}; prior = db.one("select count(*) c from quality_reports where project_id=%s and not passed", [pid])["c"]
    if prior <= 1 and all(c["name"] in retry_names for c in failed):        # 再編集を1回だけ自動実行
        set_project(db, pid, status="render", stage="render"); enqueue_next(db, "render", pid, tag=f":retry{prior}"); return {"passed": False, "retry": True}
    raise HoldForReview("品質検査に失敗しました", {"failed": [{"name": c["name"], "detail": c["detail"]} for c in failed]})
