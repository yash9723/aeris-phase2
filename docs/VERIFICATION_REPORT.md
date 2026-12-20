# AERIS Phase 2: requirement-by-requirement verification

> **Update, 20 Dec 2026 12:30 (current `phase2-final`).** `scripts/setup.py` is back as the Docker one-command setup (sha256-checked weights, YuNet download, GPU/CPU auto-pick, `-d`, `--check`, `AERIS_PORT`), next to `python run.py`. A fresh clone started with `python run.py`, `python run.py --docker` and `python scripts/setup.py`, and each served `/login` (`evidence/setup_check.json`). The suite is now **291 passed, 2 skipped, 0 failed**, 26/26 checks ([EVIDENCE.md](../EVIDENCE.md)). The report below is unchanged from its original run.

Re-checked 2026-12-20 on a Linux laptop with **no NVIDIA GPU**, Docker, and a Python 3.12 venv (`uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python --index-strategy unsafe-best-match --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt && .venv/bin/python -m playwright install chromium`). Scope: only the six graded requirements.

> **Basis.** The live checks (API probe, docker setup, Lighthouse, load test) were run on a checkout of commit `b85d4d7`, which was 20 commits behind `origin/main`. The same test suite was then re-run on current `origin/main` (`1aa8d5c`): **288 passed, 2 skipped, 0 failed**. Upstream has since added `run.py` (one-command setup), `AERIS_HTTP_PORT` and its own `tests/test_setup.py`; I did **not** run `run.py` or re-run the live probe against that code, so those rows describe the older `scripts/setup.py` path.

| # | Requirement | Pts | Checked in | Verdict |
|---|---|---|---|---|
| R1 | Multi-feed crowd counting | 10 | MC-2 | **Works; the 5 fps spec needs the GPU, which could not be re-measured here** |
| R2 | Accuracy and surge forecasting | 9 | MC-2 | **Met on the team's stored numbers; forecast backtest reproduced exactly; MAE not re-run** |
| R3 | Operator workflow and reports | 7 | MC-3 | **Verified live** |
| R4 | Role-based access, video feed protection | 7 | MC-3 | **Verified live** |
| R5 | Telugu/Hindi, accessible dashboard | 5 | MC-4 | **Verified; Lighthouse re-run, accessibility 100 on all 9 pages** |
| NFR | Performance, automated tests, one-command setup | 4 | MC-4 | **Verified; one gap fixed (port conflict), one honest limit (CPU speed)** |

"Verified live" = exercised against the running docker stack at http://localhost:8000 in this session, not only read from a committed file.

## How it was checked

1. Full test suite with coverage, on `b85d4d7` (also through `bash scripts/nfr.sh --quick`): **277 passed, 2 skipped, 0 failed, 70.9-71% coverage** (spec 60%), 26/26 proof checks; on current `origin/main`: **288 passed, 2 skipped, 0 failed**. The browser end-to-end test (NFR.3) ran and passed. The 2 skips need a CSRNet checkpoint and local drone recordings, which are outside the six requirements.
2. The older `scripts/setup.py` (superseded upstream by `run.py`) run for real (`.env`, sha256-checked weights, YuNet download, CPU profile, `docker compose up --build -d`). Stack healthy; worker analysing the 3 demo feeds.
3. A live probe script drove the running API and WebSocket: login per role, feeds and zones, a labelled drill feed (`drill=true`), alert, ack, dispatch, phone push, resolve, reports, role denials, validation, rate limit.
4. Lighthouse re-run at 360 px (3 pages x en/te/hi). Forecast backtest re-run. Quick load test re-run.
5. `scripts/build_proof.py` gave **26/26** checks on the older tree; `origin/main` already carries a 26/26 `EVIDENCE.md`. The PDF in the task brief says 25/25 and predates the NFR.4 check.

## R1 Multi-feed crowd counting (10)

| Check | Result |
|---|---|
| 3 feeds at once | Live: `feed-A`, `feed-B`, `feed-C` all reporting (8 zones) |
| Zones with count, area m², density, capacity | Live: every zone carries `count`, `area_m2`, `density`, `capacity` |
| Phone shows one column | Test `R1.4` passes (not re-checked visually) |
| Faces blurred, never identified | Frames served as JPEG from the worker's blur step; code scan test finds no face-recognition code (`R3.4`) |
| **>= 5 fps per feed** | **Not verifiable here.** Committed `perf.csv`: 17.0 fps/feed on an RTX 4060. This machine, CPU worker: **1.1-1.2 fps/feed** |

Caveat: the older `setup.py` picked the CPU profile when no GPU is found, and that does not reach 5 fps. The spec figure holds only with `--profile gpu`.

## R2 Accuracy and forecasting (9)

| Check | Result |
|---|---|
| ShanghaiTech MAE | Committed: Part B **11.97** (316 imgs), Part A **73.52** (182 imgs). **Model not re-run** (dataset not on this machine), but recomputed from `evidence/mae_per_image.csv`: 316 and 182 rows give exactly 11.97 and 73.52 |
| 5/10-min forecast vs "no change" | **Re-run**: every scalar field matched the committed file (list fields such as the parameter sweep were not compared; only runtime differed): 5 min +5.7% better, 10 min 2.7% worse |
| Forecast alert before the limit | Test `R2.3` passes; live zones expose `forecast_5m`, `forecast_10m`, `trend_per_min` |
| Flow arrows, drone drift removed | Live feeds carry `flow.arrows`; test `R2.4` passes |

Honest weak spots (the team states them too): 10-min forecast is worse than persistence; only 29% of simulated surges warned >= 2 min ahead; forecast is validated on simulation, not a real incident; dense scenes (Part A) are far above Part B error.

## R3 Operator workflow and reports (7), verified live

| Step | Result |
|---|---|
| Density jump to 5.5 p/m² on the drill feed | Critical alert in the control-room WebSocket in **0.008 s** (spec 5 s) |
| Ack with empty note | **422** rejected |
| Resolve before ack | **409** rejected |
| Ack with note | 200 |
| Supervisor dispatches task to field1 | Task on the field phone WebSocket in **0.015 s** (spec 10 s) |
| Resolve | 200 |
| Report | `/api/report` 200, `/api/report.csv` 200 (`zone_peak,feed,zone,peak_count,peak_density,peak_time`), `/api/report.pdf` 200 (`%PDF`) |
| Repeat every 2 min until acked | Covered by unit tests (`R3.1`, 8/8); not waited out live |

Role rules confirmed: operator and supervisor can ack, **only supervisor** can resolve and dispatch, only supervisor/admin can read reports.

## R4 Roles and protection of the video (7), verified live

| Check | Result |
|---|---|
| Operator -> `/api/audit` | 403 |
| Field staff -> `/api/feeds` | 403 |
| Anonymous -> `/api/feeds` | 401 |
| Admin -> `/api/audit` | 200, contains the ack and dispatch just made |
| Video: `/api/feeds/feed-A/frame.jpg`, `/mjpeg`, `/api/feeds` | anonymous 401, field staff 403, operator 200 |
| Anonymous WebSocket `/ws` | Rejected (HTTP 403) |
| Vision ingest without worker token | 403 (test) |
| Bad body -> 422 | Confirmed |
| Login rate limit | 429 after 5 attempts per minute per client. It counts good logins too, so a demo that signs in as all five users within a minute can hit it |
| All route x role pairs | Test `R4.1`: 153 denied cells requested for real, all expected 403/401 |
| bcrypt, secrets only in `.env`, append-only audit | Tests `R4.3`, `R4.4` pass |

## R5 Telugu, Hindi, accessibility (5)

| Check | Result |
|---|---|
| en/te/hi complete | `en.json`, `te.json`, `hi.json`: identical 108 keys, 0 empty values; test `R5.1` passes |
| Icon + colour + voice alerts | Test `R5.2` passes |
| 360 px, no sideways scroll | Test `R5.3` passes |
| Lighthouse accessibility >= 90 | **Re-run: 100 on all 9 runs** (login, ops, field x en/te/hi), best-practices 100, SEO 100, all te/hi string files loaded |
| Onboarding <= 5 steps, replayable | Test `R5.4` passes |

Lighthouse performance: committed evidence and the PDF say >= 96. This re-run scored **80 on `/ops` in all three languages** and 100 on login and field. The likely cause is the CPU vision worker running on the same laptop, but I did not test that (stopping the worker and re-running would). Performance is not the R5 gate (accessibility is), and I left the committed evidence in place, so the 96 figure is not reproduced on this machine.

## NFR Performance, tests, one-command setup (4)

| Check | Result |
|---|---|
| Alert latency under load (`load_test --quick`) | PASS: event day alert p95 **0.069 s**, stress (20 feeds, 50 screens, 200 phones) **0.094 s**, **0 lost**. Ingest falls to 9.7/16 Hz and 4.4/16 Hz per feed (server-limited): the documented one-worker ceiling |
| Automated tests | 277 pass (older tree), 288 pass (`origin/main`), 0 fail, ~71% coverage; browser E2E included |
| One command | The older `python3 scripts/setup.py` ran end to end (`.env`, weights, build, start, healthy). `python3 scripts/setup.py --check` also runs on the system Python 3.14 (it is stdlib only). **On a fresh clone the DM-Count weights (86 MB, gitignored) are a manual download**; without them setup starts the control room only, with no counting. They were already on this disk |

## Problems found and fixed

| Problem | Fix |
|---|---|
| Host `python3` is 3.14 (the pinned `torch<2.6` has no wheels for it) and the repo's `.venv` was empty, so the test command fails at import | New `scripts/nfr.sh` (tests + coverage, load test, proof in one command) prefers `.venv/bin/python` |
| Port 8000 hard-coded: setup fails when it is taken (it was, by another container) | Already fixed upstream (`AERIS_HTTP_PORT`); not part of this PR |
| `scripts/lighthouse_audit.py` only found Chromium on Windows; on Linux the te/hi pages were never really loaded (Chromium ignores `--lang`) | Looks up Linux and macOS Playwright Chromium; sets `LANGUAGE` per run |
| `proof.json` / `EVIDENCE.md` stale at 25 checks (missing NFR.4) | Already 26/26 upstream; not part of this PR |

## Not verified

- Fresh-clone setup including the weights download (weights were already present; YuNet download was exercised).
- 17 fps on GPU (no GPU here); 5 fps cannot be met on CPU.
- ShanghaiTech MAE model run (dataset absent); only the arithmetic over the stored per-image file was checked.
- Forecast on a real surge (simulation only, by the team's own statement).
- The 2-minute re-alert and the 10-feed GPU numbers were not re-timed live.
- `dist/HWA26-FGDS_docs.pdf` not rebuilt: it still says 25/25.
- `run.py` and the upstream `fresh_clone_check` were not run by me.
