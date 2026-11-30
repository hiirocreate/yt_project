"""Gemini Omni 1.2 Flash (gemini-omni-1.2-flash) による動画生成/編集。Interactions API のみ使用（Veo/predictLongRunningは使用禁止）。
仕様確認元: https://aistudio.google.com/docs/omni (2026-11-30確認)。未検証項目は docs/10_検証状況.md に記載。"""
from __future__ import annotations
import base64, time, re
from pathlib import Path
from . import budget
from .db import Repo
from .errors import PermanentError, RateLimited, BudgetExceeded
from .http import Http

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/interactions"
FILES = "https://generativelanguage.googleapis.com/v1beta/files"
FORBIDDEN_MODELS = re.compile(r"veo", re.I)   # Veo 3.1 は 2026-10-22 に提供終了

class Omni:
    def __init__(self, key: str, db: Repo, http: Http | None = None, sleep=time.sleep):
        self.key, self.db, self.http, self.sleep = key, db, http or Http(), sleep

    def _cfg(self) -> dict:
        c = self.db.setting("ai_video")
        if FORBIDDEN_MODELS.search(c["model"]): raise PermanentError("Veoモデルは提供終了のため使用できません。gemini-omni-1.2-flash を設定してください")
        return c

    def generate(self, prompt: str, seconds: float, *, project_id: str | None, dest: Path, kind: str = "generate",
                 resolution: str | None = None, previous_interaction_id: str | None = None, allow_reserve: bool = False) -> dict:
        """kind: generate(新規) / draft(低解像度ドラフト) / regenerate(再生成) / edit(既存動画の会話編集)。再生成と編集は区別して記録。"""
        if not self.key: raise PermanentError("GEMINI_PAID_API_KEY が未設定です（Omniは有料枠のみ）")
        c = self._cfg()
        res = resolution or (c["draft_resolution"] if kind == "draft" else c["resolution"])
        cat = budget.KIND_CATEGORY[kind]
        sec = max(int(c["min_sec"]), min(int(c["max_sec"]), int(round(seconds))))
        affordable = budget.affordable_seconds(self.db, c, sec, res, cat)          # 残額に応じて自動調整
        if affordable <= 0: raise BudgetExceeded({"wanted_sec": sec, "resolution": res, **budget.status(self.db)})
        sec = int(affordable)
        cost = budget.video_cost(c, sec, res)
        month, used_cat = budget.reserve(self.db, cost, cat, allow_reserve_fund=allow_reserve)   # 予算超過の可能性があればAPI呼び出し前に停止
        body: dict = {"model": c["model"], "input": prompt, "store": True,
                      "response_format": {"type": "video", "aspect_ratio": "9:16", "resolution": res, "duration": f"{sec}s", "delivery": "uri"}}
        if previous_interaction_id: body["previous_interaction_id"] = previous_interaction_id
        try:
            r = self.http.json("POST", ENDPOINT, headers={"x-goog-api-key": self.key}, json=body, timeout=600, retries=1, service="omni")
            data, uri = self._video_part(r)
            dest.parent.mkdir(parents=True, exist_ok=True)
            if data: dest.write_bytes(base64.b64decode(data))
            else: self._download(uri, dest)
        except Exception:
            budget.release(self.db, month, used_cat, cost); raise
        tin, tout, measured = self._tokens(r)
        if measured: actual = budget.actual_cost_from_tokens(c, tin, tout)
        else: actual = cost; tout = int(sec * c["tokens_per_sec"][res])      # 使用量が応答に無い場合は基準料金で計上（請求照合で補正）
        budget.commit(self.db, month, used_cat, cost, actual)
        budget.log_usage(self.db, project_id=project_id, provider="google", model=c["model"], kind=kind, units=sec, unit_label="sec", unit_cost=c["rate_per_sec"][res],
                         cost_usd=actual, estimated_usd=cost, billed=True, tokens_in=tin, tokens_out=tout, resolution=res, category=used_cat, interaction_id=r.get("id"))
        return {"path": dest, "seconds": sec, "resolution": res, "cost": actual, "interaction_id": r.get("id"), "category": used_cat, "usage_measured": measured}

    def edit(self, previous_interaction_id: str, instruction: str, **kw) -> dict:
        """既存動画の会話形式編集（再生成より安価な場合に優先）。「Keep everything else the same」を付与。"""
        if "keep everything else" not in instruction.lower(): instruction += " Keep everything else the same."
        return self.generate(instruction, kw.pop("seconds", 8), kind="edit", previous_interaction_id=previous_interaction_id, **kw)

    @staticmethod
    def _video_part(r: dict) -> tuple[str | None, str | None]:
        for step in r.get("steps", []):
            if step.get("type") != "model_output": continue
            for c in step.get("content", []):
                if c.get("type") == "video": return c.get("data"), c.get("uri")
        raise RateLimited("Omni応答に動画がありません（安全フィルタ等の可能性）: " + str(r.get("status")))

    @staticmethod
    def _tokens(r: dict) -> tuple[int, int, bool]:
        u = r.get("usage") or r.get("usage_metadata") or {}
        tin = u.get("input_tokens") or u.get("total_input_tokens") or u.get("prompt_token_count") or 0
        tout = u.get("output_tokens") or u.get("total_output_tokens") or u.get("candidates_token_count") or 0
        return int(tin), int(tout), bool(tout)

    def _download(self, uri: str, dest: Path):
        m = re.search(r"/files/([^:/?]+)", uri or "")
        if not m: raise RateLimited("Omni動画URIが不正です")
        for _ in range(60):                                   # ACTIVE になるまで待つ
            st = self.http.json("GET", f"{FILES}/{m.group(1)}", headers={"x-goog-api-key": self.key}, service="omni").get("state")
            if st == "ACTIVE": break
            if st == "FAILED": raise RateLimited("Omni動画の処理に失敗しました")
            self.sleep(5)
        else: raise RateLimited("Omni動画の処理がタイムアウトしました")
        dest.write_bytes(self.http.request("GET", uri, headers={"x-goog-api-key": self.key}, timeout=300, service="omni").content)
