"""R2.2 short-term density forecast per zone (5 and 10 minutes ahead).

Method: Holt's linear exponential smoothing with a damped trend (Gardner & McKenzie),
run on fixed 5-second buckets so irregular frame timing does not bias the trend.
h-step forecast = level + (phi + phi^2 + ... + phi^h) * trend, clipped at 0.
Parameters (0.35, 0.15, 0.98) were chosen by eval/forecast_backtest.py (decision-focused: beat persistence,
<=5 % steady-crowd false alarms, then maximise early warning) - see evidence/forecast_backtest.json.
Note phi damps per 5 s bucket, so the effective trend horizon is ~4 min even for the 10-min forecast.
"""
STEP_S = 5.0
MIN_BUCKETS = 12  # one minute of history before forecasting


class _State:
    __slots__ = ("bucket", "acc", "n", "level", "trend", "count")

    def __init__(self):
        self.bucket, self.acc, self.n = None, 0.0, 0
        self.level = self.trend = None
        self.count = 0


class ZoneForecaster:
    def __init__(self, alpha=0.35, beta=0.15, phi=0.98, step_s=STEP_S):
        self.alpha, self.beta, self.phi, self.step_s = alpha, beta, phi, step_s
        self._s = {}

    def update(self, key, t, value):
        s = self._s.setdefault(key, _State())
        b = int(t // self.step_s)
        if s.bucket is None:
            s.bucket = b
        if b != s.bucket:
            self._fold(s, s.acc / max(s.n, 1))
            for _ in range(min(b - s.bucket - 1, 60)):  # gaps: carry level forward
                self._fold(s, s.level)
            s.bucket, s.acc, s.n = b, 0.0, 0
        s.acc += float(value)
        s.n += 1

    def _fold(self, s, y):
        if s.level is None:
            s.level, s.trend = y, 0.0
        else:
            prev = s.level
            s.level = self.alpha * y + (1 - self.alpha) * (prev + self.phi * s.trend)
            s.trend = self.beta * (s.level - prev) + (1 - self.beta) * self.phi * s.trend
        s.count += 1

    def forecast(self, key, horizon_s):
        s = self._s.get(key)
        if s is None or s.level is None or s.count < MIN_BUCKETS:
            return None
        h = int(round(horizon_s / self.step_s))
        damp = sum(self.phi ** i for i in range(1, h + 1))
        return max(0.0, s.level + damp * s.trend)

    def trend_per_min(self, key):
        s = self._s.get(key)
        return None if s is None or s.trend is None else s.trend * (60.0 / self.step_s)
