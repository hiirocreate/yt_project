"""FastAPI: 管理用の軽量API（ヘルス/予算/Drive容量/保留解除）。Bearer(API_TOKEN)必須。ジョブ実行の本体はGitHub Actions。"""
from __future__ import annotations
import hmac, os
from fastapi import Depends, FastAPI, Header, HTTPException
from . import budget, stages

app = FastAPI(title="Short Video Factory API", docs_url=None, redoc_url=None)
_ctx = None

def ctx():
    global _ctx
    if _ctx is None:
        from .context import build; _ctx = build()
    return _ctx

def auth(authorization: str = Header("")):
    tok = os.environ.get("API_TOKEN", "")
    if not tok or not hmac.compare_digest(authorization.removeprefix("Bearer "), tok): raise HTTPException(401, "unauthorized")

@app.get("/health")
def health(): return {"ok": True}

@app.get("/budget", dependencies=[Depends(auth)])
def get_budget(): return budget.status(ctx().db)

@app.post("/budget/reconcile", dependencies=[Depends(auth)])
def reconcile(billed_usd: float): return budget.reconcile(ctx().db, billed_usd)

@app.get("/drive/quota", dependencies=[Depends(auth)])
def drive_quota(): return ctx().drive.quota()

@app.post("/projects/{pid}/resume", dependencies=[Depends(auth)])
def resume(pid: str):
    j = stages.resume_project(ctx().db, pid)
    if not j: raise HTTPException(409, "project is not on hold")
    return {"job": str(j["id"])}
