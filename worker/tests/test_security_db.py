"""RLS/権限のDBレベル検証（Supabaseの authenticated ロール相当）。"""
import psycopg, pytest

def _as(dsn_repo, uid):
    c = psycopg.connect(dsn_repo.conn.info.dsn, autocommit=True)
    c.execute("set role authenticated"); c.execute("select set_config('request.jwt.claim.sub', %s, false)", [uid or ""]); return c

def _user(db, role):
    uid = db.one("insert into auth.users(email) values (%s) returning id", [f"{role}@x"])["id"]
    db.q("update users set role=%s where id=%s", [role, uid]); return str(uid)

def test_first_signup_is_admin_then_viewer(db):
    a = db.one("insert into auth.users(email) values ('a@x') returning id")["id"]; b = db.one("insert into auth.users(email) values ('b@x') returning id")["id"]
    assert db.one("select role from users where id=%s", [a])["role"] == "admin" and db.one("select role from users where id=%s", [b])["role"] == "viewer"

def test_rls_admin_only(db):
    admin = db.one("insert into auth.users(email) values ('a@x') returning id")["id"]; viewer = db.one("insert into auth.users(email) values ('v@x') returning id")["id"]
    with _as(db, str(admin)) as c: assert c.execute("select count(*) from genres").fetchone()[0] == 2
    with _as(db, str(viewer)) as c: assert c.execute("select count(*) from genres").fetchone()[0] == 0
    with _as(db, "") as c: assert c.execute("select count(*) from video_projects").fetchone()[0] == 0
    with _as(db, str(viewer)) as c:
        with pytest.raises(psycopg.errors.InsufficientPrivilege): c.execute("insert into genres(slug,name) values ('x','x')")

def test_oauth_tokens_not_readable_even_by_admin(db):
    admin = db.one("insert into auth.users(email) values ('a@x') returning id")["id"]
    db.insert("channels", {"platform": "youtube", "display_name": "c", "token_enc": "SECRET-BLOB"})
    with _as(db, str(admin)) as c:
        assert c.execute("select display_name from channels").fetchone()[0] == "c"
        assert c.execute("select growth_note, promo_text, playlists, handle, profile_url from channels").fetchone() is not None      # 後から追加した列は読める
        with pytest.raises(psycopg.errors.InsufficientPrivilege): c.execute("select token_enc from channels")
    with _as(db, str(admin)) as c:
        with pytest.raises(psycopg.errors.InsufficientPrivilege): c.execute("select * from channels")
