"""Configuration shared by the local dashboard, camera and output loop."""

import json
import math
import re
from pathlib import Path

import numpy as np

# group, key, label, default, min, max, increment, units
FIELDS = [
    ("Camera", "camera", "Camera index", 0, 0, 15, 1, ""),
    (
        "Camera",
        "detector",
        "Feature detector",
        "orlosky",
        ["orlosky", "pupil", "ring", "onnx"],
    ),
    ("Camera", "margin", "Orlosky search inset", 36, 20, 165, 1, "px"),
    ("Camera", "offset", "Orlosky threshold offset", 0, -10, 35, 1, ""),
    ("Camera", "delay", "Camera delay relative to IMU", 0, 0, 180, 1, "ms"),
    ("Camera", "mirror", "Mirror eye image", True),
    ("Camera", "brightness", "Brightness offset", 0, -70, 90, 1, ""),
    ("Camera", "contrast", "Contrast", 100, 40, 350, 5, "%"),
    ("Camera", "denoise", "Denoise radius", 0, 0, 5, 1, "px"),
    ("Camera", "enhance", "Low-light boost", 0, 0, 200, 5, "%"),
    ("Camera", "dark", "Low-light threshold", 55, 5, 180, 1, ""),
    ("Camera", "glint", "Ring threshold", 120, 40, 250, 1, ""),
    ("Camera", "confidence", "Minimum detector score", 0.58, 0.1, 0.98, 0.01, ""),
    ("IMU", "port", "Serial port", "auto", "port"),
    ("IMU", "axes", "Axes for right, down, forward", "1,2,3", "axes"),
    ("IMU", "moveG", "Movement warning", 0.09, 0.035, 0.4, 0.005, "g"),
    ("IMU", "guard", "Pause on possible seat change", True),
    ("Geometry", "width", "Active display width", 530, 50, 2000, 1, "mm"),
    ("Geometry", "height", "Active display height", 298, 50, 1700, 1, "mm"),
    ("Geometry", "distance", "Initial eye distance", 650, 180, 2000, 1, "mm"),
    ("Geometry", "remote", "Use separate target page", False),
    ("Geometry", "remoteW", "Paired screen width", 1920, 200, 16384, 1, "px"),
    ("Geometry", "remoteH", "Paired screen height", 1080, 200, 16384, 1, "px"),
    ("Geometry", "x0", "Initial eye X", 0, -600, 600, 1, "mm"),
    ("Geometry", "y0", "Initial eye Y", 0, -600, 600, 1, "mm"),
    ("Geometry", "pivotUp", "Eye above neck pivot", 0, 0, 220, 1, "mm"),
    ("Geometry", "pivotForward", "Eye ahead of pivot", 0, 0, 220, 1, "mm"),
    ("Calibration", "settle", "Settling time", 1.0, 0.5, 2.0, 0.1, "s"),
    ("Calibration", "samples", "Samples per target", 50, 8, 100, 1, ""),
    ("Calibration", "window", "Moving average", 5, 1, 15, 1, "frames"),
    (
        "Calibration",
        "maxError",
        "Maximum target error (0 = automatic)",
        0,
        0,
        500,
        1,
        "px",
    ),
    ("Output", "jitter", "Ignore small movements", 3, 0, 30, 1, "px"),
    ("Output", "swap", "Swap tilt buttons", False),
    ("Gestures", "low", "Bandpass low", 0.5, 0.1, 1.5, 0.1, "Hz"),
    ("Gestures", "high", "Bandpass high", 3.0, 2, 8, 0.1, "Hz"),
    ("Gestures", "multiplier", "Noise multiplier", 3.0, 1, 8, 0.25, "x"),
    ("Gestures", "jerk", "Jerk limit", 12.75, 3, 60, 0.25, "m/s³"),
    ("Gestures", "drop", "Peak drop ratio", 0.55, 0.15, 0.9, 0.05, ""),
    ("Gestures", "minMs", "Minimum gesture", 100, 100, 550, 10, "ms"),
    ("Gestures", "coolMs", "Gesture cooldown", 400, 400, 2500, 50, "ms"),
    ("Gestures", "roll", "Tilt angle", 12, 7, 26, 1, "°"),
    (
        "Output",
        "route",
        "Pointer output",
        "preview",
        ["preview", "windows", "relative", "absolute"],
    ),
    ("Output", "click", "Click method", "off", ["off", "tilt", "dwell"]),
    ("Output", "dwell", "Dwell time", 1.25, 0.75, 3, 0.05, "s"),
    ("Output", "radius", "Dwell radius", 32, 8, 90, 1, "px"),
    ("Output", "speed", "Relative mouse speed", 650, 100, 1600, 25, "counts/s"),
    ("Output", "deadzone", "Relative centre dead zone", 0.18, 0.05, 0.45, 0.01, ""),
]
DEFAULT = {f[1]: f[3] for f in FIELDS}


def check(raw):
    if not isinstance(raw, dict) or set(raw) != set(DEFAULT):
        raise ValueError("Invalid settings file. Restore defaults.")
    result = {}
    for group, name, label, d, *spec in FIELDS:
        x = raw[name]
        if isinstance(d, bool):
            ok = isinstance(x, bool)
        elif isinstance(d, str):
            ok = isinstance(x, str) and len(x) < 70
            if ok and spec[0] == "port":
                ok = x == "auto" or re.fullmatch(
                    r"COM[1-9][0-9]{0,3}|/dev/tty(?:USB|ACM|AMA)[0-9]+", x
                )
            elif ok and spec[0] == "axes":
                ok = re.fullmatch(r"-?[1-3],-?[1-3],-?[1-3]", x)
            elif ok:
                ok = x in spec[0]
        else:
            ok = (
                type(x) in (int, float)
                and math.isfinite(x)
                and spec[0] <= x <= spec[1]
                and (isinstance(d, float) or int(x) == x)
            )
            if ok:
                x = type(d)(x)
        if not ok:
            raise ValueError(f"Check {label}.")
        result[name] = x
    axes(result)
    if result["route"] == "relative" and result["click"] == "dwell":
        raise ValueError("Relative output requires tilt or clicks off.")
    if result["remote"] and result["route"] == "windows":
        raise ValueError("Choose a BLE route or preview for a separate target page.")
    return result


def axes(cfg):
    ids = [int(i) for i in cfg["axes"].split(",")]
    if sorted(abs(i) for i in ids) != [1, 2, 3]:
        raise ValueError("Each sensor axis must appear exactly once.")
    matrix = np.array([np.sign(i) * np.eye(3)[abs(i) - 1] for i in ids])
    if np.linalg.det(matrix) < 0.99:
        raise ValueError("IMU axes must form a right-handed coordinate system.")
    return matrix


def load():
    file = Path("settings.json")
    if file.exists():
        try:
            return check(migrate(json.loads(file.read_text(encoding="utf-8"))))
        except (TypeError, ValueError, OSError):
            print("Settings unreadable. Using defaults.")
    return DEFAULT.copy()


def migrate(raw):
    """Accept complete v5 profiles with new options at their defaults."""
    if isinstance(raw, dict) and set(raw) == set(DEFAULT) - {
        "margin",
        "offset",
        "delay",
        "maxError",
        "jitter",
        "swap",
    }:
        return {**DEFAULT, **raw}
    return raw


def save(cfg):
    temp = Path("settings.tmp")
    temp.write_text(json.dumps(check(cfg), indent=2), encoding="utf-8")
    temp.replace("settings.json")
