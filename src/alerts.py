"""R3 alert engine: ISA-18.2-style alarm lifecycle, dispatch tasks and the event report.

States: active (unacked) -> acked -> resolved.  If the condition clears before an
operator acknowledges, the alert stays visible as 'cleared' until acknowledged
(an unacknowledged return-to-normal still needs a human to see it).
One open alert per (camera, zone): escalation updates it instead of flooding.
Unacknowledged alerts re-notify every RENOTIFY_S seconds.

Safe density comes from Fruin level-of-service: SAFE_DENSITY persons/m2 by default,
per-zone override via `safe`.  Levels are ratios of the safe density.
"""
import threading
import time
import uuid

from src.db import connect

SAFE_DENSITY = 3.5          # p/m2, Fruin queuing LoS E/F boundary
RENOTIFY_S = 120
LEVELS = (("critical", 1.4), ("warning", 1.0), ("watch", 0.7))  # x safe density
RANK = {"normal": 0, "watch": 1, "warning": 2, "critical": 3}

SCHEMA = """
CREATE TABLE IF NOT EXISTS alerts(
  id TEXT PRIMARY KEY, camera_id TEXT, zone TEXT, kind TEXT, level TEXT, state TEXT,
  value REAL, safe REAL, message TEXT, raised_at REAL, last_notified_at REAL,
  notify_count INTEGER DEFAULT 1, acked_at REAL, acked_by TEXT, note TEXT,
  cleared_at REAL, resolved_at REAL);
CREATE TABLE IF NOT EXISTS tasks(
  id TEXT PRIMARY KEY, alert_id TEXT, assignee TEXT, text TEXT, created_by TEXT,
  created_at REAL, delivered_at REAL, done_at REAL);
CREATE TABLE IF NOT EXISTS zone_peaks(
  camera_id TEXT, zone TEXT, peak_count REAL, peak_density REAL, peak_at REAL,
  PRIMARY KEY(camera_id, zone));
"""


def level_for(density, safe=SAFE_DENSITY):
    for name, ratio in LEVELS:
        if density >= ratio * safe:
            return name
    return "normal"


class AlertError(ValueError):
    pass


class AlertEngine:
    def __init__(self, db_path=":memory:", clock=time.time, renotify_s=RENOTIFY_S):
        self.clock, self.renotify_s = clock, renotify_s
        self.db = connect(db_path)
        self.db.executescript(SCHEMA)
        self.lock = threading.Lock()

    # ---------- detection side ----------
    def observe(self, camera_id, zone, count, density, forecast_density=None, safe=SAFE_DENSITY):
        """Feed one zone measurement. Returns a list of (event, alert) to push to clients."""
        now, events = self.clock(), []
        with self.lock, self.db:
            self._track_peak(camera_id, zone, count, density, now)
            level, kind = level_for(density, safe), "density"
            if RANK[level] < RANK["warning"] and forecast_density is not None and forecast_density >= safe:
                level, kind = "warning", "forecast"
            open_ = self._open(camera_id, zone)
            if RANK[level] >= RANK["warning"]:
                value = density if kind == "density" else forecast_density
                msg = (f"Forecast {forecast_density:.1f} p/m² will exceed safe {safe:.1f}" if kind == "forecast"
                       else f"Density {density:.1f} p/m² (safe {safe:.1f}), {int(count)} people")
                if open_ is None:
                    a = dict(id=uuid.uuid4().hex[:12], camera_id=camera_id, zone=zone, kind=kind, level=level,
                             state="active", value=value, safe=safe, message=msg, raised_at=now, last_notified_at=now)
                    self.db.execute(f"INSERT INTO alerts({','.join(a)}) VALUES({','.join('?' * len(a))})", tuple(a.values()))
                    events.append(("alert.raised", self._get(a["id"])))
                elif RANK[level] > RANK[open_["level"]] or (open_["kind"] == "forecast" and kind == "density"):
                    # escalation re-arms acknowledgement and notifies immediately
                    self.db.execute("UPDATE alerts SET level=?,kind=?,message=?,value=?,state='active',acked_at=NULL,"
                                    "cleared_at=NULL,last_notified_at=?,notify_count=notify_count+1 WHERE id=?",
                                    (level, kind, msg, value, now, open_["id"]))
                    events.append(("alert.escalated", self._get(open_["id"])))
                elif open_["state"] == "cleared":
                    self.db.execute("UPDATE alerts SET state='active', cleared_at=NULL WHERE id=?", (open_["id"],))
            elif open_ is not None and level == "normal":
                # hysteresis: only below the watch band counts as back to normal
                if open_["state"] == "acked":
                    self.db.execute("UPDATE alerts SET state='resolved', resolved_at=? WHERE id=?", (now, open_["id"]))
                    events.append(("alert.resolved", self._get(open_["id"])))
                elif open_["state"] == "active":
                    self.db.execute("UPDATE alerts SET state='cleared', cleared_at=? WHERE id=?", (now, open_["id"]))
                    events.append(("alert.cleared", self._get(open_["id"])))
        return events

    def due_renotify(self):
        """Unacknowledged alerts not notified for renotify_s. Call every few seconds."""
        now, events = self.clock(), []
        with self.lock, self.db:
            rows = self.db.execute("SELECT id FROM alerts WHERE state IN ('active','cleared') AND ?-last_notified_at>=?",
                                   (now, self.renotify_s)).fetchall()
            for r in rows:
                self.db.execute("UPDATE alerts SET last_notified_at=?, notify_count=notify_count+1 WHERE id=?", (now, r["id"]))
                events.append(("alert.renotify", self._get(r["id"])))
        return events

    # ---------- operator side ----------
    def ack(self, alert_id, user, note):
        note = (note or "").strip()
        if not note:
            raise AlertError("an action note is required to acknowledge")
        if len(note) > 500:
            raise AlertError("note too long (max 500)")
        now = self.clock()
        with self.lock, self.db:
            a = self._get(alert_id)
            if a is None:
                raise KeyError(alert_id)
            if a["state"] not in ("active", "cleared"):
                raise AlertError(f"alert is {a['state']}")
            new_state = "resolved" if a["state"] == "cleared" else "acked"
            self.db.execute("UPDATE alerts SET state=?, acked_at=?, acked_by=?, note=?, resolved_at=? WHERE id=?",
                            (new_state, now, user, note, now if new_state == "resolved" else None, alert_id))
            return self._get(alert_id)

    def resolve(self, alert_id, user):
        with self.lock, self.db:
            a = self._get(alert_id)
            if a is None:
                raise KeyError(alert_id)
            if a["state"] != "acked":
                raise AlertError("only acknowledged alerts can be resolved")
            self.db.execute("UPDATE alerts SET state='resolved', resolved_at=? WHERE id=?", (self.clock(), alert_id))
            return self._get(alert_id)

    def dispatch(self, alert_id, assignee, text, created_by):
        text = (text or "").strip()
        if not text or len(text) > 300:
            raise AlertError("task text must be 1-300 characters")
        with self.lock, self.db:
            if self._get(alert_id) is None:
                raise KeyError(alert_id)
            t = dict(id=uuid.uuid4().hex[:12], alert_id=alert_id, assignee=assignee, text=text,
                     created_by=created_by, created_at=self.clock())
            self.db.execute(f"INSERT INTO tasks({','.join(t)}) VALUES({','.join('?' * len(t))})", tuple(t.values()))
            return self._task(t["id"])

    def task_delivered(self, task_id):
        with self.lock, self.db:
            self.db.execute("UPDATE tasks SET delivered_at=COALESCE(delivered_at, ?) WHERE id=?", (self.clock(), task_id))
            return self._task(task_id)

    def task_done(self, task_id, user):
        with self.lock, self.db:
            t = self._task(task_id)
            if t is None:
                raise KeyError(task_id)
            if t["assignee"] != user:
                raise PermissionError("task belongs to another field staff member")
            self.db.execute("UPDATE tasks SET done_at=? WHERE id=?", (self.clock(), task_id))
            return self._task(task_id)

    # ---------- queries ----------
    def alerts(self, open_only=False, limit=200):
        q = "SELECT * FROM alerts" + (" WHERE state!='resolved'" if open_only else "") + " ORDER BY raised_at DESC LIMIT ?"
        with self.lock:
            return [dict(r) for r in self.db.execute(q, (limit,))]

    def tasks_for(self, assignee=None, open_only=True):
        q, args = "SELECT * FROM tasks WHERE 1=1", []
        if assignee:
            q, args = q + " AND assignee=?", [assignee]
        if open_only:
            q += " AND done_at IS NULL"
        with self.lock:
            return [dict(r) for r in self.db.execute(q + " ORDER BY created_at DESC", args)]

    def report(self):
        """R3.3: peak per zone and the time of every alert."""
        with self.lock:
            peaks = [dict(r) for r in self.db.execute("SELECT * FROM zone_peaks ORDER BY camera_id, zone")]
            alerts = [dict(r) for r in self.db.execute(
                "SELECT id,camera_id,zone,kind,level,state,message,raised_at,acked_at,acked_by,note,resolved_at,notify_count "
                "FROM alerts ORDER BY raised_at")]
        return {"generated_at": self.clock(), "zone_peaks": peaks, "alerts": alerts}

    # ---------- internals ----------
    def _track_peak(self, camera_id, zone, count, density, now):
        self.db.execute(
            "INSERT INTO zone_peaks VALUES(?,?,?,?,?) ON CONFLICT(camera_id,zone) DO UPDATE SET "
            "peak_count=excluded.peak_count, peak_density=excluded.peak_density, peak_at=excluded.peak_at "
            "WHERE excluded.peak_count > zone_peaks.peak_count", (camera_id, zone, count, density, now))

    def _open(self, camera_id, zone):
        r = self.db.execute("SELECT * FROM alerts WHERE camera_id=? AND zone=? AND state!='resolved' "
                            "ORDER BY raised_at DESC LIMIT 1", (camera_id, zone)).fetchone()
        return dict(r) if r else None

    def _get(self, alert_id):
        r = self.db.execute("SELECT * FROM alerts WHERE id=?", (alert_id,)).fetchone()
        return dict(r) if r else None

    def _task(self, task_id):
        r = self.db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        return dict(r) if r else None
