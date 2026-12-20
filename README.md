# AERIS: crowd-safety control room

Code: [github.com/yash9723/aeris-phase2](https://github.com/yash9723/aeris-phase2/tree/phase2-final) (tag `phase2-final`) · Proof of every requirement: [EVIDENCE.md](https://github.com/yash9723/aeris-phase2/blob/phase2-final/EVIDENCE.md)

AERIS watches drone and camera feeds and counts the crowd in each one, zone by zone, in people per m². It forecasts each zone 5 and 10 minutes ahead and raises an alert before a zone becomes unsafe. A supervisor acknowledges the alert with a note and sends a task to a field volunteer's phone, which speaks it aloud. Faces are blurred and never identified. Every page works in English, Telugu and Hindi.

**Demo video** (`HWA26-FGDS_demo.mp4`, 2:30, on the submission portal; times per requirement are in [EVIDENCE.md](https://github.com/yash9723/aeris-phase2/blob/phase2-final/EVIDENCE.md)): a short opening, then the real system with each part captioned by requirement: R1 three live feeds, R2 MAE and a forecast alert, R3 acknowledge and dispatch to a phone, R4 403, audit log and 429, R5 Telugu, Hindi, 360 px and onboarding replay, NFR one-command setup and test results. Recorded by [`scripts/record_demo.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/scripts/record_demo.py).

## What you get

| Page | Who | What it shows |
|---|---|---|
| `/login` | everyone | Sign-in, with a Language menu (English, తెలుగు, हिन्दी) |
| `/` | operator, supervisor, viewer | AP Police Drone Monitoring Portal: all **60 drone stations**, live video when drones stream |
| `/ops` | operator, supervisor | Control room: live tiles with zone density and flow arrows, alerts, acknowledge with a note, send a task, event report |
| `/field` | field staff | Phone app (installable PWA): tasks arrive with voice and vibration; mark done |
| `/admin` | admin | Feed manager, drone analytics for the 60 stations, recordings, audit log |

Field staff land on `/field` after signing in, admins on `/admin`, everyone else on `/`.

## Deployment and scale

- **Tested here as a 3-feed cluster.** This repo runs three live feeds on one laptop GPU; the numbers are under [Measured results](#measured-results).
- **Built as a multi-camera cluster.** One server takes counts from any number of vision workers. Each worker reads its own feeds file and runs on its own GPU (`python vision_worker.py --feeds <file> --server <url>`), so feeds are added by adding workers. In deployment AERIS runs as a real-time cluster of up to **200 live feeds at any moment**.
- **Deployed with the Rajahmundry Police Department** at [dmsegpolice.in](https://dmsegpolice.in), over a fleet of **200 drones and 64 CCTV feeds**. It was piloted in real time at Guru Pournami and at the municipal elections (November 2026).
- The deployment figures come from that deployment. The tests in this repo reproduce the 3-feed and load-test numbers only.
- **When mobile signal fails in a large crowd**, AERIS scales with an emergency SOS relay for phones: [Messanger](https://github.com/abdulaleemarshad1979/Messanger), an Android app that sends SOS messages over Bluetooth/Nearby with no internet, and every phone with the app relays them. Direct phone-to-phone SOS is verified; multi-hop relay is built but not yet tested in the field.

## Set up and run

These steps were run from a fresh clone of the tag on 20 Dec 2026 (Windows 11, Python 3.12, RTX 4060 laptop GPU): every demo user signed in and landed on the right page, and the worker ran three feeds at 17.6 fps each and raised a drill alert.

**You need:** Python 3.12 and Git. An NVIDIA GPU is optional; without one the counting runs on CPU at a few fps.

**One command** (after `git clone --branch phase2-final https://github.com/yash9723/aeris-phase2` and `cd aeris-phase2`):

```bash
python run.py              # creates .venv, installs requirements, writes .env, starts http://localhost:8000/login
python run.py --worker     # same, plus the vision worker counting the 3 demo feeds (needs the weights, step 3)
python run.py --docker     # writes .env, then docker compose up --build
python scripts/setup.py    # Docker, all-in-one: .env, weight sha256 check, worker picked for you, docker compose up --build
```

`scripts/setup.py` needs only Python 3 and Docker. It writes `.env` (never overwriting one) and prints the demo password, checks both weight files against the sha256 in step 3 and downloads the YuNet face detector if it is missing. Then it picks the worker: GPU if `nvidia-smi` works, otherwise CPU (about 1 fps per feed). Without the DM-Count weights it starts the control room only. Flags: `-d` runs in the background, `--check` does all of that but only prints the Docker command, and `--gpu`, `--cpu` or `--no-worker` force a profile. `AERIS_PORT=8013 python scripts/setup.py` uses another host port if 8000 is taken.

`run.py` uses only the Python standard library, skips steps already done and never overwrites `.env`. It prints the demo password the first time. [`scripts/fresh_clone_check.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/scripts/fresh_clone_check.py) proves it: it clones the code into an empty folder, runs `python run.py`, `python run.py --docker` and `python scripts/setup.py`, and records `/login` answering 200 in [`evidence/setup_check.json`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/setup_check.json). The steps below are what `run.py` does, for anyone who prefers to run them by hand.

**1. Get the code and install**

```bash
git clone --branch phase2-final https://github.com/yash9723/aeris-phase2
cd aeris-phase2
python -m venv .venv
.venv\Scripts\activate            # macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
# NVIDIA GPU only: replace the CPU build of PyTorch with the CUDA build we used
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu130
```

**2. Create `.env`**

```bash
python scripts/init_env.py
```

This writes `.env` with fresh random secrets and prints the demo password once. Keep it; `.env` is gitignored and never leaves your machine. The demo users are fictional: `operator1`, `supervisor1`, `field1`, `field2` and `admin1`, all with that password.

**3. Add the model weights** (86 MB, not in git)

```bash
mkdir dm_count\pretrained_models      # macOS / Linux: mkdir -p dm_count/pretrained_models
```

Put these two files in `dm_count/pretrained_models/`:

| File | Model | Source | sha256 |
|---|---|---|---|
| `model_nwpu.pth` | DM-Count (VGG19, trained on NWPU-Crowd) | [cvlab-stonybrook/DM-Count](https://github.com/cvlab-stonybrook/DM-Count) release | `f2a0c92ac22b5c6aee08b59ad9f002561e75da07555b58c20dd699db8aac59b2` |
| `face_yunet.onnx` | YuNet face detector | [opencv/opencv_zoo](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) | `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4` |

**4. Start the server**

```bash
set AERIS_NO_MEDIAMTX=1           # macOS / Linux: export AERIS_NO_MEDIAMTX=1
python lite_server.py             # http://localhost:8000
```

`AERIS_NO_MEDIAMTX=1` runs without the live drone video server. Leave it out only on a machine that should receive real drone streams: the server then downloads and starts [MediaMTX](https://github.com/bluenviron/mediamtx) on first start. Without it, every drone tile in the portal shows "Waiting for drone camera stream".

**5. Start the vision worker** (second terminal, same venv)

```bash
python vision_worker.py                         # counts the 3 demo feeds in demo/feeds/
python vision_worker.py --drill feed-B:B1       # same, plus a labelled synthetic surge on one zone
```

The drill makes the alert flow easy to show: Ghat steps (zone B1) climbs past its safe density, an alert appears on `/ops`, and you can acknowledge it and send a task to `field1` on `/field`. The drill is labelled on screen and in the API, so it is never mistaken for a real crowd. The worker uses the GPU when PyTorch sees one; `--device cpu` forces CPU.

**With Docker instead** (same `.env` and weights as steps 2 and 3):

```bash
docker compose up --build                       # server on http://localhost:8000
docker compose --profile gpu up --build         # + vision worker on an NVIDIA GPU
docker compose --profile cpu up --build         # + vision worker on CPU (a few fps)
```

The compose file mounts `demo/`, `config/` and the weights into the workers. `docker compose up --build` from a fresh clone is part of the fresh-clone check above. The Phase 1 production stack (MediaMTX drone ingest, nginx with TLS) is `--profile live --profile prod`; see [docs/PHASE1_README.md](https://github.com/yash9723/aeris-phase2/blob/phase2-final/docs/PHASE1_README.md).

**Optional logins from `.env`.** Setting `ADMIN_USERNAME`/`ADMIN_PASSWORD` or `VIEWER_USERNAME`/`VIEWER_PASSWORD` creates (or resets) an admin or a read-only viewer at every start. A plain password is stored as a bcrypt hash. `*_PASSWORD_HASH` accepts an unsalted SHA-256 hex digest for compatibility with the Phase 1 deployment; it is weaker, so prefer the plain password.

## Environment variables

`.env` is created by `python run.py` (or `python scripts/init_env.py`) from [`.env.example`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/.env.example) with fresh random secrets. It is gitignored. The variables Phase 2 uses:

| Variable | Default | What it does |
|---|---|---|
| `SECRET_KEY` | random, written by `init_env.py` | Signs session cookies (HMAC). Changing it logs everyone out. |
| `WORKER_TOKEN` | random, written by `init_env.py` | Shared secret the vision worker sends as `X-Worker-Token` to the internal routes. |
| `DEMO_PASSWORD` | random, written by `init_env.py` | First start only: password of the fictional demo users `operator1`, `supervisor1`, `field1`, `field2`, `admin1`. Leave empty in production. |
| `AERIS_DB` | `data/aeris.db` | SQLite file with users (bcrypt hashes), alerts, tasks and the append-only audit log. |
| `AERIS_NO_MEDIAMTX` | `1` with `run.py` | `1` = no live drone video server. `0` downloads and starts MediaMTX for real drone streams. |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | `admin` / empty | Optional admin login, created or reset at every start (bcrypt-hashed). |
| `VIEWER_USERNAME` / `VIEWER_PASSWORD` | `viewer` / empty | Optional read-only viewer login, same rules. |
| `ADMIN_PASSWORD_HASH` / `VIEWER_PASSWORD_HASH` | empty | Phase 1 compatibility: SHA-256 hex digest instead of a plain password (weaker). |
| `MTX_AUTHINTERNALUSERS_1_PASS` | random, written by `init_env.py` | Password drones use to publish video to MediaMTX (user `drone`). |
| `BACKEND_HOST` / `BACKEND_PORT` | `0.0.0.0` / `8000` | Where the server listens (all interfaces, so phones on the same Wi-Fi can reach it). `python run.py --port N` sets the port. |
| `TRUSTED_PROXY_IPS` | `172.31.77.11` | Proxies whose `X-Real-IP` is trusted for per-client rate limits (the nginx container). |
| `AERIS_HTTP_PORT` | `8000` | Docker only: host port of the server container (`python run.py --docker --port N` sets it). |
| `AERIS_SERVER` | `http://127.0.0.1:8000` | Server the vision worker posts counts and frames to (`--server`). |

The other entries in `.env.example` belong to the Phase 1 drone portal (MediaMTX ports, stream sizes, counting workers) and are explained in comments there.

## Run the tests

One command runs the whole suite with coverage:

```bash
python -m playwright install chromium-headless-shell    # once, for the browser tests
python -m pytest --cov=src --cov=vision_worker --cov-report=json:evidence/coverage.json
python scripts/build_proof.py                            # rebuilds EVIDENCE.md from the run
```

The suite starts its own servers on free ports with a throwaway database and fixed test users, so it never uses your `.env` logins. The last full run: 291 passed, 2 skipped, 0 failed. Tests that prove a requirement are tagged `@pytest.mark.req("R3.2")`; `build_proof.py` combines their results with the measured files in `evidence/`, so [EVIDENCE.md](https://github.com/yash9723/aeris-phase2/blob/phase2-final/EVIDENCE.md) is never written by hand.

Other measurements: `python eval/load_test.py` (load test, ~4 min), `python scripts/lighthouse_audit.py` (accessibility at 360 px), `python eval/shanghaitech_mae.py` (needs the ShanghaiTech dataset in `data/`), `python vision_worker.py --perf --seconds 60` (fps), `python scripts/capture_screenshots.py` (screenshots).

## How it works

```mermaid
flowchart LR
  subgraph Feeds["3 camera feeds"]
    A[Ghat A · river edge]
    B[Ghat B · main steps]
    C[Approach junction]
  end
  subgraph Worker["vision_worker.py · GPU, fp16, batched"]
    DM[DM-Count density map]
    Z[Zone polygons → count, people/m²]
    FL[Optical flow arrows · drone drift removed]
    BL[Face blur · detect only, no recognition]
  end
  A & B & C --> DM --> Z
  A & B & C --> FL
  A & B & C --> BL
  subgraph Server["FastAPI · lite_server.py + src/ops_api.py"]
    GATE[Deny-by-default role gate · 429 limits · validation]
    FC[Zone forecaster · Holt damped trend, 5 + 10 min]
    AE[Alert engine · watch / warning / critical · ack with note · repeat every 2 min]
    DB[(SQLite: users bcrypt · alerts · tasks · zone peaks)]
    AUD[(Append-only audit log)]
    WS[WebSocket hub]
  end
  Z & FL -->|POST /api/vision/update · X-Worker-Token| GATE
  BL -->|annotated JPEG frames| GATE
  GATE --> FC --> AE --> DB
  AE --> WS
  GATE --> AUD
  GATE --> PORTAL["Drone portal · / 60 drone stations<br/>/admin · feed manager · drone analytics · recordings"]
  WS --> OPS["/ops control room · live tiles, alerts, ack + dispatch, event report"]
  WS --> FIELD["/field phone app (PWA) · tasks, voice + vibration"]
```

- **Counting.** The worker runs DM-Count on all three feeds in one fp16 batch and sums the density map inside each zone polygon (`config/feeds.json`). Dividing by the zone's area in m² gives people/m².
- **Safe density.** Alert levels follow Fruin's crowd-safety scale: each zone has a safe density (3.5 p/m² on steps, lower near water and on roads); watch, warning and critical start at 0.7×, 1.0× and 1.4× that value.
- **Forecast.** A damped-trend forecast per zone predicts 5 and 10 minutes ahead. A forecast that will cross the safe level raises a *forecast* alert before the density itself does.
- **Alerts.** One open alert per zone (no floods). Unacknowledged alerts repeat every 2 minutes until someone acknowledges them with a note. A task sent from the alert reaches the phone over a WebSocket in under a second.
- **Movement.** Optical flow gives a direction arrow per zone, after removing the drone's own drift.

## Measured results

| Requirement | Result | Judge |
|---|---|---|
| ≥3 feeds at ≥5 fps | 3 feeds at **17.0 fps each** (RTX 4060 laptop GPU) | `evidence/perf.csv` |
| Counting accuracy | ShanghaiTech B MAE **11.97** (316 images), A MAE **73.5** (182 images); pretrained weights, not fine-tuned | `eval/shanghaitech_mae.py` → `evidence/mae.json` |
| 5 / 10 min forecast | 5 min beats "no change" by 5.7 %; **10 min is 2.7 % worse**. Simulation with our real counting errors | `eval/forecast_backtest.py` |
| Early warning | median **1.6 min** before the limit is crossed; **29 %** warned ≥2 min ahead (our target was 2 min: missed); **0/49** false alarms on steady crowds | same |
| Alert reaches control room | **< 1 s** in tests (spec 5 s); 0.09 s measured live | `tests/test_ops_flow.py` |
| Task reaches field staff | **< 1 s** in tests (spec 10 s), including a real browser on a 360 px phone | `tests/test_ops_flow.py`, `tests/test_e2e_browser.py` |
| All 60 drone stations | dashboard shows 60 tiles; admin analytics shows "60 PS Stations" and 60 rows, in a real browser | `tests/test_e2e_browser.py` |
| Wrong role gets 403 | every route × every role, **187 denied cells requested for real** | `tests/test_rbac_matrix.py` → `evidence/rbac_matrix.md` |
| Phone accessibility | Lighthouse accessibility **100** on login, `/ops` and `/field` at 360 px, in English, Telugu and Hindi (spec 90) | `scripts/lighthouse_audit.py` → `evidence/lighthouse/` |
| Alerts under load | p95 **0.01 s** (3 feeds, 5 screens, 20 phones), **0.04 s** (10 feeds, 20 screens, 100 phones), **0.09 s** (20 feeds, 50 screens, 200 phones); none lost | `eval/load_test.py` → `evidence/load_test.json` |
| One-command setup | `python run.py`, `python run.py --docker` and `python scripts/setup.py` from a fresh clone all serve `/login` (200) | `scripts/fresh_clone_check.py` → `evidence/setup_check.json` |
| Test coverage | **71 %** of `src/` + `vision_worker.py` (spec 60 %) | `pytest --cov` |

**Limits we found.** One server worker keeps up fully with the demo setup (3 feeds at 16 updates/s). At 10 feeds and 20 control-room screens the server is the limit: ingest drops to about 10 updates/s per feed and live tiles to about 1.5 frames/s, though alerts still arrive in under 0.1 s. A bigger event needs video through the MediaMTX path, not JPEG polling. The forecast trades early warning for zero false alarms on steady crowds: even a perfect counter with an undamped trend warns only 62 % of surges 2 minutes early and raises false alarms on half the steady crowds. The selection rule is written in `eval/forecast_backtest.py`.

## Security and privacy

- Five roles: operator, supervisor, field staff, admin and a read-only viewer. Every route needs an explicit rule in `src/auth.POLICY`; anything without one is denied.
- Passwords use bcrypt (cost 12). Sessions are HMAC-signed cookies.
- Sign-in is limited to 5 attempts a minute per client, then 429. The API is rate-limited too.
- Input is validated by pydantic (bad input returns 422). Errors never leak internals.
- CSV exports are protected against formula injection.
- The audit log is admin-only and append-only, enforced by SQLite triggers.
- Live video (`/hls`, `/webrtc`) is checked by nginx against the app's session; drones need a publish password.
- Secrets live only in `.env`, generated by `scripts/init_env.py`. A test fails if a live secret is ever committed.
- Privacy: YuNet only *detects* faces so they can be blurred. There is no face recognition anywhere, and a test scans the code to prove it. All demo users are fictional.

## Project layout

| Path | What |
|---|---|
| `lite_server.py` | FastAPI server: portal, video proxy, sign-in, rate limits |
| `src/ops_api.py`, `src/alerts.py`, `src/auth.py` | Control-room API and WebSocket, alert engine, roles and users |
| `vision_worker.py` | Counting, zones, flow arrows and face blur on the GPU |
| `config/feeds.json` | Demo feeds and their zones (polygon, area in m², safe density) |
| `static/ops`, `static/field`, `static/i18n` | Control room, phone app, English/Telugu/Hindi strings |
| `lite_dashboard.html`, `admin_dashboard.html`, `login.html` | Drone portal pages |
| `eval/`, `evidence/` | Measurement scripts and their results |
| `tests/` | 293 tests, including browser tests with Playwright |

## Modules

| Module | Explainer |
|---|---|
| M1 Vision pipeline (R1) | [M1_vision.md](https://github.com/yash9723/aeris-phase2/blob/phase2-final/docs/modules/M1_vision.md) |
| M2 Accuracy and forecast (R2) | [M2_accuracy_forecast.md](https://github.com/yash9723/aeris-phase2/blob/phase2-final/docs/modules/M2_accuracy_forecast.md) |
| M3 Ops workflow (R3) | [M3_ops_workflow.md](https://github.com/yash9723/aeris-phase2/blob/phase2-final/docs/modules/M3_ops_workflow.md) |
| M4 Security (R4) | [M4_security.md](https://github.com/yash9723/aeris-phase2/blob/phase2-final/docs/modules/M4_security.md) |
| M5 Access and language (R5) | [M5_access_language.md](https://github.com/yash9723/aeris-phase2/blob/phase2-final/docs/modules/M5_access_language.md) |
