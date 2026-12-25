"""全工程の結合テスト: 実PostgreSQL + 実FFmpeg。外部サービス(Gemini/VOICEVOX/Pexels/Drive/SNS)のみ偽物。"""
import ast, base64, datetime as dt, json, math, os, re, struct, subprocess, wave, io
from pathlib import Path
import pytest
import numpy as np
from factory import budget, runner, stages, publishing
from factory.config import Env
from factory.context import Ctx
from factory.crypto import encrypt_json
from factory.drive import LocalDrive
from factory.llm import extract_json
from factory.omni import Omni
from factory.errors import AuthExpired

KEY = base64.b64encode(os.urandom(32)).decode()
ALL = list(runner.HANDLERS)

def ff(*a): subprocess.run(["ffmpeg", "-y", "-v", "error", *a], check=True)

class FakeLLM:
    def __init__(self, bad_number=False, fixable=False): self.bad_number = bad_number; self.fixable = fixable; self.n = 0
    def complete(self, prompt, **kw): return {"text": "", "sources": [], "provider": "fake"}
    def json(self, prompt, **kw):
        self.n += 1
        if "企画案" in prompt:
            return {"topics": [{"title": "富士山の標高の秘密", "angle": "測量の歴史から見る", "keywords": ["富士山", "標高"], "theme": "地理", "interest": 8, "search_demand": 8, "originality": 7, "feasibility": 9},
                               {"title": "日本の湖の深さ", "angle": "意外な1位", "keywords": ["湖", "深さ"], "theme": "地理", "interest": 6, "search_demand": 6, "originality": 6, "feasibility": 8}]}, {"provider": "fake"}
        if "まとめ動画" in prompt:                         # 2chまとめ風(スレッド形式・ビューごとに小オチ、最後に大オチ)
            sec = int(re.search(r"目標尺(\d+)秒", prompt).group(1)); want = int(sec * 7.2); n = 12; per = max(want // n, 6)
            base = "富士山は日本一高い山らしいで。測量の歴史もおもろいんやな。"; chars = "【キャラクター】" in prompt
            posts = [{"no": i + 1, "poster": "イッチ" if i % 4 == 0 else "ABCD"[i % 4], "text": (base * 3)[i % 7: i % 7 + per].rstrip("、"), "style": "normal", "reply_to": [i] if i else []} for i in range(n)]
            views = [{"posts": posts[i:i + 4], **({"chara": [{"speaker": "A", "text": "これは草", "emotion": "smile"}, {"speaker": "B", "text": "ほんまかいな", "emotion": "surprise"}]} if chars else {})} for i in range(0, n, 4)]
            return {"title": "【驚愕】富士山の高さの秘密", "thread_title": "富士山って実は3776mなんやな", "hook": "", "views": views, "caption": "まとめ", "hashtags": ["#2ch"], "facts": [], "bgm_mood": "upbeat"}, {"provider": "fake"}
        if "台本を日本語で作って" in prompt and "【言語(最重要)】" in prompt:      # 外国語チャンネル(英語)
            sec = int(re.search(r"目標尺(\d+)秒", prompt).group(1)); want = int(sec * 14.5); per = max(want // 6 - 6, 14)
            body = "Mount Fuji keeps a quiet secret about how people measured its height long ago. "
            scenes = [{"narration": ("Mount Fuji is 3776 meters tall. " if i == 0 else "") + (body * 4)[i * 7: i * 7 + per].strip().rstrip(",") + ".", "on_screen": {"headline": f"Point {i + 1}", "number": "3776" if i == 0 else "", "unit": "m" if i == 0 else ""},
                       "visual": {"type": "stock" if i in (0, 3) else "motion", "query": "mountain landscape"}, "importance": 0.5, "emphasis": [], "emotion": "smile", "gesture": "idle"} for i in range(6)]
            return {"title": "The secret height of Mount Fuji", "title_ja": "富士山の高さの秘密", "summary_ja": "富士山の標高と測量の話", "hook": "Fuji is still growing?",
                    "scenes": scenes, "caption": "How tall is Mount Fuji, really?", "hashtags": ["#MountFuji", "#facts"], "facts": [], "bgm_mood": "calm"}, {"provider": "fake"}
        if "台本を日本語で作って" in prompt:
            sec = int(re.search(r"目標尺(\d+)秒", prompt).group(1)); want = int(sec * 6.6); per = max(want // 6, 8)
            scenes = []
            for i in range(6):
                text = (f"富士山の標高は3776メートルで日本一です。" if i == 0 else "これは測量の歴史と深く結びついた話題です。" * 3)[:per].rstrip("、") ; text = text if text.endswith("。") else text + "。"
                if self.bad_number and i == 2: bad = "利用者の87パーセントが驚いた。"; text = (bad + text)[:max(len(text), len(bad))]      # 文字数を保ったまま出典のない数値を混ぜる
                scenes.append({"narration": text, "on_screen": {"headline": f"ポイント{i + 1}", "number": "3776" if i == 0 else "", "unit": "m" if i == 0 else "", "bullets": ["標高", "測量"] if i == 2 else []},
                               "visual": {"type": "ai" if i == 1 else "stock" if i in (0, 3) else "motion", "query": "mountain landscape", "prompt": "A snowy mountain at sunrise, single continuous shot, no text, no dialogue."},
                               "importance": 0.9 if i == 1 else 0.4, "emphasis": ["日本一"] if i == 0 else [],
                               "emotion": ["smile", "neutral", "surprise", "neutral", "serious", "smile"][i], "gesture": ["explain", "idle", "surprise", "point", "idle", "joy"][i]})
            if "【掛け合い】" in prompt:                     # 掛け合い: 各シーンをA/Bのセリフに分ける
                for sc_ in scenes:
                    t = sc_["narration"]; h = max(len(t) // 2, 4); sc_["lines"] = [{"speaker": "A", "text": t[:h], "emotion": "smile"}, {"speaker": "B", "text": t[h:], "emotion": "surprise"}]
            return {"title": "富士山の標高の秘密", "hook": "日本一の山の高さ、知っていますか？", "scenes": scenes, "caption": "富士山の標高について解説", "hashtags": ["#富士山", "#雑学"], "facts": [], "bgm_mood": "calm"}, {"provider": "fake"}
        if "指摘された箇所だけ直して" in prompt:            # 事実確認の自動修正: fixable なら出典の無い数値をぼかす
            sc = ast.literal_eval(prompt.split("台本scenes: ", 1)[1].rsplit("\n出力JSON", 1)[0])
            if self.fixable:
                for x in sc: x["narration"] = x["narration"].replace("87パーセント", "多く")
            return {"scenes": sc}, {"provider": "fake"}
        if "横長動画(約" in prompt and "構成を考えて" in prompt:     # 通常動画の章立て
            return {"title": "富士山の高さ、実は誰も知らない話", "thread_title": "富士山の謎を語るスレ", "chapters": [{"title": f"第{i}章", "point": "測量の歴史"} for i in range(1, 5)]}, {"provider": "fake"}
        if "最初のコメントを1つ" in prompt: return {"comment": "あなたはどっち派？"}, {"provider": "fake"}
        if "視聴者コメントに返信" in prompt:
            ids = re.findall(r"'id': '([^']+)'", prompt.split("コメント: ", 1)[1])
            return {"items": [{"id": i, "action": "skip" if i.endswith("spam") else "reply", "reason": "スパム" if i.endswith("spam") else "", "reply": "ありがとうございます！"} for i in ids]}, {"provider": "fake"}
        if "クリックされやすい別案" in prompt: return {"title": "【衝撃】富士山の高さ、実は…"}, {"provider": "fake"}
        if "事実主張を" in prompt: return {"claims": [{"claim": "標高3776m", "verdict": "SUPPORTED", "note": ""}], "fabricated_quote": False}, {"provider": "fake"}
        raise AssertionError("unexpected prompt: " + prompt[:60])

class FakeGrounded:
    def complete(self, prompt, **kw): return {"text": "富士山の標高は3776メートルで、日本で最も高い山です。測量の歴史は古くから続いています。", "sources": [{"url": "https://www.gsi.go.jp/fuji", "title": "国土地理院"}], "provider": "fake", "tokens_in": 10, "tokens_out": 10}

class FakeVoicevox:
    def alive(self): return True
    def synth(self, text, v):
        d = max(0.14 * len(text), 0.6); n = int(24000 * d); buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"".join(struct.pack("<h", int(6000 * math.sin(2 * math.pi * 200 * i / 24000))) for i in range(n)))
        return buf.getvalue()

class FakeHttp:
    """Omni用: Interactions APIの応答を返す。"""
    def __init__(self, clip: Path): self.clip = clip; self.calls = []
    def json(self, method, url, **kw):
        self.calls.append((method, url, kw.get("json")))
        return {"id": "v1_abc", "status": "completed", "steps": [{"type": "model_output", "content": [{"type": "video", "mime_type": "video/mp4", "data": base64.b64encode(self.clip.read_bytes()).decode()}]}]}

class FakePexels:
    def __init__(self, work): self.work = work; self.n = 0
    def search(self, q, n=5): self.n += 1; return [{"id": f"p{self.n}", "url": "x", "page": "https://www.pexels.com/video/p", "creator": "tester", "duration": 4, "desc": f"{q} scenic"}]
    def download(self, item, dest):
        dest.parent.mkdir(parents=True, exist_ok=True); ff("-f", "lavfi", "-i", f"testsrc2=s=720x1280:r=30:d=4", "-vf", f"hue=h={self.n * 50}", "-pix_fmt", "yuv420p", str(dest)); return dest

class FakeYT:
    uploads = []
    def __init__(self, refresh): pass
    def upload(self, path, meta, ai, vis, publish_at, on_progress=None):
        if on_progress: on_progress(0.5)
        FakeYT.uploads.append((meta["title"], ai, vis)); FakeYT.last_meta = meta; return {"id": "yt123", "url": "https://www.youtube.com/shorts/yt123"}
    thumb_fail = 0
    def set_thumbnail(self, vid, p):
        FakeYT.calls.append(("thumb", vid)); assert p.stat().st_size <= 2 * 1024 * 1024
        if FakeYT.thumb_fail > 0: FakeYT.thumb_fail -= 1; self.thumb_error = "youtube 403: forbidden"; return False
        return True
    calls = []; views = 0; title = "orig"
    def ensure_playlist(self, title, existing=None): FakeYT.calls.append(("playlist", title)); return existing or "PL1"
    def add_to_playlist(self, pl, vid): FakeYT.calls.append(("pl_add", pl, vid))
    def post_comment(self, vid, text): FakeYT.calls.append(("comment", text)); return "c_own"
    def comment_threads(self, vid):
        def th(i, txt, author="UCviewer"): return {"id": i, "snippet": {"channelId": "UCme", "topLevelComment": {"snippet": {"authorChannelId": {"value": author}, "authorDisplayName": "u", "textOriginal": txt, "publishedAt": "2026-12-02T00:00:00Z"}}}}
        return [th("t1", "面白かった"), th("t2spam", "儲かる話 http://x"), th("t3own", "固定", "UCme")]
    def reply(self, pid, text): FakeYT.calls.append(("reply", pid, text)); return "r_" + pid
    def analytics(self, ids, start, end): return [{"video": i, "views": FakeYT.views, "likes": 1, "comments": 2, "averageViewPercentage": 55.0, "averageViewDuration": 30, "subscribersGained": 0} for i in ids]
    def retention(self, vid, start, end): return [(i / 100, max(1.0 - i / 100 * (0.3 if i < 50 else 1.2), 0.05), 0.6 if i < 50 else 0.3) for i in range(0, 101)]
    def video_snippet(self, vid): return {"snippet": {"title": FakeYT.title, "description": "d", "categoryId": "22"}, "statistics": {"viewCount": str(FakeYT.views)}}
    def update_snippet(self, vid, title=None, description=None): FakeYT.calls.append(("update", vid, title)); FakeYT.title = title or FakeYT.title

class FakeTT:
    states = ["tiktok_confirm_wait", "published"]; transfers = []; new_refresh = None
    def __init__(self, refresh): pass
    def upload_inbox(self, path=None, pull_url=None): FakeTT.transfers.append("file" if path else "pull"); assert (path is None) or path.exists(); return "v_inbox_file~v2.1"
    directs = []
    def creator_info(self): return {"privacy_level_options": ["SELF_ONLY"], "comment_disabled": False}
    def direct_post(self, path, title, privacy, is_aigc, consent, audited, options, opts=None):
        from factory.publish_tiktok import TikTok
        FakeTT.directs.append((title, privacy, consent, (opts or {}).get("allow_comment")))
        if not consent or privacy not in options: raise AssertionError("bad direct post")
        return "v_direct~1"
    def status(self, pid): s = FakeTT.states.pop(0) if FakeTT.states else "published"; return {"state": s, "raw": s, "post_id": "7300000001" if s == "published" else None, "fail_reason": None}

@pytest.fixture()
def ctx(db, tmp_path):
    ff("-f", "lavfi", "-i", "testsrc2=s=720x1280:r=24:d=3", "-pix_fmt", "yuv420p", str(tmp_path / "clip.mp4"))
    db.set_setting("video", {"min_sec": 10, "max_sec": 12, "fps": 30, "width": 1080, "height": 1920})
    g = db.where("genres", slug="genre-a")[0]; db.update("genres", g["id"], {"monthly_target": 1, "post_times": ["12:00", "19:00"], "name": "ジャンルA", "voice": {**g["voice"], "credit": "VOICEVOX:ずんだもん"}})
    db.update("genres", db.where("genres", slug="genre-b")[0]["id"], {"monthly_target": 0})
    db.set_setting("automation", {**db.setting("automation"), "exclusive_ratio": 0})      # 既定テストは両媒体へ投稿
    for plat in ("youtube", "tiktok"):
        db.insert("channels", {"genre_id": g["id"], "platform": plat, "display_name": plat, "status": "connected", "auto_publish": True, "token_enc": encrypt_json({"refresh_token": "r"}, KEY)})
    FakeYT.uploads = []; FakeYT.thumb_fail = 0; FakeYT.calls = []; FakeYT.views = 0; FakeYT.title = "orig"; FakeTT.states = ["tiktok_confirm_wait", "published"]; FakeTT.transfers = []
    env = Env(token_key=KEY, work_dir=str(tmp_path / "work"))
    c = Ctx(db=db, env=env, drive=LocalDrive(tmp_path / "drive"), llm=FakeLLM(), grounded=FakeGrounded(), omni=Omni("k", db, FakeHttp(tmp_path / "clip.mp4")), pexels=FakePexels(tmp_path), voicevox=FakeVoicevox(),
            youtube_factory=FakeYT, tiktok_factory=FakeTT, work=tmp_path / "work", fontsdir="/usr/share/fonts/opentype/noto")
    c.asr = lambda wav: {"text": "".join(s["narration"] for s in sorted(db.q("select * from video_scenes"), key=lambda r: r["idx"]))}
    return c

def drain(ctx, rounds=12):
    for _ in range(rounds):
        ctx.db.q("update video_jobs set run_after=now() where status in ('PENDING','RETRYING')")
        ctx.db.q("update publishing_jobs set scheduled_at=now() where status in ('queued','retry') and scheduled_at is not null")   # 予約日時が来たことにする
        due = publishing.publish_due(ctx)
        r = runner.run(ctx, ALL, max_jobs=30)
        if due["queued"]: continue
        if r == {"ok": 0, "failed": 0, "hold": 0}: break

def test_full_pipeline_to_publish(ctx):
    db = ctx.db; ctx.drive.init_tree(["02_Genre_A"])
    jobs = stages.plan_daily(db, dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))); assert len(jobs) >= 1
    drain(ctx)
    assert db.q("select kind,status,error from video_jobs where status in ('FAILED','HOLD')") == [], db.q("select message, detail from error_logs")
    nm = db.one("select meta from generated_files where kind='narration'")["meta"]
    assert 0.5 < nm["title_dur"] <= 3.0 and nm["sentences"][0]["start"] >= nm["title_dur"]          # 0秒目にフックの一言(1〜2秒)、本文はその直後から
    p = db.where("video_projects")[0]; assert p["status"] == "published" and p["contains_ai"] is True and 10 <= float(p["duration_sec"]) <= 26      # 本編+タイトルコール+終わりの3秒
    # 工程の連鎖と成果物
    kinds = {j["kind"] for j in db.where("video_jobs")}; assert {"plan", "script", "assets", "voice", "render", "qc", "drive_upload", "publish_youtube", "tiktok_upload", "tiktok_status"} <= kinds
    assert Path(ctx.drive.ids[p["final_drive_file_id"]]).exists() and "Final" in str(ctx.drive.ids[p["final_drive_file_id"]])
    folders = list(Path(ctx.drive.root_path).rglob("Script/script.json")); assert folders
    assert db.one("select passed from quality_reports where project_id=%s", [p["id"]])["passed"] is True
    assert db.one("select a.kind from asset_usages u join assets a on a.id=u.asset_id where u.project_id=%s and u.scene_idx=-1", [p["id"]])["kind"] == "bgm"   # 分析用: 使ったBGMを記録
    # AI予算: 8秒 $0.56 が記録され、予算が加算される
    u = db.one("select * from ai_usage_logs where kind='generate'"); assert float(u["cost_usd"]) == 0.56 and u["resolution"] == "720p" and u["model"] == "gemini-omni-1.2-flash"
    assert budget.status(db)["categories"]["base"]["spent"] == 0.56
    assert db.one("select is_scene from (select ai_generated is_scene from video_scenes where ai_generated limit 1) t") is not None
    # 共通素材: ストック/自作BGM/効果音が登録され、ライセンスが付く。2回目の登録は重複しない
    assets = db.where("assets"); assert {"video", "bgm", "sfx"} <= {a["kind"] for a in assets}; assert len({a["sha256"] for a in assets}) == len(assets)
    assert all(db.one("select commercial_ok,youtube_ok,tiktok_ok from asset_licenses where asset_id=%s", [a["id"]])["tiktok_ok"] for a in assets)
    # メタデータ: 出典・音声クレジット・AI開示が説明欄に入る
    m = db.one("select * from metadata where project_id=%s and platform='youtube'", [p["id"]]); assert "国土地理院" in m["description"] and "VOICEVOX:ずんだもん" in m["description"] and "AI" in m["description"]
    # YouTube: 1回だけ投稿、AI表示あり、未監査は非公開
    assert FakeYT.uploads == [("富士山の標高の秘密", True, "private")]
    # TikTok: クラウドから転送(端末保存なし)→確認待ち→PUBLISH_COMPLETEで初めて「投稿済み」
    assert FakeTT.transfers == ["file"]; pj = db.one("select * from publishing_jobs where platform='tiktok'"); assert pj["status"] == "published" and pj["external_id"] == "7300000001"
    states = [l["detail"].get("state") for l in db.q("select detail from publishing_logs where event='tiktok_status' order by created_at")]; assert states == ["tiktok_confirm_wait", "published"]

def test_publish_is_idempotent(ctx):
    db = ctx.db; ctx.drive.init_tree([]); stages.plan_daily(db, dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))); drain(ctx)
    pj = db.one("select * from publishing_jobs where platform='youtube'")
    j = db.enqueue("publish_youtube", str(pj["project_id"]), {"publishing_job_id": str(pj["id"])}, idem="again"); drain(ctx)
    assert len(FakeYT.uploads) == 1 and db.get("video_jobs", j["id"])["result"] == {"skipped": "already published"}

def test_fabricated_statistic_holds_then_resume(ctx):
    db = ctx.db; ctx.llm = FakeLLM(bad_number=True); stages.plan_daily(db, dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))); drain(ctx)
    p = db.where("video_projects")[0]; assert p["status"] == "hold" and "事実誤認" in p["hold_reason"] and p["stage"] == "scripting"
    assert db.one("select status from video_jobs where kind='script'")["status"] == "HOLD" and not db.where("publishing_jobs")
    ctx.llm = FakeLLM(); j = stages.resume_project(db, str(p["id"])); assert j["kind"] == "script"; drain(ctx)
    assert db.get("video_projects", p["id"])["status"] == "published"

def test_fabricated_statistic_is_auto_repaired(ctx):
    db = ctx.db; ctx.llm = FakeLLM(bad_number=True, fixable=True); stages.plan_daily(db, dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))); drain(ctx)
    p = db.where("video_projects")[0]; assert p["status"] == "published"                       # 保留せず、数値をぼかして続行
    s = db.one("select narration, facts from video_scripts where project_id=%s", [p["id"]]); assert "87" not in s["narration"] and s["facts"]["auto_repaired"] == 1

def test_budget_exhausted_falls_back_without_failing_video(ctx):
    db = ctx.db; m = budget.ensure_month(db); budget.commit(db, m, "base", 0, 16.8)            # 基本枠を使い切る
    stages.plan_daily(db, dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))); drain(ctx)
    p = db.where("video_projects")[0]; assert p["status"] == "published" and p["contains_ai"] is False       # AIは呼ばずストック/モーションで完成
    assert db.one("select count(*) c from ai_usage_logs where kind='generate'")["c"] == 0 and not ctx.omni.http.calls

def test_drive_full_stops_new_production(ctx):
    db = ctx.db; ctx.drive._free = 100; stages.plan_daily(db, dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))); drain(ctx)
    assert db.one("select status,error from video_jobs where kind='plan'")["status"] == "HOLD" and not db.where("video_projects")   # 勝手に削除せず停止

def test_auth_expired_marks_channel_and_needs_human(ctx):
    db = ctx.db
    class Bad(FakeYT):
        def upload(self, *a, **k): raise AuthExpired("YouTube")
    ctx.youtube_factory = Bad; stages.plan_daily(db, dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))); drain(ctx)
    pj = db.one("select * from publishing_jobs where platform='youtube'"); assert pj["status"] == "needs_human" and db.one("select status from channels where platform='youtube'")["status"] == "expired"


def test_publish_is_separate_trigger_and_per_platform(ctx):
    """予約投稿モード: 制作だけでは投稿されず、スケジューラが予約日時に投稿。YouTube投稿済みでもTikTokは別に投稿できる。"""
    db = ctx.db; ctx.drive.init_tree([])
    for g in db.where("genres"): db.update("genres", g["id"], {"style": {**(g.get("style") or {}), "publish_mode": "schedule"}})
    stages.plan_daily(db, dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9))))
    for _ in range(12):
        db.q("update video_jobs set run_after=now() where status in ('PENDING','RETRYING')")
        if runner.run(ctx, ALL, max_jobs=30) == {"ok": 0, "failed": 0, "hold": 0}: break
    p = db.where("video_projects")[0]; assert p["status"] == "ready" and FakeYT.uploads == []
    pjs = db.q("select * from publishing_jobs order by platform"); assert [x["platform"] for x in pjs] == ["tiktok", "youtube"] and all(x["status"] == "queued" and x["scheduled_at"] for x in pjs)
    db.q("update publishing_jobs set scheduled_at=now() + interval '3 hours'")      # 実時刻に依存しないよう予約を3時間後に固定
    assert publishing.publish_due(ctx)["queued"] == []                    # 予約時刻前は何もしない
    yt = [x for x in pjs if x["platform"] == "youtube"][0]; db.q("update publishing_jobs set scheduled_at=now() where id=%s", [yt["id"]])
    assert publishing.publish_due(ctx)["queued"] == [str(yt["id"])]; runner.run(ctx, ALL, max_jobs=10)
    assert len(FakeYT.uploads) == 1 and db.get("publishing_jobs", yt["id"])["status"] == "published" and db.get("publishing_jobs", yt["id"])["progress"] == 100
    tt = [x for x in pjs if x["platform"] == "tiktok"][0]; assert db.get("publishing_jobs", tt["id"])["status"] == "queued"     # TikTokは未投稿のまま
    db.q("update publishing_jobs set scheduled_at=now() where id=%s", [tt["id"]]); publishing.publish_due(ctx); drain(ctx)
    assert db.get("publishing_jobs", tt["id"])["status"] == "published"

def test_exclusive_targets():
    pl = {"youtube", "tiktok"}; res = [publishing.choose_targets(f"p{i}", pl, 0.3) for i in range(400)]
    ex = [r for r in res if len(r) == 1]; assert 80 <= len(ex) <= 160 and {next(iter(r)) for r in ex} == pl      # 約3割が片方だけ(両媒体に分散)
    assert publishing.choose_targets("x", pl, 0) == pl and publishing.choose_targets("x", {"youtube"}, 1) == {"youtube"}

def test_free_asset_collection_cc0_only(ctx):
    from factory.freeassets import Freesound, collect
    class R:
        def __init__(self, b): self.content = b
    class H:
        def json(self, m, u, **kw):
            q = kw["params"]["query"]; assert 'license:"Creative Commons 0"' in kw["params"]["filter"]
            return {"results": [{"id": abs(hash(q)) % 10**6, "name": q, "username": "u", "license": "http://creativecommons.org/publicdomain/zero/1.0/", "duration": 1.0, "previews": {"preview-hq-mp3": f"https://cdn.freesound.org/{abs(hash(q))}.mp3"}, "url": f"https://freesound.org/s/{abs(hash(q))}/"},
                                {"id": 9, "name": "nc", "username": "x", "license": "http://creativecommons.org/licenses/by-nc/4.0/", "previews": {"preview-hq-mp3": "https://cdn.freesound.org/nc.mp3"}, "url": "https://freesound.org/s/9/"}]}
        def request(self, m, u, **kw): return R(u.encode() * 50)
    ctx.drive.init_tree([]); got = collect(ctx, Freesound("k", H()), per_sfx=1, per_bgm=1)
    assert got == {"sfx": 9, "bgm": 4}
    rows = ctx.db.q("select a.name, a.kind, a.mood, a.source_url, l.commercial_ok from assets a join asset_licenses l on l.asset_id=a.id where a.source='freesound'")
    assert all(r["commercial_ok"] for r in rows) and not any(r["source_url"].endswith("/s/9/") for r in rows) and {r["mood"] for r in rows if r["kind"] == "bgm"} == {"calm", "upbeat", "tense", "cinematic"}
    assert collect(ctx, Freesound("k", H()), per_sfx=1, per_bgm=1) == {"sfx": 0, "bgm": 0}          # 2回目は不足分なし


def test_thread_format_matome_video(ctx, tmp_path):
    """2chまとめ風: スレッド形式の台本 → レスごとに声を変えて読み上げ、カードで積み上げ表示(字幕なし)。"""
    db = ctx.db; seen = []; orig = ctx.voicevox.synth
    def synth(text, v): seen.append(v.get("speaker")); return orig(text, v)
    ctx.voicevox.synth = synth
    g = db.where("genres", slug="genre-a")[0]; db.update("genres", g["id"], {"style": {**(g.get("style") or {}), "format": "thread", "thread_voices": [3, 2, 8]}})
    ctx.drive.init_tree(["02_Genre_A"]); stages.plan_daily(db, dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))); drain(ctx)
    assert db.q("select kind,status,error from video_jobs where status in ('FAILED','HOLD')") == [], db.q("select message, detail from error_logs")
    p = db.where("video_projects")[0]; assert p["status"] == "published"
    sc = sorted(db.where("video_scenes", project_id=p["id"]), key=lambda r: r["idx"]); assert len(sc) == 12 and all(x["on_screen"].get("post") for x in sc)
    oc = [x["on_screen"]["post"]["ochi"] for x in sc]; assert oc[3] == oc[7] == "small" and oc[11] == "big" and oc.count("none") == 9           # 各ビューの最後=小オチ、最後=大オチ
    nar = db.one("select meta from generated_files where project_id=%s and kind='narration'", [p["id"]])["meta"]; assert nar["thread"] and {3, 2, 8} <= set(seen)
    ass = Path(ctx.drive.ids[db.one("select drive_file_id from generated_files where project_id=%s and kind='subtitles'", [p["id"]])["drive_file_id"]]).read_text(); assert "Dialogue:" not in ass


def test_growth_publish_hooks_and_daily(ctx):
    from factory import growth
    db = ctx.db; stages.plan_daily(db, dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))); drain(ctx)
    kinds = [c[0] for c in FakeYT.calls]; assert "pl_add" in kinds and ("comment", "あなたはどっち派？") in FakeYT.calls      # 投稿時: 再生リスト追加・最初のコメント
    ch = db.where("channels", platform="youtube")[0]; assert ch["playlists"]
    db.update("channels", ch["id"], {"external_id": "UCme"})
    r = growth.daily(ctx); c = r["youtube"]["comments"]
    assert c["replied"] == 1 and c["skipped"] == 1                                                     # スパムは返信しない・自分のコメントは対象外
    assert db.one("select status from yt_comments where id='t1'")["status"] == "replied" and not db.one("select 1 x from yt_comments where id='t3own'")
    assert db.one("select count(*) n from video_stats")["n"] >= 1
    r2 = growth.daily(ctx); assert r2["youtube"]["comments"]["replied"] == 0                            # 同じコメントに二度返信しない


def test_genre_posts_to_other_genres_channel_with_own_playlist(ctx):
    """ジャンルBがジャンルAのチャンネルに投稿: 制作はBとして別管理、投稿先はAのチャンネル、再生リストはBだけ(Aはオフ)。"""
    db = ctx.db; ctx.drive.init_tree([]); a = db.where("genres", slug="genre-a")[0]; b = db.where("genres", slug="genre-b")[0]
    db.update("genres", a["id"], {"monthly_target": 0, "playlist": False})
    db.update("genres", b["id"], {"monthly_target": 1, "post_times": ["12:00"], "name": "ジャンルB", "publish_genre_id": a["id"], "playlist": True, "voice": {**b["voice"], "credit": "VOICEVOX:ずんだもん"}})
    stages.plan_daily(db, dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))); drain(ctx)
    assert db.q("select kind,status,error from video_jobs where status in ('FAILED','HOLD')") == [], db.q("select message, detail from error_logs")
    p = db.where("video_projects")[0]; assert p["genre_id"] == b["id"] and p["status"] == "published"
    yt = db.where("channels", platform="youtube")[0]; assert db.one("select channel_id from publishing_jobs where platform='youtube'")["channel_id"] == yt["id"]
    assert ("playlist", "ジャンルB｜ショート") in FakeYT.calls and list(yt["playlists"]) == [str(b["id"])]
    from factory import growth
    assert growth._playlist_on(db, a["id"]) is False and growth._playlist_on(db, b["id"]) is True
    # 種類ごとに別の再生リスト: ショート / ショート総集編 / 横長 / 横長総集編
    g = {"genre_id": "G"}
    assert [growth.playlist_key({**g, **x}) for x in ({}, {"format": "compilation", "topic": {"compilation": "short"}}, {"format": "long"}, {"format": "compilation", "topic": {"compilation": "long"}})] == ["G", "G:short_compilation", "G:long", "G:long_compilation"]


def test_shorts_compilation_landscape(ctx):
    from factory import compile as comp, render
    db = ctx.db; ctx.drive.init_tree(["02_Genre_A"]); g = db.where("genres", slug="genre-a")[0]
    db.update("genres", g["id"], {"monthly_target": 2, "long_settings": {"enabled": True, "compilation_min_sec": 10, "long_per_month": 0, "compilations_per_month": 0}})
    stages.plan_daily(db, dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))); drain(ctx)
    src = db.one("select * from video_projects where format='short' and status in ('ready','published')")      # 2本目は同じ完成動画を別企画として複製(企画の重複判定を避ける)
    cp = db.insert("video_projects", {k: src[k] for k in ("genre_id", "month", "title", "topic", "status", "duration_target", "duration_sec", "final_drive_file_id", "thumbnail_drive_file_id")} | {"idempotency_key": "copy1"})
    fin = db.one("select * from generated_files where project_id=%s and kind='final'", [src["id"]]); db.insert("generated_files", {"project_id": cp["id"], "kind": "final", "name": fin["name"], "drive_file_id": fin["drive_file_id"], "meta": fin["meta"]})
    shorts = db.q("select id, duration_sec from video_projects where format='short' and status in ('ready','published')"); assert len(shorts) >= 2
    db.enqueue("compile_request", None, {"genre_id": str(g["id"])}, idem="cr1"); drain(ctx)
    p = db.one("select * from video_projects where format='compilation'"); assert p and p["status"] in ("ready", "published"), db.q("select kind,status,error from video_jobs where status='FAILED'")
    v = ctx.drive.download(p["final_drive_file_id"], ctx.tmp("chk") / "c.mp4"); pr = render.probe(v); vs = next(x for x in pr["streams"] if x["codec_type"] == "video")
    assert (vs["width"], vs["height"]) == (1920, 1080)
    total = sum(float(s["duration_sec"]) - 3.0 for s in shorts[:len(p["source_ids"])])          # 各ショートの最後の登録画面(3秒)は外し、最後に1回だけ
    assert abs(float(pr["format"]["duration"]) - (3.0 + total + 3.0)) < 1.5
    md_ = db.one("select description from metadata where project_id=%s and platform='youtube'", [p["id"]]); assert "【チャプター】" in md_["description"] and "0:00 オープニング" in md_["description"]
    assert {r["platform"] for r in db.q("select platform from publishing_jobs where project_id=%s", [p["id"]])} == {"youtube"}       # 横長はYouTubeだけ
    assert comp.pick_shorts(db, g["id"], 10) == []                                                                                    # 同じショートを二度まとめない

def test_long_video_landscape_with_chapters(ctx):
    from factory import render
    db = ctx.db; ctx.drive.init_tree(["02_Genre_A"]); g = db.where("genres", slug="genre-a")[0]
    db.update("genres", g["id"], {"monthly_target": 0, "long_settings": {"enabled": True, "long_per_month": 1, "compilations_per_month": 0, "min_sec": 24, "max_sec": 26}})
    stages.plan_daily(db, dt.datetime(2026, 12, 28, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))); drain(ctx, rounds=16)
    p = db.one("select * from video_projects where format='long'"); assert p, db.q("select kind,status,error from video_jobs")
    assert p["status"] in ("ready", "published"), (p["status"], p["hold_reason"], db.q("select message, detail from error_logs"))
    v = ctx.drive.download(p["final_drive_file_id"], ctx.tmp("chk") / "l.mp4"); vs = next(x for x in render.probe(v)["streams"] if x["codec_type"] == "video")
    assert (vs["width"], vs["height"]) == (1920, 1080)
    md_ = db.one("select description from metadata where project_id=%s and platform='youtube'", [p["id"]]); assert "【チャプター】" in md_["description"] and "第4章" in md_["description"]
    assert not db.q("select 1 from metadata where project_id=%s and platform='tiktok'", [p["id"]])
    assert {r["platform"] for r in db.q("select platform from publishing_jobs where project_id=%s", [p["id"]])} == {"youtube"}


def test_thumbnail_always_set_with_retry_and_backfill(ctx):
    db = ctx.db; ctx.drive.init_tree(["02_Genre_A"]); FakeYT.thumb_fail = 1                     # 初回のサムネ設定は失敗させる
    stages.plan_daily(db, dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))); drain(ctx)
    pj = db.one("select * from publishing_jobs where platform='youtube' and status='published'")
    ev = [r["event"] for r in db.q("select event from publishing_logs where publishing_job_id=%s order by created_at", [pj["id"]])]
    assert "thumbnail_failed" in ev and ev[-1] == "thumbnail"                                        # 時間をおいて再試行し、付いた
    db.q("delete from publishing_logs where publishing_job_id=%s and event='thumbnail'", [pj["id"]]); db.q("delete from video_jobs where kind='yt_thumbnail'")
    assert publishing.backfill_thumbnails(ctx) == 1; drain(ctx)                                     # 投稿済みでサムネが無い動画にも、あとから付ける
    assert db.one("select 1 x from publishing_logs where publishing_job_id=%s and event='thumbnail'", [pj["id"]])


def test_thumbnail_retried_next_day_after_phone_verification(ctx):
    db = ctx.db; ctx.drive.init_tree(["02_Genre_A"]); FakeYT.thumb_fail = 99                    # 電話番号確認がまだ: 何度やっても失敗
    stages.plan_daily(db, dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))); drain(ctx, rounds=10)
    pj = db.one("select * from publishing_jobs where platform='youtube' and status='published'"); ch = db.get("channels", pj["channel_id"])
    assert "電話番号" in (ch["growth_note"] or "")
    FakeYT.thumb_fail = 0                                                                        # 確認を済ませた
    db.q("update video_jobs set status='FAILED', created_at=now() - interval '2 days' where kind='yt_thumbnail'")
    real = ctx.now; ctx.now = lambda: real() + dt.timedelta(days=2)                              # 翌々日
    assert publishing.backfill_thumbnails(ctx) == 1; drain(ctx)
    assert db.one("select 1 x from publishing_logs where publishing_job_id=%s and event='thumbnail'", [pj["id"]])
    assert not db.get("channels", ch["id"])["growth_note"]                                        # 付いたら案内は消える


def test_cross_promo_between_youtube_and_tiktok(ctx):
    db = ctx.db; ctx.drive.init_tree(["02_Genre_A"])
    for c in db.where("channels"):
        db.update("channels", c["id"], {"handle": "@yt_ch" if c["platform"] == "youtube" else "@tt_user", "profile_url": "https://www.youtube.com/@yt_ch" if c["platform"] == "youtube" else "https://www.tiktok.com/@tt_user"})
    stages.plan_daily(db, dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))); drain(ctx)
    p = db.one("select id from video_projects")
    yt = db.one("select description from metadata where project_id=%s and platform='youtube'", [p["id"]])["description"]
    tt = db.one("select caption, description from metadata where project_id=%s and platform='tiktok'", [p["id"]])
    assert "https://www.tiktok.com/@tt_user" in yt and "TikTokでも" in yt                     # YouTube → TikTok
    assert "YouTube「youtube」" in tt["caption"] and "プロフィールのリンク" in tt["caption"] and "@yt_ch" not in tt["caption"]   # TikTok → YouTube(チャンネル名+プロフィールへ案内)
    db.set_setting("growth", {**db.setting("growth"), "cross_promo": False})
    from factory import crosspromo
    assert crosspromo.youtube_block(db, db.where("genres", slug="genre-a")[0]["id"]) == ""        # 設定で止められる


def test_publish_waits_while_video_is_being_remade(ctx):
    """投稿待ちの動画を作り直している間は、古い動画を投稿しない。完成したら新しい動画で予約し直す(予約投稿モードで確認)。"""
    db = ctx.db; ctx.drive.init_tree([])
    for g in db.where("genres"): db.update("genres", g["id"], {"style": {**(g.get("style") or {}), "publish_mode": "schedule"}})
    stages.plan_daily(db, dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9))))
    for _ in range(12):
        db.q("update video_jobs set run_after=now() where status in ('PENDING','RETRYING')")
        if runner.run(ctx, ALL, max_jobs=30) == {"ok": 0, "failed": 0, "hold": 0}: break
    p = db.where("video_projects")[0]; assert p["status"] == "ready"
    db.q("update video_projects set status='render' where id=%s", [p["id"]]); db.q("update publishing_jobs set scheduled_at=now()")
    assert publishing.publish_due(ctx)["queued"] == []                                  # 作り直し中は投稿しない
    db.q("update video_projects set status='ready' where id=%s", [p["id"]])
    assert len(publishing.publish_due(ctx)["queued"]) == 2                              # 完成したら投稿される


class FakeTTS:
    lang_ja = False; calls = []
    def alive(self): return True
    def synth(self, text, v):
        FakeTTS.calls.append((text, v.get("tts_voice"), v.get("lang"))); d = max(0.065 * len(text), 0.5); n = int(24000 * d); buf = io.BytesIO()
        with wave.open(buf, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes((np.sin(np.arange(n) / 8) * 4000).astype(np.int16).tobytes())
        return buf.getvalue()

def test_english_channel_video(ctx):
    """外国語チャンネル: 英語で台本・読み上げ(Gemini TTS)・説明欄を作り、管理用に日本語訳を残す。日本語の読み辞書は使わない。"""
    db = ctx.db; ctx.drive.init_tree([]); FakeTTS.calls = []; ctx.tts = FakeTTS()
    g = db.where("genres", slug="genre-a")[0]; db.update("genres", g["id"], {"language": "en", "voice": {**g["voice"], "tts_voice": "Charon", "credit": "VOICEVOX:ずんだもん"}})
    stages.plan_daily(db, dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))); drain(ctx)
    assert db.q("select kind,status,error from video_jobs where status in ('FAILED','HOLD')") == [], db.q("select message, detail from error_logs")
    p = db.where("video_projects")[0]; assert p["title"] == "The secret height of Mount Fuji" and p["topic"]["title_ja"] == "富士山の高さの秘密"
    assert FakeTTS.calls and all(c[1] == "Charon" and c[2] == "en" for c in FakeTTS.calls) and any(c[0] == "Fuji is still growing?" for c in FakeTTS.calls)    # 0秒目のフックも英語の声で
    m = db.one("select description, caption from metadata where project_id=%s and platform='youtube'", [p["id"]])
    assert "VOICEVOX" not in m["description"] and "Gemini TTS" in m["description"] and "【" not in m["description"]
    assert FakeYT.uploads and FakeYT.uploads[0][0] == "The secret height of Mount Fuji"


def test_ai_quota_exhausted_job_waits_without_using_attempts(ctx):
    from factory.errors import RateLimited
    db = ctx.db; ctx.drive.init_tree([])
    def boom(*a, **k): raise RateLimited("gemini quota exhausted: You exceeded your current quota")
    ctx.llm.json = boom
    stages.plan_daily(db, dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9))))
    db.q("update video_jobs set run_after=now()"); runner.run(ctx, ALL, max_jobs=1)
    j = db.where("video_jobs", kind="plan")[0]
    assert j["status"] == "RETRYING" and j["attempts"] == 0 and "自動で再開" in j["error"] and j["run_after"] > ctx.now()


def test_tiktok_direct_post_from_admin_with_caption(ctx):
    """管理画面の「TikTokに直接投稿」: 説明文・公開範囲・同意つきで直接投稿し、投稿完了まで状態を追う。"""
    db = ctx.db; ctx.drive.init_tree([]); FakeTT.directs = []
    for g in db.where("genres"): db.update("genres", g["id"], {"style": {**(g.get("style") or {}), "publish_mode": "schedule"}})     # 管理画面からの手動投稿を確認(自動のすぐ投稿はしない)
    stages.plan_daily(db, dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9))))
    for _ in range(12):
        db.q("update video_jobs set run_after=now() where status in ('PENDING','RETRYING')")
        if runner.run(ctx, ALL, max_jobs=30) == {"ok": 0, "failed": 0, "hold": 0}: break
    pj = db.one("select * from publishing_jobs where platform='tiktok'"); FakeTT.states = ["tiktok_transferring", "published"]
    db.enqueue("tiktok_upload", str(pj["project_id"]), {"publishing_job_id": str(pj["id"]), "direct": True, "consent": True, "privacy": "SELF_ONLY", "caption": "富士山の秘密 #富士山", "allow_comment": True}, idem="direct-test")
    db.q("update publishing_jobs set scheduled_at=now() + interval '3 days' where id=%s", [pj["id"]]); drain(ctx)
    assert FakeTT.directs == [("富士山の秘密 #富士山", "SELF_ONLY", True, True)] and FakeTT.transfers == []
    assert db.get("publishing_jobs", pj["id"])["status"] == "published"


def test_retention_is_mapped_to_scenes_and_fed_back(ctx):
    """どの場面で見続けられたか(視聴維持)をシーンごとに記録し、次の台本づくりのヒントに入れる。"""
    from factory import growth
    db = ctx.db; ctx.drive.init_tree([]); stages.plan_daily(db, dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))); drain(ctx)
    pj = db.one("select * from publishing_jobs where platform='youtube'"); assert pj["status"] == "published"
    db.q("update publishing_jobs set published_at=now() - interval '3 days' where id=%s", [pj["id"]])
    ch = db.get("channels", pj["channel_id"]); assert growth.analyse_retention(ctx, ch, FakeYT("r")) == 1
    r = db.one("select * from video_retention where video_id=%s", [pj["external_id"]]); sc = r["scenes"]
    assert len(sc) == len(db.where("video_scenes", project_id=pj["project_id"])) and sc[0]["keep_start"] > sc[-1]["keep_end"] and 0 < r["hook_keep"] <= 1
    assert sc[1]["drop_per_sec"] < sc[-1]["drop_per_sec"]                                           # 前半は見続けられ、後半で離脱
    assert growth.analyse_retention(ctx, ch, FakeYT("r")) == 0                                       # 1週間は取り直さない
    db.q("insert into video_retention(video_id, project_id, curve, scenes, hook_keep) select 'v2', project_id, curve, scenes, hook_keep from video_retention")
    ri = growth.retention_insights(db); gi = ri[str(db.get("video_projects", pj["project_id"])["genre_id"])]
    assert gi["videos"] == 2 and gi["strong"] and gi["weak"] and gi["hook_keep"] > 50
    g = str(db.get("video_projects", pj["project_id"])["genre_id"])
    db.set_setting("growth_insights", {g: {"retention": {"hook_keep": 62, "strong": ["意外な事実"], "weak": ["長い説明"], "strong_kinds": ["中盤・surprise"], "weak_kinds": ["終盤"]}}})
    h = growth.prompt_hint(db, g); assert "冒頭3秒" in h and "62%" in h and "意外な事実" in h and "長い説明" in h

def test_tts_preview_job_makes_sample_and_character_style(ctx):
    """外国語の声の試聴: ジョブで見本音声を作りDriveへ、管理画面用に記録。キャラの話し方は感情の指示と合わせて渡す。"""
    from factory import runner, lang as L
    FakeTTS.calls.clear(); ctx.tts = FakeTTS(); ctx.drive.init_tree([])
    res = runner.h_tts_preview(ctx, {"payload": {"voice": "Leda", "lang": "en", "style": "shy girl", "key": "Leda:en:x"}})
    assert ctx.db.setting("tts_samples")["Leda:en:x"]["file_id"] == res["file_id"] and FakeTTS.calls[-1][1] == "Leda" and "creepy" in FakeTTS.calls[-1][0]
    v = L.voice_for({"language": "en"}, {"tts_voice": "Leda", "tts_style": "shy girl"}, "surprise")
    assert v["style"].startswith("shy girl") and "surprised" in v["style"] and "tts_preview" in runner.HANDLERS


def test_publish_now_mode_posts_as_soon_as_ready_within_daily_cap(ctx):
    """すぐ投稿(既定): 完成したらその場で投稿キューへ。1日の上限を超えた分は翌日以降の投稿時刻に回す。"""
    db = ctx.db; ctx.drive.init_tree([]); FakeYT.uploads.clear(); stages.plan_daily(db, dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9))))
    for _ in range(14):
        db.q("update video_jobs set run_after=now() where status in ('PENDING','RETRYING')")
        if runner.run(ctx, ALL, max_jobs=30) == {"ok": 0, "failed": 0, "hold": 0}: break
    yt = db.one("select * from publishing_jobs where platform='youtube'"); assert yt["status"] == "published" and len(FakeYT.uploads) == 1
    tags = FakeYT.last_meta["tags"]; assert "shorts" in tags and len(tags) >= 4 and sum(len(t) + 1 for t in tags) <= 500     # 検索用タグを付けて投稿
    pid = db.insert("video_projects", {"genre_id": db.where("genres")[0]["id"], "month": "2026-12", "title": "x", "status": "ready", "idempotency_key": "cap-test"})["id"]
    ch = db.one("select * from channels where platform='youtube'"); cap = int(db.setting("automation")["publish_per_day"])
    for i in range(cap): db.insert("publishing_jobs", {"project_id": pid, "channel_id": ch["id"], "platform": "youtube", "status": "queued", "scheduled_at": ctx.now(), "idempotency_key": f"cap{i}"})
    j = publishing.ensure_publishing_job(db, str(pid), ch); publishing.assign_slots(ctx); j = db.get("publishing_jobs", j["id"])
    assert j["scheduled_at"] and j["scheduled_at"].astimezone(dt.timezone(dt.timedelta(hours=9))).date() > ctx.now().astimezone(dt.timezone(dt.timedelta(hours=9))).date()

def test_trends_feed_planning(ctx):
    """類似ジャンルで伸びている動画を調べ(1日あたり再生数順・自分のチャンネルは除く・1日キャッシュ)、企画に使う。伸びている需要に乗った案を優先。"""
    from factory import trends, planner
    import datetime as _dt
    now = ctx.now()
    class YT:
        searched = []
        def __init__(self, r): pass
        def search_videos(self, q, after, d, region, lang, n): YT.searched.append((q, d, region)); return ["v1", "v2", "v3", "own"]
        def videos(self, ids):
            iso = lambda h: (now - _dt.timedelta(hours=h)).astimezone(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            mk = lambda i, views, h, sec, ch="c": {"id": i, "snippet": {"title": f"動画{i}", "channelTitle": ch, "channelId": ch, "publishedAt": iso(h)}, "statistics": {"viewCount": str(views)}, "contentDetails": {"duration": f"PT{sec}S"}}
            return [mk("v1", 100000, 240, 50), mk("v2", 50000, 24, 40), mk("v3", 9000000, 24, 600), mk("own", 9999999, 24, 30, "OWN")]
    db = ctx.db; g = db.where("genres")[0]; db.update("genres", g["id"], {"style": {**(g.get("style") or {}), "trend_queries": ["都市伝説", "怖い話"]}}); g = db.get("genres", g["id"])
    ch = db.one("select * from channels where platform='youtube'"); db.update("channels", ch["id"], {"external_id": "OWN"})
    ctx.youtube_factory = YT
    items = trends.fetch(ctx, g, "short")
    assert [x["title"] for x in items] == ["動画v2", "動画v1"] and 49000 <= items[0]["per_day"] <= 50000 and {q for q, _, _ in YT.searched} == {"都市伝説", "怖い話"}
    n = len(YT.searched); trends.fetch(ctx, g, "short"); assert len(YT.searched) == n            # 1日キャッシュ
    class L:
        def json(self, prompt, **kw):
            assert "伸びている動画" in prompt and "動画v2" in prompt and "丸写し" in prompt
            return {"topics": [{"title": "普通の案", "angle": "a", "keywords": ["x"], "interest": 7, "search_demand": 7, "originality": 7, "feasibility": 7},
                               {"title": "需要に乗った案", "angle": "b", "keywords": ["y"], "trend_ref": 1, "why_trending": "結末が怖い", "interest": 7, "search_demand": 7, "originality": 7, "feasibility": 7}]}, {}
    t = planner.plan_topic(db, L(), g, trends=items)
    assert t["title"] == "需要に乗った案" and t["trend"]["title"] == "動画v2" and t["trend"]["why"] == "結末が怖い" and "trend_ref" not in t


def test_monthly_cap_is_target_plus_five_and_auto_plans_stop(ctx):
    db = ctx.db; g = db.where("genres", slug="genre-a")[0]
    assert stages.month_cap(db, g) == 6 and stages.month_cap(db, db.where("genres", slug="genre-b")[0]) == 0
    for _ in range(6): db.insert("video_projects", {"genre_id": g["id"], "month": "2026-12", "status": "ready", "stage": "ready"})
    assert stages.plan_daily(db, dt.datetime(2026, 12, 1, 8, 0, tzinfo=dt.timezone(dt.timedelta(hours=9)))) == []
