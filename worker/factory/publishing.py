"""Drive保存の仕上げ + 投稿ジョブ生成 + YouTube投稿 + TikTok受信箱転送/状態確認 + 日次レポート。"""
from __future__ import annotations
import datetime as dt, json, shutil
from pathlib import Path
from . import budget, licensing, metadata as md
from .config import JST
from .context import Ctx
from .crypto import decrypt_json, encrypt_json
from .errors import AuthExpired, FactoryError, HoldForReview, PermanentError
from .publish_tiktok import signed_pull_url
from .stages import genre_dir, set_project, _latest_script, _file, genre_for, is_long, channel_genre_id

def log(db, pj_id, event, **detail): db.insert("publishing_logs", {"publishing_job_id": pj_id, "event": event, "detail": detail})

# ---------------------------------------------------------------- drive_upload (script/metadata/reports) + 投稿キュー登録
def h_drive_upload(ctx: Ctx, job: dict) -> dict:
    db = ctx.db; pid = str(job["project_id"]); p = db.get("video_projects", pid); g = genre_for(db, p); sc = _latest_script(db, pid)
    ctx.drive.ensure_space(50 * 1024 * 1024, db.setting("storage")["min_free_gb"]); folders = ctx.drive.project_folders(genre_dir(db, g), p["month"], pid); work = ctx.tmp(f"up_{pid}")
    chrow = db.get("characters", p["character_id"]) if p["character_id"] else None
    voice_credit = ((chrow["voice"] or {}).get("credit") if chrow else None) or (g.get("voice") or {}).get("credit", "")
    from . import lang as L
    if not L.is_ja(g): voice_credit = "Voice: AI (Google Gemini TTS)"           # 外国語の読み上げはGemini TTS(AI音声であることを明記)
    char_credits = [r["credit_text"] for r in db.q("select credit_text from character_rights where character_id=%s and credit_text is not null and credit_text <> ''", [p["character_id"]])] if chrow else []
    asset_rows = db.q("""select l.attribution_required, l.credit_text from asset_usages u join asset_licenses l on l.asset_id=u.asset_id where u.project_id=%s""", [pid])
    meta = md.build({"title": sc["title"], "caption": sc["captions"], "hook": sc["hook"], "hashtags": sc["hashtags"]}, g, sc["sources"], voice_credit, licensing.credit_lines(asset_rows) + char_credits, bool(p["contains_ai"]))
    from . import crosspromo
    meta = crosspromo.apply(db, g, meta)                     # YouTubeとTikTokの相互紹介
    if is_long(p):                                          # 通常動画(横長): 概要欄に章(チャプター)の時刻。YouTubeだけに投稿
        from .compile import ts
        chs = ((sc.get("scenes") or [{}])[0] or {}).get("chapters") or []; nar = _file(db, pid, "narration"); durs = (nar or {}).get("meta", {}).get("scene_durs") or []
        if len(chs) >= 3 and durs:
            lines = [f"{ts(0 if i == 0 else sum(durs[:c['scene']]))} {c['title']}" for i, c in enumerate(chs)]
            chl = "【チャプター】" if L.is_ja(g) else f"[{L.t(L.of(g), 'chapters')}]"
            meta["youtube"]["description"] = (meta["youtube"]["description"].split("\n\n", 1)[0] + f"\n\n{chl}\n" + "\n".join(lines) + "\n\n" + meta["youtube"]["credits"])[:5000]
        meta = {k: v for k, v in meta.items() if k != "tiktok"}
    for plat, m in meta.items():
        db.q("""insert into metadata(project_id,platform,title,caption,description,hashtags,credits) values(%s,%s,%s,%s,%s,%s,%s)
                on conflict (project_id,platform) do update set title=excluded.title,caption=excluded.caption,description=excluded.description,hashtags=excluded.hashtags,credits=excluded.credits""",
               [pid, plat, m["title"], m["caption"], m["description"], m["hashtags"], m["credits"]])
    files = {"script.json": ("Script", {"title": sc["title"], "hook": sc["hook"], "narration": sc["narration"], "scenes": sc["scenes"], "sources": sc["sources"], "facts": sc["facts"], "similarity": sc["similarity"], "structure": sc["structure"]}),
             "metadata.json": ("Metadata", meta),
             "report.json": ("Reports", {"quality": db.q("select version,passed,checks,summary from quality_reports where project_id=%s order by created_at desc limit 1", [pid]),
                                          "ai_usage": db.q("select kind,model,units,cost_usd,resolution,category from ai_usage_logs where project_id=%s", [pid])})}
    for name, (sub, obj) in files.items():
        f = work / name; f.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str), encoding="utf-8"); up = ctx.drive.upload(f, folders[sub], name, "application/json")
        db.insert("generated_files", {"project_id": pid, "kind": name.split(".")[0], "name": name, "drive_file_id": up["id"], "sha256": up["sha256"], "size_bytes": up["size"]})
    shutil.rmtree(work, ignore_errors=True)
    # 投稿先を決めて投稿待ちキューへ登録（媒体別）。実際の投稿は publish-scheduler が予約日時に行う（制作と投稿は別トリガー）
    auto = db.setting("automation"); chans = db.q("select * from channels where genre_id=%s and archived_at is null and status in ('connected','expiring')", [channel_genre_id(db, g["id"])]); made = []
    if is_long(p): chans = [c for c in chans if c["platform"] == "youtube"]          # 横長の通常動画はYouTubeだけ
    targets = choose_targets(pid, {c["platform"] for c in chans}, float(auto.get("exclusive_ratio", 0.3)))
    for ch in chans:
        if ch["platform"] not in targets: continue
        made.append(str(ensure_publishing_job(db, pid, ch)["id"]))
    assign_slots(ctx)
    set_project(db, pid, status="ready", stage=None)
    if made:                                                                    # すぐ投稿の枠ならこの場で投稿キューへ(1時間ごとの定期実行を待たない)
        try:
            due = publish_due(ctx)
            if due.get("queued"):
                from .runner import dispatch_pending
                dispatch_pending(ctx)
        except Exception: pass
    return {"publishing_jobs": made, "targets": sorted(targets), "note": "" if chans else "接続済みの投稿先アカウントがありません（管理画面から接続してください）"}

# ---------------------------------------------------------------- 投稿予約（スケジューラ）
PUBLISH_KINDS = ["publish_youtube", "tiktok_upload", "tiktok_status", "yt_thumbnail"]
DUE_WINDOW = dt.timedelta(minutes=60)          # 1時間ごとのスケジューラで取りこぼさないよう、予約の60分前から処理対象にする

def choose_targets(pid: str, platforms: set[str], exclusive_ratio: float) -> set[str]:
    """投稿先を決める。一定割合を片方だけの限定動画にして、両方のフォロワーに価値を作る。"""
    import random
    if len(platforms) < 2: return set(platforms)
    rng = random.Random(f"targets:{pid}")
    return {rng.choice(sorted(platforms))} if rng.random() < max(0.0, min(exclusive_ratio, 1.0)) else set(platforms)

def ensure_publishing_job(db, pid: str, ch: dict, scheduled_at=None) -> dict:
    key = f"{ch['platform']}:{ch['id']}:{pid}"
    pj = db.one("select * from publishing_jobs where idempotency_key=%s", [key])
    if pj:
        if pj["status"] in ("unposted", "failed"): pj = db.update("publishing_jobs", pj["id"], {"status": "queued", "scheduled_at": scheduled_at, "error": None})
        return pj
    return db.insert("publishing_jobs", {"project_id": pid, "channel_id": ch["id"], "platform": ch["platform"], "status": "queued", "scheduled_at": scheduled_at, "idempotency_key": key})

def assign_slots(ctx: Ctx) -> int:
    """予約日時が未設定の投稿に、ジャンルの投稿時刻から空き枠を割り当てる（媒体ごとに1日の上限を守る）。
    横長(通常動画・総集編)はショートとは別枠: 通常動画用の投稿時刻(既定20:00)・1日1本まで。"""
    from .stages import _has_col
    db = ctx.db; auto = db.setting("automation"); per_day = int(auto["publish_per_day"]); n = 0
    lf = _has_col(db, "video_projects", "format")
    rows = db.q(f"""select j.id, j.platform, g.post_times, g.style, {"p.format, g.long_settings" if lf else "'short' as format, '{{}}'::jsonb as long_settings"} from publishing_jobs j
                   join video_projects p on p.id=j.project_id join genres g on g.id=p.genre_id where j.status='queued' and j.scheduled_at is null order by j.created_at""")
    taken: dict[tuple, set] = {}
    for r in rows:
        wide = (r.get("format") or "short") != "short"; key = (r["platform"], wide)
        if key not in taken:
            q = "select j.scheduled_at from publishing_jobs j" + (" join video_projects p on p.id=j.project_id" if lf else "") + " where j.platform=%s and j.scheduled_at is not null and j.status not in ('failed','unposted')"
            if lf: q += " and (p.format <> 'short') = %s"
            taken[key] = {x["scheduled_at"] for x in db.q(q, [r["platform"], wide] if lf else [r["platform"]])}
        times = ((r.get("long_settings") or {}).get("post_times") or ["20:00"]) if wide else (r["post_times"] or ["18:00"])
        cap = 1 if wide else per_day
        if ((r.get("style") or {}).get("publish_mode") or "now") == "now":       # すぐ投稿(既定): 今日の上限内なら今すぐ。上限に達していたら翌日以降の投稿時刻へ
            today = ctx.now().astimezone(JST).date()
            if sum(1 for t in taken[key] if t.astimezone(JST).date() == today) < cap:
                db.update("publishing_jobs", r["id"], {"scheduled_at": ctx.now()}); taken[key].add(ctx.now()); n += 1; continue
        slots = md.schedule_times(times, cap, taken[key], ctx.now().astimezone(JST))
        if not slots: continue
        db.update("publishing_jobs", r["id"], {"scheduled_at": slots[0]}); taken[key].add(slots[0]); n += 1
    return n

def publish_due(ctx: Ctx) -> dict:
    """予約日時が近づいた未投稿の投稿を実行キューに入れる（YouTube/TikTokは独立。片方が投稿済みでももう片方は投稿できる）。"""
    db = ctx.db; assign_slots(ctx); queued = []
    rows = db.q("""select j.* from publishing_jobs j join video_projects p on p.id = j.project_id where j.status in ('queued','retry') and j.scheduled_at is not null and j.scheduled_at <= %s
                   and p.status in ('ready','published') order by j.scheduled_at""", [ctx.now() + DUE_WINDOW])          # 作り直し中(制作中)の動画は投稿しない
    for pj in rows:
        if db.one("select 1 from video_jobs where payload->>'publishing_job_id'=%s and status in ('PENDING','RUNNING','RETRYING') limit 1", [str(pj["id"])]): continue
        kind = "publish_youtube" if pj["platform"] == "youtube" else "tiktok_upload"
        if db.enqueue(kind, str(pj["project_id"]), {"publishing_job_id": str(pj["id"])}, idem=f"publish:{pj['id']}:{pj['scheduled_at'].isoformat()}"): queued.append(str(pj["id"]))
    return {"queued": queued, "thumbnails": backfill_thumbnails(ctx)}

def backfill_thumbnails(ctx: Ctx, limit: int = 10) -> int:
    """投稿済みなのにサムネを付けられていないYouTube動画に、あとからサムネを付ける(1回の実行で最大limit本・API枠を使いすぎない)。
    失敗し切ったもの(電話番号確認がまだ等)も1日おきに試し直すので、確認を済ませれば自然に付く。"""
    db = ctx.db
    rows = db.q("""select j.id, j.project_id, j.external_id from publishing_jobs j where j.platform='youtube' and j.status='published' and j.external_id is not null
                   and not exists (select 1 from publishing_logs l where l.publishing_job_id=j.id and l.event='thumbnail')
                   and not exists (select 1 from video_jobs v where v.kind='yt_thumbnail' and v.payload->>'publishing_job_id'=j.id::text
                                   and (v.status in ('PENDING','RUNNING','RETRYING') or (v.status='FAILED' and v.created_at > now() - interval '1 day')))
                   order by j.published_at desc limit %s""", [limit])
    n = 0
    for r in rows:
        day = ctx.now().astimezone(JST).date().isoformat()                       # 日付つき: 失敗し切っても翌日また試せる
        j = db.enqueue("yt_thumbnail", str(r["project_id"]), {"publishing_job_id": str(r["id"]), "video_id": r["external_id"]}, idem=f"yt_thumbnail:{r['id']}:{day}", max_attempts=3)
        if j and j.get("status") == "PENDING": n += 1
    return n

_HAS_PROGRESS: dict[int, bool] = {}
def progress(db, pj_id, pct: int):
    """投稿の進み具合(%)を記録（0003_publish_progress.sql 未適用なら何もしない）。"""
    k = id(db)
    if k not in _HAS_PROGRESS: _HAS_PROGRESS[k] = bool(db.one("select 1 from information_schema.columns where table_name='publishing_jobs' and column_name='progress'"))
    if _HAS_PROGRESS[k]: db.q("update publishing_jobs set progress=%s where id=%s", [max(0, min(100, int(pct))), pj_id])

# ---------------------------------------------------------------- YouTube
def _channel_creds(ctx: Ctx, ch: dict) -> dict:
    if not ch.get("token_enc"): raise AuthExpired(ch["platform"])
    return decrypt_json(ch["token_enc"], ctx.env.token_key)

def _tiktok(ctx: Ctx, ch: dict):
    """TikTokのクライアント。鍵(refresh token)が更新されたら、その場で保存する(使い捨てで、古い鍵はすぐ使えなくなるため)。"""
    creds = _channel_creds(ctx, ch); tt = ctx.tiktok_factory(creds["refresh_token"])
    def save(new: str):
        nonlocal creds; creds = {**creds, "refresh_token": new}
        ctx.db.update("channels", ch["id"], {"token_enc": encrypt_json(creds, ctx.env.token_key)})
    tt.on_refresh = save
    return tt, creds

def _mark_auth(ctx: Ctx, ch: dict, pj: dict):
    ctx.db.update("channels", ch["id"], {"status": "expired"}); ctx.db.update("publishing_jobs", pj["id"], {"status": "needs_human", "error": "認証が切れています"})

def h_publish_youtube(ctx: Ctx, job: dict) -> dict:
    db = ctx.db; pj = db.get("publishing_jobs", job["payload"]["publishing_job_id"]); p = db.get("video_projects", pj["project_id"]); ch = db.get("channels", pj["channel_id"]); auto = db.setting("automation")
    if pj["status"] == "published": return {"skipped": "already published"}            # 二重投稿防止（冪等）
    if auto.get("paused"): raise HoldForReview("自動処理が一時停止中です")
    if not (ch["auto_publish"] and auto.get("auto_publish_youtube", True)):
        db.update("publishing_jobs", pj["id"], {"status": "needs_human"}); raise HoldForReview("自動投稿がOFFのため、管理画面で承認してください", {"publishing_job_id": str(pj["id"])})
    today = ctx.now().astimezone(JST).date().isoformat()
    n = db.one("select count(*) c from publishing_jobs where platform='youtube' and status='published' and (published_at at time zone 'Asia/Tokyo')::date = %s::date", [today])["c"]
    if n >= min(int(auto["publish_per_day"]) * max(db.one("select count(*) c from channels where platform='youtube' and archived_at is null")["c"], 1), 90):
        db.update("publishing_jobs", pj["id"], {"status": "retry"}); db.enqueue("publish_youtube", str(p["id"]), job["payload"], idem=f"publish:{pj['id']}:next:{today}", run_after=ctx.now() + dt.timedelta(hours=12)); return {"deferred": "daily limit"}
    creds = _channel_creds(ctx, ch); yt = ctx.youtube_factory(creds["refresh_token"]); meta = db.one("select * from metadata where project_id=%s and platform='youtube'", [p["id"]])
    db.update("publishing_jobs", pj["id"], {"status": "publishing", "attempts": pj["attempts"] + 1}); progress(db, pj["id"], 2)
    work = ctx.tmp(f"yt_{pj['id']}"); video = ctx.drive.download(p["final_drive_file_id"], work / "v.mp4"); progress(db, pj["id"], 10)
    vis = auto.get("youtube_visibility", "private") if ch["api_audited"] else "private"      # 未監査プロジェクトは非公開固定
    sched = pj.get("scheduled_at"); publish_at = None
    if vis == "public" and sched and sched > ctx.now() + dt.timedelta(minutes=5):           # 予約時刻ちょうどに公開(非公開でアップ→指定時刻に公開)
        vis, publish_at = "private", sched.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    from . import growth
    from . import lang as L
    code = L.of(db.get("genres", p["genre_id"])); yl = {"en-gb": "en-GB", "pt": "pt-BR"}.get(code, code)
    meta = {**meta, "description": growth.enrich_description(db, ch, p, meta["description"]), "language": yl}          # 関連動画・シリーズへの導線 / 動画の言語
    try:                                                                        # 検索用タグ(企画のキーワード・テーマ・伸びている類似動画の共通タグ など)
        g_ = db.get("genres", p["genre_id"]); sc_ = _latest_script(db, str(p["id"])) or {}; sc0 = ((sc_.get("scenes") or [{}])[0] or {})
        tr_ = (db.setting(f"trends:{p['genre_id']}:{'long' if is_long(p) else 'short'}") or {}).get("items") or []
        meta["tags"] = md.youtube_tags({"hashtags": sc_.get("hashtags") or meta.get("hashtags") or [], "title_emphasis": sc0.get("title_emphasis"), "thumb": sc0.get("thumb") or {}},
                                       p.get("topic") or {}, g_, tr_, short=not is_long(p))
    except Exception: meta["tags"] = [t.lstrip("#") for t in meta.get("hashtags") or []]
    if (ch.get("promo_text") or "").strip(): meta["description"] = (meta["description"] + "\n\n" + ch["promo_text"].strip())[:5000]   # 自分の別チャンネルの紹介
    try:
        res = yt.upload(video, meta, bool(p["contains_ai"]), vis, publish_at, on_progress=lambda f: progress(db, pj["id"], 10 + int(f * 85)))
    except AuthExpired: _mark_auth(ctx, ch, pj); raise
    db.update("publishing_jobs", pj["id"], {"status": "published", "external_id": res["id"], "external_url": res["url"], "published_at": sched if publish_at else ctx.now(), "error": None}); progress(db, pj["id"], 100)
    log(db, pj["id"], "published", **res, visibility=vis, publish_at=publish_at)
    apply_thumbnail(ctx, pj, p, yt, res["id"], work, video)                  # サムネは必ず付ける(失敗したら時間をおいて再試行)
    try: log(db, pj["id"], "growth", **growth.on_published(ctx, ch, p, yt, res["id"], _latest_script(db, p["id"])))   # 再生リスト追加・最初のコメント
    except Exception as e: log(db, pj["id"], "growth_failed", error=str(e)[:200])
    set_project(db, p["id"], status="published"); shutil.rmtree(work, ignore_errors=True); return {"video_id": res["id"], "visibility": vis}

THUMB_MAX = 2 * 1024 * 1024        # YouTubeのサムネの上限(2MB)

def thumb_file(ctx: Ctx, p: dict, work: Path, video: Path | None = None) -> Path:
    """投稿に使うサムネ(JPEG・2MB以下)。動画にサムネが無ければ、その場で本編から作る(必ず何か付ける)。"""
    from PIL import Image
    t = work / "thumb.jpg"
    if p.get("thumbnail_drive_file_id"):
        try: ctx.drive.download(p["thumbnail_drive_file_id"], t)
        except Exception: t = None
    else: t = None
    if t is None or not t.exists():
        from . import render, thumbstyle as TS
        v = video or ctx.drive.download(p["final_drive_file_id"], work / "v_thumb.mp4"); fr = render.extract_frame(v, 2.5, work / "thumb_frame.png")
        g = ctx.db.get("genres", p["genre_id"]); land = (p.get("format") or "short") != "short"
        t = work / "thumb.jpg"; TS.compose((1280, 720) if land else (1080, 1920), p.get("title") or "", TS.mood_of(g, p.get("title") or "", p.get("topic")), bg=Image.open(fr), seed=str(p["id"])).save(t, quality=90)
    im = Image.open(t).convert("RGB"); q = 92
    if im.width > 1920 or im.height > 1920: im.thumbnail((1920, 1920))
    while True:                                                            # 2MBを超えないよう画質を下げる
        im.save(t, "JPEG", quality=q, optimize=True)
        if t.stat().st_size <= THUMB_MAX or q <= 50: return t
        q -= 8

def apply_thumbnail(ctx: Ctx, pj: dict, p: dict, yt, video_id: str, work: Path, video: Path | None = None) -> bool:
    try: ok = yt.set_thumbnail(video_id, thumb_file(ctx, p, work, video)); err = getattr(yt, "thumb_error", "")
    except Exception as e: ok, err = False, str(e)[:300]
    log(ctx.db, pj["id"], "thumbnail" if ok else "thumbnail_failed", video_id=video_id, error=err)
    if not ok:
        ctx.db.enqueue("yt_thumbnail", str(p["id"]), {"publishing_job_id": str(pj["id"]), "video_id": video_id}, idem=f"yt_thumbnail:{pj['id']}",
                       run_after=ctx.now() + dt.timedelta(minutes=30), max_attempts=6)
    return ok

def h_yt_thumbnail(ctx: Ctx, job: dict) -> dict:
    """サムネの設定をやり直す(初回に失敗した時)。電話番号確認が無いチャンネルは何度やっても失敗するので、その旨を管理画面に出す。"""
    from .errors import RateLimited
    db = ctx.db; pj = db.get("publishing_jobs", job["payload"]["publishing_job_id"]); p = db.get("video_projects", pj["project_id"]); ch = db.get("channels", pj["channel_id"])
    yt = ctx.youtube_factory(_channel_creds(ctx, ch)["refresh_token"]); work = ctx.tmp(f"thumb_{pj['id']}")
    try: ok = yt.set_thumbnail(job["payload"]["video_id"], thumb_file(ctx, p, work)); err = getattr(yt, "thumb_error", "")
    except Exception as e: ok, err = False, str(e)[:300]
    shutil.rmtree(work, ignore_errors=True)
    if ok:
        log(db, pj["id"], "thumbnail", video_id=job["payload"]["video_id"])
        if _has_growth_note(db) and (ch.get("growth_note") or "").startswith("サムネイル"): db.update("channels", ch["id"], {"growth_note": None})     # 付けられたら案内を消す
        return {"thumbnail": "set"}
    hint = "（YouTubeでチャンネルの電話番号確認をすると、カスタムサムネが使えるようになります）" if "forbidden" in err.lower() or "403" in err else ""
    if _has_growth_note(db): db.update("channels", ch["id"], {"growth_note": "サムネイルを設定できませんでした" + hint})
    raise RateLimited(f"サムネイル設定に失敗: {err}")

def _has_growth_note(db) -> bool:
    from .stages import _has_col
    return _has_col(db, "channels", "growth_note")

# ---------------------------------------------------------------- TikTok
def h_tiktok_upload(ctx: Ctx, job: dict) -> dict:
    db = ctx.db; pj = db.get("publishing_jobs", job["payload"]["publishing_job_id"]); p = db.get("video_projects", pj["project_id"]); ch = db.get("channels", pj["channel_id"])
    direct = bool(job["payload"].get("direct"))                                  # 管理画面の投稿画面から「直接投稿」(説明文・公開範囲つき)
    if pj["status"] == "published" or (not direct and pj["status"] in ("tiktok_confirm_wait", "tiktok_post_wait", "tiktok_transferring") and pj["tiktok_publish_id"]): return {"skipped": "already transferred"}
    if db.setting("automation").get("paused"): raise HoldForReview("自動処理が一時停止中です")
    pend = db.one("""select count(*) n from publishing_jobs j where j.channel_id=%s and j.platform='tiktok' and j.status in ('tiktok_transferring','tiktok_confirm_wait') and j.id <> %s
                     and exists (select 1 from publishing_logs l where l.publishing_job_id=j.id and l.event='tiktok_transfer_started' and l.created_at > now() - interval '24 hours')""", [ch["id"], pj["id"]])["n"]
    if pend >= 5 and not job["payload"].get("now"):                              # TikTokの上限: 未投稿の下書きは24時間で5本まで。超えると失敗するので後回し
        db.update("publishing_jobs", pj["id"], {"status": "queued", "scheduled_at": ctx.now() + dt.timedelta(hours=6), "error": "未投稿のTikTok下書きが5本あるため、6時間後に転送します(アプリで投稿・破棄すると早まります)"})
        return {"deferred": "too many pending drafts"}
    tt, creds = _tiktok(ctx, ch); meta = db.one("select * from metadata where project_id=%s and platform='tiktok'", [p["id"]])
    db.update("publishing_jobs", pj["id"], {"status": "api_transfer_wait", "attempts": pj["attempts"] + 1}); progress(db, pj["id"], 5); work = ctx.tmp(f"tt_{pj['id']}")
    try:
        if direct or (ch["tiktok_mode"] == "direct" and ch["api_audited"] and job["payload"].get("consent")):
            info = tt.creator_info(); video = ctx.drive.download(p["final_drive_file_id"], work / "v.mp4"); pl = job["payload"]
            cap = (pl.get("caption") or "").strip() or ((meta or {}).get("description") or (meta or {}).get("caption") or "")
            publish_id = tt.direct_post(video, cap, pl.get("privacy", "SELF_ONLY"), bool(p["contains_ai"]), bool(pl.get("consent")), bool(ch["api_audited"]), info.get("privacy_level_options", []), pl)
        elif ctx.env.pull_base_url and ctx.env.pull_secret:                     # PULL_FROM_URL（検証済みドメイン+期限付き署名URL）
            publish_id = tt.upload_inbox(pull_url=signed_pull_url(ctx.env.pull_base_url, ctx.env.pull_secret, p["final_drive_file_id"]))
        else:                                                                   # FILE_UPLOAD: クラウドからTikTokへ直接転送（端末に保存しない）
            publish_id = tt.upload_inbox(path=ctx.drive.download(p["final_drive_file_id"], work / "v.mp4"))
    except AuthExpired: _mark_auth(ctx, ch, pj); raise
    except FactoryError as e:
        from .publish_tiktok import FAIL
        code = next((k for k in FAIL if k in str(e)), None)
        if code in ("spam_risk_too_many_pending_share", "spam_risk_too_many_posts", "spam_risk_user_banned_from_posting"):
            db.update("publishing_jobs", pj["id"], {"status": "needs_human", "error": FAIL[code]}); return {"blocked": code}
        raise
    finally: shutil.rmtree(work, ignore_errors=True)
    db.update("publishing_jobs", pj["id"], {"status": "tiktok_transferring", "tiktok_publish_id": publish_id, "error": None}); progress(db, pj["id"], 60); log(db, pj["id"], "tiktok_transfer_started", publish_id=publish_id)
    db.enqueue("tiktok_status", str(p["id"]), {"publishing_job_id": str(pj["id"]), "n": 0}, idem=f"tiktok_status:{pj['id']}:0", run_after=ctx.now() + dt.timedelta(minutes=3))
    return {"publish_id": publish_id}

def h_tiktok_status(ctx: Ctx, job: dict) -> dict:
    """「投稿済み」にするのはTikTok側がPUBLISH_COMPLETEを返した時だけ。それまでは確定待ちとして管理画面に表示。"""
    db = ctx.db; pj = db.get("publishing_jobs", job["payload"]["publishing_job_id"]); ch = db.get("channels", pj["channel_id"]); n = int(job["payload"].get("n", 0))
    if pj["status"] == "published": return {"state": "published"}
    tt, _ = _tiktok(ctx, ch)
    try: st = tt.status(pj["tiktok_publish_id"])
    except AuthExpired: _mark_auth(ctx, ch, pj); raise
    patch: dict = {"status": st["state"]}
    if st["state"] == "published":
        patch |= {"external_id": st["post_id"], "published_at": ctx.now(), "external_url": f"https://www.tiktok.com/@/video/{st['post_id']}" if st["post_id"] else None}; set_project(db, pj["project_id"], status="published")
    elif st["state"] == "failed": patch |= {"error": f"TikTok側で失敗: {st.get('note') or st['fail_reason']}"}
    else: patch |= {"error": st.get("note")}                                     # 今の状態の説明(届かない時の確認点など)を管理画面に出す
    db.update("publishing_jobs", pj["id"], patch); log(db, pj["id"], "tiktok_status", **st)
    progress(db, pj["id"], {"published": 100, "tiktok_confirm_wait": 85, "tiktok_post_wait": 90, "tiktok_transferring": 70}.get(st["state"], 60))
    if st["state"] in ("tiktok_transferring", "tiktok_confirm_wait"):
        if n >= 96:                                                              # 約2日間確定されなければ人間確認へ
            db.update("publishing_jobs", pj["id"], {"status": "needs_human", "error": "TikTokアプリでの投稿確定が行われていません"}); return {"state": "stale"}
        db.enqueue("tiktok_status", str(pj["project_id"]), {"publishing_job_id": str(pj["id"]), "n": n + 1}, idem=f"tiktok_status:{pj['id']}:{n + 1}", run_after=ctx.now() + dt.timedelta(minutes=30 if st["state"] == "tiktok_confirm_wait" else 5))
    return {"state": st["state"]}

# ---------------------------------------------------------------- report
def h_report(ctx: Ctx, job: dict) -> dict:
    db = ctx.db; b = budget.status(db); month = b["month"]; q = ctx.drive.quota()
    per = db.q("select g.name, count(*) filter (where p.status in ('ready','published')) done, count(*) filter (where p.status='hold') hold, max(g.monthly_target) target from video_projects p join genres g on g.id=p.genre_id where p.month=%s group by g.name", [month])
    pending = db.q("select platform,status,count(*) c from publishing_jobs where status not in ('published') group by 1,2")
    lines = [f"# 日次レポート {ctx.now().astimezone(JST):%Y-%m-%d}", f"AI予算: ${b['spent']:.2f} / ${b['limit']:.2f} (残 ${b['remaining']:.2f})", f"Drive: {q['used']/1e9:.2f}GB / {('%.1fGB' % (q['limit']/1e9)) if q['limit'] else '無制限'}", ""]
    lines += [f"- {r['name']}: 完成 {r['done']} / 目標 {r['target']}（保留 {r['hold']}）" for r in per] + ["", "## 投稿待ち"] + [f"- {r['platform']} {r['status']}: {r['c']}" for r in pending]
    work = ctx.tmp("report"); f = work / f"report_{ctx.now().astimezone(JST):%Y%m%d}.md"; f.write_text("\n".join(lines), encoding="utf-8")
    ctx.drive.upload(f, ctx.drive.ensure_path("05_Reports"), f.name, "text/markdown"); shutil.rmtree(work, ignore_errors=True)
    db.set_setting("last_report", {"at": str(ctx.now()), "budget": b, "drive": q}); return {"lines": len(lines)}
