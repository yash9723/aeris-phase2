"""Shared test setup: throwaway DB, fixed test secrets, no MediaMTX, fresh rate limiter per test.

Every value here is a test-only fixture (fictional users, no real secret)."""
import os
import sys
import tempfile

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="aeris-test-")
os.environ.update({
    "AERIS_DB": os.path.join(_TMP, "test.db"),
    "SECRET_KEY": "test-only-secret-key-0123456789abcdef-0123456789",
    "WORKER_TOKEN": "test-worker-token",
    "DEMO_PASSWORD": "test-demo-pass-123",
    "AERIS_NO_MEDIAMTX": "1",             # never download/start a media server in tests
    # blank, so a developer's real .env can't overwrite the test users via ensure_env_accounts
    **{f"{p}_{k}": "" for p in ("ADMIN", "VIEWER") for k in ("PASSWORD", "PASSWORD_HASH")},
})

DEMO_PASSWORD = os.environ["DEMO_PASSWORD"]
LEGACY = {"admin": ("review_admin_password_2026", "admin"),     # Phase-1 tests' users
          "viewer": ("review_viewer_password_2026", "operator")}


def _seed():
    from src import ops_api
    for name, (pw, role) in LEGACY.items():
        if not any(u["username"] == name for u in ops_api.OPS.users.list()):
            ops_api.OPS.users.create(name, pw, role, name.title())
    if not any(u["username"] == "viewer_ro" for u in ops_api.OPS.users.list()):   # the read-only "viewer" role
        ops_api.OPS.users.create("viewer_ro", DEMO_PASSWORD, "viewer", "Viewer (read-only)")


@pytest.fixture(autouse=True)
def _fresh_limits():
    """Rate limits are per process; reset them so one test's logins don't 429 the next."""
    try:
        import lite_server
    except Exception:          # pure unit tests that never import the server
        yield
        return
    _seed()
    from src.drone_analytics import drone_flight_analytics_store   # keep test flights out of tracked config/
    drone_flight_analytics_store.data_file = os.path.join(_TMP, "drone_flight_analytics.json")
    lite_server.rate_limiter.hits.clear()
    yield
    lite_server.rate_limiter.hits.clear()


@pytest.fixture
def login():
    """login(role_or_username) -> TestClient with a session cookie."""
    from fastapi.testclient import TestClient
    import lite_server
    users = {"operator": "operator1", "supervisor": "supervisor1", "field_staff": "field1", "admin": "admin1", "viewer": "viewer_ro"}

    def _login(who):
        c = TestClient(lite_server.app)
        name = users.get(who, who)
        pw = LEGACY[name][0] if name in LEGACY else DEMO_PASSWORD
        r = c.post("/login", json={"username": name, "password": pw})
        assert r.status_code == 200, r.text
        return c
    return _login


# ---- evidence: every @pytest.mark.req test's outcome -> evidence/test_results.json (scripts/build_proof.py)
_REQ_RESULTS = {}


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    rep = (yield).get_result()
    ids = [m.args[0] for m in item.iter_markers("req")]
    if ids and (rep.when == "call" or rep.failed or rep.skipped):
        prev = _REQ_RESULTS.get(item.nodeid, {}).get("outcome")
        if prev != "failed":
            _REQ_RESULTS[item.nodeid] = {"req": ids, "outcome": rep.outcome, "seconds": round(rep.duration, 3)}


def pytest_sessionfinish(session):
    full = not session.config.option.keyword and {a.rstrip("/\\") for a in session.config.args} <= {"tests"}
    if _REQ_RESULTS and full:          # a partial run (-k, single file) must not overwrite the evidence
        import json
        import platform, time
        stats = session.config.pluginmanager.get_plugin("terminalreporter").stats
        n = {k: len([r for r in stats.get(k, []) if getattr(r, "when", "call") in ("call", "setup")]) for k in ("passed", "skipped")}
        with open(os.path.join(ROOT, "evidence", "test_results.json"), "w", encoding="utf-8") as fh:
            json.dump({"tests": _REQ_RESULTS, "collected": session.testscollected, "failed": session.testsfailed,
                       "passed": n["passed"], "skipped": n["skipped"], "finished_at": time.strftime("%Y-%m-%d %H:%M"),
                       "python": platform.python_version(), "os": f"{platform.system()} {platform.release()}"}, fh, indent=1)
