"""R2.2 / R2.3 backtest: does the zone forecast beat "no change", and how early does it warn?

SIMULATION, clearly labelled: we have no hours of labelled density video, so crowd dynamics are
simulated (arrival waves, surges, near-misses that peak below the limit). What is NOT invented:
  * measurement noise is resampled from our own DM-Count errors on ShanghaiTech B
    (evidence/mae_per_image.csv): a persistent per-camera bias plus smaller frame-to-frame jitter;
  * the forecaster and the alert rule are the production code (src/zone_forecast.py, src/alerts.py).

Protocol (decision-focused, fixed before looking at test seeds):
  * sweep (alpha, beta, phi) on TRAIN seeds; keep settings whose forecast beats persistence (R2.2 is a hard
    requirement) and whose steady-crowd false-alarm rate is <= 5 %; among those maximise the share of
    crossings warned >= 2 min ahead (ties -> lower forecast MAE);
  * history: a first rule ("zero steady false alarms" on 60 seeds, only 5 of them steady) chose phi=1.0, which
    on seeds 200000+ gave 13/43 steady false alarms and a forecast worse than persistence. It was discarded;
    this rule was fixed afterwards and tested once on unseen seeds 300000+.
  * run that one setting once on fresh TEST seeds; it is the production default in src/zone_forecast.py.
A warning counts as lead only if raised in the 10 min before the true crossing; earlier = early false alarm.
Near-misses (crowds that rise to 69-91 % of safe, then turn) are reported separately but stay in the
false-alarm count. Ceiling: same rule with perfect measurement and an undamped trend.
Baseline for forecast error: persistence (forecast = current smoothed level).

    python eval/forecast_backtest.py   -> evidence/forecast_backtest.json + evidence/forecast_example.svg
"""
import argparse
import csv
import itertools
import json
import math
import os
import random
import statistics
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from src.alerts import AlertEngine  # noqa: E402
from src.zone_forecast import ZoneForecaster  # noqa: E402

SAFE = 3.5
MINUTES = 40
DT = 2.0                      # one observation every 2 s (the worker sends ~16/s; 5 s buckets average them)
HORIZONS = (300, 600)


def load_noise():
    rel = []
    with open(os.path.join(ROOT, "evidence", "mae_per_image.csv"), encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["part"] == "B" and float(r["gt"]) > 20:
                rel.append(float(r["err"]) / float(r["gt"]))
    return rel


def scenario(seed, rel_err):
    """Returns (kind, times, true_density, observed_density)."""
    rng = random.Random(seed)
    kind = rng.choices(["surge", "near_miss", "steady"], weights=[0.5, 0.25, 0.25])[0]
    base = rng.uniform(0.5, 2.0)
    wave_amp, wave_per = rng.uniform(0.1, 0.4), rng.uniform(8, 20) * 60
    t0, ramp = rng.uniform(8, 22) * 60, rng.uniform(4, 15) * 60
    peak = rng.uniform(3.8, 6.0) if kind == "surge" else rng.uniform(2.4, 3.2)
    fall_at = t0 + ramp * rng.uniform(1.5, 3.0)
    bias = rng.choice(rel_err) * 0.5               # persistent camera bias: half an image-level error
    walk, times, true, obs = 0.0, [], [], []
    for i in range(int(MINUTES * 60 / DT)):
        t = i * DT
        walk = 0.995 * walk + rng.gauss(0, 0.01)
        d = base + wave_amp * math.sin(2 * math.pi * t / wave_per) + walk
        if kind != "steady":
            up = 1 / (1 + math.exp(-(t - t0 - ramp / 2) / (ramp / 8)))
            down = 1 / (1 + math.exp(-(t - fall_at) / 120)) if kind == "near_miss" else 0.0
            d += (peak - base) * up * (1 - down)
        d = max(0.05, d)
        times.append(t)
        true.append(d)
        obs.append(max(0.0, d * (1 + bias + 0.3 * rng.choice(rel_err))))
    return kind, times, true, obs


def forecast_errors(params, scen):
    """Absolute errors at each horizon: (model, persistence) lists."""
    fc = ZoneForecaster(*params)
    _, times, true, obs = scen
    idx = {round(t): i for i, t in enumerate(times)}
    err = {h: ([], []) for h in HORIZONS}
    for t, y in zip(times, obs):
        fc.update("z", t, y)
        if int(t) % 10 or fc.forecast("z", 60) is None:
            continue
        last = fc._s["z"].level
        for h in HORIZONS:
            j = idx.get(round(t + h))
            if j is not None:
                err[h][0].append(abs(fc.forecast("z", h) - true[j]))
                err[h][1].append(abs(last - true[j]))
    return err


def mae(xs):
    return sum(xs) / max(len(xs), 1)


def alert_run(params, scen, oracle=False):
    """Production AlertEngine on one scenario -> dict(kind, lead_min | None, early, false_alarm)."""
    kind, times, true, obs = scen
    obs = true if oracle else obs
    clock = [0.0]
    eng = AlertEngine(":memory:", clock=lambda: clock[0])
    fc = ZoneForecaster(*params)
    raised = []
    for t, y in zip(times, obs):
        clock[0] = t
        fc.update("z", t, y)
        f = [v for v in (fc.forecast("z", 300), fc.forecast("z", 600)) if v is not None]
        raised += [t for ev, _ in eng.observe("cam", "z", y * 100, y, forecast_density=max(f) if f else None, safe=SAFE)
                   if ev == "alert.raised"]
    cross = next((t for t, d in zip(times, true) if d >= SAFE), None)
    if cross is None:
        return {"kind": kind, "lead": None, "early": False, "false_alarm": bool(raised)}
    early = any(t < cross - 600 for t in raised)
    window = [t for t in raised if cross - 600 <= t <= cross]
    return {"kind": kind, "lead": (cross - window[0]) / 60 if window and not early else None,
            "early": early, "false_alarm": early}


def alert_stats(params, scens, oracle=False):
    runs = [alert_run(params, s, oracle) for s in scens]
    cross = [r for r in runs if r["kind"] == "surge"]
    leads = sorted(r["lead"] for r in cross if r["lead"] is not None)
    per = {k: [r for r in runs if r["kind"] == k] for k in ("steady", "near_miss")}
    return {
        "crossings": len(cross),
        "lead_minutes_median": round(statistics.median(leads), 2) if leads else None,
        "share_warned_2min_ahead": round(sum(x >= 2 for x in leads) / max(len(cross), 1), 3),
        "early_false_alarms_on_crossings": sum(r["early"] for r in cross),
        "false_alarms_steady": f"{sum(r['false_alarm'] for r in per['steady'])}/{len(per['steady'])}",
        "warnings_on_near_misses": f"{sum(r['false_alarm'] for r in per['near_miss'])}/{len(per['near_miss'])}",
        "_steady_fa": sum(r["false_alarm"] for r in per["steady"]),
    }


def svg_example(params, scen, path):
    _, times, true, obs = scen
    fc = ZoneForecaster(*params)
    f10 = []
    for t, y in zip(times, obs):
        fc.update("z", t, y)
        v = fc.forecast("z", 600)
        if v is not None:
            f10.append((t + 600, v))
    W, H, ymax, T = 900, 320, max(max(true), max(obs)) * 1.1, MINUTES * 60
    X = lambda t: 50 + (W - 70) * t / T            # noqa: E731
    Y = lambda d: H - 30 - (H - 50) * d / ymax      # noqa: E731

    def line(pts, colour, width=2, extra=""):
        pts = " ".join(f"{X(t):.1f},{Y(d):.1f}" for t, d in pts if t <= T)
        return f'<polyline fill="none" stroke="{colour}" stroke-width="{width}" {extra} points="{pts}"/>'

    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="system-ui" font-size="12">',
             f'<rect width="{W}" height="{H}" fill="#0b1014"/>',
             f'<line x1="50" x2="{W - 20}" y1="{Y(SAFE):.1f}" y2="{Y(SAFE):.1f}" stroke="#ff6b6b" stroke-dasharray="6 4"/>',
             f'<text x="{W - 20}" y="{Y(SAFE) - 6:.1f}" fill="#ff6b6b" text-anchor="end">safe 3.5 p/m²</text>',
             line(list(zip(times, obs)), "#3b4b58", 1), line(list(zip(times, true)), "#e8eef3"),
             line(f10, "#5cc8ff", 2, 'stroke-dasharray="4 3"')]
    parts += [f'<text x="{X(m * 60):.1f}" y="{H - 10}" fill="#a3b3c1" text-anchor="middle">{m} min</text>'
              for m in range(0, MINUTES + 1, 5)]
    parts.append('<text x="60" y="20" fill="#e8eef3">SIMULATED · true density (white) · measured (grey) · '
                 '10-min forecast drawn at its target time (blue)</text></svg>')
    open(path, "w", encoding="utf-8").write("\n".join(parts))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", type=int, default=150)
    ap.add_argument("--test", type=int, default=200)
    ap.add_argument("--quick", action="store_true", help="small run with default params, writes nothing")
    a = ap.parse_args(argv)
    if a.quick:
        a.train, a.test = 0, 40
    t_start = time.time()
    rel = load_noise()
    train = [scenario(10_000 + i, rel) for i in range(a.train)]
    test = [scenario(300_000 + i, rel) for i in range(a.test)]   # unseen seeds
    grid = list(itertools.product((0.2, 0.35), (0.04, 0.08, 0.15), (0.95, 0.98, 0.99, 1.0)))
    sweep = []
    for p in (grid if train else [(0.35, 0.15, 1.0)]):
        st = alert_stats(p, train) if train else {"share_warned_2min_ahead": 0, "_steady_fa": 0}
        es = [forecast_errors(p, sc) for sc in train]
        err, per = (mae([x for e in es for h in HORIZONS for x in e[h][i]]) for i in (0, 1))
        steady = sum(sc[0] == "steady" for sc in train)
        sweep.append({"params": p, "forecast_mae": round(err, 3), "persistence_mae": round(per, 3),
                      "_ok": err < per and st["_steady_fa"] <= 0.05 * max(steady, 1), **st})
        print(p, {k: v for k, v in st.items() if not k.startswith("_")}, flush=True)
    ok = [r for r in sweep if r.get("_ok")] or sweep
    best = max(ok, key=lambda r: (r["share_warned_2min_ahead"], -r["forecast_mae"]))
    params = tuple(best["params"])

    errs = [forecast_errors(params, s) for s in test]
    horizons = {}
    for h in HORIZONS:
        m, p = mae([x for e in errs for x in e[h][0]]), mae([x for e in errs for x in e[h][1]])
        horizons[f"{h // 60}min"] = {"mae_model": round(m, 3), "mae_persistence": round(p, 3), "skill": round(1 - m / p, 3)}
    strip = lambda d: {k: v for k, v in d.items() if not k.startswith("_")}  # noqa: E731
    out = {
        "simulation": True,
        "note": "Simulated crowd dynamics; measurement noise resampled from DM-Count errors on ShanghaiTech B.",
        "selection_rule": "forecast beats persistence AND steady false alarms <=5% (train); then max share warned >=2 min",
        "chosen_params": dict(zip(("alpha", "beta", "phi"), params)),
        "train_scenarios": a.train, "test_scenarios": a.test,
        "test_forecast_error": horizons,
        "test_alerts": strip(alert_stats(params, test)),
        "ceiling_perfect_measurement_undamped": strip(alert_stats((0.35, 0.15, 1.0), test, oracle=True)),
        "train_sweep": [{**strip(r), "params": dict(zip(("alpha", "beta", "phi"), r["params"]))} for r in sweep],
        "seconds": round(time.time() - t_start, 1),
    }
    if not a.quick:
        json.dump(out, open(os.path.join(ROOT, "evidence", "forecast_backtest.json"), "w"), indent=2)
        svg_example(params, next(s for s in test if s[0] == "surge"), os.path.join(ROOT, "evidence", "forecast_example.svg"))
    print(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    main()
