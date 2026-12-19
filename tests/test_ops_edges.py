"""Edge and failure paths of the ops API: frames, error codes, resolve, re-notify loop, sockets, pages."""
import asyncio
import time

import pytest

from src import ops_api

from tests.test_ops_flow import WORKER, new_feed, post

JPEG = b"\xff\xd8" + b"\x00" * 64 + b"\xff\xd9"


def _alert(client, feed, density=4.6):
    post(feed, density)
    return next(a for a in client.get("/api/alerts?open=1").json() if a["camera_id"] == feed)


def test_frames_are_jpeg_only_and_served_to_staff(login):
    f = new_feed()
    assert WORKER.post(f"/api/vision/frame/{f}", content=b"GIF89a").status_code == 400
    assert WORKER.post(f"/api/vision/frame/{f}", content=b"\xff\xd8" + b"0" * 2_000_001).status_code == 400
    assert WORKER.post(f"/api/vision/frame/{f}", content=JPEG).json() == {"ok": True}
    op = login("operator")
    r = op.get(f"/api/feeds/{f}/frame.jpg")
    assert r.content == JPEG and r.headers["cache-control"] == "no-store"
    assert op.get("/api/feeds/nope/frame.jpg").status_code == 404
    assert op.get("/api/feeds/nope/mjpeg").status_code == 404


@pytest.mark.req("R3.1")
def test_ack_resolve_lifecycle_and_error_codes(login):
    sup = login("supervisor")
    a = _alert(sup, new_feed())
    assert sup.post("/api/alerts/missing/ack", json={"note": "x"}).status_code == 404
    assert sup.post(f"/api/alerts/{a['id']}/resolve").status_code == 409          # must be acked first
    assert sup.post(f"/api/alerts/{a['id']}/ack", json={"note": "Gate 3 opened"}).status_code == 200
    assert sup.post(f"/api/alerts/{a['id']}/ack", json={"note": "again"}).status_code == 409
    r = sup.post(f"/api/alerts/{a['id']}/resolve")
    assert r.status_code == 200 and r.json()["state"] == "resolved"
    assert sup.post("/api/alerts/missing/resolve").status_code == 404
    assert sup.post("/api/alerts/missing/dispatch", json={"assignee": "field1", "text": "go"}).status_code == 404
    assert [x["action"] for x in ops_api.OPS.audit.list(5) if x["target"] == a["id"]][:2] == ["alert.resolve", "alert.ack"]


@pytest.mark.req("R3.1")
def test_renotify_loop_repeats_unacked_alerts(login, monkeypatch):
    a = _alert(login("operator"), new_feed())
    monkeypatch.setattr(ops_api.OPS.alerts, "clock", lambda: time.time() + 121)          # 2 min later, still unacked

    async def run():
        stop = asyncio.Event()
        task = asyncio.create_task(ops_api.renotify_loop(stop, every_s=0.01))
        await asyncio.sleep(0.05)
        stop.set()
        await task
    asyncio.run(run())
    again = next(x for x in ops_api.OPS.alerts.alerts() if x["id"] == a["id"])
    assert again["notify_count"] >= 1


def test_dead_sockets_are_dropped_and_filters_apply():
    sent = []

    class Sock:
        def __init__(self, fail):
            self.fail = fail

        async def send_text(self, msg):
            if self.fail:
                raise RuntimeError("gone")
            sent.append(msg)

    good, dead, other = Sock(False), Sock(True), Sock(False)
    ops_api.OPS.sockets.update({good: {"username": "op", "role": "operator"}, dead: {"username": "op2", "role": "operator"},
                        other: {"username": "f", "role": "field_staff"}})
    try:
        asyncio.run(ops_api.OPS.push("x", {"a": 1}, roles=("operator",)))
        assert len(sent) == 1 and dead not in ops_api.OPS.sockets and other in ops_api.OPS.sockets
        asyncio.run(ops_api.OPS.push("y", {}, username="f"))
        assert len(sent) == 2
    finally:
        for s in (good, dead, other):
            ops_api.OPS.sockets.pop(s, None)


@pytest.mark.req("R3.2")
def test_field_phone_gets_open_tasks_again_after_reconnect(login):
    sup, field = login("supervisor"), login("field_staff")
    a = _alert(sup, new_feed())
    t = sup.post(f"/api/alerts/{a['id']}/dispatch", json={"assignee": "field1", "text": "Close gate 2"}).json()
    open_tasks = field.get("/api/tasks/mine").json()
    assert any(x["id"] == t["id"] for x in open_tasks)
    assert login("field2").post(f"/api/tasks/{t['id']}/delivered").status_code == 404     # not field2's task
    with field.websocket_connect("/ws") as ws:                       # phone was offline when it was sent
        assert ws.receive_json()["event"] == "hello"
        seen = [ws.receive_json() for _ in open_tasks]
        assert any(m["event"] == "task.assigned" and m["data"]["id"] == t["id"] for m in seen)
        ws.send_text("ping")
        assert ws.receive_json() == {"event": "pong"}
    assert field.post("/api/tasks/missing/done").status_code == 404
    assert field.post(f"/api/tasks/{t['id']}/done").status_code == 200       # leave no open task behind


def test_duplicate_user_is_rejected(login):
    admin = login("admin")
    body = {"username": "dupe_user", "password": "longenough1", "role": "operator"}
    assert admin.post("/api/users", json=body).status_code == 200
    assert admin.post("/api/users", json=body).status_code == 422


@pytest.mark.req("NFR.1")
def test_proof_shows_live_alert_latency(login, monkeypatch):
    monkeypatch.setattr(ops_api.OPS, "latency", [0.05, 0.08, 0.3])
    p = login("admin").get("/api/proof").json()
    assert p["live"] == {"alert_push_latency_p50_s": 0.08, "alert_push_latency_max_s": 0.3, "samples": 3}
    assert "checks" in p and isinstance(p["feeds"], list)


def test_pages_and_service_worker_scope(login):
    op, field = login("operator"), login("field_staff")
    assert "<html" in op.get("/ops").text.lower()
    assert "<html" in field.get("/field").text.lower()
    sw = field.get("/field/sw.js")
    assert sw.headers["service-worker-allowed"] == "/field" and "javascript" in sw.headers["content-type"]
