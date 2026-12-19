"""Behaviour tests for Phase-1 helpers still used by infer.py: overlay drawing, perf telemetry, geo alerts.
All file output goes to tmp_path and all network calls hit a recorder, never the internet."""
import csv
import json

import numpy as np
import pytest

from src import geo_alert, overlay, perf_metrics


# ------------------------------------------------------------------ overlay
def frame():
    return np.full((480, 640, 3), 60, np.uint8)


def test_colour_scales_run_from_calm_to_danger():
    assert overlay._density_colormap(0.0) == (255, 0, 0)             # blue (BGR)
    assert overlay._density_colormap(0.6)[2] == 255                  # red channel full when dense
    assert overlay._density_colormap(5.0) == overlay._density_colormap(1.0)   # clipped
    assert [overlay._pressure_color(p) for p in (0.1, 0.3, 0.6, 0.9)] == \
        [overlay.C_GREEN, overlay.C_YELLOW, overlay.C_ORANGE, overlay.C_RED]


def test_banner_grid_heatmap_panel_and_ticker_draw_where_expected():
    f = frame()
    overlay.draw_top_banner(f, "STAMPEDE", overlay.C_RED, 0.8)
    assert (f[5:overlay.BANNER_H - 5, 5:200] != 60).any() and (f[300:, :] == 60).all()

    g = frame()
    scores = np.array([[10, 50, 200], [0, 80, 400], [5, 5, 900]], float)
    overlay.draw_grid_3x3(g, zone_scores=scores, zone_motions=np.ones((3, 3)),
                          trend_matrix=np.full((3, 3), "GROWING", object),
                          opposing_danger=np.eye(3, dtype=bool), capacity_grid=np.full((3, 3), 500.0),
                          panel_visible=True, density_map=np.random.default_rng(0).random((60, 80)), show_heatmap=True)
    assert (g != 60).mean() > 0.2

    h = frame()
    overlay.draw_density_heatmap(h, np.zeros((10, 10)))               # empty map: frame untouched
    assert (h == 60).all()
    dm = np.zeros((48, 64)); dm[:24, :32] = 5
    overlay.draw_density_heatmap(h, dm)
    assert not np.array_equal(h[:200, :300], h[300:, 400:])           # hot corner differs from cold corner

    p = frame()
    overlay.draw_stampede_panel(p, {"risk_index": 82.0, "label": "HIGH", "label_color": overlay.C_ORANGE,
                                    "confidence": 0.9, "primary_causes": ["rapid density increase"],
                                    "terms": {"density": 0.8, "motion": 0.4}})
    assert (p[overlay.BANNER_H + 5:400, -overlay.PANEL_W + 5:] != 60).any() and (p[:, :300] == 60).all()


@pytest.mark.parametrize("alerts,bg", [(["WATCH B2", "CRITICAL A1"], overlay.C_RED),
                                       (["OPPOSING FLOW A2"], overlay.C_ORANGE),
                                       (["GROWING C3"], overlay.C_YELLOW),
                                       (["all calm"], overlay.C_DGRAY)])
def test_ticker_picks_the_most_severe_alert(alerts, bg):
    f = frame()
    overlay.draw_alert_ticker(f, alerts)
    assert tuple(int(v) for v in f[-2, -2]) == bg


def test_ticker_dims_then_hides_repeats():
    f = frame()
    overlay.draw_alert_ticker(f, [])
    assert (f == 60).all()
    overlay.draw_alert_ticker(f, ["CRITICAL A1"], {"CRITICAL A1": 0.0}, current_time=15.0)
    assert tuple(int(v) for v in f[-2, -2]) == overlay.C_DGRAY        # dimmed after 10 s
    g = frame()
    overlay.draw_alert_ticker(g, ["CRITICAL A1"], {"CRITICAL A1": 0.0}, current_time=40.0)
    assert (g == 60).all()                                           # hidden after 30 s


# ------------------------------------------------------------------ perf telemetry
def test_perf_metrics_write_csv_and_summarise(tmp_path, capsys, monkeypatch):
    c = perf_metrics.PerfMetricsCollector(str(tmp_path))
    c.print_summary()
    assert "No metrics" in capsys.readouterr().out
    for i in range(3):
        c.log_frame(0, "Drone A", 0.2, 0.05, i, 1.5, 15.0)
    rows = list(csv.DictReader(open(c.csv_path, encoding="utf-8")))
    assert len(rows) == 3 and rows[0]["drone_name"] == "Drone A" and float(rows[-1]["fps"]) == 15.0
    c.print_summary()
    out = capsys.readouterr().out
    assert "200.0 ms" in out and "15.0 FPS" in out and "Max Reconnects:                 2" in out
    monkeypatch.setattr(perf_metrics, "global_collector", c)
    perf_metrics.log_drone_metrics(1, "Drone B", 0.1, 0.02, 0, 0.0, 10.0)
    perf_metrics.print_metrics_summary()
    assert "Drone 2 (Drone B)" in capsys.readouterr().out


def test_perf_history_is_bounded(tmp_path):
    c = perf_metrics.PerfMetricsCollector(str(tmp_path))
    for _ in range(510):
        c.log_frame(0, "D", 0.1, 0.1, 0, 0.0, 10.0)
    assert len(c.history[0]) == 500


# ------------------------------------------------------------------ geo alerts
class Recorder:
    def __init__(self):
        self.calls = []

    def post(self, url, **kw):
        self.calls.append(("post", url, kw))

    def get(self, url, **kw):
        self.calls.append(("get", url, kw))


@pytest.fixture
def geo(tmp_path, monkeypatch):
    monkeypatch.setattr(geo_alert, "GEOJSON_LOG_PATH", tmp_path / "alerts.geojson")
    monkeypatch.setattr(geo_alert, "ALERT_LOG_PATH", tmp_path / "alert_log.jsonl")
    for k, v in {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "c", "WHATSAPP_PHONE": "1", "WHATSAPP_API_KEY": "k"}.items():
        monkeypatch.setattr(geo_alert, k, v)

    class SyncThread:                                   # run the background dispatch inline
        def __init__(self, target, args, daemon):
            self.target, self.args = target, args

        def start(self):
            self.target(*self.args)
    monkeypatch.setattr(geo_alert.threading, "Thread", SyncThread)
    d = geo_alert.GeoAlertDispatcher()
    d._session = Recorder()
    return d, tmp_path


ALERT = {"zone": "CRITICAL", "drone_id": "drone-1", "camera_name": "Ghat A", "cell": "B2", "occupancy_pct": 91.0,
         "density": 340, "gps_lat": 17.0, "gps_lon": 81.8, "predicted_count": 420, "growth_percent": 23.5,
         "primary_causes": ["rapid density increase"], "message": "Open gate 4"}


def test_geo_alert_logs_and_notifies_once_per_cooldown(geo):
    d, tmp = geo
    d.dispatch_alerts([ALERT, {"zone": "LOW", "drone_id": "x"}])          # LOW is below the dispatch threshold
    d.dispatch_alerts([ALERT])                                             # same zone within 60 s: suppressed
    assert [c[0] for c in d._session.calls] == ["post", "get"]             # one Telegram + one WhatsApp
    msg = d._session.calls[0][2]["data"]["text"]
    assert "CRITICAL" in msg and "Ghat A" in msg and "340 ➔ 420" in msg and "maps.google.com/?q=17.0,81.8" in msg
    log = [json.loads(l) for l in open(tmp / "alert_log.jsonl", encoding="utf-8")]
    assert len(log) == 1 and log[0]["cell"] == "B2"
    gj = json.load(open(tmp / "alerts.geojson", encoding="utf-8"))
    assert gj["type"] == "FeatureCollection" and len(gj["features"]) == 1


def test_geo_alert_survives_channel_errors(geo, capsys):
    d, _ = geo

    class Broken:
        def post(self, *a, **k):
            raise ConnectionError("down")
        get = post
    d._session = Broken()
    d._do_dispatch({"risk_level": "HIGH", "drone_id": "drone-2"})
    out = capsys.readouterr().out
    assert "Telegram error" in out and "WhatsApp error" in out
