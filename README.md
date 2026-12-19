# AERIS: crowd-safety control room

Team **HWA26-FGDS "Git Push Kar na Bhai"** · HackWithAditya Level 2 · CodeForge

AERIS watches camera feeds and counts the crowd in each one, zone by zone, in people per m². It forecasts each zone 5 and 10 minutes ahead and raises alerts before a zone becomes unsafe. Faces are blurred and never identified. The user interface is the **AP Police Drone Monitoring Portal** (all **60 drone stations** on the dashboard and in the admin analytics) plus the Phase 2 control room and field app, in English, Telugu and Hindi.

> **UI restored.** The Phase 2 control room (`/ops`), field phone app (`/field`) and the English/Telugu/Hindi files are back, next to the Phase 1 portal (viewer `/`, admin `/admin`, `/login`), which now uses the current portal theme and has the same three languages. Pick a language with the Language menu on each page; the choice is kept in the browser. [EVIDENCE.md](EVIDENCE.md), `scripts/build_proof.py` and the screenshots still describe the 19 Dec rollback and have not been regenerated.

> **Logins.** Besides the fictional demo users, the same two logins as CCTV_MONITOR work: set `ADMIN_USERNAME`/`ADMIN_PASSWORD` and `VIEWER_USERNAME`/`VIEWER_PASSWORD` (or `*_PASSWORD_HASH`, a SHA-256 hex digest) in `.env`. Admin opens `/admin`; the viewer is a read-only role that opens `/` (dashboard and live video only).

Every claim below has a test or a measured file behind it. **[EVIDENCE.md](EVIDENCE.md)** lists every check with the number measured, and `/api/proof` (admin) returns the same data as JSON.

## Architecture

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
  GATE --> PORTAL["Phase 1 drone portal · / dashboard, 60 drone stations<br/>/admin · feed manager · drone analytics · recordings"]
  WS --> API["alerts · tasks · report APIs (no Phase 2 screens)"]
```

The worker runs DM-Count on all three feeds in one fp16 batch and sums the density map inside each zone polygon. Dividing by the zone's area in m² gives people/m². Alert levels use Fruin's crowd-safety scale: each zone has a safe density (3.5 p/m² on steps, lower near water and on roads), and watch / warning / critical start at 0.7×, 1.0× and 1.4× that value. A forecast that will cross the safe level raises a *forecast* alert before the density itself does. Unacknowledged alerts repeat every 2 minutes until someone acknowledges them with a note.

## Run it

```bash
python scripts/init_env.py          # writes .env with random secrets; prints the demo password once
docker compose up --build           # http://localhost:8000/  (dashboard, 60 drone stations) · /admin
docker compose --profile gpu up --build   # + live analysis of the 3 demo feeds on an NVIDIA GPU
docker compose --profile cpu up --build   # same on CPU (slow, a few fps)
```

The demo users are fictional: `operator1`, `supervisor1`, `field1`, `field2` and `admin1`. They share the password `init_env.py` printed. Admins land on `/admin`, everyone else on `/`. Field staff can log in but have no page in the Phase 1 portal.

**Model weights** are not in git (86 MB). The workers need them in `dm_count/pretrained_models/`:
- `model_nwpu.pth`: DM-Count VGG19 trained on NWPU-Crowd, from the authors' release ([cvlab-stonybrook/DM-Count](https://github.com/cvlab-stonybrook/DM-Count)). sha256 `f2a0c92ac22b5c6aee08b59ad9f002561e75da07555b58c20dd699db8aac59b2`
- `face_yunet.onnx`: YuNet face detector ([opencv/opencv_zoo](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet)). sha256 `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4`

Without Docker, use Python 3.12 with `pip install -r requirements.txt`. Then run `python lite_server.py`, and `python vision_worker.py` in a second terminal. `python vision_worker.py --drill feed-B:B1` adds a **labelled** synthetic surge to one zone, so the alert flow can be demonstrated. The drill is marked on screen and in the API.

## What we measured

| Requirement | Result | Judge |
|---|---|---|
| ≥3 feeds at ≥5 fps | 3 feeds at **17.0 fps each** (RTX 4060 laptop GPU) | `evidence/perf.csv` |
| Counting accuracy | ShanghaiTech B MAE **11.97** (316 images), A MAE **73.5** (182 images), pretrained weights, not fine-tuned | `eval/shanghaitech_mae.py` → `evidence/mae.json` |
| 5 / 10 min forecast | 5 min beats "no change" by 5.7 %; **10 min is 2.7 % worse**. Simulation with our real counting errors | `eval/forecast_backtest.py` |
| Early warning | median **1.6 min** before the limit is crossed; **29 %** warned ≥2 min ahead (our target was ≥2 min, missed); **0/49** false alarms on steady crowds | same |
| Alert reaches control room | **< 1 s** in tests (spec 5 s); 0.09 s measured live | `tests/test_ops_flow.py` |
| Task reaches field staff | **< 1 s** over the WebSocket API in tests (spec 10 s). EVIDENCE.md predates the restore and still marks R3.2 failing | `tests/test_ops_flow.py` |
| All 60 drone stations | dashboard shows 60 tiles; admin analytics shows "60 PS Stations" and 60 rows, in a real browser | `tests/test_e2e_browser.py` |
| Wrong role gets 403 | every route × every role, **155 denied cells requested for real** | `tests/test_rbac_matrix.py` → `evidence/rbac_matrix.md` |
| Alerts under load | p95 **0.01 s** (3 feeds, 5 screens, 20 phones), **0.04 s** (10 feeds, 20 screens, 100 phones), **0.09 s** (20 feeds, 50 screens, 200 phones); none lost | `eval/load_test.py` → `evidence/load_test.json` |
| Test coverage | **71 %** of `src/` + `vision_worker.py` (spec 60 %) | `pytest --cov` |

**Capacity limit.** One server worker keeps up fully with the demo setup (3 feeds at 16 updates/s). At 10 feeds and 20 control-room screens, the server is the limit: ingest drops to about 10 updates/s per feed and live tiles to about 1.5 frames/s, and an idle test client queues almost as long as the loaded ones. Alerts still arrive in under 0.1 s, because each update carries the full zone density and a separate, unloaded probe times them. A bigger event needs video through the Phase-1 MediaMTX path, not JPEG polling. At 20 feeds the run is **inconclusive** about the cause: the server and every load process sat near 80 % of a core on the same laptop, so the machine itself was full. A separate load machine would settle it. The pass/fail is on alerts alone.

We report the forecast honestly. Even a perfect counter with an undamped trend warns only 62 % of surges 2 minutes early, and it pays for that with false alarms on half the steady crowds. So we chose zero false alarms on steady crowds over earlier warnings. The selection rule and its history are written in `eval/forecast_backtest.py`.

## Security and privacy

- Four roles: operator, supervisor, field staff and admin. Every route needs an explicit rule in `src/auth.POLICY`, and anything without one is denied.
- Passwords use bcrypt (cost 12). Sessions are HMAC-signed cookies.
- Logins are limited to 5 attempts, then 429. The API is rate-limited too.
- Input is validated by pydantic (bad input returns 422). Errors never leak internals.
- CSV exports are protected against formula injection.
- The admin-only audit log is enforced append-only by SQLite triggers.
- Secrets live only in `.env`, which is gitignored and generated by `scripts/init_env.py`. A test fails if a live secret is ever committed.
- Privacy: YuNet only *detects* faces so they can be blurred. There is no face recognition anywhere, and a test scans the code to prove it.

## Tests

```bash
python -m pytest --cov=src --cov=vision_worker --cov-report=json:evidence/coverage.json
python scripts/build_proof.py       # → evidence/proof.json (/api/proof) + EVIDENCE.md
python eval/load_test.py            # 3 load stages, ~4 min → evidence/load_test.json
python scripts/capture_screenshots.py  # portal pages from a real server run → screenshots/
```

`scripts/lighthouse_audit.py` drives the Phase 2 pages (`/ops`, `/field`); `evidence/lighthouse/` was measured on commit `1b4da76` and has not been re-run on this branch.

Tests that prove a requirement are tagged `@pytest.mark.req("R4.1")`. `build_proof.py` combines their results with the measured files, so the evidence table is never written by hand.

## Team and modules

| Module | Owner | Explainer |
|---|---|---|
| M1 Vision pipeline (R1) | Nyamatulla | [docs/modules/M1_vision.md](docs/modules/M1_vision.md) |
| M2 Accuracy and forecast (R2) | Yash | [docs/modules/M2_accuracy_forecast.md](docs/modules/M2_accuracy_forecast.md) |
| M3 Ops workflow (R3) | Abdul | [docs/modules/M3_ops_workflow.md](docs/modules/M3_ops_workflow.md) |
| M4 Security (R4) | Bhavya | [docs/modules/M4_security.md](docs/modules/M4_security.md) |
| M5 Access and language (R5) | Akanksha | [docs/modules/M5_access_language.md](docs/modules/M5_access_language.md) |

M5 screens (languages, phone layout, onboarding) and the M3 phone app are back in `static/ops`, `static/field` and `static/i18n`; their evidence was measured on commit `1b4da76`.

Live drone video in the portal needs MediaMTX: see [docs/PHASE1_README.md](docs/PHASE1_README.md) and `docker compose --profile live --profile prod`.
