from __future__ import annotations
import argparse, json, sys
from . import budget, runner, stages
from .context import build

def main(argv=None):
    ap = argparse.ArgumentParser(prog="factory"); sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run"); r.add_argument("--kinds", required=True); r.add_argument("--max-jobs", type=int, default=10); r.add_argument("--max-seconds", type=int, default=3000); r.add_argument("--no-dispatch", action="store_true")
    sub.add_parser("plan-daily"); sub.add_parser("init-drive"); sub.add_parser("budget"); sub.add_parser("report")
    rc = sub.add_parser("reconcile"); rc.add_argument("--billed", type=float, required=True)
    rs = sub.add_parser("resume"); rs.add_argument("project_id")
    sub.add_parser("serve"); sub.add_parser("sync-voices"); sub.add_parser("publish-due"); sub.add_parser("collect-assets"); sub.add_parser("growth-daily")
    a = ap.parse_args(argv)
    if a.cmd == "serve":
        import uvicorn; uvicorn.run("factory.api:app", host="0.0.0.0", port=8000); return 0
    ctx = build()
    if a.cmd == "collect-assets":
        from .freeassets import Freesound, collect
        if not ctx.env.freesound_key: print("FREESOUND_API_KEY が未設定のためスキップ"); return 0
        print(json.dumps(collect(ctx, Freesound(ctx.env.freesound_key)))); return 0
    if a.cmd == "growth-daily":
        from . import growth
        print(json.dumps(growth.daily(ctx), ensure_ascii=False, default=str)); return 0
    if a.cmd == "publish-due":
        from . import publishing; print(json.dumps(publishing.publish_due(ctx)))
        print(json.dumps(runner.run(ctx, publishing.PUBLISH_KINDS, 30, 2400))); print("dispatched:", runner.dispatch_pending(ctx)); return 0
    if a.cmd == "sync-voices":
        from .voice import sync_speakers; print(f"speakers: {sync_speakers(ctx.db, ctx.voicevox)}"); return 0
    if a.cmd == "run":
        if "voice" in a.kinds.split(","):
            try:
                from .voice import sync_speakers; sync_speakers(ctx.db, ctx.voicevox)
            except Exception as e: print("speaker sync skipped:", type(e).__name__)
        res = runner.run(ctx, a.kinds.split(","), a.max_jobs, a.max_seconds); print(json.dumps(res))
        if not a.no_dispatch: print("dispatched:", runner.dispatch_pending(ctx))
    elif a.cmd == "plan-daily": print(f"planned {len(stages.plan_daily(ctx.db))} jobs")
    elif a.cmd == "init-drive": ctx.drive.init_tree([stages.genre_dir(ctx.db, g) for g in ctx.db.q("select * from genres where archived_at is null order by created_at")]); print("drive tree ready")
    elif a.cmd == "report":
        import datetime as dt; ctx.db.enqueue("report", None, {}, idem=f"report:{dt.date.today()}"); print(json.dumps(runner.run(ctx, ["report"], 1)))
    elif a.cmd == "budget": print(json.dumps(budget.status(ctx.db), ensure_ascii=False, indent=2))
    elif a.cmd == "reconcile": print(json.dumps(budget.reconcile(ctx.db, a.billed)))
    elif a.cmd == "resume": print(stages.resume_project(ctx.db, a.project_id))
    return 0

if __name__ == "__main__": sys.exit(main())
