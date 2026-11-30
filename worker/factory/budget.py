"""AI予算管理（月額上限$20をシステム側で強制）。
カテゴリ: base=基本生成 / regen=再生成・編集 / reserve=入力・テキスト処理・予備。
流れ: 費用計算 → 予約(原子的UPDATE) → API → 実績(使用トークン)で確定 → 請求書との照合。
推定値だけでは管理しない: 応答のトークン数から実費を算出し、さらに管理画面で入力した請求額との差分(billing_adjustment_usd)を月間総額に加算する。"""
from __future__ import annotations
from .config import month_key
from .db import Repo
from .errors import BudgetExceeded

CATEGORIES = ("base", "regen", "reserve")
KIND_CATEGORY = {"generate": "base", "draft": "base", "regenerate": "regen", "edit": "regen", "text": "reserve", "input": "reserve", "grounding": "reserve"}

def ensure_month(db: Repo, month: str | None = None) -> str:
    m = month or month_key(); cfg = db.setting("ai_budget")
    for c in CATEGORIES:
        db.q("insert into ai_budget(month,category,limit_usd) values(%s,%s,%s) on conflict (month, category) do nothing", [m, c, cfg.get(c, 0)])
    return m

def video_cost(ai: dict, seconds: float, resolution: str | None = None) -> float:
    """基準料金: 720p=$0.07/秒（8秒=$0.56）。"""
    return round(float(ai["rate_per_sec"][resolution or ai["resolution"]]) * float(seconds), 4)

def actual_cost_from_tokens(ai: dict, tokens_in: int, tokens_out: int) -> float:
    return round(tokens_in * float(ai["input_usd_per_mtok"]) / 1e6 + tokens_out * float(ai["output_usd_per_mtok"]) / 1e6, 4)

def status(db: Repo, month: str | None = None) -> dict:
    m = ensure_month(db, month); cfg = db.setting("ai_budget")
    rows = {r["category"]: r for r in db.q("select * from ai_budget where month=%s", [m])}
    adj = float(cfg.get("billing_adjustment_usd", 0) or 0)
    spent = sum(float(r["spent_usd"]) for r in rows.values()) + adj
    reserved = sum(float(r["reserved_usd"]) for r in rows.values()); limit = float(cfg.get("total", 20))
    return {"month": m, "limit": limit, "spent": round(spent, 4), "reserved": round(reserved, 4), "remaining": round(limit - spent - reserved, 4), "billing_adjustment": adj,
            "categories": {c: {"limit": float(r["limit_usd"]), "spent": float(r["spent_usd"]), "reserved": float(r["reserved_usd"])} for c, r in rows.items()}}

def affordable_seconds(db: Repo, ai: dict, wanted: float, resolution: str | None = None, category: str = "base") -> float:
    """予算残額に応じて生成秒数を自動調整（最小 min_sec 未満なら 0 = 生成しない）。"""
    s = status(db); cat = s["categories"][category]
    room = min(s["remaining"], cat["limit"] - cat["spent"] - cat["reserved"])
    rate = float(ai["rate_per_sec"][resolution or ai["resolution"]]); sec = min(float(wanted), int(room / rate) if rate else 0)
    return float(sec) if sec >= float(ai.get("min_sec", 3)) else 0.0

def reserve(db: Repo, cost: float, category: str = "base", allow_reserve_fund: bool = False) -> tuple[str, str]:
    """カテゴリ上限と月間総額(請求照合の調整額を含む)の両方を満たす時だけ予約。不足なら BudgetExceeded（APIは呼ばない）。"""
    m = ensure_month(db); cfg = db.setting("ai_budget"); total = float(cfg.get("total", 20)); adj = float(cfg.get("billing_adjustment_usd", 0) or 0)
    for cat in [category] + (["reserve"] if allow_reserve_fund and category != "reserve" else []):
        r = db.one("""update ai_budget set reserved_usd = reserved_usd + %(c)s
                      where month=%(m)s and category=%(cat)s and spent_usd + reserved_usd + %(c)s <= limit_usd
                        and (select coalesce(sum(spent_usd+reserved_usd),0) from ai_budget where month=%(m)s) + %(adj)s + %(c)s <= %(t)s returning category""",
                   {"c": cost, "m": m, "cat": cat, "t": total, "adj": adj})
        if r: return m, cat
    raise BudgetExceeded({"requested": cost, "category": category, **status(db, m)})

def commit(db: Repo, month: str, category: str, reserved: float, actual: float):
    db.q("update ai_budget set reserved_usd = greatest(reserved_usd - %s, 0), spent_usd = spent_usd + %s where month=%s and category=%s", [reserved, actual, month, category])

def release(db: Repo, month: str, category: str, reserved: float):
    db.q("update ai_budget set reserved_usd = greatest(reserved_usd - %s, 0) where month=%s and category=%s", [reserved, month, category])

def log_usage(db: Repo, **kw):
    from .config import month_key as mk
    kw.setdefault("month", mk()); return db.insert("ai_usage_logs", kw)

def reconcile(db: Repo, billed_usd: float, month: str | None = None) -> dict:
    """Google Cloud請求額(円換算でなくUSD)を入力すると、システム記録との差を調整額として保存し、以後の予算判定に反映する。"""
    m = ensure_month(db, month); cfg = db.setting("ai_budget")
    recorded = sum(float(r["spent_usd"]) for r in db.q("select spent_usd from ai_budget where month=%s", [m]))
    cfg["billing_adjustment_usd"] = round(max(billed_usd - recorded, 0.0), 4); db.set_setting("ai_budget", cfg)
    db.q("update ai_usage_logs set reconciled=true where month=%s", [m])
    return {"recorded": round(recorded, 4), "billed": billed_usd, "adjustment": cfg["billing_adjustment_usd"]}
