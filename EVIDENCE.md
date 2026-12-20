# AERIS Phase 2: evidence

Team **HWA26-FGDS** · HackWithAditya Level 2 · code: [github.com/yash9723/aeris-phase2 (tag `phase2-final`)](https://github.com/yash9723/aeris-phase2/tree/phase2-final)

Generated 2026-12-20T13:25:09 by [`scripts/build_proof.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/scripts/build_proof.py) from the test run and the measured files in `evidence/`. Nothing in the tables below is typed by hand.

## Summary

- **26/26 checks pass.** Every check is judged by a test tagged `@pytest.mark.req("<id>")` and/or a measured file.
- **Test run** (2026-12-20 11:48, Python 3.12.10, Windows 11): **291 passed, 2 skipped, 0 failed** of 293 collected. 64 of them are tagged to a requirement and listed under each check below.
- **Where we missed our own targets** (the checks above still pass against the spec):
  - The 10 min forecast is worse than "no change" (MAE 0.997 vs 0.971); only the 5 min forecast beats it (R2.2).
  - Early warning: median lead 1.63 min, and only 29% of surges were warned at least 2 min ahead (our target was 2 min). In exchange, 0/49 false alarms on steady crowds (R2.3).
  - R2.2 and R2.3 are measured on a **simulation** driven by our real counting errors, and are labelled SIMULATED.

## Checks

| Req | Check | Result | Measured | Evidence | Screenshot / video time |
|---|---|---|---|---|---|
| R1.1 | At least 3 video feeds processed; count and density map per feed. | PASS | 3 feeds processed simultaneously · density map: 1/1 tests pass | [`tests/test_pipeline_units.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_pipeline_units.py), [`evidence/perf.csv`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/perf.csv), [`config/feeds.json`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/config/feeds.json) | `screenshots/07_control_room_3_live_feeds.png` · video 0:24 |
| R1.2 | Zones drawn per camera with capacity. | PASS | 2/2 tests pass | [`tests/test_ops_flow.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py), [`tests/test_pipeline_units.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_pipeline_units.py) | `screenshots/07_control_room_3_live_feeds.png` · video 0:32 |
| R1.3 | Runs >= 5 fps per feed on laptop GPU/CPU. | PASS | 3 feeds, min 17.0 fps on NVIDIA GeForce RTX 4060 Laptop GPU (target 15) | [`evidence/perf.csv`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/perf.csv) | `screenshots/07_control_room_3_live_feeds.png` · video 0:37 |
| R1.4 | Operators see all feeds in a grid view with the count and alert level on each tile. | PASS | 1/1 tests pass | [`tests/test_e2e_browser.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_e2e_browser.py) | `screenshots/07_control_room_3_live_feeds.png` · video 0:37 |
| R2.1 | Count MAE reported on ShanghaiTech/own labelled frames. | PASS | ShanghaiTech B MAE 11.97 (316 imgs, target <=12) · A MAE 73.52 (182 imgs, target <=90) | [`evidence/mae.json`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/mae.json) | video 0:44 |
| R2.2 | Short-term forecast (5-10 min) of density per zone. | PASS | SIMULATED: MAE vs persistence 5min 0.562 vs 0.596 (better), 10min 0.997 vs 0.971 (WORSE) | [`evidence/forecast_backtest.json`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/forecast_backtest.json) | `screenshots/08_forecast_alert_before_limit.png` · video 1:00 |
| R2.3 | Alerts when forecast crosses safe density. | PASS | 2/2 tests pass · SIMULATED: median lead 1.63 min, 29% warned >=2 min ahead, steady false alarms 0/49 | [`tests/test_alerts.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_alerts.py), [`tests/test_ops_flow.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py), [`evidence/forecast_backtest.json`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/forecast_backtest.json) | `screenshots/08_forecast_alert_before_limit.png` · video 1:00 |
| R2.4 | Crowd flow direction is estimated with optical flow and shown as arrows on each feed. | PASS | 1/1 tests pass | [`tests/test_flow.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_flow.py) | `screenshots/07_control_room_3_live_feeds.png` · video 0:32 |
| R3.1 | Operators acknowledge each alert and add action notes; unacknowledged alerts repeat after 2 minutes. | PASS | 8/8 tests pass | [`tests/test_alerts.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_alerts.py), [`tests/test_ops_edges.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_edges.py), [`tests/test_ops_flow.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py) | `screenshots/09_alert_acknowledged_and_dispatched.png` · video 1:03 |
| R3.2 | Field staff receive dispatched tasks on a mobile app within 10 seconds. | PASS | 4/4 tests pass | [`tests/test_alerts.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_alerts.py), [`tests/test_e2e_browser.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_e2e_browser.py), [`tests/test_ops_edges.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_edges.py), [`tests/test_ops_flow.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py) | `screenshots/10_field_phone_task_received.png` · video 1:10 |
| R3.3 | An event report shows peak counts per zone and the time of each alert. | PASS | 2/2 tests pass | [`tests/test_alerts.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_alerts.py), [`tests/test_ops_flow.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py) | `screenshots/12_event_report_peaks_and_alert_times.png` · video 1:17 |
| R3.4 | No face recognition; privacy blur option. | PASS | 2/2 tests pass | [`tests/test_ops_flow.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py), [`tests/test_pipeline_units.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_pipeline_units.py) | `screenshots/07_control_room_3_live_feeds.png` · video 1:24 |
| R4.1 | Login with at least these roles: operator, supervisor, field staff, admin; each API/action checks the role and returns 403 for a wrong role. | PASS | 11/11 tests pass | [`tests/test_auth.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py), [`tests/test_ops_flow.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py), [`tests/test_rbac_matrix.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_rbac_matrix.py) | `screenshots/13_operator_gets_403_on_audit_log.png` · video 1:27 |
| R4.2 | All inputs are validated and the main endpoints are rate-limited (return 429 when exceeded); errors never crash the app. | PASS | 8/8 tests pass | [`tests/test_auth.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py) | `screenshots/15_login_flood_gets_429.png` · video 1:33 |
| R4.3 | Video feeds are protected: passwords hashed, secrets only in .env, sensitive fields not exposed in API responses or logs. | PASS | 6/6 tests pass | [`tests/test_auth.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py) | video 1:33 |
| R4.4 | Critical actions are written to an audit log with user, time and action, viewable by the admin role. | PASS | 3/3 tests pass | [`tests/test_auth.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py) | `screenshots/14_admin_audit_log_shows_ack.png` · video 1:38 |
| R5.1 | All dashboard screens are available in English, Telugu and Hindi with a language switch; no hard-coded English on the main screens. | PASS | 3/3 tests pass | [`tests/test_i18n.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_i18n.py) | `screenshots/06_dashboard_in_telugu.png` · video 1:46 |
| R5.2 | Alerts are clear without reading: icons, colours and a buzzer/voice cue for event and venue staff. | PASS | 2/2 tests pass | [`tests/test_e2e_browser.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_e2e_browser.py), [`tests/test_i18n.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_i18n.py) | `screenshots/10_field_phone_task_received.png` · video 2:01 |
| R5.3 | The dashboard works on a 360 px wide phone screen without horizontal scrolling | PASS | 1/1 tests pass | [`tests/test_e2e_browser.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_e2e_browser.py) | `screenshots/11_field_phone_in_hindi.png` · video 1:55 |
| R5.3b | ... and passes a Lighthouse/Accessibility Scanner check (score >= 90 or no critical issues). | PASS | 9 runs (login, ops, field x en/te/hi) at 360 px with live content: lowest accessibility 100, best practices 96, performance 96, SEO 91 | [`evidence/lighthouse/summary.json`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/lighthouse/summary.json) | video 1:55 |
| R5.4 | A first-run onboarding of at most 5 steps explains the main flow and can be replayed. | PASS | 1/1 tests pass | [`tests/test_i18n.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_i18n.py) | `screenshots/16_onboarding_replay.png` · video 2:01 |
| NFR.1 | Alert within 5 seconds of crossing threshold. | PASS | 4/4 tests pass | [`tests/test_ops_edges.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_edges.py), [`tests/test_ops_flow.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py), [`tests/test_store_threads.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_store_threads.py) | video 2:07 |
| NFR.1b | Alert within 5 seconds of crossing threshold, also with the server under load (eval/load_test.py). | PASS | demo (3 feeds, 5 screens, 20 phones; full rate): alert p95 0.0121 s, 0 lost; event day (10 feeds, 20 screens, 100 phones; ingest 9.5 Hz/feed, limited by server): alert p95 0.0367 s, 0 lost; stress (20 feeds, 50 screens, 200 phones; ingest 3.0 Hz/feed, cause unclear): alert p95 0.0869 s, 0 lost | [`evidence/load_test.json`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/load_test.json), [`eval/load_test.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/eval/load_test.py) | video 2:07 |
| NFR.2 | Automated tests cover the new Phase-2 code (coverage >= 60% of the main backend/logic) and run with one command. | PASS | 71.4% line coverage of src/ + vision_worker (spec 60, target 70) | [`evidence/coverage.json`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/coverage.json) | video 2:07 |
| NFR.3 | At least one end-to-end or integration test walks through the main user flow. | PASS | 1/1 tests pass | [`tests/test_e2e_browser.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_e2e_browser.py) | video 2:07 |
| NFR.4 | One-command setup (docker compose up or a start script) and a README with run steps, environment variables and test commands. | PASS | 4/4 tests pass · fresh clone of commit 841287f, 2026-12-20: `python run.py --port 8011` -> /login 200 in 243.9 s; `python run.py --docker --port 8012  (docker compose up --build)` -> /login 200 in 14.8 s; `AERIS_PORT=8013 python scripts/setup.py --no-worker  (weights sha256 checked, docker compose up --build)` -> /login 200 in 4.8 s | [`tests/test_setup.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_setup.py), [`evidence/setup_check.json`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/setup_check.json) | video 2:07 |

## Tests behind each check

Outcome and time of every tagged test in the run above (`evidence/test_results.json`).

**R1.1** At least 3 video feeds processed; count and density map per feed.
- passed · 0.005 s · [`test_each_feed_frame_carries_its_density_map`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_pipeline_units.py#L51) in `tests/test_pipeline_units.py`

**R1.2** Zones drawn per camera with capacity.
- passed · 0.238 s · [`test_zones_carry_capacity_and_density`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py#L42) in `tests/test_ops_flow.py`
- passed · 0.006 s · [`test_publish_sends_zone_density_and_annotated_frame`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_pipeline_units.py#L35) in `tests/test_pipeline_units.py`

**R1.4** Operators see all feeds in a grid view with the count and alert level on each tile.
- passed · 8.106 s · [`test_control_room_shows_feeds_as_a_grid`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_e2e_browser.py#L189) in `tests/test_e2e_browser.py`

**R2.3** Alerts when forecast crosses safe density.
- passed · 0.001 s · [`test_forecast_alert_before_threshold`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_alerts.py#L73) in `tests/test_alerts.py`
- passed · 0.731 s · [`test_forecast_alert_fires_before_the_limit_is_crossed`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py#L109) in `tests/test_ops_flow.py`

**R2.4** Crowd flow direction is estimated with optical flow and shown as arrows on each feed.
- passed · 0.021 s · [`test_arrows_follow_the_moving_group_and_ignore_camera_drift`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_flow.py#L10) in `tests/test_flow.py`

**R3.1** Operators acknowledge each alert and add action notes; unacknowledged alerts repeat after 2 minutes.
- passed · 0.002 s · [`test_ack_requires_note_and_stops_repeats`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_alerts.py#L53) in `tests/test_alerts.py`
- passed · 0.001 s · [`test_escalation_rearms_ack`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_alerts.py#L64) in `tests/test_alerts.py`
- passed · 0.003 s · [`test_raise_once_per_zone_no_flood`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_alerts.py#L31) in `tests/test_alerts.py`
- passed · 0.001 s · [`test_unacked_repeats_after_two_minutes`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_alerts.py#L40) in `tests/test_alerts.py`
- passed · 0.31 s · [`test_ack_resolve_lifecycle_and_error_codes`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_edges.py#L32) in `tests/test_ops_edges.py`
- passed · 0.291 s · [`test_renotify_loop_repeats_unacked_alerts`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_edges.py#L47) in `tests/test_ops_edges.py`
- passed · 0.263 s · [`test_alert_reaches_control_room_under_one_second_and_needs_a_note`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py#L58) in `tests/test_ops_flow.py`
- passed · 0.384 s · [`test_one_alert_per_zone_no_flood`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py#L78) in `tests/test_ops_flow.py`

**R3.2** Field staff receive dispatched tasks on a mobile app within 10 seconds.
- passed · 0.002 s · [`test_dispatch_and_task_ownership`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_alerts.py#L92) in `tests/test_alerts.py`
- passed · 7.782 s · [`test_alert_ack_dispatch_reaches_phone_in_browser`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_e2e_browser.py#L118) in `tests/test_e2e_browser.py`
- passed · 0.752 s · [`test_field_phone_gets_open_tasks_again_after_reconnect`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_edges.py#L88) in `tests/test_ops_edges.py`
- passed · 0.749 s · [`test_dispatch_reaches_field_phone_under_one_second`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py#L87) in `tests/test_ops_flow.py`

**R3.3** An event report shows peak counts per zone and the time of each alert.
- passed · 0.001 s · [`test_report_has_peaks_and_alert_times`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_alerts.py#L106) in `tests/test_alerts.py`
- passed · 1.005 s · [`test_event_report_has_peaks_and_alert_times`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py#L125) in `tests/test_ops_flow.py`

**R3.4** No face recognition; privacy blur option.
- passed · 0.013 s · [`test_privacy_detection_only_no_face_recognition`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py#L143) in `tests/test_ops_flow.py`
- passed · 0.01 s · [`test_privacy_blur_removes_face_detail_and_can_be_switched_off`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_pipeline_units.py#L61) in `tests/test_pipeline_units.py`

**R4.1** Login with at least these roles: operator, supervisor, field staff, admin; each API/action checks the role and returns 403 for a wrong role.
- passed · 0.258 s · [`test_each_role_logs_in_to_its_home[admin1-admin-/admin]`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L23) in `tests/test_auth.py`
- passed · 0.257 s · [`test_each_role_logs_in_to_its_home[field1-field_staff-/field]`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L23) in `tests/test_auth.py`
- passed · 0.25 s · [`test_each_role_logs_in_to_its_home[operator1-operator-/]`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L23) in `tests/test_auth.py`
- passed · 0.239 s · [`test_each_role_logs_in_to_its_home[supervisor1-supervisor-/]`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L23) in `tests/test_auth.py`
- passed · 0.501 s · [`test_redirect_param_cannot_escalate`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L31) in `tests/test_auth.py`
- passed · 0.016 s · [`test_unauthenticated_html_goes_to_login_api_gets_401`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L40) in `tests/test_auth.py`
- passed · 0.008 s · [`test_vision_ingest_rejects_callers_without_token`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py#L51) in `tests/test_ops_flow.py`
- passed · 0.005 s · [`test_websocket_rejects_anonymous`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py#L156) in `tests/test_ops_flow.py`
- passed · 2.653 s · [`test_denied_cells_return_403_and_matrix_is_written`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_rbac_matrix.py#L48) in `tests/test_rbac_matrix.py`
- passed · 0.001 s · [`test_every_route_has_an_explicit_policy`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_rbac_matrix.py#L42) in `tests/test_rbac_matrix.py`
- passed · 0.001 s · [`test_internal_routes_need_worker_token_off_host`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_rbac_matrix.py#L82) in `tests/test_rbac_matrix.py`

**R4.2** All inputs are validated and the main endpoints are rate-limited (return 429 when exceeded); errors never crash the app.
- passed · 2.441 s · [`test_api_flood_gets_429`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L88) in `tests/test_auth.py`
- passed · 0.278 s · [`test_bad_input_is_422_not_500[/api/alerts/x1/ack-body0]`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L102) in `tests/test_auth.py`
- passed · 0.304 s · [`test_bad_input_is_422_not_500[/api/alerts/x1/ack-body1]`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L102) in `tests/test_auth.py`
- passed · 0.251 s · [`test_bad_input_is_422_not_500[/api/alerts/x1/ack-body2]`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L102) in `tests/test_auth.py`
- passed · 0.241 s · [`test_bad_input_is_422_not_500[/api/alerts/x1/dispatch-body3]`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L102) in `tests/test_auth.py`
- passed · 0.248 s · [`test_bad_input_is_422_not_500[/api/alerts/x1/dispatch-body4]`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L102) in `tests/test_auth.py`
- passed · 1.206 s · [`test_login_brute_force_gets_429_with_retry_after`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L78) in `tests/test_auth.py`
- passed · 0.489 s · [`test_user_create_validates`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L109) in `tests/test_auth.py`

**R4.3** Video feeds are protected: passwords hashed, secrets only in .env, sensitive fields not exposed in API responses or logs.
- passed · 0.12 s · [`test_env_file_is_ignored_and_no_secret_is_committed`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L135) in `tests/test_auth.py`
- passed · 0.044 s · [`test_init_env_generates_fresh_secrets_and_never_overwrites`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L171) in `tests/test_auth.py`
- passed · 0.29 s · [`test_no_secret_or_hash_leaks_in_responses`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L119) in `tests/test_auth.py`
- passed · 0.001 s · [`test_passwords_are_bcrypt_never_plain`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L47) in `tests/test_auth.py`
- passed · 0.256 s · [`test_tampered_or_forged_session_is_rejected`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L59) in `tests/test_auth.py`
- passed · 0.003 s · [`test_unhandled_errors_are_generic`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L127) in `tests/test_auth.py`

**R4.4** Critical actions are written to an audit log with user, time and action, viewable by the admin role.
- passed · 0.992 s · [`test_admin_sees_audit_others_do_not`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L162) in `tests/test_auth.py`
- passed · 0.031 s · [`test_audit_log_is_append_only`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L152) in `tests/test_auth.py`
- passed · 0.242 s · [`test_failed_login_is_audited_without_the_password`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L70) in `tests/test_auth.py`

**R5.1** All dashboard screens are available in English, Telugu and Hindi with a language switch; no hard-coded English on the main screens.
- passed · 0.014 s · [`test_every_key_the_ui_uses_exists`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_i18n.py#L28) in `tests/test_i18n.py`
- passed · 0.004 s · [`test_same_keys_same_placeholders_real_script[hi]`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_i18n.py#L17) in `tests/test_i18n.py`
- passed · 0.005 s · [`test_same_keys_same_placeholders_real_script[te]`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_i18n.py#L17) in `tests/test_i18n.py`

**R5.2** Alerts are clear without reading: icons, colours and a buzzer/voice cue for event and venue staff.
- passed · 1.494 s · [`test_alarm_waiting_at_page_load_plays_on_first_tap`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_e2e_browser.py#L156) in `tests/test_e2e_browser.py`
- passed · 0.003 s · [`test_alerts_use_icon_colour_and_voice`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_i18n.py#L53) in `tests/test_i18n.py`

**R5.3** The dashboard works on a 360 px wide phone screen without horizontal scrolling
- passed · 7.782 s · [`test_alert_ack_dispatch_reaches_phone_in_browser`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_e2e_browser.py#L118) in `tests/test_e2e_browser.py`

**R5.4** A first-run onboarding of at most 5 steps explains the main flow and can be replayed.
- passed · 0.002 s · [`test_onboarding_has_at_most_five_steps_and_is_replayable`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_i18n.py#L44) in `tests/test_i18n.py`

**NFR.1** Alert within 5 seconds of crossing threshold.
- passed · 0.246 s · [`test_proof_shows_live_alert_latency`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_edges.py#L113) in `tests/test_ops_edges.py`
- passed · 0.263 s · [`test_alert_reaches_control_room_under_one_second_and_needs_a_note`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py#L58) in `tests/test_ops_flow.py`
- passed · 0.264 s · [`test_feed_updates_to_screens_are_capped_but_level_changes_and_alerts_go_at_once`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py#L165) in `tests/test_ops_flow.py`
- passed · 4.302 s · [`test_stores_survive_concurrent_reads_and_writes`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_store_threads.py#L14) in `tests/test_store_threads.py`

**NFR.3** At least one end-to-end or integration test walks through the main user flow.
- passed · 7.782 s · [`test_alert_ack_dispatch_reaches_phone_in_browser`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_e2e_browser.py#L118) in `tests/test_e2e_browser.py`

**NFR.4** One-command setup (docker compose up or a start script) and a README with run steps, environment variables and test commands.
- passed · 0.01 s · [`test_readme_has_one_command_run_steps_env_vars_and_test_command`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_setup.py#L23) in `tests/test_setup.py`
- passed · 0.253 s · [`test_run_py_and_compose_are_the_one_command`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_setup.py#L37) in `tests/test_setup.py`
- passed · 0.29 s · [`test_setup_py_check_prints_the_docker_command_with_port_and_profile`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_setup.py#L65) in `tests/test_setup.py`
- passed · 0.082 s · [`test_setup_py_downloads_missing_weights_and_rejects_a_bad_sha256`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_setup.py#L52) in `tests/test_setup.py`

## Load test (one server worker, same laptop)

| Stage | Ingest per feed (16 Hz sent) | Limited by | Server CPU | Alert p50 / p95 | Alerts lost | Tile fps |
|---|---|---|---|---|---|---|
| demo (3 feeds, 5 screens, 20 phones) | 16.3 Hz | full rate | 30 % | 0.0092 / 0.0121 s | 0 | 10.9 |
| event day (10 feeds, 20 screens, 100 phones) | 9.5 Hz | server | 87 % | 0.0237 / 0.0367 s | 0 | 1.5 |
| stress (20 feeds, 50 screens, 200 phones) | 3.0 Hz | inconclusive | 80 % | 0.0332 / 0.0869 s | 0 | 0.2 |

A separate, unloaded probe times the alerts. 'Limited by' says which side capped ingest: *server* when an idle client queues as long as the loaded ones, *client* when a load process is pegged, otherwise *inconclusive* (at 20 feeds the server and every load process shared one laptop, so the machine itself was full).

## Measured files

- [`evidence/perf.csv`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/perf.csv): fps per feed from `python vision_worker.py --perf` (GPU, fp16, 3 feeds batched).
- [`evidence/mae.json`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/mae.json) and [`evidence/mae_per_image.csv`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/mae_per_image.csv): ShanghaiTech A and B test splits, every image.
- [`evidence/forecast_backtest.json`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/forecast_backtest.json): forecast error and alert lead time, from `eval/forecast_backtest.py`.
- [`evidence/rbac_matrix.md`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/rbac_matrix.md): every route × every role, requested for real.
- [`evidence/load_test.json`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/load_test.json): the load test above.
- [`evidence/lighthouse`](https://github.com/yash9723/aeris-phase2/tree/phase2-final/evidence/lighthouse): Lighthouse at 360 px for login, `/ops` and `/field` in English, Telugu and Hindi.
- [`evidence/coverage.json`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/coverage.json): line coverage from `pytest --cov`.
- [`screenshots`](https://github.com/yash9723/aeris-phase2/tree/phase2-final/screenshots): the running system, captured by `python scripts/capture_screenshots.py`.

## Reproduce

```bash
python -m pytest --cov=src --cov=vision_worker --cov-report=json:evidence/coverage.json   # tests + coverage
python vision_worker.py --perf --seconds 60      # fps (needs the model weights, see README)
python eval/shanghaitech_mae.py                 # counting accuracy (needs ShanghaiTech in data/)
python eval/forecast_backtest.py                # forecast + early-warning simulation
python eval/load_test.py                        # load test, ~4 min
python scripts/lighthouse_audit.py              # accessibility at 360 px
python scripts/build_proof.py                   # -> evidence/proof.json + this file
```
