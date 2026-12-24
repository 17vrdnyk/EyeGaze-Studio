"""Independent acceleration gesture filter, orientation channel and BLE status."""

import time

import numpy as np

from .imu import SerialIMU


class Bandpass:
    """Bilinear transform of a second order Butterworth prototype into a bandpass."""

    def __init__(self, low, high, fs=100):
        lo, hi = np.tan(np.pi * np.array([low, high]) / fs)
        width = hi - lo
        # Substitute s=(1-z^-1)/(1+z^-1) into the normalised analog filter.
        p = np.array([1.0, -1.0])
        q = np.array([1.0, 1.0])
        h = np.convolve(p, p) + lo * hi * np.convolve(q, q)
        k = width * np.convolve(p, q)
        den = np.convolve(h, h) + np.sqrt(2) * np.convolve(h, k) + np.convolve(k, k)
        self.a = den / den[0]
        self.b = np.convolve(k, k) / den[0]
        self.state = np.zeros((4, 3))

    def step(self, x):
        y = self.b[0] * x + self.state[0]
        self.state[:-1] = self.state[1:]
        self.state[-1] = 0
        self.state += self.b[1:, None] * x - self.a[1:, None] * y
        return y


class Motion:
    def __init__(self, cfg):
        self.cfg = cfg
        self.filt = Bandpass(cfg["low"], cfg["high"])
        self.filtered = self.a = self.g = np.zeros(3)
        self.mean = None
        self.jerk = self.extra = self.shiftTime = self.activity = 0.0
        self.last = None
        self.hits = 0
        self.detecting = False
        self.event = self.peak = self.cool = 0.0
        self.sign = 0
        self.count = 0

    def feed(self, raw, orient, now):
        self.a = orient.axes @ raw[1]
        self.g = orient.axes @ raw[2]
        self.count = len(orient.initial)
        if orient.bias is None:
            return
        if self.mean is None:
            a = np.array(orient.initial)[-150:, :3]
            self.mean = a.mean(0)
            self.threshold = max(
                0.025, np.linalg.norm(1.5 * a.std(0)) * self.cfg["multiplier"]
            )
        previous = self.filtered
        self.filtered = f = self.filt.step(self.a - self.mean)
        self.jerk = float(np.linalg.norm(f - previous) * 100 * 9.80665)
        self.extra = float(np.linalg.norm(orient.R @ self.a - self.mean))
        if self.extra > self.cfg["moveG"] and np.linalg.norm(self.g - orient.bias) < 32:
            self.hits += 1
            if self.hits >= 6:
                self.shiftTime = now
        else:
            self.hits = max(0, self.hits - 2)
        main = np.argmax(abs(f))
        mag = np.linalg.norm(f)
        # With X right and Y down, a roll about Z changes the lateral X gravity component.
        if self.detecting:
            dt = now - self.activity
            self.peak = max(self.peak, mag)
            if dt > 1.35 or self.jerk > self.cfg["jerk"] * 2:
                self.detecting = False
            elif mag < self.cfg["drop"] * self.peak:
                if dt >= self.cfg["minMs"] / 1000 and self.jerk < self.cfg["jerk"]:
                    self.event = now
                    self.cool = now + self.cfg["coolMs"] / 1000
                self.detecting = False
        elif (
            now >= self.cool
            and mag > self.threshold
            and main == 0
            and max(abs(f[1:])) < 0.6 * abs(f[0])
            and self.jerk < self.cfg["jerk"]
        ):
            self.activity, self.peak, self.detecting = now, mag, True
            self.sign = -1 if f[0] > 0 else 1


class Link(SerialIMU):
    def __init__(self, port, axes, cfg):
        self.cfg = cfg
        self.motion = Motion(cfg)
        self.profile, self.ble, self.updated = "none", "offline", 0.0
        super().__init__(port, axes)
        self.device.write_timeout = 0.06

    def status_line(self, raw, at):
        parts = raw.strip().split(b",")
        if (
            len(parts) == 3
            and parts[0] == b"#HID"
            and parts[1] in (b"relative", b"absolute")
            and parts[2] in (b"offline", b"pairing", b"connecting", b"ready", b"armed")
        ):
            self.profile, self.ble, self.updated = (
                parts[1].decode(),
                parts[2].decode(),
                at,
            )

    def packet(self, data, now):
        if self.filter.bias is None and self.motion.mean is not None:
            self.motion = Motion(self.cfg)
        self.motion.feed(data, self.filter, now)

    def send(self, text):
        self.device.write((text + "\n").encode("ascii"))

    def telemetry(self):
        with self.lock:
            f, m = self.filter, self.motion
            return dict(
                sensorError=self.sensor_error,
                malformed=self.invalid,
                hz=(
                    (len(self.times) - 1) / max(0.001, self.times[-1] - self.times[0])
                    if len(self.times) > 2
                    else None
                ),
                still=f.still_seconds,
                acc=m.a.tolist(),
                gyro=m.g.tolist(),
                band=m.filtered.tolist(),
                bias=f.bias.tolist() if f.bias is not None else None,
                baseline=m.count,
                shift=m.shiftTime,
                event=m.event,
                sign=m.sign,
                jerk=m.jerk,
                extra=m.extra,
                gesture="Detecting" if m.detecting else "Idle",
                profile=self.profile,
                ble=self.ble if time.monotonic() - self.updated < 0.65 else "offline",
            )


class Velocity:
    """Relative BLE mouse. Integrate requested speed, never replay old motion after loss."""

    def __init__(self):
        self.rem = np.zeros(2)
        self.last = None

    def packet(self, uv, now, cfg, button):
        dt = 0 if self.last is None else np.clip(now - self.last, 0, 0.067)
        self.last = now
        x = np.asarray(uv) * 2 - 1
        dz = cfg["deadzone"]
        self.rem[abs(x) <= dz] = 0
        speed = np.sign(x) * np.maximum(0, (abs(x) - dz) / (1 - dz)) ** 1.45
        self.rem += dt * cfg["speed"] * speed
        out = np.clip(np.trunc(self.rem), -127, 127).astype(int)
        self.rem -= out
        return f"R,{out[0]},{out[1]},{button}"


def absolute_packet(uv, button):
    x, y = np.rint(np.clip(uv, 0, 1) * 32767).astype(int)
    return f"A,{x},{y},{button}"
