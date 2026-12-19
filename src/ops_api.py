"""Phase-2 operations API: vision ingest, protected feeds, alerts, dispatch, report, users, audit, proof, WebSocket.

Mounted by lite_server.py with `app.include_router(ops.router)`. Access control for every route
here is declared in src/auth.POLICY and enforced by the server middleware; handlers get the
signed-in user from request.state.user.
"""
import asyncio
import csv
import io
import json
import os
import time
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field, field_validator

from src.alerts import AlertEngine, AlertError, SAFE_DENSITY, RANK
from src.audit import AuditLog
from src.auth import DEMO_USERS, ROLES, UserStore
from src.zone_forecast import ZoneForecaster

ROOT = Path(__file__).resolve().parents[1]
SESSION_COOKIE_NAME = "egdms_session"
router = APIRouter()
ALERT_ROLES = ("operator", "supervisor", "admin")
FEED_PUSH_S = 0.25  # feed.update fan-out cap per feed (4 Hz); alerts are separate events and always go at once.
                    # eval/load_test.py, 10 feeds x 20 screens: ~690 WS msgs/s with the cap, ~1700 at the same ingest without.


# ----------------------------------------------------------------- state
class Ops:
    def __init__(self, db_path, secret, clock=time.time):
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.clock = clock
        self.users = UserStore(db_path, secret)
        self.audit = AuditLog(db_path, clock)
        self.alerts = AlertEngine(db_path, clock)
        self.forecaster = ZoneForecaster()
        self.feeds = {}       # feed_id -> state dict (no frames)
        self.frames = {}      # feed_id -> latest annotated JPEG bytes
        self.frame_seq = {}
        self.sockets = {}     # websocket -> user
        self.feed_pushed = {} # feed_id -> (time, level) of the last feed.update sent to screens
        self.latency = []     # seconds from frame capture to alert push

    async def push(self, event, data, roles=None, username=None):
        msg = json.dumps({"event": event, "data": data, "server_ts": self.clock()}, default=str)
        dead = []
        for ws, user in list(self.sockets.items()):
            if roles and user["role"] not in roles:
                continue
            if username and user["username"] != username:
                continue
            try:
                await ws.send_text(msg)
            except Exception:
                dead.append(ws)
        for d in dead:
            self.sockets.pop(d, None)


OPS: Optional[Ops] = None


def init(db_path, secret, demo_password=None, clock=time.time):
    global OPS
    OPS = Ops(db_path, secret, clock)
    if demo_password:
        OPS.users.seed(demo_password, DEMO_USERS)
    return OPS


def _user(request):
    return getattr(request.state, "user", None)


def _ip(request):
    return request.client.host if request.client else ""


async def _push_alert_events(events, captured_at=None):
    for name, alert in events:
        if captured_at:
            lat = max(0.0, OPS.clock() - captured_at)
            OPS.latency = (OPS.latency + [lat])[-500:]
            alert = dict(alert, detect_to_push_s=round(lat, 3))
        await OPS.push(name, alert, roles=ALERT_ROLES)


async def renotify_loop(stop: asyncio.Event, every_s=2.0):
    while not stop.is_set():
        await _push_alert_events(OPS.alerts.due_renotify())
        try:
            await asyncio.wait_for(stop.wait(), every_s)
        except asyncio.TimeoutError:
            pass


# ----------------------------------------------------------------- models (R4.2 validation)
class ZoneIn(BaseModel):
    id: str = Field(min_length=1, max_length=32, pattern=r"^[\w-]+$")
    name: str = Field(default="", max_length=64)
    count: float = Field(ge=0, le=100000)
    density: float = Field(ge=0, le=50)
    area_m2: float = Field(gt=0, le=1e6)
    safe: float = Field(default=SAFE_DENSITY, gt=0, le=20)
    poly: list[list[float]] = Field(default_factory=list, max_length=64)


class VisionUpdate(BaseModel):
    feed_id: str = Field(min_length=1, max_length=32, pattern=r"^[\w-]+$")
    name: str = Field(default="", max_length=64)
    captured_at: float
    fps: float = Field(ge=0, le=1000)
    count: float = Field(ge=0, le=1e6)
    frame_w: int = Field(gt=0, le=10000)
    frame_h: int = Field(gt=0, le=10000)
    zones: list[ZoneIn] = Field(max_length=32)
    flow: dict = Field(default_factory=dict)
    blur: bool = True
    drill: bool = False  # true while a labelled synthetic surge drill is running on this feed


class AckIn(BaseModel):
    note: str = Field(min_length=1, max_length=500)

    @field_validator("note")
    @classmethod
    def not_blank(cls, v):
        if not v.strip():
            raise ValueError("note must not be blank")
        return v.strip()


class DispatchIn(BaseModel):
    assignee: str = Field(min_length=3, max_length=32, pattern=r"^[a-z0-9_.-]+$")
    text: str = Field(min_length=1, max_length=300)


class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[a-z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=72)
    role: str
    display_name: str = Field(default="", max_length=64)

    @field_validator("role")
    @classmethod
    def known_role(cls, v):
        if v not in ROLES:
            raise ValueError(f"role must be one of {ROLES}")
        return v


# ----------------------------------------------------------------- vision ingest (internal)
@router.post("/api/vision/update")
async def vision_update(u: VisionUpdate):
    now = OPS.clock()
    zones_out, events = [], []
    for z in u.zones:
        key = f"{u.feed_id}:{z.id}"
        OPS.forecaster.update(key, now, z.density)
        f5, f10 = OPS.forecaster.forecast(key, 300), OPS.forecaster.forecast(key, 600)
        fmax = max([v for v in (f5, f10) if v is not None], default=None)
        events += OPS.alerts.observe(u.feed_id, z.id, z.count, z.density, forecast_density=fmax, safe=z.safe)
        zones_out.append(dict(z.model_dump(), capacity=round(z.area_m2 * z.safe), forecast_5m=f5, forecast_10m=f10,
                              trend_per_min=OPS.forecaster.trend_per_min(key)))
    open_levels = [a["level"] for a in OPS.alerts.alerts(open_only=True) if a["camera_id"] == u.feed_id]
    level = max(open_levels, key=lambda l: RANK.get(l, 0), default="normal")
    state = dict(feed_id=u.feed_id, name=u.name or u.feed_id, fps=round(u.fps, 1), count=round(u.count),
                 frame_w=u.frame_w, frame_h=u.frame_h, zones=zones_out, flow=u.flow, blur=u.blur, drill=u.drill,
                 level=level, captured_at=u.captured_at, updated_at=now)
    OPS.feeds[u.feed_id] = state
    await _push_alert_events(events, captured_at=u.captured_at)
    last_t, last_level = OPS.feed_pushed.get(u.feed_id, (float("-inf"), None))
    if now - last_t >= FEED_PUSH_S or level != last_level:
        OPS.feed_pushed[u.feed_id] = (now, level)
        await OPS.push("feed.update", state, roles=ALERT_ROLES)
    return {"ok": True, "events": len(events)}


@router.post("/api/vision/frame/{feed_id}")
async def vision_frame(feed_id: str, request: Request):
    body = await request.body()
    if not body.startswith(b"\xff\xd8") or len(body) > 2_000_000:
        raise HTTPException(400, "expected a JPEG under 2 MB")
    OPS.frames[feed_id] = body
    OPS.frame_seq[feed_id] = OPS.frame_seq.get(feed_id, 0) + 1
    return {"ok": True}


# ----------------------------------------------------------------- feeds (staff only)
@router.get("/api/feeds")
def feeds():
    stale = OPS.clock() - 5
    return [dict(f, online=f["updated_at"] > stale) for f in OPS.feeds.values()]


@router.get("/api/feeds/{feed_id}/mjpeg")
async def feed_mjpeg(feed_id: str, request: Request):
    if feed_id not in OPS.frames:
        raise HTTPException(404, "feed not found")

    async def gen():
        last = -1
        while not await request.is_disconnected():
            seq = OPS.frame_seq.get(feed_id, 0)
            if seq != last:
                last = seq
                jpg = OPS.frames[feed_id]
                yield b"--f\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n"
            await asyncio.sleep(0.03)

    return StreamingResponse(gen(), media_type="multipart/x-mixed-replace; boundary=f",
                             headers={"Cache-Control": "no-store"})


@router.get("/api/feeds/{feed_id}/frame.jpg")
def feed_frame(feed_id: str):
    if feed_id not in OPS.frames:
        raise HTTPException(404, "feed not found")
    return Response(OPS.frames[feed_id], media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.get("/api/zones")
def zones():
    return [dict(z, feed_id=f["feed_id"]) for f in OPS.feeds.values() for z in f["zones"]]


# ----------------------------------------------------------------- alerts & tasks (R3)
@router.get("/api/alerts")
def list_alerts(open: int = 0, limit: int = 200):
    return OPS.alerts.alerts(open_only=bool(open), limit=max(1, min(limit, 1000)))


@router.post("/api/alerts/{alert_id}/ack")
async def ack(alert_id: str, body: AckIn, request: Request):
    user = _user(request)
    try:
        a = OPS.alerts.ack(alert_id, user["username"], body.note)
    except KeyError:
        raise HTTPException(404, "alert not found")
    except AlertError as e:
        raise HTTPException(409, str(e))
    OPS.audit.record(user, "alert.ack", alert_id, {"note": body.note, "zone": a["zone"]}, _ip(request))
    await OPS.push("alert.acked", a, roles=ALERT_ROLES)
    return a


@router.post("/api/alerts/{alert_id}/resolve")
async def resolve(alert_id: str, request: Request):
    user = _user(request)
    try:
        a = OPS.alerts.resolve(alert_id, user["username"])
    except KeyError:
        raise HTTPException(404, "alert not found")
    except AlertError as e:
        raise HTTPException(409, str(e))
    OPS.audit.record(user, "alert.resolve", alert_id, {}, _ip(request))
    await OPS.push("alert.resolved", a, roles=ALERT_ROLES)
    return a


@router.post("/api/alerts/{alert_id}/dispatch")
async def dispatch(alert_id: str, body: DispatchIn, request: Request):
    user = _user(request)
    if body.assignee not in {u["username"] for u in OPS.users.list("field_staff")}:
        raise HTTPException(422, "assignee is not a field staff member")
    try:
        t = OPS.alerts.dispatch(alert_id, body.assignee, body.text, user["username"])
    except KeyError:
        raise HTTPException(404, "alert not found")
    except AlertError as e:
        raise HTTPException(422, str(e))
    alert = next((a for a in OPS.alerts.alerts() if a["id"] == alert_id), {})
    task = dict(t, zone=alert.get("zone"), feed_id=alert.get("camera_id"), level=alert.get("level"),
                feed_name=OPS.feeds.get(alert.get("camera_id"), {}).get("name"))
    OPS.audit.record(user, "task.dispatch", t["id"], {"alert": alert_id, "assignee": body.assignee}, _ip(request))
    await OPS.push("task.assigned", task, username=body.assignee)
    await OPS.push("task.created", task, roles=ALERT_ROLES)
    return task


@router.get("/api/field-staff")
def field_staff():
    online = {u["username"] for u in OPS.sockets.values()}
    return [dict(u, online=u["username"] in online) for u in OPS.users.list("field_staff")]


@router.get("/api/tasks/mine")
def my_tasks(request: Request):
    return OPS.alerts.tasks_for(_user(request)["username"])


@router.post("/api/tasks/{task_id}/delivered")
async def task_delivered(task_id: str, request: Request):
    mine = {t["id"] for t in OPS.alerts.tasks_for(_user(request)["username"], open_only=False)}
    if task_id not in mine:
        raise HTTPException(404, "task not found")
    t = OPS.alerts.task_delivered(task_id)
    await OPS.push("task.delivered", t, roles=ALERT_ROLES)
    return t


@router.post("/api/tasks/{task_id}/done")
async def task_done(task_id: str, request: Request):
    user = _user(request)
    try:
        t = OPS.alerts.task_done(task_id, user["username"])
    except KeyError:
        raise HTTPException(404, "task not found")
    except PermissionError:
        raise HTTPException(403, "not your task")
    OPS.audit.record(user, "task.done", task_id, {}, _ip(request))
    await OPS.push("task.done", t, roles=ALERT_ROLES)
    return t


# ----------------------------------------------------------------- report (R3.3)
def _csv_safe(v):
    """Spreadsheet apps execute cells starting with = + - @ (CSV injection); prefix them with a quote."""
    return "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


def _ts(t):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t)) if t else ""


@router.get("/api/report")
def report(request: Request):
    return OPS.alerts.report()


@router.get("/api/report.csv")
def report_csv(request: Request):
    r = OPS.alerts.report()
    buf = io.StringIO()
    out = csv.writer(buf)
    row = lambda cells: out.writerow([_csv_safe(c) for c in cells])  # noqa: E731
    row(["section", "feed", "zone", "peak_count", "peak_density_p_m2", "peak_time"])
    for p in r["zone_peaks"]:
        row(["zone_peak", p["camera_id"], p["zone"], round(p["peak_count"]), round(p["peak_density"], 2), _ts(p["peak_at"])])
    row([])
    row(["section", "feed", "zone", "level", "kind", "raised", "acknowledged", "by", "note", "resolved", "notifications"])
    for a in r["alerts"]:
        row(["alert", a["camera_id"], a["zone"], a["level"], a["kind"], _ts(a["raised_at"]), _ts(a["acked_at"]),
                    a["acked_by"] or "", a["note"] or "", _ts(a["resolved_at"]), a["notify_count"]])
    OPS.audit.record(_user(request), "report.export", "csv", {}, _ip(request))
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="aeris_event_report.csv"'})


@router.get("/api/report.pdf")
def report_pdf(request: Request):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    r, ss, buf = OPS.alerts.report(), getSampleStyleSheet(), io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title="AERIS event report")
    style = TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f2937")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTSIZE", (0, 0), (-1, -1), 8)])
    peaks = [["Feed", "Zone", "Peak people", "Peak p/m2", "Time"]] + [
        [p["camera_id"], p["zone"], round(p["peak_count"]), f'{p["peak_density"]:.2f}', _ts(p["peak_at"])] for p in r["zone_peaks"]]
    alerts = [["Feed", "Zone", "Level", "Raised", "Acknowledged", "Note", "Resolved"]] + [
        [a["camera_id"], a["zone"], a["level"], _ts(a["raised_at"]), f'{_ts(a["acked_at"])} {a["acked_by"] or ""}',
         Paragraph((a["note"] or "")[:120], ss["BodyText"]), _ts(a["resolved_at"])] for a in r["alerts"]]
    doc.build([Paragraph("AERIS event report", ss["Title"]), Paragraph(f"Generated {_ts(r['generated_at'])}", ss["Normal"]),
               Spacer(1, 10), Paragraph("Peak count per zone", ss["Heading2"]), Table(peaks, style=style),
               Spacer(1, 10), Paragraph("Alerts", ss["Heading2"]), Table(alerts, style=style, colWidths=[45, 35, 45, 80, 110, 140, 80])])
    OPS.audit.record(_user(request), "report.export", "pdf", {}, _ip(request))
    return Response(buf.getvalue(), media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="aeris_event_report.pdf"'})


# ----------------------------------------------------------------- admin (R4)
@router.get("/api/audit")
def audit(limit: int = 200, action: Optional[str] = None):
    return OPS.audit.list(limit=max(1, min(limit, 1000)), action=action)


@router.get("/api/users")
def users():
    return OPS.users.list()


@router.post("/api/users")
def create_user(body: UserIn, request: Request):
    try:
        OPS.users.create(body.username, body.password, body.role, body.display_name)
    except ValueError as e:
        raise HTTPException(422, str(e))
    OPS.audit.record(_user(request), "user.create", body.username, {"role": body.role}, _ip(request))
    return {"username": body.username, "role": body.role}


@router.get("/api/proof")
def proof():
    p = ROOT / "evidence" / "proof.json"
    data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"checks": [], "note": "run `make proof` to generate"}
    lat = sorted(OPS.latency)
    if lat:
        data["live"] = {"alert_push_latency_p50_s": round(lat[len(lat) // 2], 3),
                        "alert_push_latency_max_s": round(lat[-1], 3), "samples": len(lat)}
    data["feeds"] = [{"feed_id": f["feed_id"], "fps": f["fps"]} for f in OPS.feeds.values()]
    return data


# ----------------------------------------------------------------- pages
@router.get("/ops")
def ops_page():
    return FileResponse(ROOT / "static" / "ops" / "index.html")


@router.get("/field")
def field_page():
    return FileResponse(ROOT / "static" / "field" / "index.html")


@router.get("/field/sw.js")
def field_sw():
    return FileResponse(ROOT / "static" / "field" / "sw.js", media_type="application/javascript",
                        headers={"Service-Worker-Allowed": "/field"})


# ----------------------------------------------------------------- websocket
@router.websocket("/ws")
async def ws(websocket: WebSocket):
    user = OPS.users.check(websocket.cookies.get(SESSION_COOKIE_NAME))
    if user is None:
        await websocket.close(code=4401)
        return
    await websocket.accept()
    OPS.sockets[websocket] = user
    try:
        await websocket.send_text(json.dumps({"event": "hello", "data": user, "server_ts": OPS.clock()}))
        if user["role"] == "field_staff":
            for t in OPS.alerts.tasks_for(user["username"]):
                await websocket.send_text(json.dumps({"event": "task.assigned", "data": t, "server_ts": OPS.clock()}))
        while True:
            if await websocket.receive_text() == "ping":
                await websocket.send_text('{"event":"pong"}')
    except WebSocketDisconnect:
        pass
    finally:
        OPS.sockets.pop(websocket, None)
