"""Behaviour tests for the vision pipeline's pure logic (no model, no camera, no server)."""
import time
from types import SimpleNamespace

import numpy as np
import pytest

import vision_worker as vw
from src.hotspot_tracker import HotspotTracker
from src.opposing_flow_detector import OpposingFlowDetector
from src.optical_flow import CrowdMotionAnalyzer
from src.risk_engine import RiskEngineTracker, compute_pressure_metrics, get_alert_level, get_crowd_state, get_risk_zone


def test_level_bands_follow_fruin_ratios():
    assert [vw.level_for(d, 3.5) for d in (1.0, 2.5, 3.5, 4.9)] == ["normal", "watch", "warning", "critical"]


def test_zone_masks_match_polygons():
    (m,) = vw.zone_masks([{"poly": [[0, 0], [0.5, 0], [0.5, 1], [0, 1]]}], 80, 45)
    assert m.shape == (45, 80) and m[:, :38].all() and not m[:, 42:].any()


def _worker(drill=None):
    w = object.__new__(vw.Worker)
    w.a = SimpleNamespace(server="http://x", frame_every=1, drill_minutes=6)
    w.drill, w.t_start, w.masks, w.ow, w.oh, w.face = drill or {}, time.time() - 400, {}, 320, 180, None
    w.pool = SimpleNamespace(submit=lambda fn, *args: fn(*args))       # run the post-processing inline
    w.sent = []
    w._send = lambda kind, path, payload, feed_id: w.sent.append((kind, path, payload))
    return w


@pytest.mark.req("R1.2")
def test_publish_sends_zone_density_and_annotated_frame():
    zone = {"id": "Z1", "name": "Steps", "area_m2": 100.0, "safe": 3.5, "poly": [[0, 0], [1, 0], [1, 1], [0, 1]]}
    feed = SimpleNamespace(id="f1", name="Feed 1", cfg={"zones": [zone]}, processed=1, busy=False,
                           grays=None, arrows=[(0.5, 0.5, 0.02, 0.0)], speed=1.0, faces=[])
    w = _worker(drill={"f1": "Z1"})
    dm = np.full((45, 80), 0.05, np.float32)                               # 180 people in the frame
    w.publish(feed, np.zeros((180, 320, 3), np.uint8), time.time(), dm)
    (kind, path, upd), (jkind, jpath, jpg) = w.sent
    z = upd["zones"][0]
    assert path == "/api/vision/update" and upd["drill"] is True
    assert z["count"] == pytest.approx(180 + 1.6 * 3.5 * 100, rel=1e-3)    # drill ramp complete: +1.6x safe
    assert z["density"] == pytest.approx(z["count"] / 100, rel=1e-3)
    assert jpath == "/api/vision/frame/f1" and jpg[:2] == b"\xff\xd8" and not feed.busy


@pytest.mark.req("R1.1")
def test_each_feed_frame_carries_its_density_map():
    w, feed = _worker(), SimpleNamespace(id="f1", name="Feed 1", processed=1, faces=[])
    dm = np.zeros((45, 80), np.float32)
    dm[:, :40] = 0.2                                                       # crowd only on the left half
    jpg = w.annotate(feed, np.zeros((180, 320, 3), np.uint8), dm, [], [], 16.0, float(dm.sum()))
    img = vw.cv2.imdecode(np.frombuffer(jpg, np.uint8), 1)                # the JPEG the control room shows
    assert img[40:, :140].mean() > 40 and img[40:, 180:].mean() < 5        # heatmap follows the density


@pytest.mark.req("R3.4")
def test_privacy_blur_removes_face_detail_and_can_be_switched_off():
    frame = np.indices((180, 320)).sum(axis=0) % 2 * 255                 # checkerboard: maximum fine detail
    frame = np.repeat(frame[..., None], 3, axis=2).astype(np.uint8)
    box = np.array([[120, 60, 40, 40, 0.9]], np.float32)                  # one detected face (x, y, w, h, score)

    def face_detail(blur_on):
        w = _worker()
        w.face = {"f1": SimpleNamespace(detect=lambda img: (1, box))} if blur_on else None
        feed = SimpleNamespace(id="f1", name="Feed 1", processed=3, faces=[])
        img = vw.cv2.imdecode(np.frombuffer(w.annotate(feed, frame, np.zeros((45, 80), np.float32), [], [], 16.0, 0.0),
                                            np.uint8), 0)
        return float(img[65:95, 125:155].std()), float(img[130:170, 20:60].std())   # face box, background

    (face_on, bg_on), (face_off, bg_off) = face_detail(True), face_detail(False)
    assert face_on < 0.2 * face_off                                       # --blur (default): face detail gone
    assert bg_on > 0.8 * bg_off                                           # the rest of the frame is untouched


def test_drill_only_touches_the_named_zone():
    w = _worker(drill={"f1": "Z1"})
    assert w.drill_extra("f1", {"id": "Z2", "safe": 3.5, "area_m2": 100}) == 0.0
    assert w.drill_extra("f2", {"id": "Z1", "safe": 3.5, "area_m2": 100}) == 0.0


def test_risk_engine_scales_with_density_and_motion():
    r = RiskEngineTracker()
    assert r.compute_composite_risk(0.5, 0, 0, 0, 0) == 0.0
    calm = r.compute_composite_risk(500, 1, 0.1, 0.5, 0.2)
    rush = r.compute_composite_risk(3000, 3, 0.3, 8.0, 4.0)
    assert 0 < calm < rush <= 1
    assert compute_pressure_metrics(None) == (0.0, 0.0, 0.0, 0.0)
    dense = np.zeros((40, 40)); dense[:10, :10] = 20
    score, peak, hot, risk = compute_pressure_metrics(dense)
    assert score == 2000 and peak == 20 and 0 < hot < 1 and 0 < risk < 1
    assert get_risk_zone(0.9)[0] == "STAMPEDE" and get_alert_level("SAFE") == "NORMAL"
    assert get_crowd_state(80) == "STAMPEDE RISK" and get_alert_level("STAMPEDE") == "STAMPEDE WARNING"


def test_opposing_flow_flags_counterflow_cells_only():
    flow = np.zeros((90, 90, 2), np.float32)
    flow[:30, :30, 0] = 2.0                          # A1: everyone walks right
    flow[30:60, :30, 0] = np.where(np.arange(30) % 2, 2.0, -2.0)[None, :]   # B1: half left, half right
    out = OpposingFlowDetector().analyze(flow)
    assert out["danger_grid"][1, 0] and not out["danger_grid"][0, 0]
    assert out["alert_text"] == "OPPOSING FLOW DETECTED: B1"
    quiet = OpposingFlowDetector().analyze(flow, zone_scores=np.zeros((3, 3)))   # empty cells are skipped
    assert not quiet["any_dangerous"]


def test_hotspot_tracker_reports_growing_dense_cells():
    growth = np.zeros((3, 3)); growth[0, 0], growth[2, 2] = 0.05, -0.05
    t = HotspotTracker(SimpleNamespace(zone_growth_matrix=lambda w: growth))
    scores = np.zeros((3, 3)); scores[0, 0], scores[2, 2] = 120, 80
    out = t.update(scores)
    assert out["hotspots"][0][:2] == (0, 0) and out["expanding"]
    assert out["alert_text"] == "HOTSPOT EXPANDING: A1 CRITICAL" and out["trend_matrix"][2, 2] == "EASING"


def test_motion_analyzer_sees_movement():
    rng = np.random.default_rng(1)
    base = (rng.random((260, 340)) * 255).astype(np.uint8)
    a = CrowdMotionAnalyzer()
    grid0, _, _ = a.analyze_motion(np.dstack([base[:240, :320]] * 3))
    grid1, speed, turb = a.analyze_motion(np.dstack([base[:240, 6:326]] * 3), dt=0.2)
    assert grid0.shape == grid1.shape == (3, 3) and speed >= 0 and turb >= 0 and a.last_flow is not None
