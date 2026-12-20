# M3 · Operator workflow and reports (R3): owner HWA26-FGDS

**What it does:** turns detections into action. Operators acknowledge alerts with notes. Unacknowledged alerts repeat every 2 minutes. Tasks are dispatched to field staff's phones in under a second. Event reports are produced, and faces are blurred.

**Files:** `src/alerts.py` (alert engine), `src/ops_api.py` (WebSocket `/ws`, dispatch, event report as CSV and PDF), `static/ops/` (control room), `static/field/` (installable PWA), face blur in `vision_worker.py`.

**How it works:**
- **Alert state machine:** raised → acknowledged (note required) → resolved.
- **Re-notify:** a timer re-sends unacked alerts every 120 s.
- **Dedupe:** one open alert per zone, so operators aren't flooded.
- **Dispatch:** creates a task, pushes it over WebSocket to the field PWA, and the phone speaks it and vibrates.
- **Report:** peak count per zone and every alert with its raise, ack and resolve times, as PDF and CSV.
- **Privacy:** faces are *detected only to blur them*. There is no recognition and no identity is stored.

**Done when (checked at MC-3):** ack with notes, 2-min repeat; field task < 10 s (our target is < 1 s); report; blur option, no face recognition.

**Proof:** `tests/test_alerts.py`, `tests/test_ops_flow.py`, and `tests/test_e2e_browser.py` (alert → ack → dispatch → phone in a real browser, timed).

**Be ready to explain:** the state machine; why dedupe prevents alarm fatigue; how WebSocket push differs from polling.

Reviewed by owner: [ ]
