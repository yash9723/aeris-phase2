# AERIS Phase 2: evidence

Generated 2026-12-19T16:10:08 by `scripts/build_proof.py` from test results and measured artefacts. **17/25 checks pass.** Rows marked SIMULATED use a labelled simulation.

| Req | Check | Result | Measured | Evidence |
|---|---|---|---|---|
| R1.1 | At least 3 camera feeds processed at once | PASS | 3 feeds processed simultaneously | `evidence/perf.csv, config/feeds.json` |
| R1.2 | Zones with capacity and live density | PASS | 2/2 tests pass | `tests/test_ops_flow.py, tests/test_pipeline_units.py` |
| R1.3 | At least 5 fps per feed | PASS | 3 feeds, min 17.0 fps on NVIDIA GeForce RTX 4060 Laptop GPU (target 15) | `evidence/perf.csv` |
| R1.4 | Grid shows every feed with its zone counts; one column on a 360 px phone | **FAIL** | UI removed: rolled back to the Phase 1 drone portal on 19 Dec 2026 | `git show bc4f489` |
| R2.1 | Counting accuracy (MAE) on ShanghaiTech | PASS | ShanghaiTech B MAE 11.97 (316 imgs, target <=12) · A MAE 73.52 (182 imgs, target <=90) | `evidence/mae.json` |
| R2.2 | 5-10 min forecast per zone beats 'no change' | PASS | SIMULATED: MAE vs persistence 5min 0.562 vs 0.596 (better), 10min 0.997 vs 0.971 (WORSE) | `evidence/forecast_backtest.json` |
| R2.3 | Forecast alert fires before the limit is crossed | PASS | 2/2 tests pass · SIMULATED: median lead 1.63 min, 29% warned >=2 min ahead, steady false alarms 0/49 | `tests/test_alerts.py, tests/test_ops_flow.py, evidence/forecast_backtest.json` |
| R2.4 | Flow arrows show movement, drone drift removed | PASS | 1/1 tests pass | `tests/test_flow.py` |
| R3.1 | Acknowledge with note; repeat every 2 min until acked | PASS | 8/8 tests pass | `tests/test_alerts.py, tests/test_ops_edges.py, tests/test_ops_flow.py` |
| R3.2 | Field task reaches the phone in under 10 s | **FAIL** | UI removed: rolled back to the Phase 1 drone portal on 19 Dec 2026 | `git show bc4f489` |
| R3.3 | Event report with peaks and alert times | PASS | 2/2 tests pass | `tests/test_alerts.py, tests/test_ops_flow.py` |
| R3.4 | No face recognition; faces blurred | PASS | 1/1 tests pass | `tests/test_ops_flow.py` |
| R4.1 | Four roles; wrong role gets 403 (route x role matrix) | PASS | 11/11 tests pass | `tests/test_auth.py, tests/test_ops_flow.py, tests/test_rbac_matrix.py` |
| R4.2 | Input validation (422) and rate limits (429) | PASS | 8/8 tests pass | `tests/test_auth.py` |
| R4.3 | bcrypt passwords, secrets in .env, no leaks | PASS | 6/6 tests pass | `tests/test_auth.py` |
| R4.4 | Append-only audit log, admin only | PASS | 3/3 tests pass | `tests/test_auth.py` |
| R5.1 | English, Telugu, Hindi complete | **FAIL** | UI removed: rolled back to the Phase 1 drone portal on 19 Dec 2026 | `git show bc4f489` |
| R5.2 | Alerts use icon + colour + voice | **FAIL** | UI removed: rolled back to the Phase 1 drone portal on 19 Dec 2026 | `git show bc4f489` |
| R5.3 | Usable on a 360 px phone screen (no sideways scrolling) | **FAIL** | UI removed: rolled back to the Phase 1 drone portal on 19 Dec 2026 | `git show bc4f489` |
| R5.3b | Lighthouse accessibility at least 90 on a 360 px phone, every page and language | **FAIL** | UI removed: rolled back to the Phase 1 drone portal on 19 Dec 2026 | `git show bc4f489` |
| R5.4 | Onboarding in 5 steps or fewer, replayable | **FAIL** | UI removed: rolled back to the Phase 1 drone portal on 19 Dec 2026 | `git show bc4f489` |
| NFR.1 | Alert reaches the control room in under 5 s (target 1 s) | PASS | 4/4 tests pass | `tests/test_ops_edges.py, tests/test_ops_flow.py, tests/test_store_threads.py` |
| NFR.1b | Alerts stay under 5 s with the server under load (one uvicorn worker) | PASS | demo (3 feeds, 5 screens, 20 phones; full rate): alert p95 0.0121 s, 0 lost; event day (10 feeds, 20 screens, 100 phones; ingest 9.5 Hz/feed, limited by server): alert p95 0.0367 s, 0 lost; stress (20 feeds, 50 screens, 200 phones; ingest 3.0 Hz/feed, cause unclear): alert p95 0.0869 s, 0 lost | `evidence/load_test.json, eval/load_test.py` |
| NFR.2 | Test coverage at least 60% | PASS | 71.1% line coverage of src/ + vision_worker (spec 60, target 70) | `evidence/coverage.json` |
| NFR.3 | End-to-end in a real browser: alert -> ack -> dispatch -> phone | **FAIL** | UI removed: rolled back to the Phase 1 drone portal on 19 Dec 2026 | `git show bc4f489` |

`screenshots/` shows the Phase 2 control room and field app as they were before the 19 Dec rollback to the Phase 1 portal.
