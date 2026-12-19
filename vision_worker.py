"""R1 multi-feed vision worker (M1) + R2.4 flow arrows + R3.4 privacy blur.

One process reads every feed, runs DM-Count for all of them in ONE batched fp16 GPU pass,
sums the density map inside each zone polygon, estimates crowd flow with Farneback optical
flow, blurs faces (detection only, never recognition), draws the overlay and posts
results to the server.

    python vision_worker.py                       # all feeds in config/feeds.json
    python vision_worker.py --seconds 60 --perf   # measure, write evidence/perf.csv
    python vision_worker.py --drill feed-B:B1     # labelled synthetic surge for drills/demos
"""
import argparse
import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
import time
from pathlib import Path

import cv2
import numpy as np
import requests
import torch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from dm_count.models import vgg19  # noqa: E402

LEVEL_BGR = {"normal": (90, 200, 90), "watch": (0, 210, 255), "warning": (0, 140, 255), "critical": (40, 40, 230)}
RATIOS = (("critical", 1.4), ("warning", 1.0), ("watch", 0.7))


def level_for(density, safe):
    return next((n for n, r in RATIOS if density >= r * safe), "normal")


def load_env():
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, _, v = line.partition("=")
                os.environ.setdefault(k.strip(), v.strip())


# ------------------------------------------------------------------ feed reader
class Feed:
    """Reads a video file (looped, real-time paced) or a stream; keeps only the newest frame."""

    def __init__(self, cfg, out_w, out_h):
        self.cfg, self.id, self.name = cfg, cfg["id"], cfg["name"]
        src = str(cfg["source"])
        self.src = src if src.startswith(("rtsp:", "rtmp:", "http")) or src.isdigit() else str(ROOT / src)
        self.out_w, self.out_h = out_w, out_h
        self.latest, self.captured_at, self.seq = None, 0.0, 0
        self.lock, self.stop = threading.Lock(), False
        self.prev_gray, self.processed = None, 0
        self.arrows, self.speed, self.faces, self.busy, self.grays = [], 0.0, [], False, []
        threading.Thread(target=self._run, daemon=True, name=f"read-{self.id}").start()

    def _open(self):
        return cv2.VideoCapture(int(self.src) if self.src.isdigit() else self.src)

    def _run(self):
        cap = self._open()
        fps = cap.get(cv2.CAP_PROP_FPS) or 25
        is_file = Path(self.src).exists()
        t0, n = time.time(), 0
        while not self.stop:
            ok, frame = cap.read()
            if not ok:
                if is_file:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                time.sleep(0.5)
                cap = self._open()
                continue
            frame = cv2.resize(frame, (self.out_w, self.out_h), interpolation=cv2.INTER_AREA)
            with self.lock:
                self.latest, self.captured_at, self.seq = frame, time.time(), self.seq + 1
            if is_file:  # play files at native speed, like a live camera
                n += 1
                delay = t0 + n / fps - time.time()
                if delay > 0:
                    time.sleep(delay)

    def grab(self):
        with self.lock:
            return self.latest, self.captured_at, self.seq


# ------------------------------------------------------------------ geometry
def zone_masks(zones, w, h):
    masks = []
    for z in zones:
        m = np.zeros((h, w), np.uint8)
        pts = (np.array(z["poly"], np.float32) * [w, h]).astype(np.int32)
        cv2.fillPoly(m, [pts], 1)
        masks.append(m.astype(bool))
    return masks


def flow_arrows(prev_gray, gray, grid=(6, 4)):
    """Farneback dense flow averaged per grid cell, minus the global median (drone drift / ego-motion).

    Returns [(cx, cy, dx, dy)] with dx, dy in frame fractions over the frame gap, and the mean
    crowd speed in pixels. Cells with little texture (water, sky) are left out.
    """
    flow = cv2.calcOpticalFlowFarneback(prev_gray, gray, None, 0.5, 3, 15, 3, 5, 1.2, 0)
    flow -= np.median(flow.reshape(-1, 2), axis=0)          # ego-motion compensation
    tex = cv2.Laplacian(gray, cv2.CV_32F)
    h, w = gray.shape
    gx, gy = grid
    out = []
    for j in range(gy):
        for i in range(gx):
            ys, xs = slice(j * h // gy, (j + 1) * h // gy), slice(i * w // gx, (i + 1) * w // gx)
            if float(np.abs(tex[ys, xs]).mean()) < 4.0:
                continue
            cell = flow[ys, xs]
            out.append(((i + 0.5) / gx, (j + 0.5) / gy, float(cell[..., 0].mean()) / w, float(cell[..., 1].mean()) / h))
    return out, float(np.linalg.norm(flow, axis=2).mean())


# ------------------------------------------------------------------ worker
class Worker:
    def __init__(self, a):
        self.a = a
        cfg = json.loads((ROOT / a.feeds).read_text(encoding="utf-8"))
        self.ow, self.oh = 960, 540                    # display / annotation size
        self.iw, self.ih = a.infer_w, a.infer_h        # model input size
        self.feeds = [Feed(f, self.ow, self.oh) for f in cfg["feeds"]][: a.max_feeds or None]
        self.device = torch.device(a.device)
        model = vgg19(pretrained=False)
        model.load_state_dict(torch.load(ROOT / "dm_count/pretrained_models/model_nwpu.pth", map_location="cpu", weights_only=True))
        self.fp16 = a.fp16 and self.device.type == "cuda"
        self.model = (model.half() if self.fp16 else model).to(self.device).eval()
        if self.device.type == "cuda":
            torch.backends.cudnn.benchmark = True
        self.mean = torch.tensor([0.485, 0.456, 0.406], device=self.device).view(1, 3, 1, 1)
        self.std = torch.tensor([0.229, 0.224, 0.225], device=self.device).view(1, 3, 1, 1)
        self.masks = {}  # built from the real density-map shape on first use (VGG pooling floors odd sizes)
        self.face = None
        yunet = ROOT / "dm_count/pretrained_models/face_yunet.onnx"
        if a.blur and yunet.exists():  # one detector per feed: FaceDetectorYN is not thread-safe (shared one
            self.face = {f.id: cv2.FaceDetectorYN.create(str(yunet), "", (self.ow, self.oh), 0.6, 0.3, 50)
                         for f in self.feeds}  # corrupted the heap when two feeds annotated at once)
        self.pending, self.cv = {}, threading.Condition()  # newest payload per endpoint
        for _ in range(3):
            threading.Thread(target=self._sender, daemon=True).start()
        self.drill = dict(d.split(":") for d in a.drill) if a.drill else {}
        self.t_start = time.time()
        self.last_seq = {f.id: -1 for f in self.feeds}
        self.pool = ThreadPoolExecutor(max_workers=len(self.feeds))  # per-feed CPU post-processing

    def _sender(self):
        """Newest-wins delivery: a stale update is overwritten, never queued, so lag can't build up."""
        session = requests.Session()
        session.headers["X-Worker-Token"] = os.getenv("WORKER_TOKEN", "")
        while True:
            with self.cv:
                while not self.pending:
                    self.cv.wait()
                key = next(iter(self.pending))        # oldest slot first (fair), newest payload
                kind, path, payload = self.pending.pop(key)
            try:
                if kind == "json":
                    session.post(self.a.server.rstrip("/") + path, json=payload, timeout=2)
                else:
                    session.post(self.a.server.rstrip("/") + path, data=payload,
                                 headers={"Content-Type": "image/jpeg"}, timeout=2)
            except requests.RequestException:
                pass

    def _send(self, kind, path, payload, feed_id):
        with self.cv:
            self.pending[(kind, feed_id)] = (kind, path, payload)
            self.cv.notify()

    def infer(self, frames):
        x = np.stack([cv2.resize(f, (self.iw, self.ih), interpolation=cv2.INTER_AREA)[..., ::-1] for f in frames])
        t = torch.from_numpy(np.ascontiguousarray(x)).to(self.device, non_blocking=True).permute(0, 3, 1, 2)
        t = (t.float() / 255.0 - self.mean) / self.std
        with torch.inference_mode():
            mu, _ = self.model(t.half() if self.fp16 else t)
        return mu[:, 0].float().cpu().numpy()  # (B, H/8, W/8) people per cell

    def drill_extra(self, feed_id, zone):
        """DRILL ONLY (labelled on screen and in the API): adds synthetic people to one zone so its
        density ramps linearly to 1.6x the safe density over --drill-minutes. Real counts are unchanged."""
        if self.drill.get(feed_id) != zone["id"]:
            return 0.0
        ramp = min(1.0, (time.time() - self.t_start) / (60.0 * self.a.drill_minutes))
        return ramp * 1.6 * zone["safe"] * zone["area_m2"]

    def step(self):
        batch = []
        for f in self.feeds:
            frame, cap_t, seq = f.grab()
            if frame is not None and seq != self.last_seq[f.id]:
                batch.append((f, frame, cap_t))
                self.last_seq[f.id] = seq
        if not batch:
            time.sleep(0.003)
            return 0
        for (f, frame, cap_t), dm in zip(batch, self.infer([b[1] for b in batch])):
            f.processed += 1
            self.publish(f, frame, cap_t, dm)
        return len(batch)

    def publish(self, f, frame, cap_t, dm):
        """Cheap per-frame work stays on the GPU loop; flow + overlay run on a per-feed thread."""
        zones = []
        if f.id not in self.masks or self.masks[f.id][0].shape != dm.shape:
            self.masks[f.id] = zone_masks(f.cfg["zones"], dm.shape[1], dm.shape[0])
        for z, m in zip(f.cfg["zones"], self.masks[f.id]):
            cnt = float(dm[m].sum()) + self.drill_extra(f.id, z)
            zones.append({"id": z["id"], "name": z["name"], "count": round(cnt, 1), "density": round(cnt / z["area_m2"], 3),
                          "area_m2": z["area_m2"], "safe": z["safe"], "poly": z["poly"]})
        fps = f.processed / max(time.time() - self.t_start, 1e-6)
        total = float(dm.sum())
        if self.a.server:
            self._send("json", "/api/vision/update", {
                "feed_id": f.id, "name": f.name, "captured_at": cap_t, "fps": fps, "count": total,
                "frame_w": self.ow, "frame_h": self.oh, "zones": zones, "blur": self.face is not None,
                "flow": {"arrows": f.arrows, "mean_speed_px": f.speed}, "drill": f.id in self.drill}, f.id)
        if not f.busy:
            f.busy = True
            send = bool(self.a.server) and f.processed % self.a.frame_every == 0
            self.pool.submit(self._post, f, frame, dm, zones, fps, total, send)

    def _post(self, f, frame, dm, zones, fps, total, send):
        try:
            gray = cv2.cvtColor(cv2.resize(frame, (192, 108)), cv2.COLOR_BGR2GRAY)
            now = time.time()
            f.grays = [(t, g) for t, g in (f.grays or []) if now - t < 1.0] + [(now, gray)]
            old = next((g for t, g in f.grays if now - t >= 0.5), None)   # flow over ~0.5 s
            if old is not None:
                f.arrows, f.speed = flow_arrows(old, gray)
            if send:
                self._send("jpeg", f"/api/vision/frame/{f.id}", self.annotate(f, frame, dm, zones, f.arrows, fps, total), f.id)
        finally:
            f.busy = False

    def annotate(self, f, frame, dm, zones, arrows, fps, total):
        img = frame.copy()
        if self.face is not None:  # R3.4 privacy: blur faces, never identify
            if f.processed % 3 == 0 or not len(f.faces):  # faces move slowly: detect every 3rd frame
                _, det = self.face[f.id].detect(img)
                f.faces = [] if det is None else det[:, :4].astype(int)
            for x, y, w, h in f.faces:
                x0, y0, x1, y1 = max(x - w // 4, 0), max(y - h // 4, 0), x + w * 5 // 4, y + h * 5 // 4
                if x1 > x0 and y1 > y0:
                    img[y0:y1, x0:x1] = cv2.GaussianBlur(img[y0:y1, x0:x1], (0, 0), 9)
        heat = cv2.resize(dm, (self.ow, self.oh), interpolation=cv2.INTER_LINEAR)
        heat = np.clip(heat / max(float(np.percentile(dm, 99.5)), 1e-3) * 255, 0, 255).astype(np.uint8)
        alpha = (heat.astype(np.float32) / 255.0 * 0.55)[..., None]
        img = (img * (1 - alpha) + cv2.applyColorMap(heat, cv2.COLORMAP_INFERNO) * alpha).astype(np.uint8)
        for z in zones:
            pts = (np.array(z["poly"], np.float32) * [self.ow, self.oh]).astype(np.int32)
            col = LEVEL_BGR[level_for(z["density"], z["safe"])]
            cv2.polylines(img, [pts], True, col, 2, cv2.LINE_AA)
            cx, cy = pts.mean(axis=0).astype(int)
            label = f'{z["id"]} {z["count"]:.0f} | {z["density"]:.2f}/m2'
            cv2.putText(img, label, (cx - 60, cy), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3, cv2.LINE_AA)
            cv2.putText(img, label, (cx - 60, cy), cv2.FONT_HERSHEY_SIMPLEX, 0.5, col, 1, cv2.LINE_AA)
        for cx, cy, dx, dy in arrows:  # R2.4 crowd-flow arrows, length ~ speed
            if abs(dx) + abs(dy) < 1.5e-3:   # ignore sub-pixel jitter
                continue
            p0 = (int(cx * self.ow), int(cy * self.oh))
            p1 = (int(p0[0] + dx * self.ow * 8), int(p0[1] + dy * self.oh * 8))
            cv2.arrowedLine(img, p0, p1, (255, 255, 255), 3, cv2.LINE_AA, tipLength=0.35)
            cv2.arrowedLine(img, p0, p1, (255, 170, 0), 1, cv2.LINE_AA, tipLength=0.35)
        hud = f"{f.name}  |  {total:.0f} people  |  {fps:.1f} fps" + ("  |  DRILL: synthetic surge" if f.id in self.drill else "")
        cv2.rectangle(img, (0, 0), (self.ow, 30), (20, 20, 20), -1)
        cv2.putText(img, hud, (10, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
        return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 72])[1].tobytes()

    def run(self, seconds=0, perf_path=None):
        while any(f.grab()[0] is None for f in self.feeds):
            time.sleep(0.05)
        for _ in range(5):  # cudnn autotune + allocator warm-up, excluded from the fps measurement
            self.infer([f.grab()[0] for f in self.feeds])
        self.t_start = time.time()
        for f in self.feeds:
            f.processed = 0
        last_print = time.time()
        while not seconds or time.time() - self.t_start < seconds:
            self.step()
            if time.time() - last_print > 5:
                last_print = time.time()
                el = last_print - self.t_start
                print("  ".join(f"{f.id}: {f.processed / el:5.1f} fps" for f in self.feeds), flush=True)
        el = time.time() - self.t_start
        res = [(f.id, f.processed, round(f.processed / el, 2)) for f in self.feeds]
        if perf_path:
            gpu = torch.cuda.get_device_name(0) if self.device.type == "cuda" else "cpu"
            new = not Path(perf_path).exists()
            with open(perf_path, "a", encoding="utf-8") as fh:
                if new:
                    fh.write("timestamp,device,fp16,infer_size,feeds,with_server,feed_id,frames,seconds,fps\n")
                for fid, n, fps in res:
                    fh.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')},{gpu},{self.fp16},{self.iw}x{self.ih},"
                             f"{len(self.feeds)},{bool(self.a.server)},{fid},{n},{el:.1f},{fps}\n")
        return res


def main():
    load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--feeds", default="config/feeds.json")
    ap.add_argument("--server", default=os.getenv("AERIS_SERVER", "http://127.0.0.1:8000"), help="'' to run offline")
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--fp16", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--infer-w", type=int, default=640)
    ap.add_argument("--infer-h", type=int, default=360)
    ap.add_argument("--blur", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--frame-every", type=int, default=2, help="send every Nth annotated frame to the dashboard")
    ap.add_argument("--max-feeds", type=int, default=0)
    ap.add_argument("--drill", nargs="*", default=[], help="feed:zone pairs that get a labelled synthetic surge")
    ap.add_argument("--drill-minutes", type=float, default=6.0, help="ramp time of the drill surge")
    ap.add_argument("--seconds", type=float, default=0)
    ap.add_argument("--perf", action="store_true", help="append per-feed fps to evidence/perf.csv")
    a = ap.parse_args()
    res = Worker(a).run(a.seconds, str(ROOT / "evidence" / "perf.csv") if a.perf else None)
    print("RESULT", res)


if __name__ == "__main__":
    main()
