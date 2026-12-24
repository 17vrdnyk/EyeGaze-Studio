"""One inward camera, one ESP32 serial link. All I/O stays off the HTTP thread."""

import threading
import time
from .phantom import Phantom

import cv2 as cv
import numpy as np

from .cameras import Camera
from .geometry import rotation
from .motion import Link
from .settings import axes
from .orlosky import frame43
from .vision import detector, orlosky, ring


def resolve_port(port, ports=None):
    if port != "auto":
        return port
    if ports is None:
        from serial.tools.list_ports import comports

        ports = comports()
    # Never probe unrelated serial devices or guess between USB adapters.
    possible = [
        p.device
        for p in ports
        if (p.vid, p.pid)
        in {
            (0x10C4, 0xEA60),
            (0x1A86, 0x7523),
            (0x1A86, 0x55D4),
            (0x0403, 0x6001),
            (0x303A, 0x1001),
        }
    ]
    if len(possible) != 1:
        raise ValueError(
            "Select the ESP32 port in IMU & gestures. Auto needs one supported USB adapter."
        )
    return possible[0]


def configured_detector(cfg):
    if cfg["detector"] == "orlosky":
        return lambda frame: orlosky(frame, cfg["margin"], cfg["offset"])
    if cfg["detector"] == "ring":
        return lambda frame: ring(frame, cfg["glint"])
    try:
        return detector(cfg["detector"], "best.onnx")
    except (ImportError, ValueError) as exc:
        raise ValueError(
            "Install requirements-iris.txt and import best.onnx, or select a built-in detector."
        ) from exc


def preprocess(raw, cfg):
    frame = frame43(raw)
    if cfg["mirror"]:
        frame = cv.flip(frame, 1)
    mean = float(frame[::8, ::8].mean())
    gain = cfg["contrast"] / 100
    if mean < cfg["dark"]:
        gain *= 1 + cfg["enhance"] / 100
    if gain != 1 or cfg["brightness"]:
        frame = cv.addWeighted(frame, gain, frame, 0, cfg["brightness"])
    if cfg["denoise"]:
        r = 2 * cfg["denoise"] + 1
        frame = cv.GaussianBlur(frame, (r, r), 0)
    return frame, mean


class Hardware:
    demo = False

    def __init__(self, cfg):
        self.cfg = cfg
        self.stop = threading.Event()
        self.latest = self.error = self.link = None
        self.status = "Opening camera and serial port"
        self.worker = threading.Thread(target=self.run, daemon=True)
        self.worker.start()

    def run(self):
        cam = None
        try:
            detect = configured_detector(self.cfg)
            cam = Camera(self.cfg["camera"], (640, 480))
            port = None
            try:
                port = resolve_port(self.cfg["port"])
                self.link = Link(port, axes(self.cfg), self.cfg)
            except (OSError, ValueError) as exc:
                self.status = f"Camera only · {exc} Check port and reconnect."
            last = None
            start = time.monotonic()
            while not self.stop.is_set():
                shot = cam.get()
                if shot is None or shot[0] == last:
                    if time.monotonic() - (last or start) > 4:
                        raise RuntimeError(
                            "Camera timed out. Check USB and camera index, then reconnect."
                        )
                    self.stop.wait(0.003)
                    continue
                last, raw = shot
                frame, brightness = preprocess(raw, self.cfg)
                tic = time.perf_counter()
                feature = detect(frame)
                elapsed = (time.perf_counter() - tic) * 1000
                gen, R, info = (
                    0,
                    None,
                    dict(ble="offline", profile="none", shift=0, port=port),
                )
                if self.link:
                    eye_time = last - self.cfg["delay"] * 0.001
                    gen, _, R, self.status = self.link.sample(last, eye_time)
                    info.update(self.link.telemetry())
                    if info.get("sensorError"):
                        R = None
                self.latest = (
                    last,
                    frame,
                    feature,
                    R,
                    gen,
                    brightness,
                    elapsed,
                    info,
                )
        except Exception as exc:
            self.error = str(exc)
        finally:
            if self.link:
                self.link.close()
            if cam:
                cam.close()

    def close(self):
        self.stop.set()
        self.worker.join(1.2)


class Simulation:
    """Project a synthetic ray into a generated eye frame and run a real detector."""

    demo = True
    link = error = None
    status = "Simulation only"

    def __init__(self, cfg):
        self.cfg = cfg
        self.eye = Phantom()
        self.last = self.latest = None
        self.detect = configured_detector(cfg) if cfg["detector"] != "onnx" else orlosky

    def sample(self, now, seq, shift):
        if self.last and now - self.last < 0.032:
            return self.latest
        self.last = now
        r = np.array(
            [
                0.025 * np.sin(now * 0.9),
                0.055 * np.cos(now * 0.8),
                0.05 * np.sin(now * 1.7),
            ]
        )
        R = rotation(r)
        xy = artificial_xy(now, seq, shift, R)
        raw = self.eye.render(xy, self.cfg["detector"] == "ring")
        frame, light = preprocess(raw, {**self.cfg, "mirror": not self.cfg["mirror"]})
        t = time.perf_counter()
        feature = self.detect(frame)
        elapsed = (time.perf_counter() - t) * 1000
        info = dict(
            gyro=[
                1.3 * np.cos(now * 0.9),
                -2.5 * np.sin(now * 0.8),
                4.87 * np.cos(now * 1.7),
            ],
            bias=[0, 0, 0],
            acc=(R.T @ [0, -1, 0]).tolist(),
            band=[-0.035 * np.sin(now * 1.7), 0, 0],
            shift=0,
            event=0,
            sign=0,
            jerk=0.58,
            extra=0,
            profile="none",
            ble="offline",
            baseline=150,
            gesture="Idle",
        )
        self.latest = (now, frame, feature, R, 1, light, elapsed, info)
        return self.latest

    def close(self):
        pass


def artificial_xy(now, seq, shift, R):
    m = seq.mapper
    target = (
        seq.target
        if seq.phase
        else [0.5 + 0.31 * np.sin(now * 0.65), 0.5 + 0.30 * np.cos(now * 0.92)]
    )
    off = m.shift(R)
    seat = m.base + shift
    v = (
        R.T
        @ np.r_[
            (np.array(target) - 0.5) * m.screen - seat[:2] - off[:2], seat[2] - off[2]
        ]
    )
    return (
        np.array([0.5, 0.5])
        + v[:2] / v[2] * [0.48, 0.68]
        + 0.00045 * np.sin([3 * now, 4 * now])
    )
