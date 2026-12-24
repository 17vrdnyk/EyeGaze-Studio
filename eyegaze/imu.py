"""MPU6050 packet validation and short-term, body-frame gyro integration."""

import time
from collections import deque
from threading import Event, Lock, Thread

import numpy as np

from .geometry import blend, rotation


def parse(line):
    try:
        parts = line.decode("ascii").strip().split(",")
        if len(parts) != 7:
            return None
        tick = int(parts[0])
        values = np.array(parts[1:], dtype=float)
    except (UnicodeError, ValueError):
        return None
    if (
        not 0 <= tick < 2**32
        or not np.isfinite(values).all()
        or (abs(values[:3]) >= 1.999).any()
        or (abs(values[3:]) >= 249.9).any()
    ):
        return None
    return tick, values[:3], values[3:]


class Orientation:
    def __init__(self, axes):
        self.axes = axes
        self.generation = 0
        self.reset()

    def reset(self):
        self.generation += 1
        self.tick = None
        self.bias = None
        self.R = np.eye(3)
        self.initial = deque(maxlen=150)
        self.history = deque(maxlen=100)
        self.still_seconds = 0.0

    def add(self, packet, at):
        tick, accel, gyro = packet
        dt = ((tick - self.tick) % 2**32) * 1e-6 if self.tick is not None else 0
        if self.tick is not None and dt < 0.002:
            return
        if dt > 0.08 or (self.history and at - self.history[-1][0] > 0.15):
            self.reset()
        self.tick = tick
        a = self.axes @ accel
        g = self.axes @ gyro
        if self.bias is None:
            if not 0.90 < np.linalg.norm(a) < 1.10 or np.linalg.norm(g) > 6:
                self.initial.clear()
                return
            self.initial.append(np.r_[a, g])
            if len(self.initial) < self.initial.maxlen:
                return
            values = np.array(self.initial)
            if (
                max(values[:, :3].std(axis=0)) > 0.025
                or max(values[:, 3:].std(axis=0)) > 0.55
            ):
                return
            self.bias = values[:, 3:].mean(axis=0)
            self.up = values[:, :3].mean(axis=0)
            self.up /= np.linalg.norm(self.up)
        else:
            # Bound small bias changes only after a sustained stationary interval.
            # Gravity cannot disambiguate slow true yaw from a rate bias.
            near_rest = (
                np.linalg.norm(g - self.bias) < 0.28
                and np.linalg.norm(self.R @ a - self.up) < 0.025
            )
            self.still_seconds = self.still_seconds + dt if near_rest else 0.0
            if self.still_seconds > 2.0:
                self.bias += (g - self.bias) * (1 - np.exp(-dt / 25))
            self.R = self.R @ rotation(np.deg2rad(g - self.bias) * dt)
            # Gravity constrains tilt near 1 g. It cannot constrain yaw.
            length = np.linalg.norm(a)
            if abs(length - 1) < 0.045:
                error = np.cross(self.R @ (a / length), self.up)
                self.R = rotation(error * (1.0 - np.exp(-dt / 1.8))) @ self.R
        self.history.append((at, self.R.copy()))

    def at(self, t):
        if not self.history:
            return None
        if t >= self.history[-1][0]:
            return self.history[-1][1] if t - self.history[-1][0] <= 0.045 else None
        for i, (end, R) in enumerate(self.history):
            if end >= t:
                if not i:
                    return R if end - t <= 0.02 else None
                start, R0 = self.history[i - 1]
                if end - start > 0.065:
                    return None
                return blend(R0, R, (t - start) / max(end - start, 1e-6))
        return None


class SerialIMU:
    def __init__(self, port, axes):
        import serial

        self.device = serial.Serial(port, 115200, timeout=0.04)
        self.device.reset_input_buffer()
        self.filter = Orientation(axes)
        self.lock, self.stop = Lock(), Event()
        self.error = ""
        self.good = None
        self.sensor_error = ""
        self.invalid = 0
        self.times = deque(maxlen=101)
        self.worker = Thread(target=self.read, daemon=True)
        self.worker.start()

    def read(self):
        try:
            while not self.stop.is_set():
                if self.device.in_waiting > 650:
                    self.device.reset_input_buffer()
                    with self.lock:
                        self.filter.reset()
                line = self.device.read_until(b"\n", 128)
                if line.startswith(b"# MPU6050"):
                    with self.lock:
                        self.sensor_error = line.strip().decode("ascii", "replace")[2:]
                        self.filter.reset()
                        self.good = None
                        self.times.clear()
                    continue
                if line.startswith(b"#HID,") and hasattr(self, "status_line"):
                    with self.lock:
                        self.status_line(line, time.monotonic())
                data = parse(line) if line.endswith(b"\n") else None
                if line and data is None and not line.startswith(b"#"):
                    self.invalid += 1
                if data is not None:
                    with self.lock:
                        if (
                            self.filter.tick is not None
                            and (data[0] - self.filter.tick) % 2**32 < 2000
                        ):
                            self.invalid += 1
                            continue
                        self.good = time.monotonic()
                        self.times.append(self.good)
                        self.sensor_error = ""
                        self.filter.add(data, self.good)
                        if hasattr(self, "packet"):
                            self.packet(data, self.good)
        except Exception as exc:
            self.error = str(exc)

    def sample(self, scene_time, eye_time):
        if self.error:
            raise RuntimeError(f"Serial disconnected: {self.error}")
        with self.lock:
            token = self.filter.generation
            if self.sensor_error:
                return token, None, None, self.sensor_error
            if self.good is None or time.monotonic() - self.good > 0.12:
                return token, None, None, "Waiting for seven-field IMU packets"
            if self.filter.bias is None:
                return token, None, None, f"Hold still | {len(self.filter.initial)}/150"
            g0, g1 = self.filter.at(scene_time), self.filter.at(eye_time)
            return (
                token,
                g0,
                g1,
                "IMU synced" if g0 is not None and g1 is not None else "IMU timing gap",
            )

    def close(self):
        self.stop.set()
        self.worker.join(0.3)
        self.device.close()
