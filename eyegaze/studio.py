"""One owner for calibration, output, motion warnings and the hardware lifecycle."""

import csv
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path

import cv2 as cv
import numpy as np

from .control import Desktop
from .fit import POINTS, Average, Sequence
from .motion import Velocity, absolute_packet
from .settings import check, load, save
from .stream import Hardware, Simulation


class Studio:
    def __init__(self):
        self.lock = threading.RLock()
        self.cfg = load()
        self.size = (1920, 1080)
        self.source = None
        self.events = deque(maxlen=50)
        self.viewer = time.monotonic()
        self.stopped = threading.Event()
        self.reset("demo")

    def log(self, message):
        self.events.appendleft([time.strftime("%H:%M:%S"), message])

    def reset(self, mode):
        if self.source is not None:
            self.pause()
            self.source.close()
        self.source = None
        self.seq = Sequence(self.cfg, self.size)
        self.avg = Average(self.cfg["window"])
        self.io = Desktop(False, self.size)
        self.vel = Velocity()
        self.shift = np.zeros(3)
        self.prev = self.gen = self.ready = self.uv = self.feed = None
        self.armed = self.locked = self.valid = False
        self.blocked = ""
        self.event = self.cool = self.lastjpeg = self.rate = self.armTime = 0.0
        self.meta = {}
        self.frames = deque(maxlen=35)
        self.reason = ""
        self.last_epoch = None
        self.sequence_deadline = None
        self.last_output = self.suspect = None
        self.coverage = deque(maxlen=100)
        self.log_error = ""
        self.cancel_click()
        self.fired = None
        if mode == "demo":
            self.source = Simulation(self.cfg)
        elif mode == "hardware":
            self.source = Hardware(self.cfg)
        self.log(
            {
                "demo": "Simulation loaded. Mouse output disabled.",
                "hardware": "Opening the inward camera and ESP32.",
                "idle": "Hardware disconnected.",
            }[mode]
        )

    @property
    def mode(self):
        return (
            "idle" if not self.source else ("demo" if self.source.demo else "hardware")
        )

    def cancel_click(self):
        self.anchor = self.since = self.rollStart = None
        self.maxRoll = 0.0
        self.neutral = False

    def send(self, msg):
        if self.mode == "hardware" and self.source.link:
            self.source.link.send(msg)

    def pause(self):
        self.cancel_click()
        self.last_output = self.suspect = None
        self.ready = None
        self.vel = Velocity()
        if self.armed:
            self.armed = False
            self.log("Pointer paused")
            if self.cfg["route"] in ("absolute", "relative"):
                try:
                    self.send("STOP")
                except OSError:
                    pass

    def arm_hint(self, t):
        route = self.cfg["route"]
        if self.mode != "hardware":
            return "Connect devices to enable pointer output."
        if self.armed:
            return "Esc pauses on Windows. Use Pause output on any processor."
        if self.locked:
            return self.seq.message
        if self.reason:
            return self.reason
        if not self.seq.passed:
            return "Calibrate and pass the five-point check."
        if route == "preview":
            return "Select an output route in Pointer & HID."
        if route == "windows" and self.io.win is None:
            return "Choose BLE on this processor."
        if route in ("relative", "absolute"):
            if self.meta.get("profile") != route:
                return "Select the route that matches your ESP32 firmware."
            if self.meta.get("ble") != "ready":
                return "Pair the ESP32 mouse and wait for ready."
        if (
            self.uv is None
            or self.ready is None
            or t - self.ready < 0.4
            or not self.prev
            or t - self.prev > 0.18
        ):
            return "Hold a steady on-screen gaze for 0.4 seconds."
        return ""

    def arm(self, t):
        route = self.cfg["route"]
        if self.armed:
            return
        if self.suspect is not None:
            raise ValueError("Wait for the gaze direction to settle.")
        if t - self.viewer > 2.5:
            raise ValueError("Reopen the local dashboard before arming.")
        if self.mode != "hardware" or route == "preview":
            raise ValueError("Choose hardware and an output route first.")
        if self.locked or not self.seq.passed or self.seq.phase or self.uv is None:
            raise ValueError("Complete calibration and pass the five-point check.")
        if self.ready is None or t - self.ready < 0.4 or t - self.prev > 0.18:
            raise ValueError("Look steadily at the screen before arming.")
        if route == "windows":
            # Preserve the F8 edge while the user is holding the key down.
            desktop = Desktop(True, self.size)
            desktop.f8 = self.io.f8
            self.io = desktop
        else:
            if self.meta.get("profile") != route or self.meta.get("ble") != "ready":
                raise ValueError("Pair the matching ESP32 mouse profile first.")
            self.send("ARM")
        self.armed = True
        self.cancel_click()
        self.last_output = self.suspect = None
        self.armTime = t
        self.event = t
        self.cool = t + 0.75
        self.log("Pointer armed on " + route)

    def control(self, data):
        t = time.monotonic()
        action = data["action"]
        if action in ("demo", "hardware", "idle"):
            self.reset(action)
        elif action == "settings":
            cfg = check(data["cfg"])
            old = self.cfg
            if self.seq.phase:
                raise ValueError("Finish or cancel the current target sequence.")
            self.pause()
            save(cfg)
            self.cfg = cfg
            nonsensor = {
                "window",
                "route",
                "click",
                "speed",
                "deadzone",
                "dwell",
                "radius",
                "roll",
                "jitter",
                "swap",
                "coolMs",
            }
            if any(old[k] != cfg[k] for k in cfg if k not in nonsensor):
                self.reset(self.mode)
            else:
                self.avg = Average(cfg["window"])
                self.seq.cfg = cfg
                if self.mode == "hardware" and self.source.link:
                    with self.source.link.lock:
                        self.source.link.motion.cfg = cfg
                        self.source.link.cfg = cfg
                self.uv = None
            self.log("Settings saved locally. Output paused.")
        elif action == "pair":
            if self.mode != "hardware" or not self.source.link or self.armed:
                raise ValueError("Connect the ESP32 and pause output first.")
            if (
                not self.meta.get("angles")
                or self.meta.get("ble") != "offline"
                or self.meta.get("profile") not in ("relative", "absolute")
            ):
                raise ValueError(
                    "Wait for a healthy ESP32 and disconnect any existing receiver."
                )
            self.send("PAIR")
            self.log("Requested 60 seconds of Bluetooth advertising")
        elif action == "arm":
            self.arm(t)
        elif action == "pause":
            self.pause()
        elif action == "cancel":
            self.pause()
            if self.seq.phase:
                self.seq.cancel("Calibration cancelled")
        elif action in POINTS:
            self.pause()
            if not self.valid or self.prev is None or t - self.prev > 0.25:
                raise ValueError("Wait for a stable eye and sensor signal.")
            size = tuple(int(v) for v in data["size"])
            if self.cfg["remote"]:
                size = (self.cfg["remoteW"], self.cfg["remoteH"])
            if len(size) != 2 or min(size) < 200 or max(size) > 16384:
                raise ValueError("Invalid display size")
            if action != "fit" and self.size != size:
                raise ValueError("Display changed. Start a new 13-point calibration.")
            if action == "fit":
                self.size = size
                self.seq = Sequence(self.cfg, self.size)
                self.io = Desktop(False, self.size)
                self.shift[:] = 0.0
            self.seq.begin(action)
            self.sequence_deadline = t + 60
            self.last_epoch = self.seq.epoch
            self.log("Started " + action + " sequence")
        elif action == "shown":
            self.seq.confirm(data["epoch"], t)
        elif action == "move":
            if self.mode != "demo" or self.seq.phase or self.seq.mapper.net is None:
                raise ValueError(
                    "Complete a simulated calibration before shifting seats."
                )
            self.shift = (
                np.array([42.0, -18.0, 65.0]) if not self.shift.any() else np.zeros(3)
            )
            self.warn()
        else:
            raise ValueError("Unknown action")

    def warn(self):
        self.pause()
        self.locked = True
        self.seq.cancel("Possible seat change. Run the three-point alignment.")
        self.log(self.seq.message)

    def check_file(self):
        folder = Path("results") / self.mode
        folder.mkdir(exist_ok=True, parents=True)
        file = folder / datetime.now().strftime("check-%Y%m%d-%H%M%S-%f.csv")
        with file.open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(
                [
                    "width_px",
                    "height_px",
                    "target_u",
                    "target_v",
                    "pred_u",
                    "pred_v",
                    "error_px",
                    "fixed_error_px",
                    "check_passed",
                    "seat_x_mm",
                    "seat_y_mm",
                    "distance_mm",
                    "source",
                    "detector",
                ]
            )
            for row in self.seq.results:
                writer.writerow(
                    [
                        *self.size,
                        *row,
                        int(self.seq.passed),
                        *self.seq.tested_seat,
                        self.mode,
                        self.cfg["detector"],
                    ]
                )
        self.log(self.seq.message + " · " + file.name)

    def clicks(self, t, uv):
        cfg = self.cfg
        point = uv * np.array(self.size)
        click = 0
        if t >= self.cool and cfg["click"] == "dwell":
            if (
                self.fired is not None
                and np.linalg.norm(self.fired - point) > 2.2 * cfg["radius"]
            ):
                self.fired = None
            if (
                self.anchor is None
                or np.linalg.norm(point - self.anchor) > cfg["radius"]
            ):
                self.anchor, self.since = point, t
            elif t - self.since >= cfg["dwell"] and self.fired is None:
                click = 1
                self.fired = point.copy()
                self.anchor = None
        elif cfg["click"] == "tilt":
            roll = self.meta["angles"][2]
            if abs(roll) < 4 and self.rollStart is None:
                self.neutral = True
                self.anchor = point
            if self.neutral and abs(roll) > 5 and self.rollStart is None:
                self.rollStart = t
                self.maxRoll = 0.0
            if self.rollStart is not None:
                if abs(roll) > abs(self.maxRoll):
                    self.maxRoll = roll
                held = t - self.rollStart
                if held > 1.8 or abs(roll) > 35:
                    self.cancel_click()
                elif abs(roll) < 4:
                    signal = self.meta["event"]
                    if (
                        t >= self.cool
                        and abs(self.maxRoll) >= cfg["roll"]
                        and held >= cfg["minMs"] / 1000
                        and signal > max(self.event, self.rollStart - 0.20)
                        and self.meta["sign"] * self.maxRoll > 0
                        and np.linalg.norm(self.anchor - point) < 85
                    ):
                        click = 1 if self.maxRoll < 0 else 2
                        if cfg["swap"]:
                            click = 3 - click
                        uv = self.anchor / np.array(self.size)
                        self.event = signal
                    self.cancel_click()
                elif self.anchor is not None:
                    uv = self.anchor / np.array(self.size)
        if click:
            self.cool = t + cfg["coolMs"] / 1000
            self.log("Left click" if click == 1 else "Right click")
        return uv, click

    def output(self, t):
        route = self.cfg["route"]
        if route != "windows" and self.meta.get("ble") != "armed":
            if t - self.armTime > 0.31:
                self.pause()
            return
        if (
            self.uv is None
            or self.ready is None
            or t - self.ready < 0.2
            or t - self.armTime < 0.25
        ):
            if route != "windows":
                self.send("HOLD")
            return
        uv, b = self.clicks(t, self.uv)
        if route != "relative":
            if (
                self.last_output is not None
                and np.linalg.norm((uv - self.last_output) * self.size)
                <= self.cfg["jitter"]
            ):
                uv = self.last_output
            self.last_output = uv.copy()
        if route == "windows":
            self.io.emit(uv * (np.array(self.size) - 1), [None, "left", "right"][b])
        elif route == "absolute":
            self.send(absolute_packet(uv, b))
        else:
            if self.rollStart is not None or b:
                self.vel = Velocity()
                self.send(f"R,0,0,{b}")
            else:
                self.send(self.vel.packet(uv, t, self.cfg, b))

    def tick(self, t):
        if not self.source:
            return
        if self.source.error:
            raise RuntimeError(self.source.error)
        if t - self.viewer > 2.5:
            self.pause()
            if self.seq.phase:
                self.seq.cancel("Dashboard lost. Repeat calibration.")
        if self.mode == "hardware":
            escape, toggle = self.io.keys()
            if escape:
                self.pause()
                if self.seq.phase:
                    self.seq.cancel("Cancelled")
            elif toggle and not self.seq.phase and t - self.viewer <= 2.5:
                try:
                    self.pause() if self.armed else self.arm(t)
                except ValueError as exc:
                    self.log(str(exc))
        obs = (
            self.source.sample(t, self.seq, self.shift)
            if self.source.demo
            else self.source.latest
        )
        if not obs or t - obs[0] > 0.25:
            self.valid = False
            self.reason = "No fresh frame. Check camera access and USB."
            self.meta = {}
            self.feed = None
            self.frames.clear()
            self.uv = self.avg.update(None)
            self.ready = None
            self.cancel_click()
            if self.prev and t - self.prev > 0.5:
                self.pause()
            if self.seq.phase and self.prev and t - self.prev > 2:
                self.seq.cancel("Camera stalled. Reconnect and retry.")
            return
        stamp, frame, feature, R, gen, light, elapsed, info = obs
        if self.prev == stamp:
            return
        if self.prev and stamp - self.prev > 0.20:
            self.ready = None
            self.cancel_click()
            self.avg.update(None)
            if stamp - self.prev > 0.5:
                self.pause()
        if self.gen is not None and self.gen != gen:
            self.pause()
            self.avg.update(None)
            self.seq = Sequence(self.cfg, self.size)
            self.log("IMU reset. Recalibrate.")
        self.prev, self.gen = stamp, gen
        self.frames.append(stamp)
        self.rate = (len(self.frames) - 1) / max(0.001, stamp - self.frames[0])
        angles = None
        if R is not None:
            angles = np.degrees(
                [
                    np.arctan2(R[0, 2], R[2, 2]),
                    -np.arcsin(np.clip(R[1, 2], -1, 1)),
                    np.arctan2(R[1, 0], R[0, 0]),
                ]
            ).tolist()
        xy = (
            None
            if feature is None or feature.score < self.cfg["confidence"]
            else feature.xy
        )
        self.meta = dict(
            **info,
            angles=angles,
            light=light,
            ms=elapsed,
            fps=self.rate,
            xy=None if feature is None else feature.xy.tolist(),
            score=float(feature.score) if feature else 0.0,
        )
        self.coverage.append(xy is not None)
        self.meta["coverage"] = round(100 * sum(self.coverage) / len(self.coverage))
        self.meta["ellipse"] = feature.ellipse if feature else None
        self.reason = (
            self.source.status
            if R is None
            else (
                "No feature. Check focus, glare and detector choice."
                if feature is None
                else (
                    "Score below threshold. Inspect the eye image."
                    if xy is None
                    else ""
                )
            )
        )
        if t - self.lastjpeg > 0.095:
            preview = frame
            if feature is not None and feature.ellipse:
                preview = frame.copy()
                cv.ellipse(
                    preview,
                    feature.ellipse,
                    (190, 251, 80) if xy is not None else (45, 170, 255),
                    2,
                    cv.LINE_AA,
                )
            self.feed = cv.imencode(".jpg", preview, [cv.IMWRITE_JPEG_QUALITY, 80])[
                1
            ].tobytes()
            self.lastjpeg = t
        self.valid = xy is not None and R is not None
        if (
            self.cfg["guard"]
            and not self.locked
            and self.seq.passed
            and stamp - info["shift"] < 0.25
        ):
            self.warn()
        if self.seq.phase:
            self.uv = self.avg.update(None)
            if self.last_epoch != self.seq.epoch:
                self.last_epoch = self.seq.epoch
                self.sequence_deadline = t + 60
            if (
                self.seq.shown is None
                and self.sequence_deadline
                and t > self.sequence_deadline
            ):
                self.seq.cancel(
                    "Target never confirmed. Check full screen or press Space on the operator page."
                )
                self.log(self.seq.message)
                return
            try:
                self.seq.record(stamp, xy, R)
            except ValueError as exc:
                self.seq.cancel(str(exc))
            if not self.seq.phase:
                if self.seq.results:
                    self.locked = not self.seq.passed
                    try:
                        self.check_file()
                        self.log_error = ""
                    except OSError as exc:
                        self.log_error = (
                            f"Cannot save CSV. Export the check from Calibration. {exc}"
                        )
                        self.log(self.log_error)
                else:
                    self.log(self.seq.message)
            return
        slopes = self.seq.mapper.direction(xy, R) if self.valid else None
        point = self.seq.mapper.hit(slopes, R) if slopes is not None else None
        if point is not None and (
            not np.isfinite(point).all() or min(point) < 0 or max(point) > 1
        ):
            point = None
        if self.seq.mapper.net is not None and self.valid and point is None:
            self.reason = "Outside the learned range. Look at centre, then recheck."
        # Isolated large detector jumps must never generate movement or a click.
        if (
            self.mode == "hardware"
            and point is not None
            and self.uv is not None
            and np.linalg.norm(point - self.uv) > 0.15
        ):
            if self.suspect is None or np.linalg.norm(point - self.suspect) > 0.075:
                if self.suspect is None:
                    self.suspect_since = t
                elif t - self.suspect_since > 0.35:
                    self.pause()
                    self.uv = self.avg.update(None)
                    self.reason = (
                        "Unstable tracking. Inspect the detector before arming."
                    )
                    return
                self.suspect = point.copy()
                self.cancel_click()
                self.vel = Velocity()
                self.reason = "Confirming fast gaze change"
                if self.armed and self.cfg["route"] in ("relative", "absolute"):
                    self.send("HOLD")
                return
            self.avg.update(None)
        self.suspect = None
        self.uv = self.avg.update(point)
        if self.uv is None:
            if self.ready is not None:
                self.lost = t
            self.ready = None
            self.last_output = None
            self.vel = Velocity()
            self.cancel_click()
            if self.armed and t - getattr(self, "lost", 0) > 0.5:
                self.pause()
        elif self.ready is None:
            self.ready = t
        if self.armed:
            self.output(stamp)

    def state(self):
        s = self.seq
        self.viewer = time.monotonic()
        return dict(
            mode=self.mode,
            reason=self.reason,
            warning=self.log_error,
            resets=s.resets,
            armHint=self.arm_hint(self.viewer),
            status=(
                "Camera stalled. Check the camera connection."
                if self.prev is not None and self.viewer - self.prev > 0.25
                else self.source.status if self.source else self.blocked
            ),
            valid=self.valid,
            armed=self.armed,
            passed=s.passed,
            locked=self.locked,
            size=self.size,
            seat=s.mapper.seat.tolist(),
            adjustment=self.shift.tolist(),
            phase=s.phase,
            target=s.target,
            epoch=s.epoch,
            index=len(s.rows),
            samples=len(s.samples),
            goal=s.count,
            results=s.results,
            message=s.message,
            metrics=self.meta,
            uv=None if self.uv is None else self.uv.tolist(),
            events=list(self.events),
            trained=bool(s.mapper.net),
            loss=s.mapper.net.loss if s.mapper.net else None,
            rms=s.rms,
            age=round(1000 * (self.viewer - self.prev)) if self.prev else None,
        )

    def run(self):
        while not self.stopped.wait(0.005):
            with self.lock:
                try:
                    self.tick(time.monotonic())
                except Exception as exc:
                    self.reset("idle")
                    self.blocked = str(exc)
                    self.log("Stopped · " + str(exc))
