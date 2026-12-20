# M2 · Accuracy and surge forecasting (R2): owner HWA26-FGDS

**What it does:** measures how accurate our counts are on a public benchmark, forecasts each zone's density 5 and 10 minutes ahead, raises an alert *before* density crosses the safe limit, and draws crowd-flow arrows.

**Files:** `eval/shanghaitech_mae.py`, `eval/forecast_backtest.py`, `src/zone_forecast.py` (per-zone 5/10 min forecast), `src/optical_flow.py` (flow arrows), `vision_worker.py`.

**How it works:**
- **MAE** = mean over images of |predicted count − true count|, on the full ShanghaiTech Part A (182 test images) and Part B (316) test sets. RMSE is reported too.
- **Forecast:** per-zone history, then a trend model for t+5 and t+10 min. It is backtested against the naive "no change" baseline on held-out replay, At 5 min it beats that baseline; at 10 min it does not yet (disclosed in EVIDENCE.md as a known miss).
- **Forecast alert:** fires when the predicted density crosses the zone's safe band. Lead time is measured.
- **Flow:** Farneback dense optical flow, averaged per grid cell and drawn as arrows.

**Done when (checked at MC-2):** MAE reported; 5–10 min forecast per zone; forecast alert; arrows on each feed.

**Proof:** `evidence/mae.json`, `evidence/forecast_backtest.json`.

**Be ready to explain:** MAE vs RMSE; why a forecast must beat the persistence baseline; what optical flow measures.

Reviewed by owner: [ ]
