"""Builds evidence/proof.json (shown on the admin /proof page) and EVIDENCE.md.

Every check has an outside judge: a pytest test tagged @pytest.mark.req("<id>") and/or a measured
artefact in evidence/. Nothing here is typed in by hand; a missing artefact is reported as FAIL.

    python -m pytest --cov=src --cov=vision_worker --cov-report=json:evidence/coverage.json
    python scripts/build_proof.py
"""
import csv
import json
import os
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EV = os.path.join(ROOT, "evidence")


def load(name):
    p = os.path.join(EV, name)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as fh:
        return json.load(fh) if name.endswith(".json") else list(csv.DictReader(fh))


TESTS = (load("test_results.json") or {}).get("tests", {})


def tests_for(req):
    rows = [(k, v) for k, v in TESTS.items() if req in v["req"]]
    passed = sum(v["outcome"] == "passed" for _, v in rows)
    ok = bool(rows) and passed == len(rows)
    return ok, f"{passed}/{len(rows)} tests pass", ", ".join(sorted({k.split("::")[0] for k, _ in rows})) or "no tests"


def fps():
    rows = load("perf.csv")
    if not rows:
        return False, "no perf run", "evidence/perf.csv"
    last = max(r["timestamp"] for r in rows)
    rows = [r for r in rows if r["timestamp"] == last]
    low = min(float(r["fps"]) for r in rows)
    return len(rows) >= 3 and low >= 5, f"{len(rows)} feeds, min {low:.1f} fps on {rows[0]['device']} (target 15)", "evidence/perf.csv"


def feeds():
    rows = load("perf.csv") or []
    n = len({r["feed_id"] for r in rows})
    ok, measured, ev = tests_for("R1.1")        # the density map (heatmap) drawn on each feed's frame
    return n >= 3 and ok, f"{n} feeds processed simultaneously · density map: {measured}", ev + ", evidence/perf.csv, config/feeds.json"


def setup():
    ok, measured, ev = tests_for("NFR.4")
    sc = load("setup_check.json")
    if not sc:
        return False, measured + " · fresh-clone run missing", ev + ", scripts/fresh_clone_check.py"
    runs = "; ".join(f"`{r['command']}` -> /login {r['status']} in {r['seconds']} s" for r in sc["runs"])
    return ok and sc["pass"], f"{measured} · fresh clone of commit {sc['commit'][:7]}, {sc['date'][:10]}: {runs}", ev + ", evidence/setup_check.json"


def mae():
    m = load("mae.json")
    if not m:
        return False, "not run", "eval/shanghaitech_mae.py"
    a, b = m["parts"]["A"], m["parts"]["B"]
    return True, (f"ShanghaiTech B MAE {b['mae']} ({b['images']} imgs, target <=12) · "
                  f"A MAE {a['mae']} ({a['images']} imgs, target <=90)"), "evidence/mae.json"


def forecast():
    f = load("forecast_backtest.json")
    if not f or "test_forecast_error" not in f:
        return False, "not run", "eval/forecast_backtest.py"
    h = f["test_forecast_error"]
    ok = h["5min"]["skill"] > 0          # spec: a 5-10 min forecast exists; our bar: 5 min beats "no change"
    return ok, ("SIMULATED: MAE vs persistence " + ", ".join(
        f"{k} {v['mae_model']} vs {v['mae_persistence']} ({'better' if v['skill'] > 0 else 'WORSE'})"
        for k, v in h.items())), "evidence/forecast_backtest.json"


def lead():
    ok, measured, ev = tests_for("R2.3")
    al = (load("forecast_backtest.json") or {}).get("test_alerts")
    if al:
        measured += (f" · SIMULATED: median lead {al['lead_minutes_median']} min, "
                     f"{al['share_warned_2min_ahead']:.0%} warned >=2 min ahead, steady false alarms {al['false_alarms_steady']}")
    return ok, measured, ev + ", evidence/forecast_backtest.json"


def coverage():
    c = load("coverage.json")
    if not c:
        return False, "not run", "pytest --cov"
    pct = c["totals"]["percent_covered"]
    return pct >= 60, f"{pct:.1f}% line coverage of src/ + vision_worker (spec 60, target 70)", "evidence/coverage.json"


def lighthouse():
    lh = load(os.path.join("lighthouse", "summary.json"))
    if not lh:
        return False, "not run", "python scripts/lighthouse_audit.py"
    m, n = lh["min"], len(lh["runs"])
    ok = m["accessibility"] >= 90 and lh["all_languages_loaded"]
    return ok, (f"{n} runs (login, ops, field x en/te/hi) at 360 px with live content: lowest accessibility "
                f"{m['accessibility']}, best practices {m['best-practices']}, performance {m['performance']}, SEO {m['seo']}"
                f"{'' if lh['all_languages_loaded'] else ' - a te/hi string file did not load'}"), "evidence/lighthouse/summary.json"


def load_test():
    lt = load("load_test.json")
    if not lt:
        return False, "not run", "python eval/load_test.py"
    parts = []
    for name, st in lt["stages"].items():
        a, how = st["alert_s"], "full rate" if st["full_rate"] else f"ingest {st['ingest_hz_per_feed']} Hz/feed, " + ("cause unclear" if st["bound_by"] == "inconclusive" else f"limited by {st['bound_by']}")
        parts.append(f"{name.split(' (')[0]} ({st['feeds']} feeds, {st['screens']} screens, {st['phones']} phones; {how}): "
                     f"alert p95 {a['p95']} s, {a['lost']} lost")
    return lt["pass"], "; ".join(parts), "evidence/load_test.json, eval/load_test.py"


CHECKS = [   # titles are the official Phase-2 "Done when" text, word for word
    ("R1.1", "At least 3 video feeds processed; count and density map per feed.", feeds),
    ("R1.2", "Zones drawn per camera with capacity.", lambda: tests_for("R1.2")),
    ("R1.3", "Runs >= 5 fps per feed on laptop GPU/CPU.", fps),
    ("R1.4", "Operators see all feeds in a grid view with the count and alert level on each tile.", lambda: tests_for("R1.4")),
    ("R2.1", "Count MAE reported on ShanghaiTech/own labelled frames.", mae),
    ("R2.2", "Short-term forecast (5-10 min) of density per zone.", forecast),
    ("R2.3", "Alerts when forecast crosses safe density.", lead),
    ("R2.4", "Crowd flow direction is estimated with optical flow and shown as arrows on each feed.", lambda: tests_for("R2.4")),
    ("R3.1", "Operators acknowledge each alert and add action notes; unacknowledged alerts repeat after 2 minutes.", lambda: tests_for("R3.1")),
    ("R3.2", "Field staff receive dispatched tasks on a mobile app within 10 seconds.", lambda: tests_for("R3.2")),
    ("R3.3", "An event report shows peak counts per zone and the time of each alert.", lambda: tests_for("R3.3")),
    ("R3.4", "No face recognition; privacy blur option.", lambda: tests_for("R3.4")),
    ("R4.1", "Login with at least these roles: operator, supervisor, field staff, admin; each API/action checks the role and returns 403 for a wrong role.", lambda: tests_for("R4.1")),
    ("R4.2", "All inputs are validated and the main endpoints are rate-limited (return 429 when exceeded); errors never crash the app.", lambda: tests_for("R4.2")),
    ("R4.3", "Video feeds are protected: passwords hashed, secrets only in .env, sensitive fields not exposed in API responses or logs.", lambda: tests_for("R4.3")),
    ("R4.4", "Critical actions are written to an audit log with user, time and action, viewable by the admin role.", lambda: tests_for("R4.4")),
    ("R5.1", "All dashboard screens are available in English, Telugu and Hindi with a language switch; no hard-coded English on the main screens.", lambda: tests_for("R5.1")),
    ("R5.2", "Alerts are clear without reading: icons, colours and a buzzer/voice cue for event and venue staff.", lambda: tests_for("R5.2")),
    ("R5.3", "The dashboard works on a 360 px wide phone screen without horizontal scrolling", lambda: tests_for("R5.3")),
    ("R5.3b", "... and passes a Lighthouse/Accessibility Scanner check (score >= 90 or no critical issues).", lighthouse),
    ("R5.4", "A first-run onboarding of at most 5 steps explains the main flow and can be replayed.", lambda: tests_for("R5.4")),
    ("NFR.1", "Alert within 5 seconds of crossing threshold.", lambda: tests_for("NFR.1")),
    ("NFR.1b", "Alert within 5 seconds of crossing threshold, also with the server under load (eval/load_test.py).", load_test),
    ("NFR.2", "Automated tests cover the new Phase-2 code (coverage >= 60% of the main backend/logic) and run with one command.", coverage),
    ("NFR.3", "At least one end-to-end or integration test walks through the main user flow.", lambda: tests_for("NFR.3")),
    ("NFR.4", "One-command setup (docker compose up or a start script) and a README with run steps, environment variables and test commands.", setup),
]


REPO = "https://github.com/yash9723/aeris-phase2"
TAG = "phase2-final"


# where each check is seen: screenshot in screenshots/ and time in HWA26-FGDS_demo.mp4 (2:30 cut)
DEMO = {"R1.1": ("07_control_room_3_live_feeds", "0:24"), "R1.2": ("07_control_room_3_live_feeds", "0:32"),
        "R1.3": ("07_control_room_3_live_feeds", "0:37"), "R1.4": ("07_control_room_3_live_feeds", "0:37"),
        "R2.1": ("", "0:44"), "R2.2": ("08_forecast_alert_before_limit", "1:00"),
        "R2.3": ("08_forecast_alert_before_limit", "1:00"), "R2.4": ("07_control_room_3_live_feeds", "0:32"),
        "R3.1": ("09_alert_acknowledged_and_dispatched", "1:03"), "R3.2": ("10_field_phone_task_received", "1:10"),
        "R3.3": ("12_event_report_peaks_and_alert_times", "1:17"), "R3.4": ("07_control_room_3_live_feeds", "1:24"),
        "R4.1": ("13_operator_gets_403_on_audit_log", "1:27"), "R4.2": ("15_login_flood_gets_429", "1:33"),
        "R4.3": ("", "1:33"), "R4.4": ("14_admin_audit_log_shows_ack", "1:38"),
        "R5.1": ("06_dashboard_in_telugu", "1:46"), "R5.2": ("10_field_phone_task_received", "2:01"),
        "R5.3": ("11_field_phone_in_hindi", "1:55"), "R5.3b": ("", "1:55"), "R5.4": ("16_onboarding_replay", "2:01"),
        "NFR.1": ("", "2:07"), "NFR.1b": ("", "2:07"), "NFR.2": ("", "2:07"), "NFR.3": ("", "2:07"), "NFR.4": ("", "2:07")}


def link(path):
    """Absolute link pinned to the release tag: EVIDENCE.md is also uploaded on its own, where relative links die."""
    path, _, name = path.partition("::")
    anchor = ""
    if name and os.path.exists(os.path.join(ROOT, path)):
        func = name.split("[")[0].split("::")[-1]
        with open(os.path.join(ROOT, path), encoding="utf-8") as fh:
            for i, line in enumerate(fh, 1):
                if line.lstrip().startswith(f"def {func}("):
                    anchor = f"#L{i}"
                    break
    kind = "tree" if os.path.isdir(os.path.join(ROOT, path)) else "blob"
    return f"[`{name or path}`]({REPO}/{kind}/{TAG}/{path}{anchor})"


def evidence_md(out):
    run = load("test_results.json") or {}
    al = (load("forecast_backtest.json") or {}).get("test_alerts") or {}
    fc = ((load("forecast_backtest.json") or {}).get("test_forecast_error") or {}).get("10min") or {}
    by_id = {c["id"]: c for c in out["checks"]}
    L = ["# AERIS Phase 2: evidence", "",
         f"Team **HWA26-FGDS** · HackWithAditya Level 2 · code: [{REPO.split('//')[1]} (tag `{TAG}`)]({REPO}/tree/{TAG})", "",
         f"Generated {out['generated_at']} by [`scripts/build_proof.py`]({REPO}/blob/{TAG}/scripts/build_proof.py) from the test run "
         "and the measured files in `evidence/`. Nothing in the tables below is typed by hand.", "",
         "## Summary", "",
         f"- **{out['passed']}/{out['total']} checks pass.** Every check is judged by a test tagged `@pytest.mark.req(\"<id>\")` and/or a measured file.",
         f"- **Test run** ({run.get('finished_at', '?')}, Python {run.get('python', '?')}, {run.get('os', '?')}): "
         f"**{run.get('passed', '?')} passed, {run.get('skipped', '?')} skipped, {run.get('failed', '?')} failed** of {run.get('collected', '?')} collected. "
         f"{len(run.get('tests', {}))} of them are tagged to a requirement and listed under each check below.",
         "- **Where we missed our own targets** (the checks above still pass against the spec):"]
    if fc:
        L.append(f"  - The 10 min forecast is worse than \"no change\" (MAE {fc['mae_model']} vs {fc['mae_persistence']}); only the 5 min forecast beats it (R2.2).")
    if al:
        L.append(f"  - Early warning: median lead {al['lead_minutes_median']} min, and only {al['share_warned_2min_ahead']:.0%} of surges were "
                 f"warned at least 2 min ahead (our target was 2 min). In exchange, {al['false_alarms_steady']} false alarms on steady crowds (R2.3).")
    L += ["  - R2.2 and R2.3 are measured on a **simulation** driven by our real counting errors, and are labelled SIMULATED.",
          "", "## Checks", "",
          "| Req | Check | Result | Measured | Evidence | Screenshot / video time |", "|---|---|---|---|---|---|"]
    for c in out["checks"]:
        ev = ", ".join(link(e.strip()) if not e.strip().startswith(("pytest", "python")) else f"`{e.strip()}`"
                       for e in c["evidence"].split(","))
        shot, t = DEMO.get(c["id"], ("", ""))
        seen = " · ".join(x for x in (f"`screenshots/{shot}.png`" if shot else "", f"video {t}" if t else "") if x)
        L.append(f"| {c['id']} | {c['title']} | {'PASS' if c['passed'] else '**FAIL**'} | {c['measured']} | {ev} | {seen} |")
    L += ["", "## Tests behind each check", "",
          "Outcome and time of every tagged test in the run above (`evidence/test_results.json`).", ""]
    for cid in by_id:
        rows = sorted((k, v) for k, v in run.get("tests", {}).items() if cid in v["req"])
        if rows:
            L.append(f"**{cid}** {by_id[cid]['title']}")
            L += [f"- {v['outcome']} · {v['seconds']} s · {link(k)} in `{k.split('::')[0]}`" for k, v in rows]
            L.append("")
    lt = load("load_test.json")
    if lt:
        L += ["## Load test (one server worker, same laptop)", "",
              "| Stage | Ingest per feed (16 Hz sent) | Limited by | Server CPU | Alert p50 / p95 | Alerts lost | Tile fps |",
              "|---|---|---|---|---|---|---|"]
        L += [f"| {name} | {st['ingest_hz_per_feed']} Hz | {st['bound_by'] or 'full rate'} | {st['cpu_percent_avg']['server']} % | "
              f"{st['alert_s']['p50']} / {st['alert_s']['p95']} s | {st['alert_s']['lost']} | {st['tile_fps_per_screen_tile']} |"
              for name, st in lt["stages"].items()]
        L += ["", "A separate, unloaded probe times the alerts. 'Limited by' says which side capped ingest: *server* when an idle "
              "client queues as long as the loaded ones, *client* when a load process is pegged, otherwise *inconclusive* "
              "(at 20 feeds the server and every load process shared one laptop, so the machine itself was full).", ""]
    L += ["## Measured files", "",
          f"- {link('evidence/perf.csv')}: fps per feed from `python vision_worker.py --perf` (GPU, fp16, 3 feeds batched).",
          f"- {link('evidence/mae.json')} and {link('evidence/mae_per_image.csv')}: ShanghaiTech A and B test splits, every image.",
          f"- {link('evidence/forecast_backtest.json')}: forecast error and alert lead time, from `eval/forecast_backtest.py`.",
          f"- {link('evidence/rbac_matrix.md')}: every route × every role, requested for real.",
          f"- {link('evidence/load_test.json')}: the load test above.",
          f"- {link('evidence/lighthouse')}: Lighthouse at 360 px for login, `/ops` and `/field` in English, Telugu and Hindi.",
          f"- {link('evidence/coverage.json')}: line coverage from `pytest --cov`.",
          f"- {link('screenshots')}: the running system, captured by `python scripts/capture_screenshots.py`.",
          "", "## Reproduce", "", "```bash",
          "python -m pytest --cov=src --cov=vision_worker --cov-report=json:evidence/coverage.json   # tests + coverage",
          "python vision_worker.py --perf --seconds 60      # fps (needs the model weights, see README)",
          "python eval/shanghaitech_mae.py                 # counting accuracy (needs ShanghaiTech in data/)",
          "python eval/forecast_backtest.py                # forecast + early-warning simulation",
          "python eval/load_test.py                        # load test, ~4 min",
          "python scripts/lighthouse_audit.py              # accessibility at 360 px",
          "python scripts/build_proof.py                   # -> evidence/proof.json + this file", "```", ""]
    return "\n".join(L)


def main():
    checks = []
    for cid, title, judge in CHECKS:
        passed, measured, evidence = judge()
        checks.append({"id": cid, "title": title, "passed": passed, "measured": measured, "evidence": evidence})
    out = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "passed": sum(c["passed"] for c in checks),
           "total": len(checks), "checks": checks}
    with open(os.path.join(EV, "proof.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
    with open(os.path.join(ROOT, "EVIDENCE.md"), "w", encoding="utf-8") as fh:
        fh.write(evidence_md(out))
    print(f"{out['passed']}/{out['total']} checks pass")
    for c in checks:
        print(("PASS " if c["passed"] else "FAIL ") + c["id"], c["measured"])


if __name__ == "__main__":
    main()
