# AERIS Phase 2: design and task plan (MC-1)

Team **Git Push Kar na Bhai** · HWA26-FGDS · Hall 2.2, seat 60

> This is the plan we presented at MC-1 on 18 Dec, kept as written. Some file names in it were placeholders and changed while we built (for example the end-to-end test is `tests/test_e2e_browser.py`, and the proof page is `/api/proof`). What shipped, and the test behind each check, is in [EVIDENCE.md](../EVIDENCE.md).

## 1. What we are building
Phase 1 counted people in CCTV and drone feeds. Phase 2 turns AERIS into a control-room system that can be relied on for crowd safety. It must:
- count accurately across several feeds at once;
- warn before an area gets dangerous;
- turn each alert into a task in a field worker's hand within seconds;
- be secure enough for live video;
- be usable in Telugu and Hindi on a small phone.

Our rule for every requirement: **we don't claim it, we measure it.** Each "Done when" check has a script or test that anyone can rerun, and the admin `/proof` page shows the current result.

## 2. Architecture

```mermaid
flowchart LR
  subgraph Sources
    F1[Feed 1 · drone]:::src
    F2[Feed 2 · CCTV]:::src
    F3[Feed 3 · replay]:::src
  end
  subgraph Vision["M1 Vision worker (GPU, fp16, batched)"]
    DEC[Decode + resize] --> CNT[DM-Count density map]
    CNT --> ZON[Zone polygons → count, persons/m²]
    DEC --> FLW[Optical flow → direction arrows]
    DEC --> BLR[Privacy blur · face detect only, no recognition]
  end
  F1 & F2 & F3 --> DEC
  subgraph Server["FastAPI server (lite_server.py)"]
    API[REST API + pydantic validation]
    AUTH[M4 auth · 4 roles · bcrypt · 429 limits]
    FC[M2 forecast · 5/10 min per zone]
    AL[M3 alert engine · raise → ack → resolve · re-notify 120 s]
    AUD[(Audit log)]
    DB[(SQLite: users, alerts, tasks, zone history)]
    WS[WebSocket hub]
  end
  ZON & FLW -->|update_stats| API
  API --> FC --> AL
  AL --> DB
  AL --> WS
  AUTH --- API
  API --> AUD
  WS --> OPS[Operator / supervisor dashboard\nfeed grid · ack · notes · report]
  WS --> PWA[M3 field-staff PWA on Android\ntask + voice + vibrate]
  OPS & PWA --- I18N[M5 en / te / hi · voice cue · 360 px · onboarding]
  classDef src fill:#eef,stroke:#88a
```

**Data flow.** The vision worker processes each feed. It posts per-zone counts, density, flow and FPS to `/cameras/update_stats`. The server records history, runs the forecast, and raises or updates alerts. It then pushes every change over the WebSocket to dashboards and field phones. Every critical action (login, ack, dispatch, role change, export) goes to the audit log.

## 3. Requirements → owner → how we prove it
| # | Check (Done when) | Owner | Our target (spec) | Proof anyone can rerun |
|---|---|---|---|---|
| R1.1 | ≥3 feeds, count + density map each | M1 Nyamatulla | 3 feeds | `scripts/perf_fps.py` + grid screenshot |
| R1.2 | Zones per camera with capacity | M1 | Capacity from zone area × Fruin density band | `config/zones.json`, `test_zones.py` |
| R1.3 | ≥5 fps per feed | M1 | **≥15 fps** × 3 on RTX 4060 (CPU fallback reported) | `evidence/perf.csv` |
| R1.4 | Grid with count + alert level per tile | M1 | Live tiles | Playwright screenshot |
| R2.1 | MAE on ShanghaiTech / own frames | M2 Yash | Full SHA and SHB test splits | `eval/shanghaitech_mae.py` → `evidence/mae.json` |
| R2.2 | 5–10 min forecast per zone | M2 | Must beat the "no change" baseline | `eval/forecast_backtest.py` |
| R2.3 | Alert when forecast crosses safe density | M2 + M3 | Lead time ≥ 2 min in replay | `test_forecast_alert.py` |
| R2.4 | Flow direction arrows per feed | M2 | Arrows on every tile | Overlay test + screenshot |
| R3.1 | Ack + notes; repeat after 2 min | M3 Abdul | ISA-18.2 style lifecycle | `test_alerts.py` (clock-controlled) |
| R3.2 | Field task on mobile < 10 s | M3 | **p95 < 1 s** | Playwright e2e timing |
| R3.3 | Report: peak per zone + alert times | M3 | PDF + CSV | `test_report.py` |
| R3.4 | No face recognition; privacy blur | M3 | Blur on by default | `test_blur.py` |
| R4.1 | 4 roles; 403 on wrong role | M4 Bhavya | Every route × every role | `test_rbac_matrix.py` (built from the route table) |
| R4.2 | Validation; 429; never crashes | M4 | Fuzzed inputs | `test_validation.py`, `test_ratelimit.py` |
| R4.3 | bcrypt, secrets in .env, no leaks | M4 | Scan of responses and logs for secret fields | `test_no_secret_leak.py` |
| R4.4 | Audit log viewable by admin | M4 | Append-only | `test_audit.py` |
| R5.1 | en/te/hi, no hard-coded English | M5 Akanksha | 0 missing keys | `test_i18n_keys.py` |
| R5.2 | Icons, colours, buzzer/voice | M5 | te-IN / hi-IN speech | Manual + screenshot |
| R5.3 | 360 px, Lighthouse ≥ 90 | M5 | **≥ 95** in all 3 languages | `evidence/lighthouse-*.json` |
| R5.4 | ≤5-step replayable onboarding | M5 | 4 steps | Playwright |
| NFR1 | Alert < 5 s after crossing | all | **< 1 s** | `test_alert_latency.py` |
| NFR2 | Coverage ≥ 60 %, one command | all | **≥ 70 %** | `make test` → coverage report |
| NFR3 | e2e of main flow | all | login → alert → ack → dispatch → phone | `e2e/main-flow.spec.ts` |
| NFR4 | One-command setup + README | all | `docker compose up` | Fresh clone on a second laptop |

## 4. Design decisions (and why)
- **Safe density comes from crowd-safety science, not guesses.** Each zone has an area in m². Its alert levels use Fruin level-of-service bands: about 2 persons/m² = watch, 4 = warning, ≥5 = critical, with crowd crush risk rising sharply past that. Capacity = area × safe density.
- **Alerts follow control-room alarm practice (ISA-18.2).** Each alert has one state machine: raised → acknowledged (with a note) → resolved. Unacknowledged alerts re-notify every 120 s. Duplicate alerts for the same zone are merged, not repeated, to prevent alarm floods.
- **The GPU does the heavy lifting.** Phase 1 ran on CPU at 0.53 fps. Phase 2 runs DM-Count in fp16 on the RTX 4060 and batches frames from all feeds together. A CPU fallback stays available, and its real fps is reported.
- **Honest numbers.** We remove Phase 1's floor that showed a minimum 85 % "confidence" on stampede notifications, and report the model's real value. Any target we miss appears on `/proof` with its real number.
- **Privacy.** Face *detection* is used only to blur faces, never to recognise anyone. Demo data is ShanghaiTech (a public benchmark) plus our own drone footage with blur on. All demo users are fictional.
- **Field app as a PWA.** One codebase with the dashboard. It installs on an Android home screen and receives tasks over WebSocket with voice and vibration.

## 5. Plan against the Mentor Connects
| Window | Goal | Done by |
|---|---|---|
| Now → MC-1 (18 Dec 10 PM) | Repo, design, owners, GPU and dataset setup | This document plus one commit per member |
| → MC-2 (19 Dec 11 AM) | **R1 + R2** complete: 3 feeds at ≥15 fps, MAE published, forecast alert, arrows | M1, M2 (others start R3/R4 skeletons) |
| → MC-3 (19 Dec 9 PM) | **R3 + R4** working end to end | M3, M4 |
| → MC-4 (20 Dec 11 AM) | **R5 + NFR**, `/proof`, `phase2-final` tag, 3-min demo video | M5 + all |

Rules we follow: free/open-source only; at least one commit per member before each Mentor Connect; every member presents and explains their own module (see `docs/modules/`).
