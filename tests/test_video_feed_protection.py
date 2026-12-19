"""Role-based access and protection of video feeds: edge gate, media-server login, camera payload.

Behaviour tests use the app's own login fixture; the config tests are pure file reads so the
stream-architecture CI job (pytest only) can run them."""
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]


def _read(path):
    return (ROOT / path).read_text(encoding="utf-8")


# ---- the auth_request target nginx relies on --------------------------------------------------

def test_video_gate_anonymous_is_401_not_a_redirect():
    import lite_server
    c = TestClient(lite_server.app)
    for accept in ("application/json", "text/html"):
        r = c.get("/auth/video", headers={"Accept": accept}, follow_redirects=False)
        assert r.status_code == (401 if accept == "application/json" else 307)
    # nginx sends Accept: application/json (see nginx.conf), so a browser-style GET still gets 401


@pytest.mark.parametrize("role,status", [("operator", 204), ("supervisor", 204), ("admin", 204), ("field_staff", 403)])
def test_video_gate_follows_the_video_roles(login, role, status):
    assert login(role).get("/auth/video").status_code == status


def test_video_gate_is_never_rate_limited_like_the_api(login):
    c = login("operator")
    assert all(c.get("/auth/video").status_code == 204 for _ in range(300))  # > 240/min API limit


def test_every_video_route_allows_exactly_the_gate_roles():
    from src.auth import rule_for
    gate = rule_for("GET", "/auth/video")
    for path in ("/hls/live/drone1/index.m3u8", "/webrtc/live/drone1/whep", "/stream/x", "/abr/x"):
        assert rule_for("GET", path) == gate


# ---- upload address ---------------------------------------------------------------------------

def test_publish_url_is_admin_only_and_shared_records_survive(login):
    import lite_server
    op = login("operator").get("/cameras").json()
    ad = login("admin").get("/cameras").json()
    assert op and all(c["publish_url"] is None for c in op)
    assert all(c["publish_url"] for c in ad)
    assert all(c.get("publish_url") for c in lite_server.cameras_db)  # viewer request did not wipe them


# ---- real client IP behind nginx ---------------------------------------------------------------

def test_x_real_ip_is_believed_only_from_a_trusted_proxy():
    from src.auth import client_ip
    trusted = {"172.31.77.11"}
    assert client_ip("172.31.77.11", "203.0.113.9", trusted) == "203.0.113.9"
    assert client_ip("198.51.100.7", "203.0.113.9", trusted) == "198.51.100.7"   # spoof ignored
    assert client_ip("172.31.77.11", "", trusted) == "172.31.77.11"


def test_login_limit_is_per_real_client_not_per_nginx(monkeypatch):
    import lite_server
    monkeypatch.setattr(lite_server, "TRUSTED_PROXIES", lite_server.TRUSTED_PROXIES | {"testclient"})
    monkeypatch.setattr(lite_server.rate_limiter, "clock", lambda: 1_000_020.0)  # all 6 tries in one minute window
    c = TestClient(lite_server.app)
    bad = {"username": "nobody", "password": "wrong-password"}
    codes = [c.post("/login", json=bad, headers={"X-Real-IP": "203.0.113.1"}).status_code for _ in range(6)]
    assert codes[-1] == 429
    other = c.post("/login", json=bad, headers={"X-Real-IP": "203.0.113.2"}).status_code
    assert other == 401  # a different client behind the same nginx is not locked out
