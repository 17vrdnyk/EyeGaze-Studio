"""The paper's calibration plus orientation-aware, marker-free seat realignment."""

from collections import deque

import numpy as np

GRID = [
    (0, 0),
    (0.5, 0),
    (1, 0),
    (0.25, 0.25),
    (0.75, 0.25),
    (0, 0.5),
    (0.5, 0.5),
    (1, 0.5),
    (0.25, 0.75),
    (0.75, 0.75),
    (0, 1),
    (0.5, 1),
    (1, 1),
]
REALIGN = [(0.15, 0.22), (0.85, 0.22), (0.5, 0.82)]
VERIFY = [(0.39, 0.46), (0.81, 0.16), (0.19, 0.84), (0.83, 0.78), (0.17, 0.15)]
POINTS = {"fit": GRID, "align": REALIGN, "check": VERIFY}


class Network:
    """2-32-16-2 ReLU network with an affine starting fit and full-batch Adam."""

    def __init__(self, x, y):
        x, y = np.asarray(x), np.asarray(y)
        if (
            x.shape != (13, 2)
            or y.shape != (13, 2)
            or not np.isfinite([x, y]).all()
            or min(np.ptp(x, axis=0)) < 0.025
        ):
            raise ValueError(
                "Too little eye travel. Check the detector and repeat the grid."
            )
        self.lo, self.span = x.min(0), np.ptp(x, axis=0) + 1e-8
        u = (x - self.lo) / self.span
        affine = np.column_stack((u, np.ones(len(u))))
        if np.linalg.cond(affine) > 35:
            raise ValueError("Missing one axis of eye movement. Check all 13 points.")
        # Start near a linear response so 13 locations need only teach residual curvature.
        coef = np.linalg.lstsq(affine, y, rcond=None)[0]
        rng = np.random.default_rng(42)
        w1 = rng.normal(0, 0.65, (2, 32))
        b1 = -w1.sum(0) * 0.5 + rng.uniform(-0.3, 0.3, 32)
        w1[:, :2], b1[:2] = np.eye(2), 0.5
        w2 = rng.normal(0, 0.20, (32, 16))
        w2[:, :2] = 0.0
        w2[:2, :2] = np.eye(2)
        b2 = np.zeros(16)
        w3 = np.zeros((16, 2))
        w3[:2] = coef[:2]
        b3 = coef[2] - 0.5 * coef[:2].sum(0)
        self.params = (w1, b1, w2, b2, w3, b3)
        m = [np.zeros_like(p) for p in self.params]
        v = [np.zeros_like(p) for p in self.params]
        for step in range(1, 501):
            h = np.maximum(u @ w1 + b1, 0)
            j = np.maximum(h @ w2 + b2, 0)
            dy = (j @ w3 + b3 - y) / len(u)
            if np.max(abs(dy)) * len(u) < 0.001:
                break
            dj = (dy @ w3.T) * (j > 0)
            dh = (dj @ w2.T) * (h > 0)
            grads = (u.T @ dh, dh.sum(0), h.T @ dj, dj.sum(0), j.T @ dy, dy.sum(0))
            for i, (param, g) in enumerate(zip(self.params, grads)):
                m[i] = 0.9 * m[i] + 0.1 * g
                v[i] = 0.999 * v[i] + 0.001 * g * g
                param -= (
                    0.002
                    * (m[i] / (1 - 0.9**step))
                    / (np.sqrt(v[i] / (1 - 0.999**step)) + 1e-8)
                )
        self.steps = step
        self.loss = float(np.mean((self.forward(u) - y) ** 2))
        if not np.isfinite(self.loss) or self.loss > 0.004:
            raise ValueError(
                "Inconsistent eye samples. Repeat calibration with a steady fit."
            )

    def forward(self, u):
        w1, b1, w2, b2, w3, b3 = self.params
        return np.maximum(np.maximum(u @ w1 + b1, 0) @ w2 + b2, 0) @ w3 + b3

    def predict(self, xy):
        u = (np.asarray(xy) - self.lo) / self.span
        if not np.isfinite(u).all() or min(u) < -0.20 or max(u) > 1.20:
            return None
        return self.forward(u)


def solve_seat(xy_mm, slopes, offsets):
    """Solve Txy = [X,Y] + offset.xy + (D - offset.z) * world_slopes."""
    slopes, offsets = np.array(slopes), np.array(offsets)
    if slopes.shape != (3, 2) or offsets.shape != (3, 3):
        raise ValueError("Three complete targets required.")
    A = np.column_stack((np.tile(np.eye(2), (3, 1)), slopes.ravel()))
    b = np.asarray(xy_mm) - offsets[:, :2] + slopes * offsets[:, 2, None]
    if not np.isfinite(A).all() or not np.isfinite(b).all() or np.linalg.cond(A) > 60:
        raise ValueError("Insufficient angle between targets. Try again.")
    xyz = np.linalg.lstsq(A, b.ravel(), rcond=None)[0]
    rms = np.sqrt(np.mean((A @ xyz - b.ravel()) ** 2))
    if not 180 < xyz[2] < 2200 or max(abs(xyz[:2])) > 800 or rms > 18:
        raise ValueError(
            "Realignment inconsistent. Sit still, check dimensions and retry."
        )
    return xyz, float(rms)


class Mapper:
    def __init__(self, cfg):
        self.screen = np.array([cfg["width"], cfg["height"]], float)
        self.base = np.array([cfg["x0"], cfg["y0"], cfg["distance"]], float)
        self.seat = self.base.copy()
        self.lever = np.array([0, -cfg["pivotUp"], cfg["pivotForward"]])
        self.net = None

    def shift(self, R):
        return R @ self.lever - self.lever

    def label(self, target, R):
        d = self.shift(R)
        delta = (np.asarray(target) - 0.5) * self.screen - self.base[:2] - d[:2]
        ray = R.T @ np.r_[delta, self.base[2] - d[2]]
        if ray[2] < 30:
            raise ValueError("Target behind head. Re-zero the IMU.")
        return 0.5 + (self.base[:2] + self.base[2] * ray[:2] / ray[2]) / self.screen

    def direction(self, xy, R):
        uv = self.net.predict(xy) if self.net is not None else None
        if uv is None:
            return None
        slopes = ((uv - 0.5) * self.screen - self.base[:2]) / self.base[2]
        ray = R @ np.r_[slopes, 1.0]
        return ray[:2] / ray[2] if ray[2] > 0.3 else None

    def hit(self, slopes, R, seat=None):
        s = self.seat if seat is None else seat
        off = self.shift(R)
        return 0.5 + (s[:2] + off[:2] + (s[2] - off[2]) * slopes) / self.screen


class Sequence:
    """Require proof of display for every target before collecting any samples."""

    def __init__(self, cfg, size):
        self.cfg, self.size = cfg, np.array(size)
        self.mapper = Mapper(cfg)
        self.phase = self.shown = self.proposed = None
        self.samples, self.rows, self.results = [], [], []
        self.tested_seat = None
        self.passed = False
        self.message = "Ready for calibration"
        self.epoch = 0
        self.rms = None
        self.resets = 0

    def begin(self, phase):
        if phase not in POINTS or (phase != "fit" and self.mapper.net is None):
            raise ValueError("Complete the 13-point calibration first.")
        if phase == "fit":
            self.mapper = Mapper(self.cfg)
            self.rms = None
        if phase != "check":
            self.proposed = None
        self.epoch += 1
        self.phase, self.shown, self.passed = phase, None, False
        self.rows, self.samples, self.results = [], [], []
        self.tested_seat = None
        self.message = "Look at the centre of the target"
        self.resets = 0

    def cancel(self, reason):
        self.passed = False
        self.phase = self.shown = self.proposed = None
        self.message = reason

    @property
    def target(self):
        return POINTS[self.phase][len(self.rows)] if self.phase else None

    @property
    def count(self):
        return (
            self.cfg["samples"] if self.phase == "fit" else min(15, self.cfg["samples"])
        )

    def confirm(self, epoch, now):
        if self.phase and epoch == self.epoch and self.shown is None:
            self.shown = now

    def record(self, now, xy, R):
        if not self.phase or self.shown is None:
            return
        age = now - self.shown
        if age > 30:
            self.cancel("Target timed out. Inspect the eye feed and IMU, then retry.")
            return
        if xy is None or R is None:
            self.resets += int(bool(self.samples))
            self.samples.clear()
            self.message = (
                "Waiting for IMU samples"
                if R is None
                else "Eye lost. Check focus and detector score."
            )
            return
        if age < (self.cfg["settle"] if self.phase == "fit" else 0.65):
            return
        if self.phase == "fit":
            row = np.r_[xy, self.mapper.label(self.target, R)]
        else:
            slope = self.mapper.direction(xy, R)
            if slope is None:
                self.samples.clear()
                self.message = "Outside calibrated eye range"
                return
            if self.phase == "align":
                row = np.r_[xy, slope, self.mapper.shift(R)]
            else:
                trial = None if self.proposed is None else self.proposed
                row = np.r_[
                    xy,
                    self.mapper.hit(slope, R, trial),
                    self.mapper.hit(slope, R, self.mapper.base),
                ]
        if self.samples and now - self.samples[-1][0] > 0.24:
            self.resets += 1
            self.samples.clear()
        self.samples.append((now, row))
        self.samples = self.samples[-self.count :]
        self.message = "Hold your gaze steady"
        if len(self.samples) < self.count:
            return
        a = np.stack([s[1] for s in self.samples])
        if np.max(a[:, :2].std(0)) > 0.016:
            self.message = "Eye feature is jumping. Hold one point."
            return
        if np.max(a[:, 2:4].std(0)) > 0.035:
            self.message = "Unsteady direction. Keep your head still."
            return
        # Remove isolated spikes from the fitting set only. Preserve every
        # sample in the independent error measurement.
        if self.phase == "fit":
            x = a[:, :2]
            dev = abs(x - np.median(x, axis=0))
            good = (dev <= np.maximum(0.004, 5 * np.median(dev, axis=0))).all(axis=1)
            if good.mean() < 0.80:
                self.message = "Inconsistent pupil centre. Check for glare."
                return
            a = a[good]
        self.rows.append(a.mean(0))
        self.shown = None
        self.samples = []
        self.epoch += 1
        if len(self.rows) == len(POINTS[self.phase]):
            self.finish()

    def finish(self):
        arr = np.stack(self.rows)
        if self.phase == "fit":
            self.mapper.net = Network(arr[:, :2], arr[:, 2:4])
            self.begin("check")
        elif self.phase == "align":
            self.proposed, self.rms = solve_seat(
                (np.array(REALIGN) - 0.5) * self.mapper.screen, arr[:, 2:4], arr[:, 4:]
            )
            self.begin("check")
        else:
            errors = np.linalg.norm((arr[:, 2:4] - VERIFY) * (self.size - 1), axis=1)
            fixed = np.linalg.norm((arr[:, 4:] - VERIFY) * (self.size - 1), axis=1)
            diag = np.linalg.norm(self.size)
            cap = min(0.08 * diag, self.cfg["maxError"] or np.inf)
            self.passed = bool(np.median(errors) <= 0.04 * diag and max(errors) <= cap)
            self.results = [
                [*target, *row[2:4], float(e), float(b)]
                for target, row, e, b in zip(VERIFY, arr, errors, fixed)
            ]
            trial = self.mapper.seat if self.proposed is None else self.proposed
            self.tested_seat = trial.copy()
            if self.proposed is not None and self.passed:
                self.mapper.seat = self.proposed.copy()
            self.proposed = self.phase = None
            self.message = (
                "Five-point check passed"
                if self.passed
                else f"Check failed at point {int(np.argmax(errors))+1} ({max(errors):.1f} px worst). Output locked."
            )


class Average:
    def __init__(self, n):
        self.data = deque(maxlen=n)

    def update(self, uv):
        if uv is None:
            self.data.clear()
            return None
        self.data.append(uv)
        return np.mean(self.data, axis=0)
