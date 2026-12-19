"""End-to-end control-room workflow through the real API + WebSocket (R1.2, R2.3, R3.1-R3.4, NFR.1).

The vision worker is replaced by direct posts to /api/vision/update with the worker token, which is
exactly the path the real worker uses."""
import os
import re
import time

import pytest
from fastapi.testclient import TestClient

import lite_server
from src import ops_api

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
WORKER = TestClient(lite_server.app, headers={"X-Worker-Token": os.environ["WORKER_TOKEN"]})
_n = iter(range(10_000))


def post(feed, density, area=100.0, safe=3.5, zone="Z1", captured_at=None):
    r = WORKER.post("/api/vision/update", json={
        "feed_id": feed, "name": f"Feed {feed}", "captured_at": captured_at or time.time(), "fps": 16.0,
        "count": density * area, "frame_w": 960, "frame_h": 540, "blur": True,
        "zones": [{"id": zone, "name": "Steps", "count": density * area, "density": density, "area_m2": area, "safe": safe}]})
    assert r.status_code == 200, r.text
    return r


def until(ws, event, limit=50, where=lambda data: True):
    for _ in range(limit):
        m = ws.receive_json()
        if m.get("event") == event and where(m.get("data") or {}):
            return m
    raise AssertionError(f"{event} not received")


def new_feed():
    return f"t{next(_n)}-{int(time.time() * 1000) % 100000}"


@pytest.mark.req("R1.2")
def test_zones_carry_capacity_and_density(login):
    f = new_feed()
    post(f, 2.0, area=250.0)
    feed = next(x for x in login("operator").get("/api/feeds").json() if x["feed_id"] == f)
    z = feed["zones"][0]
    assert z["capacity"] == round(250 * 3.5) and z["density"] == 2.0 and feed["online"] is True


@pytest.mark.req("R4.1")
def test_vision_ingest_rejects_callers_without_token():
    r = TestClient(lite_server.app).post("/api/vision/update", json={})
    assert r.status_code == 403


@pytest.mark.req("R3.1")
@pytest.mark.req("NFR.1")
def test_alert_reaches_control_room_under_one_second_and_needs_a_note(login):
    op = login("operator")
    f = new_feed()
    post(f, 1.0)
    with op.websocket_connect("/ws") as ws:
        assert ws.receive_json()["event"] == "hello"
        t0 = time.perf_counter()
        post(f, 5.2, captured_at=time.time())              # 1.49 x safe -> critical
        m = until(ws, "alert.raised")
        wall = time.perf_counter() - t0
    a = m["data"]
    assert a["level"] == "critical" and a["state"] == "active"
    assert a["detect_to_push_s"] < 1.0 and wall < 1.0, (a["detect_to_push_s"], wall)
    assert op.post(f"/api/alerts/{a['id']}/ack", json={"note": "  "}).status_code == 422
    r = op.post(f"/api/alerts/{a['id']}/ack", json={"note": "Holding gate 2"})
    assert r.status_code == 200 and r.json()["state"] == "acked" and r.json()["acked_by"] == "operator1"
    assert any(x["action"] == "alert.ack" and x["target"] == a["id"] for x in ops_api.OPS.audit.list(20))


@pytest.mark.req("R3.1")
def test_one_alert_per_zone_no_flood(login):
    f = new_feed()
    for _ in range(20):
        post(f, 4.0)
    mine = [a for a in login("operator").get("/api/alerts?open=1").json() if a["camera_id"] == f]
    assert len(mine) == 1


@pytest.mark.req("R3.2")
def test_dispatch_reaches_field_phone_under_one_second(login):
    sup, field = login("supervisor"), login("field_staff")
    f = new_feed()
    post(f, 4.5)
    alert = next(a for a in sup.get("/api/alerts?open=1").json() if a["camera_id"] == f)
    with field.websocket_connect("/ws") as ws:
        assert ws.receive_json()["event"] == "hello"
        t0 = time.perf_counter()
        r = sup.post(f"/api/alerts/{alert['id']}/dispatch", json={"assignee": "field1", "text": "Open gate 4"})
        assert r.status_code == 200
        m = until(ws, "task.assigned", where=lambda d: d.get("id") == r.json()["id"])   # skip redelivered old tasks
        latency = time.perf_counter() - t0
    task = m["data"]
    assert task["text"] == "Open gate 4" and task["zone"] == "Z1" and latency < 1.0
    d = field.post(f"/api/tasks/{task['id']}/delivered").json()
    assert d["delivered_at"] - d["created_at"] < 10
    assert login("field2").post(f"/api/tasks/{task['id']}/done").status_code in (403, 404)   # not their task
    assert field.post(f"/api/tasks/{task['id']}/done").json()["done_at"]
    assert sup.post(f"/api/alerts/{alert['id']}/dispatch", json={"assignee": "operator1", "text": "x"}).status_code == 422


@pytest.mark.req("R2.3")
def test_forecast_alert_fires_before_the_limit_is_crossed(login, monkeypatch):
    clock = [time.time() + 10_000]
    monkeypatch.setattr(ops_api.OPS, "clock", lambda: clock[0])
    monkeypatch.setattr(ops_api.OPS.alerts, "clock", lambda: clock[0])
    f = new_feed()
    for i in range(30):                                    # 2.5 minutes of a steady rise, 5 s apart
        clock[0] += 5
        post(f, 1.2 + 0.05 * i)                            # ends at 2.65 p/m2: still under safe 3.5
    feed = next(x for x in login("operator").get("/api/feeds").json() if x["feed_id"] == f)
    z = feed["zones"][0]
    assert z["density"] < 3.5 and z["forecast_10m"] >= 3.5, z
    alert = next(a for a in login("operator").get("/api/alerts?open=1").json() if a["camera_id"] == f)
    assert alert["kind"] == "forecast"


@pytest.mark.req("R3.3")
def test_event_report_has_peaks_and_alert_times(login):
    sup = login("supervisor")
    f = new_feed()
    post(f, 1.0); post(f, 4.6); post(f, 2.0)
    alert = next(a for a in sup.get("/api/alerts?open=1").json() if a["camera_id"] == f)
    sup.post(f"/api/alerts/{alert['id']}/ack", json={"note": "=HYPERLINK(\"http://x\")"})
    rep = sup.get("/api/report").json()
    peak = next(p for p in rep["zone_peaks"] if p["camera_id"] == f)
    assert peak["peak_count"] == pytest.approx(460) and peak["peak_at"]
    row = next(a for a in rep["alerts"] if a["camera_id"] == f)
    assert row["raised_at"] and row["acked_at"] >= row["raised_at"]
    csv_text = sup.get("/api/report.csv").text
    assert "'=HYPERLINK" in csv_text and ",=HYPERLINK" not in csv_text     # CSV formula injection guarded
    pdf = sup.get("/api/report.pdf")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"


@pytest.mark.req("R3.4")
def test_privacy_detection_only_no_face_recognition():
    code = ""
    for name in os.listdir(os.path.join(ROOT, "src")):
        if name.endswith(".py"):
            code += open(os.path.join(ROOT, "src", name), encoding="utf-8", errors="ignore").read()
    worker = open(os.path.join(ROOT, "vision_worker.py"), encoding="utf-8").read()
    banned = re.findall(r"face_recognition|insightface|FaceRecognizerSF|deepface|facenet|dlib", code + worker)
    assert not banned, banned
    assert "FaceDetectorYN" in worker and "GaussianBlur" in worker
    assert '"--blur", action=argparse.BooleanOptionalAction, default=True' in worker   # on by default


@pytest.mark.req("R4.1")
def test_websocket_rejects_anonymous():
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect) as e:
        with TestClient(lite_server.app).websocket_connect("/ws") as ws:
            ws.receive_json()
    assert e.value.code == 4401


@pytest.mark.req("NFR.1")
def test_feed_updates_to_screens_are_capped_but_level_changes_and_alerts_go_at_once(login):
    from src import ops_api
    clock = [1000.0]
    real = ops_api.OPS.clock
    ops_api.OPS.clock = lambda: clock[0]
    try:
        sup, fid = login("supervisor1"), new_feed()
        with sup.websocket_connect("/ws") as ws:
            until(ws, "hello")
            post(fid, 1.0)
            until(ws, "feed.update")
            post(fid, 1.1)                                   # 0 s later, same level: not pushed
            post(fid, 6.0)                                   # level changes: alert + feed.update at once
            seen = []
            while not (seen and seen[-1]["event"] == "feed.update"):
                seen.append(ws.receive_json())
            dens = [m["data"]["zones"][0]["density"] for m in seen if m["event"] == "feed.update"]
            assert dens == [6.0] and any(m["event"] == "alert.raised" for m in seen)
            clock[0] += 0.3                                  # after the cap, the same level is pushed again
            post(fid, 6.1)
            assert until(ws, "feed.update")["data"]["zones"][0]["density"] == 6.1
    finally:
        ops_api.OPS.clock = real
