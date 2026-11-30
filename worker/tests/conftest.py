import os, pathlib, shutil, subprocess, sys, tempfile, uuid
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
PGBIN = "/usr/lib/postgresql/16/bin"
MIGRATIONS = sorted((pathlib.Path(__file__).resolve().parents[2] / "supabase" / "migrations").glob("*.sql"))
STUB = """
create schema if not exists auth;
create table if not exists auth.users (id uuid primary key default gen_random_uuid(), email text);
create or replace function auth.uid() returns uuid language sql stable as $$ select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid $$;
do $$ begin if not exists (select 1 from pg_roles where rolname='authenticated') then create role authenticated; end if; if not exists (select 1 from pg_roles where rolname='anon') then create role anon; end if; end $$;
alter default privileges in schema public grant all on tables to authenticated, anon;   -- Supabase既定の権限を再現
grant usage on schema public, auth to authenticated, anon;
"""

@pytest.fixture(scope="session")
def pg_dsn():
    if not os.path.exists(f"{PGBIN}/initdb"): pytest.skip("postgres not installed")
    d = tempfile.mkdtemp(prefix="pgtest_"); os.chmod(d, 0o777); data = f"{d}/data"; port = 54329
    run = (lambda c: subprocess.run(["su", "postgres", "-c", c], capture_output=True, text=True)) if os.geteuid() == 0 else (lambda c: subprocess.run(c, shell=True, capture_output=True, text=True))
    r = run(f"{PGBIN}/initdb -D {data} -A trust"); 
    if r.returncode: pytest.skip(f"initdb failed: {r.stderr[:200]}")
    r = run(f"{PGBIN}/pg_ctl -D {data} -o '-p {port} -k {d} -c listen_addresses=127.0.0.1' -l {d}/log -w start")
    if r.returncode: pytest.skip(f"pg start failed: {r.stderr[:200]}")
    yield f"host=127.0.0.1 port={port} user=postgres dbname=postgres"
    run(f"{PGBIN}/pg_ctl -D {data} -m immediate stop"); shutil.rmtree(d, ignore_errors=True)

@pytest.fixture()
def db(pg_dsn):
    """テストごとに新しいスキーマ(データベース)を作成してマイグレーションを適用。"""
    import psycopg
    from factory.db import Repo
    name = f"t_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(pg_dsn, autocommit=True) as c: c.execute(f'create database "{name}"')
    dsn = pg_dsn.replace("dbname=postgres", f"dbname={name}")
    with psycopg.connect(dsn, autocommit=True) as c:
        c.execute(STUB)
        for m in MIGRATIONS: c.execute(m.read_text())
    repo = Repo(dsn); yield repo; repo.close()
