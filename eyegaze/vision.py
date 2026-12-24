"""One consistent eye feature per calibration. All outputs use image fractions."""

from dataclasses import dataclass
from pathlib import Path
from .orlosky import find

import cv2 as cv
import numpy as np


@dataclass
class Feature:
    xy: np.ndarray
    score: float
    ellipse: tuple | None = None


def orlosky(frame, margin=36, offset=0):
    match = find(frame, margin, offset)
    if match is None:
        return None
    score, fit = match
    return Feature(np.array(fit[0]) / [640, 480], score, fit)


def pupil(frame):
    """Dark, enclosed pupil or iris with sufficient local contrast and visible rim."""
    gray = cv.cvtColor(
        cv.resize(frame, (320, 240), interpolation=cv.INTER_AREA), cv.COLOR_BGR2GRAY
    )
    gray = cv.GaussianBlur(gray, (7, 7), 1.5)
    low, high = np.percentile(gray[::3, ::3], [3, 95])
    if high - low < 12:
        return None
    best = None
    kernel = cv.getStructuringElement(cv.MORPH_ELLIPSE, (7, 7))
    angles = np.linspace(0, 2 * np.pi, 48, endpoint=False)
    unit = np.array([np.cos(angles), np.sin(angles)])
    for fraction in (0.15, 0.28, 0.43):
        mask = (gray < low + fraction * (high - low)).astype("uint8")
        mask = cv.morphologyEx(mask, cv.MORPH_CLOSE, kernel)
        contours, _ = cv.findContours(mask, cv.RETR_LIST, cv.CHAIN_APPROX_SIMPLE)
        for c in contours:
            area = cv.contourArea(c)
            if len(c) < 10 or not 160 < area < 40000:
                continue
            (x, y), (a, b), angle = cv.fitEllipse(c)
            if not 14 <= a <= b <= 258 or a / b < 0.57:
                continue
            fill = area / (np.pi * a * b / 4)
            if not 0.76 < fill < 1.16:
                continue
            r = np.radians(angle)
            axes = np.array([[np.cos(r), -np.sin(r)], [np.sin(r), np.cos(r)]])
            samples = axes @ (unit * np.array([[a], [b]]) / 2)
            centre = np.array([[x], [y]])
            inner = np.rint(centre + samples * 0.80).astype(int)
            outer = np.rint(centre + samples * 1.14).astype(int)
            if (outer < 0).any() or (outer >= [[320], [240]]).any():
                continue
            diff = gray[outer[1], outer[0]].astype(float) - gray[inner[1], inner[0]]
            support = np.mean(diff > max(5, (high - low) * 0.10))
            if support < 0.63 or np.median(diff) < 8:
                continue
            score = 0.6 * support + 0.2 * (a / b) + 0.2 * min(1.0, np.median(diff) / 30)
            if best is None or score > best.score:
                best = Feature(np.array([x / 320, y / 240]), float(score))
    return best


def ring(frame, threshold=120):
    """Six compact corneal reflections seen in the project's close-up photographs."""
    gray = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
    # Saturated reflections may touch at their edges. Search brighter cores only
    # when necessary, without relaxing the geometry or dark-surround checks.
    for fraction in (0, 0.25, 0.5, 0.625):
        level = round(threshold + (255 - threshold) * fraction)
        if gray.max() < level:
            break
        feature = _ring_at_level(gray, level)
        if feature is not None:
            return feature
    return None


def _ring_at_level(gray, threshold):
    h, w = gray.shape
    scale = w / 640
    # Look for separated glints. A broad reflection on the eyelid is not a ring.
    n, _, stats, centres = cv.connectedComponentsWithStats(
        (gray >= threshold).astype("uint8")
    )
    areas = stats[1:, cv.CC_STAT_AREA] / scale**2
    blobs = centres[1:][(areas >= 5) & (areas <= 105)]
    if not 5 <= len(blobs) <= 100:
        return None
    best = None
    for point in blobs:
        cluster = blobs[np.linalg.norm(blobs - point, axis=1) < 35 * scale]
        if not 5 <= len(cluster) <= 6:
            continue
        x, y = cluster.T
        A = np.column_stack((2 * x, 2 * y, np.ones(len(x))))
        p = np.linalg.lstsq(A, x * x + y * y, rcond=None)[0][:2]
        delta = cluster - p
        radii = np.linalg.norm(delta, axis=1) / scale
        if not 7 < radii.mean() < 16 or radii.std() > 1.75:
            continue
        az = np.sort(np.arctan2(delta[:, 1], delta[:, 0]))
        gaps = np.diff(np.r_[az, az[0] + 2 * np.pi])
        if min(gaps) < 0.60 or max(gaps) > 2.45 or np.count_nonzero(gaps > 1.50) > 1:
            continue
        u, v = np.rint(p).astype(int)
        r = round(28 * scale)
        if not (r <= u < w - r and r <= v < h - r):
            continue
        if np.median(gray[v - r : v + r : 2, u - r : u + r : 2]) > 55:
            continue
        score = len(cluster) / 6 - 0.09 * radii.std()
        if best is None or score > best.score:
            best = Feature(p / [w, h], float(score))
    return best


class Iris:
    """Adapter for the original single-class YOLO11 ONNX export only."""

    def __init__(self, file):
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        self.net = ort.InferenceSession(
            str(file), sess_options=options, providers=["CPUExecutionProvider"]
        )
        inp = self.net.get_inputs()[0]
        if inp.shape != [1, 3, 416, 416] or self.net.get_outputs()[0].shape != [
            1,
            5,
            3549,
        ]:
            raise ValueError("Expected the project's 416 x 416 iris ONNX export.")
        self.name = inp.name

    def __call__(self, frame):
        h, w = frame.shape[:2]
        k = 416 / max(w, h)
        a, b = round(w * k), round(h * k)
        left, top = (416 - a) // 2, (416 - b) // 2
        image = np.full((416, 416, 3), 114, dtype=np.uint8)
        image[top : top + b, left : left + a] = cv.resize(frame, (a, b))
        data = cv.dnn.blobFromImage(image, 1 / 255.0, swapRB=True)
        boxes = self.net.run(None, {self.name: data})[0][0].T
        x, y, bw, bh, score = boxes[np.argmax(boxes[:, 4])]
        x, y = (x - left) / a, (y - top) / b
        if not (
            0.65 <= score <= 1
            and 0.08 < x < 0.92
            and 0.10 < y < 0.90
            and 0.50 < bh / b < 0.99
            and 0.20 < bw / a < 0.92
            and 0.48 < bw / bh < 1.5
        ):
            return None
        return Feature(np.array([float(x), float(y)]), float(score))


def detector(kind, model):
    if kind == "onnx":
        if not Path(model).is_file():
            raise ValueError("Supply --model pointing to the original best.onnx.")
        return Iris(model)
    return {"orlosky": orlosky, "pupil": pupil, "ring": ring}[kind]
