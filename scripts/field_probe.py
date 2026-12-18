"""Headless field-staff client: logs in, waits for task.assigned on /ws, posts the delivery receipt
and prints dispatch -> phone latency. Used for the R3.2 (<10 s, target p95 < 1 s) measurement.

    python scripts/field_probe.py --user field1 --seconds 120
"""
import argparse, asyncio, json, os, sys, time
import requests, websockets

ENV = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
if os.path.exists(ENV):
    for line in open(ENV, encoding="utf-8"):
        if "=" in line and not line.lstrip().startswith("#"):
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip())


async def main(a):
    s = requests.Session()
    r = s.post(f"{a.server}/login", json={"username": a.user, "password": os.environ["DEMO_PASSWORD"]}, timeout=5)
    r.raise_for_status()
    cookie = "; ".join(f"{k}={v}" for k, v in s.cookies.items())
    lat = []
    async with websockets.connect(a.server.replace("http", "ws", 1) + "/ws", additional_headers={"Cookie": cookie}) as ws:
        end = time.time() + a.seconds
        while time.time() < end and (not a.count or len(lat) < a.count):
            try:
                m = json.loads(await asyncio.wait_for(ws.recv(), timeout=max(0.1, end - time.time())))
            except asyncio.TimeoutError:
                break
            if m.get("event") == "task.assigned" and not m["data"].get("delivered_at"):
                t = s.post(f"{a.server}/api/tasks/{m['data']['id']}/delivered", timeout=5).json()
                lat.append(t["delivered_at"] - t["created_at"])
                print(f"task {t['id']} delivered in {lat[-1]*1000:.0f} ms: {t['text']}", flush=True)
    if lat:
        lat.sort()
        print(json.dumps({"n": len(lat), "p50_s": round(lat[len(lat)//2], 3), "p95_s": round(lat[int(len(lat)*.95) - (len(lat) >= 20)], 3), "max_s": round(lat[-1], 3)}))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default="http://127.0.0.1:8000")
    ap.add_argument("--user", default="field1")
    ap.add_argument("--seconds", type=float, default=120)
    ap.add_argument("--count", type=int, default=0)
    asyncio.run(main(ap.parse_args()))
