"""R4: four roles, bcrypt, signed sessions, validation, 429, no leaks, append-only audit."""
import asyncio
import os
import sqlite3
import subprocess

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

import lite_server
from src import ops_api
from src.audit import AuditLog
from tests.conftest import DEMO_PASSWORD

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
anon = TestClient(lite_server.app)


@pytest.mark.req("R4.1")
@pytest.mark.parametrize("user,role,home", [("operator1", "operator", "/"), ("supervisor1", "supervisor", "/"),
                                            ("field1", "field_staff", "/field"), ("admin1", "admin", "/admin")])
def test_each_role_logs_in_to_its_home(user, role, home):
    c = TestClient(lite_server.app)
    r = c.post("/login", json={"username": user, "password": DEMO_PASSWORD})
    assert r.status_code == 200 and r.json()["role"] == role and r.json()["redirect"] == home
    assert c.get("/api/auth/check").json()["role"] == role


@pytest.mark.req("R4.1")
def test_redirect_param_cannot_escalate():
    c = TestClient(lite_server.app)
    r = c.post("/login", json={"username": "field1", "password": DEMO_PASSWORD, "redirect": "/admin"})
    assert r.json()["redirect"] == "/field"
    r = c.post("/login", json={"username": "operator1", "password": DEMO_PASSWORD, "redirect": "https://evil.example/x"})
    assert r.json()["redirect"] == "/"


@pytest.mark.req("R4.1")
def test_unauthenticated_html_goes_to_login_api_gets_401():
    r = anon.get("/", headers={"accept": "text/html"}, follow_redirects=False)
    assert r.status_code in (303, 307) and "/login" in r.headers["location"]
    assert anon.get("/api/alerts").status_code == 401


@pytest.mark.req("R4.3")
def test_passwords_are_bcrypt_never_plain():
    rows = ops_api.OPS.users.db.execute("SELECT username, pw_hash FROM users").fetchall()
    assert rows
    rows = [(n, h.decode() if isinstance(h, bytes) else h) for n, h in rows]
    for name, h in rows:
        assert h.startswith("$2b$12$"), name          # bcrypt, cost 12, per-user salt
        assert DEMO_PASSWORD not in h
    hashes = [h for _, h in rows]
    assert len(set(hashes)) == len(hashes)          # same password, different salts


@pytest.mark.req("R4.3")
def test_tampered_or_forged_session_is_rejected(login):
    c = login("operator")
    tok = c.cookies.get(ops_api.SESSION_COOKIE_NAME)
    user, role, exp, sig = tok.split(":")
    for forged in (f"{user}:admin:{exp}:{sig}", f"{user}:{role}:{int(exp) + 9999}:{sig}", tok[:-2] + "00"):
        x = TestClient(lite_server.app)
        x.cookies.set(ops_api.SESSION_COOKIE_NAME, forged)
        assert x.get("/api/alerts").status_code == 401


@pytest.mark.req("R4.4")
def test_failed_login_is_audited_without_the_password():
    r = anon.post("/login", json={"username": "operator1", "password": "wrong-guess-1"})
    assert r.status_code == 401 and r.json()["detail"] == "Invalid username or password."
    last = ops_api.OPS.audit.list(5, action="login.failed")[0]
    assert last["username"] == "operator1" and "wrong-guess-1" not in str(last)


@pytest.mark.req("R4.2")
def test_login_brute_force_gets_429_with_retry_after(monkeypatch):
    # frozen clock: 6 bcrypt checks take ~2 s and could otherwise straddle a minute window
    monkeypatch.setattr(lite_server.rate_limiter, "clock", lambda: 1_000_020.0)
    c = TestClient(lite_server.app)
    codes = [c.post("/login", json={"username": "admin1", "password": f"nope{i}"}).status_code for i in range(6)]
    assert codes[:5] == [401] * 5 and codes[5] == 429
    assert int(c.post("/login", json={"username": "a", "password": "b"}).headers["retry-after"]) > 0


@pytest.mark.req("R4.2")
def test_api_flood_gets_429(login):
    c = login("operator")
    codes = [c.get("/api/zones").status_code for _ in range(250)]
    assert codes[0] == 200 and 429 in codes


@pytest.mark.req("R4.2")
@pytest.mark.parametrize("path,body", [
    ("/api/alerts/x1/ack", {"note": "   "}),
    ("/api/alerts/x1/ack", {"note": "x" * 501}),
    ("/api/alerts/x1/ack", {}),
    ("/api/alerts/x1/dispatch", {"assignee": "field1", "text": "y" * 301}),
    ("/api/alerts/x1/dispatch", {"assignee": "Robert'); DROP TABLE users;--", "text": "go"}),
])
def test_bad_input_is_422_not_500(login, path, body):
    r = login("supervisor").post(path, json=body)
    assert r.status_code == 422, r.text
    assert "Traceback" not in r.text


@pytest.mark.req("R4.2")
def test_user_create_validates(login):
    c = login("admin")
    assert c.post("/api/users", json={"username": "ab", "password": "longenough1", "role": "operator"}).status_code == 422
    assert c.post("/api/users", json={"username": "newop", "password": "short", "role": "operator"}).status_code == 422
    assert c.post("/api/users", json={"username": "newop", "password": "longenough1", "role": "root"}).status_code == 422
    r = c.post("/api/users", json={"username": "newop2", "password": "longenough1", "role": "operator"})
    assert r.status_code == 200 and "password" not in r.text


@pytest.mark.req("R4.3")
def test_no_secret_or_hash_leaks_in_responses(login):
    c = login("admin")
    for path in ("/api/users", "/api/auth/check", "/api/audit", "/api/proof"):
        body = c.get(path).text
        assert "pw_hash" not in body and "$2b$" not in body and os.environ["SECRET_KEY"] not in body, path


@pytest.mark.req("R4.3")
def test_unhandled_errors_are_generic():
    handler = lite_server.app.exception_handlers[Exception]
    req = Request({"type": "http", "method": "GET", "path": "/x", "headers": [], "query_string": b""})
    r = asyncio.run(handler(req, RuntimeError("db password=hunter2 at C:/secret")))
    assert r.status_code == 500 and b"hunter2" not in r.body and b"secret" not in r.body


@pytest.mark.req("R4.3")
def test_env_file_is_ignored_and_no_secret_is_committed():
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    assert ".env" not in tracked and ".env.example" in tracked
    env = os.path.join(ROOT, ".env")
    if not os.path.exists(env):
        return
    secrets = [l.split("=", 1)[1].strip() for l in open(env, encoding="utf-8")
               if "=" in l and l.split("=", 1)[0].strip() in ("SECRET_KEY", "DEMO_PASSWORD", "WORKER_TOKEN")]
    secrets = [s for s in secrets if len(s) >= 8]
    if not secrets:
        return
    args = ["git", "grep", "-l", "-F"] + [x for s in secrets for x in ("-e", s)]
    hit = subprocess.run(args, cwd=ROOT, capture_output=True, text=True).stdout.strip()
    assert hit == "", f"a live secret from .env is committed in: {hit}"


@pytest.mark.req("R4.4")
def test_audit_log_is_append_only(tmp_path):
    log = AuditLog(str(tmp_path / "a.db"))
    log.record({"username": "u", "role": "admin"}, "x", "t", {"password": "p", "ok": 1}, "1.2.3.4")
    assert "password" not in log.list()[0]["detail"]
    for sql in ("UPDATE audit SET action='y'", "DELETE FROM audit"):
        with pytest.raises(sqlite3.DatabaseError):
            log.db.execute(sql)


@pytest.mark.req("R4.4")
def test_admin_sees_audit_others_do_not(login):
    assert login("admin").get("/api/audit").status_code == 200
    for role in ("operator", "supervisor", "field_staff"):
        assert login(role).get("/api/audit").status_code == 403
    denied = ops_api.OPS.audit.list(50, action="access.denied")
    assert any(d["target"] == "GET /api/audit" and d["role"] == "field_staff" for d in denied)


@pytest.mark.req("R4.3")
def test_init_env_generates_fresh_secrets_and_never_overwrites(tmp_path):
    from scripts.init_env import init_env
    (tmp_path / ".env.example").write_text(open(os.path.join(ROOT, ".env.example"), encoding="utf-8").read(), encoding="utf-8")
    pw = init_env(str(tmp_path))
    env = dict(l.split("=", 1) for l in (tmp_path / ".env").read_text(encoding="utf-8").splitlines() if "=" in l and not l.startswith("#"))
    assert env["DEMO_PASSWORD"] == pw and len(pw) >= 12
    assert len(env["SECRET_KEY"]) >= 32 and len(env["WORKER_TOKEN"]) >= 32 and env["SECRET_KEY"] != env["WORKER_TOKEN"]
    assert init_env(str(tmp_path)) is None                                       # second run leaves .env alone


def test_env_logins_like_cctv_monitor(tmp_path):
    """ADMIN_*/VIEWER_* variables give the same two logins as CCTV_MONITOR; the viewer is read-only."""
    import hashlib
    from src.auth import UserStore, decide
    st = UserStore(str(tmp_path / "u.db"), "k" * 40)
    made = st.ensure_env_accounts({"ADMIN_USERNAME": "boss", "ADMIN_PASSWORD": "admin-pass-123",
                                   "VIEWER_PASSWORD_HASH": hashlib.sha256(b"view-pass").hexdigest()})
    assert made == ["boss", "viewer"]
    assert st.verify("boss", "admin-pass-123")["role"] == "admin" and st.verify("boss", "nope") is None
    v = st.verify("viewer", "view-pass")
    assert v["role"] == "viewer" and st.verify("viewer", "wrong") is None
    for method, path, want in [("GET", "/", "allow"), ("GET", "/cameras", "allow"), ("GET", "/hls/x/index.m3u8", "allow"),
                               ("GET", "/admin", "forbid"), ("GET", "/api/alerts", "forbid"),
                               ("POST", "/api/alerts/x/ack", "forbid"), ("GET", "/api/audit", "forbid")]:
        assert decide(method, path, v) == want, (method, path)
    assert UserStore(str(tmp_path / "e.db"), "k" * 40).ensure_env_accounts({}) == []     # no password set, no account
