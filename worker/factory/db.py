"""PostgreSQL(Supabase)アクセス。SQLはすべてパラメータ化。テーブル/カラム名は識別子として検証。"""
from __future__ import annotations
import re, uuid, datetime as dt
from contextlib import contextmanager
from typing import Any, Iterable
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from .config import DEFAULT_SETTINGS

_IDENT = re.compile(r"^[a-z_][a-z0-9_]*$")
def _id(s: str) -> str:
    if not _IDENT.match(s): raise ValueError(f"bad identifier: {s}")
    return s

_JSONB: dict[str, set[str]] = {}

class Repo:
    def __init__(self, dsn: str, autocommit: bool = True):
        self.conn = psycopg.connect(dsn, row_factory=dict_row, autocommit=autocommit)

    def close(self): self.conn.close()

    def _jcols(self, table: str) -> set[str]:
        """jsonb列を調べてキャッシュ（list/dictを正しいJSONとして渡すため。text[]列のlistとは区別する）。"""
        if table not in _JSONB:
            _JSONB[table] = {r["column_name"] for r in self.q("select column_name from information_schema.columns where table_schema='public' and table_name=%s and data_type='jsonb'", [table])}
        return _JSONB[table]

    def _val(self, table: str, col: str, v: Any) -> Any:
        return Jsonb(v) if col in self._jcols(table) and v is not None else v

    def q(self, sql: str, params: Iterable | dict = ()) -> list[dict]:
        with self.conn.cursor() as cur:
            cur.execute(sql, params)  # type: ignore[arg-type]
            return cur.fetchall() if cur.description else []

    def one(self, sql: str, params: Iterable | dict = ()) -> dict | None:
        r = self.q(sql, params); return r[0] if r else None

    # ---- generic CRUD ----
    def insert(self, table: str, data: dict) -> dict:
        cols = [_id(c) for c in data]
        sql = f"insert into {_id(table)} ({','.join(cols)}) values ({','.join(['%s'] * len(cols))}) returning *"
        return self.q(sql, [self._val(table, c, data[c]) for c in cols])[0]

    def get(self, table: str, id_: str) -> dict | None:
        return self.one(f"select * from {_id(table)} where id = %s", [id_])

    def where(self, table: str, **eq) -> list[dict]:
        if not eq: return self.q(f"select * from {_id(table)} order by created_at")
        cl = " and ".join(f"{_id(k)} = %s" for k in eq)
        return self.q(f"select * from {_id(table)} where {cl} order by created_at", list(eq.values()))

    def update(self, table: str, id_: str, patch: dict) -> dict:
        if not patch: return self.get(table, id_)  # type: ignore[return-value]
        sets = ",".join(f"{_id(k)} = %s" for k in patch)
        r = self.q(f"update {_id(table)} set {sets} where id = %s returning *", [self._val(table, k, v) for k, v in patch.items()] + [id_])
        if not r: raise KeyError(f"{table}/{id_}")
        return r[0]

    def upsert(self, table: str, data: dict, conflict: str) -> dict:
        cols = [_id(c) for c in data]; upd = ",".join(f"{c}=excluded.{c}" for c in cols if c != conflict)
        sql = f"insert into {_id(table)} ({','.join(cols)}) values ({','.join(['%s']*len(cols))}) on conflict ({_id(conflict)}) do update set {upd} returning *"
        return self.q(sql, [self._val(table, c, data[c]) for c in cols])[0]

    # ---- settings ----
    def setting(self, key: str) -> dict:
        r = self.one("select value from system_settings where key=%s", [key])
        base = dict(DEFAULT_SETTINGS.get(key, {})); base.update(r["value"] if r else {}); return base

    def set_setting(self, key: str, value: dict):
        self.q("insert into system_settings(key,value) values(%s,%s) on conflict(key) do update set value=excluded.value", [key, Jsonb(value)])

    # ---- jobs ----
    def enqueue(self, kind: str, project_id: str | None, payload: dict | None = None, idem: str | None = None,
                run_after: dt.datetime | None = None, max_attempts: int = 3) -> dict | None:
        """冪等キーが同じ未完了/成功ジョブがあれば新規作成しない（二重実行防止）。"""
        idem = idem or f"{kind}:{project_id}:{uuid.uuid4()}"
        r = self.q("""insert into video_jobs(kind, project_id, payload, idempotency_key, run_after, max_attempts)
                      values (%s,%s,%s,%s,coalesce(%s, now()),%s) on conflict (idempotency_key) do nothing returning *""",
                   [kind, project_id, Jsonb(payload or {}), idem, run_after, max_attempts])
        return r[0] if r else self.one("select * from video_jobs where idempotency_key=%s", [idem])

    def claim(self, kinds: list[str], worker: str, stale_min: int = 200) -> dict | None:
        """FOR UPDATE SKIP LOCKED で1件だけ確保。放置された RUNNING は RETRYING に戻す(長いジョブ=最大3時間を誤って取り直さないよう200分)。"""
        self.q("update video_jobs set status='RETRYING', locked_by=null where status='RUNNING' and locked_at < now() - make_interval(mins => %s)", [stale_min])
        return self.one("""update video_jobs set status='RUNNING', locked_by=%s, locked_at=now(), attempts=attempts+1
            where id = (select id from video_jobs where status in ('PENDING','RETRYING') and kind = any(%s) and run_after <= now()
                        order by run_after, created_at for update skip locked limit 1) returning *""", [worker, kinds])

    def finish_job(self, id_: str, result: dict | None = None):
        self.q("update video_jobs set status='SUCCESS', result=%s, error=null, locked_by=null where id=%s", [Jsonb(result or {}), id_])

    def fail_job(self, job: dict, err: str, retryable: bool, backoff_min: int = 5):
        if retryable and job["attempts"] < job["max_attempts"]:
            self.q("update video_jobs set status='RETRYING', error=%s, run_after=now()+make_interval(mins => %s), locked_by=null where id=%s", [err[:2000], backoff_min * job["attempts"], job["id"]])
        else:
            self.q("update video_jobs set status='FAILED', error=%s, locked_by=null where id=%s", [err[:2000], job["id"]])

    def defer_job(self, job: dict, reason: str, until):
        """待てば直る失敗(AIの枠切れなど): 再試行回数に数えずに、指定時刻まで待つ。"""
        self.q("update video_jobs set status='RETRYING', error=%s, run_after=%s, attempts=greatest(attempts-1,0), locked_by=null where id=%s", [reason[:2000], until, job["id"]])

    def hold_job(self, job: dict, reason: str):
        self.q("update video_jobs set status='HOLD', error=%s, locked_by=null where id=%s", [reason[:2000], job["id"]])

    def log_error(self, source: str, message: str, project_id=None, job_id=None, detail: dict | None = None):
        self.insert("error_logs", {"source": source, "message": message[:2000], "project_id": project_id, "job_id": job_id, "detail": detail or {}})

def connect(dsn: str) -> Repo:
    return Repo(dsn)
