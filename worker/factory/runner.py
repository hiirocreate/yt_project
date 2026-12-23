"""ジョブランナー: ワークフローごとの種別を取り出して順次実行。失敗した工程から再開（成功済み工程は再実行しない）。"""
from __future__ import annotations
from .config import JST
import os, time, traceback, requests
from . import stages, publishing
from .character.service import h_character_model, h_character_preview
from .context import Ctx
from .errors import FactoryError, HoldForReview
from .http import redact

def _compile_request(ctx, job):
    from .compile import h_compile_request
    return h_compile_request(ctx, job)

def _compile(ctx, job):
    from .compile import h_compile
    return h_compile(ctx, job)

HANDLERS = {"plan": stages.h_plan, "script": stages.h_script, "assets": stages.h_assets, "voice": stages.h_voice, "render": stages.h_render, "qc": stages.h_qc,
            "drive_upload": publishing.h_drive_upload, "publish_youtube": publishing.h_publish_youtube, "tiktok_upload": publishing.h_tiktok_upload, "tiktok_status": publishing.h_tiktok_status, "report": publishing.h_report, "yt_thumbnail": publishing.h_yt_thumbnail, "character_model": h_character_model, "character_preview": h_character_preview, "compile": _compile, "compile_request": _compile_request}
WORKFLOWS = {"daily-planning.yml": ["plan"], "script-generation.yml": ["script"], "video-generation.yml": ["assets"], "voice-generation.yml": ["voice"], "video-rendering.yml": ["render", "compile_request", "compile"],
             "quality-check.yml": ["qc"], "drive-upload.yml": ["drive_upload"], "publish-scheduler.yml": ["publish_youtube", "tiktok_upload", "tiktok_status", "yt_thumbnail"], "daily-report.yml": ["report"], "character-model.yml": ["character_model", "character_preview"]}

def quota_out(e: Exception) -> bool:
    """全部のAIが「枠切れ・利用制限」で失敗した(待てば戻る)。"""
    m = str(e).lower()
    return type(e).__name__ == "RateLimited" and ("quota" in m or "429" in m) and "invalid json" not in m

def quota_reset(now):
    """Geminiの無料枠は米国太平洋時間の0時に戻る(UTC 8時。夏時間は7時)。余裕を見てUTC 8:10。"""
    import datetime as _dt
    t = now.astimezone(_dt.timezone.utc).replace(hour=8, minute=10, second=0, microsecond=0)
    return t if t > now else t + _dt.timedelta(days=1)

def run(ctx: Ctx, kinds: list[str], max_jobs: int = 10, max_seconds: int = 3000, worker: str | None = None) -> dict:
    db = ctx.db; worker = worker or f"gha-{os.environ.get('GITHUB_RUN_ID', 'local')}"; t0 = time.time(); done = {"ok": 0, "failed": 0, "hold": 0}
    while done["ok"] + done["failed"] + done["hold"] < max_jobs and time.time() - t0 < max_seconds:
        job = db.claim(kinds, worker)
        if not job: break
        try:
            res = HANDLERS[job["kind"]](ctx, job); db.finish_job(job["id"], res if isinstance(res, dict) else {}); done["ok"] += 1
        except HoldForReview as e:                              # 人間確認: 停止理由を記録し、解決後に該当工程から再開
            db.hold_job(job, e.reason); done["hold"] += 1; print(f"[HOLD] {job['kind']} {job.get('project_id')}: {redact(e.reason)[:300]}", flush=True)
            if job["project_id"] and job["kind"] in stages.STAGE_KIND.values():
                p = db.get("video_projects", job["project_id"]); db.update("video_projects", job["project_id"], {"stage": p["stage"] or p["status"], "status": "hold", "hold_reason": e.reason, "hold_detail": e.detail})
            db.log_error(job["kind"], e.reason, job["project_id"], job["id"], e.detail)
        except Exception as e:
            msg = redact(f"{type(e).__name__}: {e}")
            if quota_out(e):                                    # AIの1日の無料枠切れ: 再試行回数を使わず、枠が戻る時刻まで待って自動で再開
                until = quota_reset(ctx.now()); db.defer_job(job, f"AIの無料枠を今日は使い切りました。{until.astimezone(JST):%m/%d %H:%M}ごろ自動で再開します（{msg[:300]}）", until)
                print(f"[WAIT] {job['kind']} {job.get('project_id')}: quota exhausted, resume at {until.isoformat()}", flush=True); done["failed"] += 1; continue
            db.fail_job(job, msg, getattr(e, "retryable", True)); done["failed"] += 1
            where = [f"{fr.filename.split('factory/')[-1]}:{fr.lineno} {fr.name}" for fr in traceback.extract_tb(e.__traceback__) if "factory/" in fr.filename][-3:]
            print(f"[FAILED] {job['kind']} {job.get('project_id')} (attempt {job.get('attempts')}): {msg[:400]}  at {' > '.join(where)}", flush=True)             # Actionsのログで原因と場所が分かるように
            db.log_error(job["kind"], msg, job["project_id"], job["id"], {"trace": redact(traceback.format_exc()[-1500:])})
            if job["kind"] in ("character_model", "character_preview") and db.get("video_jobs", job["id"])["status"] == "FAILED":      # モデル化の失敗は無制限に再試行せず、管理画面に通知
                vid = job["payload"].get("version_id")
                if vid: v = db.update("character_versions", vid, {"status": "failed", "note": msg[:300]}); db.update("characters", v["character_id"], {"status": "draft"})
            if job["project_id"] and db.get("video_jobs", job["id"])["status"] == "FAILED" and job["kind"] in stages.STAGE_KIND.values():
                db.update("video_projects", job["project_id"], {"status": "failed", "hold_reason": msg[:300]})
    return done

def dispatch_pending(ctx: Ctx, ref: str = "main") -> list[str]:
    """未処理ジョブがある工程のワークフローを workflow_dispatch で起動（GITHUB_TOKENのdispatchは再帰的にワークフローを起動できる）。"""
    if not (ctx.env.github_token and ctx.env.github_repo): return []
    fired = []
    for wf, kinds in WORKFLOWS.items():
        if wf in ("daily-planning.yml", "daily-report.yml"): continue
        if ctx.db.one("select 1 from video_jobs where status in ('PENDING','RETRYING') and kind = any(%s) and run_after <= now() limit 1", [kinds]):
            r = requests.post(f"https://api.github.com/repos/{ctx.env.github_repo}/actions/workflows/{wf}/dispatches", headers={"Authorization": f"Bearer {ctx.env.github_token}", "Accept": "application/vnd.github+json"}, json={"ref": ref}, timeout=20)
            if r.status_code == 204: fired.append(wf)
    return fired

def h_tts_preview(ctx, job: dict) -> dict:
    """外国語の声(Gemini TTS)の試聴サンプルを作ってDriveへ。管理画面で再生する。同じ声・言語・話し方は使い回す。"""
    from . import lang as L
    from .voice import GeminiTTS
    import hashlib, tempfile
    from pathlib import Path
    pl = job.get("payload") or {}; voice = pl.get("voice") if pl.get("voice") in L.TTS_VOICES else "Kore"; code = pl.get("lang") if pl.get("lang") in L.LANGS and pl.get("lang") != "ja" else "en"
    style = (pl.get("style") or "").strip()[:200]; key = pl.get("key") or f"{voice}:{code}:{hashlib.sha1(style.encode()).hexdigest()[:8]}"
    engine = getattr(ctx, "tts", None) or GeminiTTS(ctx.env.gemini_key or ctx.env.gemini_paid_key)
    wav = engine.synth(L.sample_text(code), {"tts_voice": voice, **({"style": style} if style else {})})
    f = Path(tempfile.mkdtemp()) / f"tts_{voice}_{code}.wav"; f.write_bytes(wav)
    up = ctx.drive.upload(f, ctx.drive.ensure_path("System/VoiceSamples"), f.name, "audio/wav")
    cur = ctx.db.setting("tts_samples") or {}; cur[key] = {"file_id": up["id"], "at": ctx.now().isoformat()}
    ctx.db.set_setting("tts_samples", cur); return {"key": key, "file_id": up["id"]}

HANDLERS["tts_preview"] = h_tts_preview
WORKFLOWS["character-model.yml"] = WORKFLOWS["character-model.yml"] + ["tts_preview"]
