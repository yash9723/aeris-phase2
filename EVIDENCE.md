# AERIS Phase 2: evidence

Team **HWA26-FGDS "Git Push Kar na Bhai"** · HackWithAditya Level 2 · code: [github.com/yash9723/aeris-phase2 (tag `phase2-final`)](https://github.com/yash9723/aeris-phase2/tree/phase2-final)

Generated 2026-12-20T05:34:12 by [`scripts/build_proof.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/scripts/build_proof.py) from the test run and the measured files in `evidence/`. Nothing in the tables below is typed by hand.

## Summary

- **25/25 checks pass.** Every check is judged by a test tagged `@pytest.mark.req("<id>")` and/or a measured file.
- **Test run** (2026-12-20 05:34, Python 3.12.10, Windows 11): **285 passed, 2 skipped, 0 failed** of 287 collected. 58 of them are tagged to a requirement and listed under each check below.
- **Where we missed our own targets** (the checks above still pass against the spec):
  - The 10 min forecast is worse than "no change" (MAE 0.997 vs 0.971); only the 5 min forecast beats it (R2.2).
  - Early warning: median lead 1.63 min, and only 29% of surges were warned at least 2 min ahead (our target was 2 min). In exchange, 0/49 false alarms on steady crowds (R2.3).
  - R2.2 and R2.3 are measured on a **simulation** driven by our real counting errors, and are labelled SIMULATED.

## Checks

| Req | Check | Result | Measured | Evidence |
|---|---|---|---|---|
| R1.1 | At least 3 camera feeds processed at once | PASS | 3 feeds processed simultaneously | [`evidence/perf.csv`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/perf.csv), [`config/feeds.json`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/config/feeds.json) |
| R1.2 | Zones with capacity and live density | PASS | 2/2 tests pass | [`tests/test_ops_flow.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py), [`tests/test_pipeline_units.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_pipeline_units.py) |
| R1.3 | At least 5 fps per feed | PASS | 3 feeds, min 17.0 fps on NVIDIA GeForce RTX 4060 Laptop GPU (target 15) | [`evidence/perf.csv`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/perf.csv) |
| R1.4 | Grid shows every feed with its zone counts; one column on a 360 px phone | PASS | 1/1 tests pass | [`tests/test_e2e_browser.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_e2e_browser.py) |
| R2.1 | Counting accuracy (MAE) on ShanghaiTech | PASS | ShanghaiTech B MAE 11.97 (316 imgs, target <=12) · A MAE 73.52 (182 imgs, target <=90) | [`evidence/mae.json`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/mae.json) |
| R2.2 | 5 and 10 min forecast per zone; the 5 min forecast beats 'no change' | PASS | SIMULATED: MAE vs persistence 5min 0.562 vs 0.596 (better), 10min 0.997 vs 0.971 (WORSE) | [`evidence/forecast_backtest.json`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/forecast_backtest.json) |
| R2.3 | Forecast alert fires before the limit is crossed | PASS | 2/2 tests pass · SIMULATED: median lead 1.63 min, 29% warned >=2 min ahead, steady false alarms 0/49 | [`tests/test_alerts.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_alerts.py), [`tests/test_ops_flow.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py), [`evidence/forecast_backtest.json`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/forecast_backtest.json) |
| R2.4 | Flow arrows show movement, drone drift removed | PASS | 1/1 tests pass | [`tests/test_flow.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_flow.py) |
| R3.1 | Acknowledge with note; repeat every 2 min until acked | PASS | 8/8 tests pass | [`tests/test_alerts.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_alerts.py), [`tests/test_ops_edges.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_edges.py), [`tests/test_ops_flow.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py) |
| R3.2 | Field task reaches the phone in under 10 s | PASS | 4/4 tests pass | [`tests/test_alerts.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_alerts.py), [`tests/test_e2e_browser.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_e2e_browser.py), [`tests/test_ops_edges.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_edges.py), [`tests/test_ops_flow.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py) |
| R3.3 | Event report with peaks and alert times | PASS | 2/2 tests pass | [`tests/test_alerts.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_alerts.py), [`tests/test_ops_flow.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py) |
| R3.4 | No face recognition; faces blurred | PASS | 1/1 tests pass | [`tests/test_ops_flow.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py) |
| R4.1 | Roles (operator, supervisor, field staff, admin, viewer); wrong role gets 403 (route x role matrix) | PASS | 11/11 tests pass | [`tests/test_auth.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py), [`tests/test_ops_flow.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py), [`tests/test_rbac_matrix.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_rbac_matrix.py) |
| R4.2 | Input validation (422) and rate limits (429) | PASS | 8/8 tests pass | [`tests/test_auth.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py) |
| R4.3 | bcrypt passwords, secrets in .env, no leaks | PASS | 6/6 tests pass | [`tests/test_auth.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py) |
| R4.4 | Append-only audit log, admin only | PASS | 3/3 tests pass | [`tests/test_auth.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py) |
| R5.1 | English, Telugu, Hindi complete | PASS | 3/3 tests pass | [`tests/test_i18n.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_i18n.py) |
| R5.2 | Alerts use icon + colour + voice | PASS | 2/2 tests pass | [`tests/test_e2e_browser.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_e2e_browser.py), [`tests/test_i18n.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_i18n.py) |
| R5.3 | Usable on a 360 px phone screen (no sideways scrolling) | PASS | 1/1 tests pass | [`tests/test_e2e_browser.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_e2e_browser.py) |
| R5.3b | Lighthouse accessibility at least 90 on a 360 px phone, every page and language | PASS | 9 runs (login, ops, field x en/te/hi) at 360 px with live content: lowest accessibility 100, best practices 96, performance 96, SEO 91 | [`evidence/lighthouse/summary.json`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/lighthouse/summary.json) |
| R5.4 | Onboarding in 5 steps or fewer, replayable | PASS | 1/1 tests pass | [`tests/test_i18n.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_i18n.py) |
| NFR.1 | Alert reaches the control room in under 5 s (target 1 s) | PASS | 4/4 tests pass | [`tests/test_ops_edges.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_edges.py), [`tests/test_ops_flow.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py), [`tests/test_store_threads.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_store_threads.py) |
| NFR.1b | Alerts stay under 5 s with the server under load (one uvicorn worker) | PASS | demo (3 feeds, 5 screens, 20 phones; full rate): alert p95 0.0121 s, 0 lost; event day (10 feeds, 20 screens, 100 phones; ingest 9.5 Hz/feed, limited by server): alert p95 0.0367 s, 0 lost; stress (20 feeds, 50 screens, 200 phones; ingest 3.0 Hz/feed, cause unclear): alert p95 0.0869 s, 0 lost | [`evidence/load_test.json`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/load_test.json), [`eval/load_test.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/eval/load_test.py) |
| NFR.2 | Test coverage at least 60% | PASS | 71.3% line coverage of src/ + vision_worker (spec 60, target 70) | [`evidence/coverage.json`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/evidence/coverage.json) |
| NFR.3 | End-to-end in a real browser: alert -> ack -> dispatch -> phone | PASS | 1/1 tests pass | [`tests/test_e2e_browser.py`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_e2e_browser.py) |

## Tests behind each check

Outcome and time of every tagged test in the run above (`evidence/test_results.json`).

**R1.2** Zones with capacity and live density
- passed · 0.229 s · [`test_zones_carry_capacity_and_density`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py#L42) in `tests/test_ops_flow.py`
- passed · 0.004 s · [`test_publish_sends_zone_density_and_annotated_frame`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_pipeline_units.py#L35) in `tests/test_pipeline_units.py`

**R1.4** Grid shows every feed with its zone counts; one column on a 360 px phone
- passed · 3.256 s · [`test_control_room_shows_feeds_as_a_grid`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_e2e_browser.py#L189) in `tests/test_e2e_browser.py`

**R2.3** Forecast alert fires before the limit is crossed
- passed · 0.0 s · [`test_forecast_alert_before_threshold`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_alerts.py#L73) in `tests/test_alerts.py`
- passed · 0.74 s · [`test_forecast_alert_fires_before_the_limit_is_crossed`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py#L109) in `tests/test_ops_flow.py`

**R2.4** Flow arrows show movement, drone drift removed
- passed · 0.017 s · [`test_arrows_follow_the_moving_group_and_ignore_camera_drift`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_flow.py#L10) in `tests/test_flow.py`

**R3.1** Acknowledge with note; repeat every 2 min until acked
- passed · 0.001 s · [`test_ack_requires_note_and_stops_repeats`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_alerts.py#L53) in `tests/test_alerts.py`
- passed · 0.001 s · [`test_escalation_rearms_ack`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_alerts.py#L64) in `tests/test_alerts.py`
- passed · 0.001 s · [`test_raise_once_per_zone_no_flood`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_alerts.py#L31) in `tests/test_alerts.py`
- passed · 0.001 s · [`test_unacked_repeats_after_two_minutes`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_alerts.py#L40) in `tests/test_alerts.py`
- passed · 0.294 s · [`test_ack_resolve_lifecycle_and_error_codes`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_edges.py#L32) in `tests/test_ops_edges.py`
- passed · 0.283 s · [`test_renotify_loop_repeats_unacked_alerts`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_edges.py#L47) in `tests/test_ops_edges.py`
- passed · 0.272 s · [`test_alert_reaches_control_room_under_one_second_and_needs_a_note`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py#L58) in `tests/test_ops_flow.py`
- passed · 0.35 s · [`test_one_alert_per_zone_no_flood`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py#L78) in `tests/test_ops_flow.py`

**R3.2** Field task reaches the phone in under 10 s
- passed · 0.001 s · [`test_dispatch_and_task_ownership`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_alerts.py#L92) in `tests/test_alerts.py`
- passed · 1.651 s · [`test_alert_ack_dispatch_reaches_phone_in_browser`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_e2e_browser.py#L118) in `tests/test_e2e_browser.py`
- passed · 0.713 s · [`test_field_phone_gets_open_tasks_again_after_reconnect`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_edges.py#L88) in `tests/test_ops_edges.py`
- passed · 0.723 s · [`test_dispatch_reaches_field_phone_under_one_second`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py#L87) in `tests/test_ops_flow.py`

**R3.3** Event report with peaks and alert times
- passed · 0.001 s · [`test_report_has_peaks_and_alert_times`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_alerts.py#L106) in `tests/test_alerts.py`
- passed · 0.954 s · [`test_event_report_has_peaks_and_alert_times`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py#L125) in `tests/test_ops_flow.py`

**R3.4** No face recognition; faces blurred
- passed · 0.013 s · [`test_privacy_detection_only_no_face_recognition`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py#L143) in `tests/test_ops_flow.py`

**R4.1** Roles (operator, supervisor, field staff, admin, viewer); wrong role gets 403 (route x role matrix)
- passed · 0.22 s · [`test_each_role_logs_in_to_its_home[admin1-admin-/admin]`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L23) in `tests/test_auth.py`
- passed · 0.218 s · [`test_each_role_logs_in_to_its_home[field1-field_staff-/field]`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L23) in `tests/test_auth.py`
- passed · 0.222 s · [`test_each_role_logs_in_to_its_home[operator1-operator-/]`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L23) in `tests/test_auth.py`
- passed · 0.222 s · [`test_each_role_logs_in_to_its_home[supervisor1-supervisor-/]`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L23) in `tests/test_auth.py`
- passed · 0.439 s · [`test_redirect_param_cannot_escalate`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L31) in `tests/test_auth.py`
- passed · 0.01 s · [`test_unauthenticated_html_goes_to_login_api_gets_401`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L40) in `tests/test_auth.py`
- passed · 0.01 s · [`test_vision_ingest_rejects_callers_without_token`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py#L51) in `tests/test_ops_flow.py`
- passed · 0.004 s · [`test_websocket_rejects_anonymous`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py#L156) in `tests/test_ops_flow.py`
- passed · 2.386 s · [`test_denied_cells_return_403_and_matrix_is_written`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_rbac_matrix.py#L48) in `tests/test_rbac_matrix.py`
- passed · 0.001 s · [`test_every_route_has_an_explicit_policy`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_rbac_matrix.py#L42) in `tests/test_rbac_matrix.py`
- passed · 0.0 s · [`test_internal_routes_need_worker_token_off_host`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_rbac_matrix.py#L82) in `tests/test_rbac_matrix.py`

**R4.2** Input validation (422) and rate limits (429)
- passed · 1.83 s · [`test_api_flood_gets_429`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L88) in `tests/test_auth.py`
- passed · 0.226 s · [`test_bad_input_is_422_not_500[/api/alerts/x1/ack-body0]`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L102) in `tests/test_auth.py`
- passed · 0.218 s · [`test_bad_input_is_422_not_500[/api/alerts/x1/ack-body1]`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L102) in `tests/test_auth.py`
- passed · 0.232 s · [`test_bad_input_is_422_not_500[/api/alerts/x1/ack-body2]`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L102) in `tests/test_auth.py`
- passed · 0.22 s · [`test_bad_input_is_422_not_500[/api/alerts/x1/dispatch-body3]`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L102) in `tests/test_auth.py`
- passed · 0.228 s · [`test_bad_input_is_422_not_500[/api/alerts/x1/dispatch-body4]`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L102) in `tests/test_auth.py`
- passed · 1.073 s · [`test_login_brute_force_gets_429_with_retry_after`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L78) in `tests/test_auth.py`
- passed · 0.461 s · [`test_user_create_validates`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L109) in `tests/test_auth.py`

**R4.3** bcrypt passwords, secrets in .env, no leaks
- passed · 0.098 s · [`test_env_file_is_ignored_and_no_secret_is_committed`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L135) in `tests/test_auth.py`
- passed · 0.022 s · [`test_init_env_generates_fresh_secrets_and_never_overwrites`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L171) in `tests/test_auth.py`
- passed · 0.275 s · [`test_no_secret_or_hash_leaks_in_responses`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L119) in `tests/test_auth.py`
- passed · 0.001 s · [`test_passwords_are_bcrypt_never_plain`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L47) in `tests/test_auth.py`
- passed · 0.227 s · [`test_tampered_or_forged_session_is_rejected`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L59) in `tests/test_auth.py`
- passed · 0.003 s · [`test_unhandled_errors_are_generic`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L127) in `tests/test_auth.py`

**R4.4** Append-only audit log, admin only
- passed · 0.929 s · [`test_admin_sees_audit_others_do_not`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L162) in `tests/test_auth.py`
- passed · 0.039 s · [`test_audit_log_is_append_only`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L152) in `tests/test_auth.py`
- passed · 0.214 s · [`test_failed_login_is_audited_without_the_password`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_auth.py#L70) in `tests/test_auth.py`

**R5.1** English, Telugu, Hindi complete
- passed · 0.01 s · [`test_every_key_the_ui_uses_exists`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_i18n.py#L28) in `tests/test_i18n.py`
- passed · 0.002 s · [`test_same_keys_same_placeholders_real_script[hi]`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_i18n.py#L17) in `tests/test_i18n.py`
- passed · 0.002 s · [`test_same_keys_same_placeholders_real_script[te]`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_i18n.py#L17) in `tests/test_i18n.py`

**R5.2** Alerts use icon + colour + voice
- passed · 1.456 s · [`test_alarm_waiting_at_page_load_plays_on_first_tap`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_e2e_browser.py#L156) in `tests/test_e2e_browser.py`
- passed · 0.002 s · [`test_alerts_use_icon_colour_and_voice`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_i18n.py#L53) in `tests/test_i18n.py`

**R5.3** Usable on a 360 px phone screen (no sideways scrolling)
- passed · 1.651 s · [`test_alert_ack_dispatch_reaches_phone_in_browser`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_e2e_browser.py#L118) in `tests/test_e2e_browser.py`

**R5.4** Onboarding in 5 steps or fewer, replayable
- passed · 0.002 s · [`test_onboarding_has_at_most_five_steps_and_is_replayable`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_i18n.py#L44) in `tests/test_i18n.py`

**NFR.1** Alert reaches the control room in under 5 s (target 1 s)
- passed · 0.231 s · [`test_proof_shows_live_alert_latency`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_edges.py#L113) in `tests/test_ops_edges.py`
- passed · 0.272 s · [`test_alert_reaches_control_room_under_one_second_and_needs_a_note`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py#L58) in `tests/test_ops_flow.py`
- passed · 0.263 s · [`test_feed_updates_to_screens_are_capped_but_level_changes_and_alerts_go_at_once`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_ops_flow.py#L165) in `tests/test_ops_flow.py`
- passed · 4.315 s · [`test_stores_survive_concurrent_reads_and_writes`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_store_threads.py#L14) in `tests/test_store_threads.py`

**NFR.3** End-to-end in a real browser: alert -> ack -> dispatch -> phone
- passed · 1.651 s · [`test_alert_ack_dispatch_reaches_phone_in_browser`](https://github.com/yash9723/aeris-phase2/blob/phase2-final/tests/test_e2e_browser.py#L118) in `tests/test_e2e_browser.py`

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
