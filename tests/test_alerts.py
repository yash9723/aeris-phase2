"""R3.1 / R3.3 / R2.3: alert lifecycle, 2-minute re-notify, forecast alert, dispatch, report."""
import pytest

from src.alerts import AlertEngine, AlertError, level_for


class Clock:
    def __init__(self):
        self.t = 1_000.0

    def __call__(self):
        return self.t


@pytest.fixture
def eng():
    c = Clock()
    e = AlertEngine(clock=c)
    e.c = c
    return e


def test_levels_follow_fruin_ratios():
    assert level_for(1.0) == "normal"
    assert level_for(2.5) == "watch"
    assert level_for(3.5) == "warning"
    assert level_for(5.0) == "critical"


@pytest.mark.req("R3.1")
def test_raise_once_per_zone_no_flood(eng):
    ev = eng.observe("cam1", "Z1", 400, 4.0)
    assert ev[0][0] == "alert.raised"
    for _ in range(50):
        assert eng.observe("cam1", "Z1", 400, 4.0) == []
    assert len(eng.alerts(open_only=True)) == 1


@pytest.mark.req("R3.1")
def test_unacked_repeats_after_two_minutes(eng):
    eng.observe("cam1", "Z1", 400, 4.0)
    eng.c.t += 119
    assert eng.due_renotify() == []
    eng.c.t += 1
    ev = eng.due_renotify()
    assert [e[0] for e in ev] == ["alert.renotify"]
    assert ev[0][1]["notify_count"] == 2
    eng.c.t += 120
    assert eng.due_renotify()[0][1]["notify_count"] == 3


@pytest.mark.req("R3.1")
def test_ack_requires_note_and_stops_repeats(eng):
    a = eng.observe("cam1", "Z1", 400, 4.0)[0][1]
    with pytest.raises(AlertError):
        eng.ack(a["id"], "op1", "  ")
    acked = eng.ack(a["id"], "op1", "Sent 2 volunteers to divert at gate 3")
    assert acked["state"] == "acked" and acked["acked_by"] == "op1"
    eng.c.t += 600
    assert eng.due_renotify() == []


@pytest.mark.req("R3.1")
def test_escalation_rearms_ack(eng):
    a = eng.observe("cam1", "Z1", 400, 3.6)[0][1]
    eng.ack(a["id"], "op1", "watching")
    ev = eng.observe("cam1", "Z1", 600, 5.5)
    assert ev[0][0] == "alert.escalated"
    assert ev[0][1]["level"] == "critical" and ev[0][1]["state"] == "active"


@pytest.mark.req("R2.3")
def test_forecast_alert_before_threshold(eng):
    ev = eng.observe("cam1", "Z2", 200, 2.0, forecast_density=4.1)
    assert ev[0][0] == "alert.raised"
    assert ev[0][1]["kind"] == "forecast"


def test_clear_then_ack_resolves(eng):
    a = eng.observe("cam1", "Z1", 400, 4.0)[0][1]
    ev = eng.observe("cam1", "Z1", 100, 1.0)
    assert ev[0][0] == "alert.cleared"
    assert eng.ack(a["id"], "op1", "crowd dispersed")["state"] == "resolved"


def test_hysteresis_no_flap_in_watch_band(eng):
    eng.observe("cam1", "Z1", 400, 3.6)
    assert eng.observe("cam1", "Z1", 300, 3.0) == []  # watch band: neither raise nor clear


@pytest.mark.req("R3.2")
def test_dispatch_and_task_ownership(eng):
    a = eng.observe("cam1", "Z1", 400, 4.0)[0][1]
    t = eng.dispatch(a["id"], "field1", "Open exit gate 4", "sup1")
    assert eng.tasks_for("field1")[0]["id"] == t["id"]
    eng.c.t += 0.3
    assert eng.task_delivered(t["id"])["delivered_at"] - t["created_at"] == pytest.approx(0.3)
    with pytest.raises(PermissionError):
        eng.task_done(t["id"], "field2")
    assert eng.task_done(t["id"], "field1")["done_at"]
    with pytest.raises(AlertError):
        eng.dispatch(a["id"], "field1", "", "sup1")


@pytest.mark.req("R3.3")
def test_report_has_peaks_and_alert_times(eng):
    eng.observe("cam1", "Z1", 300, 3.0)
    eng.c.t += 10
    a = eng.observe("cam1", "Z1", 520, 5.2)[0][1]
    eng.observe("cam1", "Z1", 410, 4.1)
    r = eng.report()
    assert r["zone_peaks"][0]["peak_count"] == 520
    assert r["zone_peaks"][0]["peak_at"] == 1010.0
    assert r["alerts"][0]["id"] == a["id"] and r["alerts"][0]["raised_at"] == 1010.0
