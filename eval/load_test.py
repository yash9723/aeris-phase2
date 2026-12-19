"""NFR load test: does a raised alert still reach the control room in < 5 s while the server is busy?

    python eval/load_test.py            # ~4 min; writes evidence/load_test.json
    python eval/load_test.py --quick    # 12 s stages

Traffic copies the real clients, read from the code:
  vision worker    per feed: POST /api/vision/update every frame (16 Hz, as measured in evidence/perf.csv) and an
                   annotated 960x540 JPEG (quality 72) every 2nd frame -> POST /api/vision/frame/{id}
  control room     one WebSocket (gets every feed.update) + per tile a frame.jpg poll, next fetch 90 ms after the
                   last one arrived (static/ops/ops.js)
  field phones     an idle WebSocket each (static/field/field.js)
  probe            runs in its own process with no other load; every 1 s it times one update (the server's own
                   latency, free of client queueing) and every 2 s one zone of a separate feed jumps to a critical density; the clock runs from just
                   before the POST to the moment a control-room WebSocket receives the alert. The probe socket
                   connects LAST, so the server pushes to it after every other screen (worst case in the queue).
The load comes from CLIENT_PROCS processes so the client is not the bottleneck; server and client CPU are
recorded per stage, so the result says which side ran out. Both share this laptop, so the numbers are a floor
on what a dedicated server would do. Asyncio + httpx + websockets (already installed); no load-tool dependency."""
import argparse
import asyncio
import json
import os
import platform
import sys
import threading
import time
from concurrent.futures import ProcessPoolExecutor

import cv2
import httpx
import psutil
import websockets

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from scripts.local_server import local_server, login  # noqa: E402

STAGES = [  # name, feeds, control-room screens, field phones
    ("demo (3 feeds, 5 screens, 20 phones)", 3, 5, 20),
    ("event day (10 feeds, 20 screens, 100 phones)", 10, 20, 100),
    ("stress (20 feeds, 50 screens, 200 phones)", 20, 50, 200),
]
HZ, FRAME_EVERY, TILE_GAP, SETUP_S = 16, 2, 0.09, 12
FEED_PROCS, VIEW_PROCS = 2, 7          # + 1 probe process; the server gets the remaining cores of this laptop
CLIENT_PROCS = 1 + FEED_PROCS + VIEW_PROCS


def pct(xs, p):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(p / 100 * len(xs)))], 4) if xs else None


def ms(xs):
    return {p: (round(1000 * v, 1) if (v := pct(xs, p)) is not None else None) for p in (50, 95, 99)}


def jpeg():
    cap = cv2.VideoCapture(os.path.join(ROOT, "demo", "feeds", "feed_A.mp4"))
    ok, frame = cap.read()
    cap.release()
    return cv2.imencode(".jpg", cv2.resize(frame, (960, 540)), [cv2.IMWRITE_JPEG_QUALITY, 72])[1].tobytes()


def update(feed, zones, density):
    return {"feed_id": feed, "name": feed, "captured_at": time.time(), "fps": HZ, "count": density * 100 * len(zones),
            "frame_w": 960, "frame_h": 540, "blur": True,
            "zones": [{"id": z, "name": z, "count": density * 100, "density": density, "area_m2": 100, "safe": 3.5,
                       "poly": [[0, 0], [1, 0], [1, 1], [0, 1]]} for z in zones]}


async def run_part(url, cookies, token, img, my_feeds, tile_feeds, screens, phones, t0, seconds, probe):
    """One client process' share of the stage. Starts its sockets and tiles now, its feeds at wall time t0."""
    hdr = {"X-Worker-Token": token}
    m = {"update": [], "frame_post": [], "tile": [], "alert": [], "canary": [], "errors": {}, "ws_msgs": 0, "updates_sent": 0,
         "tiles_shown": 0, "lost": 0, "late_setup": False}
    stop = asyncio.Event()
    ws_url = url.replace("http", "ws") + "/ws"

    def err(kind):
        m["errors"][kind] = m["errors"].get(kind, 0) + 1

    async def timed(lst, coro):
        t = time.perf_counter()
        try:
            r = await coro
            if r.status_code >= 400:
                err(f"{r.status_code}")
            else:
                lst.append(time.perf_counter() - t)
            return r
        except httpx.HTTPError as e:
            err(type(e).__name__)

    async def worker(client, fid):
        n, nxt = 0, time.perf_counter()
        while not stop.is_set():
            await timed(m["update"], client.post(url + "/api/vision/update", json=update(fid, ["Z1", "Z2"], 1.0), headers=hdr))
            m["updates_sent"] += 1
            if n % FRAME_EVERY == 0:
                await timed(m["frame_post"], client.post(f"{url}/api/vision/frame/{fid}", content=img, headers=hdr))
            n += 1
            nxt += 1 / HZ
            await asyncio.sleep(max(0, nxt - time.perf_counter()))

    async def tile(client, fid):
        while not stop.is_set():
            r = await timed(m["tile"], client.get(f"{url}/api/feeds/{fid}/frame.jpg", cookies=cookies["supervisor1"]))
            ok = r is not None and r.status_code == 200
            m["tiles_shown"] += ok
            await asyncio.sleep(TILE_GAP if ok else 1.5)

    async def socket(user, on_msg=None, ready=None):
        cookie = "; ".join(f"{k}={v}" for k, v in cookies[user].items())
        try:
            async with websockets.connect(ws_url, additional_headers={"Cookie": cookie}, max_size=None,
                                          open_timeout=20) as ws:
                if ready:
                    ready.set()
                while not stop.is_set():
                    try:
                        raw = await asyncio.wait_for(ws.recv(), 0.5)
                    except asyncio.TimeoutError:
                        continue
                    m["ws_msgs"] += 1
                    if on_msg:
                        on_msg(json.loads(raw))
        except (OSError, websockets.WebSocketException) as e:
            err("ws:" + type(e).__name__)

    limits = httpx.Limits(max_connections=2000, max_keepalive_connections=2000)
    async with httpx.AsyncClient(timeout=20, limits=limits) as client:
        tasks = [asyncio.create_task(socket("field1" if i % 2 else "field2")) for i in range(phones)]
        tasks += [asyncio.create_task(socket("supervisor1" if i % 2 else "operator1")) for i in range(screens)]
        tasks += [asyncio.create_task(tile(client, fid)) for _ in range(screens) for fid in tile_feeds]
        sent = {}

        def on_probe(msg):
            d = msg.get("data") or {}
            if msg.get("event") == "alert.raised" and d.get("camera_id") == "probe" and d.get("zone") in sent:
                m["alert"].append(time.perf_counter() - sent.pop(d["zone"]))

        m["late_setup"] = time.time() > t0 - 2
        await asyncio.sleep(max(0, t0 - 1 - time.time()))   # every part's sockets are in before the probe joins
        if probe:
            ready = asyncio.Event()
            tasks.append(asyncio.create_task(socket("operator1", on_probe, ready)))
            await asyncio.wait_for(ready.wait(), 20)
        await asyncio.sleep(max(0, t0 - time.time()))
        tasks += [asyncio.create_task(worker(client, fid)) for fid in my_feeds]
        t_end, i, cpu0 = time.perf_counter() + seconds, 0, time.process_time()
        while time.perf_counter() < t_end:
            await asyncio.sleep(1)
            if probe:                                       # this process carries no other load: what it sees is the server
                await timed(m["canary"], client.post(url + "/api/vision/update", json=update("canary", ["Z1"], 1.0), headers=hdr))
                if i % 2 == 0:                              # zone ids unique per stage: one open alert per zone
                    z = f"{probe}-P{i}"
                    sent[z] = time.perf_counter()
                    await client.post(url + "/api/vision/update", json=update("probe", [z], 6.0), headers=hdr)
                i += 1
        m["cpu_pct"] = round(100 * (time.process_time() - cpu0) / seconds)
        m["role"] = "probe" if probe else "feeds" if my_feeds else "screens+phones"
        await asyncio.sleep(5 if probe else 0)              # a probe alert later than this counts as lost
        stop.set()
        await asyncio.gather(*tasks, return_exceptions=True)
    m["lost"] = len(sent)
    return m


def part_main(args):
    return asyncio.run(run_part(*args))


def split(n, parts):
    return [n // parts + (i < n % parts) for i in range(parts)]


def run_stage(pool, tag, url, cookies, token, img, feeds, screens, phones, seconds, server_procs):
    fids = [f"load-{i}" for i in range(feeds)]
    with httpx.Client() as c:                               # tiles need a first frame
        for fid in fids:
            c.post(f"{url}/api/vision/frame/{fid}", content=img, headers={"X-Worker-Token": token})
    t0 = time.time() + SETUP_S
    jobs = [(url, cookies, token, img, [], [], 0, 0, t0, seconds, tag)]                  # the unloaded probe
    jobs += [(url, cookies, token, img, fids[i::FEED_PROCS], [], 0, 0, t0, seconds, None)   # vision workers
             for i in range(FEED_PROCS)]
    jobs += [(url, cookies, token, img, [], fids, s, p, t0, seconds, None)                 # screens + phones
             for s, p in zip(split(screens, VIEW_PROCS), split(phones, VIEW_PROCS))]
    futs = [pool.submit(part_main, j) for j in jobs]
    cpu, stop = [], threading.Event()

    def sample():                                           # server CPU, 100 = one core
        for p in server_procs:
            p.cpu_percent()
        while not stop.wait(1):
            if t0 + 1 < time.time() < t0 + seconds - 1:
                cpu.append(sum(p.cpu_percent() for p in server_procs))

    threading.Thread(target=sample, daemon=True).start()
    parts = [f.result() for f in futs]
    stop.set()
    cat = lambda k: [x for p in parts for x in p[k]]
    errors = {}
    for p in parts:
        for k, v in p["errors"].items():
            errors[k] = errors.get(k, 0) + v
    alert = cat("alert")
    server_cpu = round(sum(cpu) / max(1, len(cpu)))
    feed_cpu = max(p["cpu_pct"] for p in parts if p["role"] == "feeds")
    canary, update = ms(cat("canary")), ms(cat("update"))
    lost = sum(p["lost"] for p in parts)
    return {
        "seconds": seconds, "feeds": feeds, "screens": screens, "phones": phones, "client_processes": CLIENT_PROCS,
        "setup_late": any(p["late_setup"] for p in parts),
        "ingest_hz_per_feed": (hz := round(sum(p["updates_sent"] for p in parts) / seconds / feeds, 1)), "target_hz": HZ,
        "full_rate": hz >= 0.9 * HZ,
        "update_ms": update, "canary_update_ms_unloaded_client": canary, "frame_post_ms": ms(cat("frame_post")), "tile_ms": ms(cat("tile")),
        "tile_fps_per_screen_tile": round(sum(p["tiles_shown"] for p in parts) / seconds / max(1, screens * feeds), 1),
        "ws_msgs_per_s": round(sum(p["ws_msgs"] for p in parts) / seconds),
        "requests_per_s": round((len(cat("update")) + len(cat("frame_post")) + len(cat("tile"))) / seconds),
        # Short of 16 Hz: who set the pace? Informational only; the pass/fail is on alerts (see main).
        # client: a feed process (the only ones that set ingest Hz) is pegged near a full core.
        # server: the unloaded probe's canary queues about as long as the loaded clients do (a saturated server
        #   delays everyone; a slow load generator delays only itself).  Otherwise inconclusive.
        # (History: "server CPU >= 85 %" flipped between runs at 81-94 % with the same throughput; replaced 2026-12-19.)
        "bound_by": None if hz >= 0.9 * HZ else "client" if feed_cpu >= 90 else
                    "server" if (canary[95] or 0) >= 0.5 * (update[95] or 0) else "inconclusive",
        "cpu_percent_avg": {"server": server_cpu, "busiest_feed_process": feed_cpu,
                            "by_role": {r: [p["cpu_pct"] for p in parts if p["role"] == r] for r in ("probe", "feeds", "screens+phones")}},
        "alert_s": {"n": len(alert), "lost": lost, "p50": pct(alert, 50), "p95": pct(alert, 95),
                    "max": round(max(alert), 4) if alert else None},
        "errors": errors,
    }


def main(seconds):
    img = jpeg()
    out = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
           "machine": f"{platform.processor() or platform.machine()}, {os.cpu_count()} logical CPUs, "
                      f"{platform.system()} {platform.release()}",
           "server": "1 uvicorn worker (as in docker-compose.yml); load client on the same machine",
           "cpu_note": "100 = one fully used core", "jpeg_bytes": len(img), "stages": {}}
    with local_server() as (url, pw, token), ProcessPoolExecutor(CLIENT_PROCS) as pool:
        server_procs = [p for p in psutil.Process().children(recursive=True)
                        if "uvicorn" in " ".join(p.cmdline())]      # venv launcher + the real interpreter
        list(pool.map(abs, range(CLIENT_PROCS)))                     # start the client processes up front
        cookies = {u: dict(login(url, u, pw).cookies) for u in ("supervisor1", "operator1", "field1", "field2")}
        for k, (name, feeds, screens, phones) in enumerate(STAGES):
            r = run_stage(pool, f"S{k}", url, cookies, token, img, feeds, screens, phones, seconds, server_procs)
            out["stages"][name] = r
            a = r["alert_s"]
            print(f"{name:46} {'full rate' if r['full_rate'] else 'limited by ' + r['bound_by']}  ingest {r['ingest_hz_per_feed']:5}/{HZ} Hz  update p95 {r['update_ms'][95]} ms  "
                  f"canary p50/p95 {r['canary_update_ms_unloaded_client'][50]}/{r['canary_update_ms_unloaded_client'][95]} ms  "
                  f"tile p95 {r['tile_ms'][95]} ms ({r['tile_fps_per_screen_tile']} fps)  CPU {r['cpu_percent_avg']}  "
                  f"alert p50/p95/max {a['p50']}/{a['p95']}/{a['max']} s  lost {a['lost']}  errors {r['errors']}", flush=True)
    # NFR.1b is about alerts, measured by the unloaded probe, so the verdict is on alerts alone; bound_by only says
    # which side limited ingest Hz in a stage.
    out["pass"] = all(s["alert_s"]["n"] and not s["alert_s"]["lost"] and s["alert_s"]["p95"] < 5
                      for s in out["stages"].values())
    with open(os.path.join(ROOT, "evidence", "load_test.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print("PASS" if out["pass"] else "FAIL", "- in every stage alerts arrived, p95 < 5 s, nothing lost")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    main(12 if ap.parse_args().quick else 45)
