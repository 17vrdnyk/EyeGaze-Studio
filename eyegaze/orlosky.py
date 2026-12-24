"""JEOresearch EyeTracker adaptation for camera frames. See docs/JEOresearch-LICENSE.txt.

Use the dark-patch search, the three local thresholds, and contour-to-ellipse
agreement from OrloskyPupilDetector.py. Replace display/video code with a
bounded, vectorized search, rim checks and explicit rejection on occlusion.
"""

import cv2 as cv
import numpy as np

_phi = np.arange(64) * np.pi / 32
_circle = np.array([np.cos(_phi), np.sin(_phi)])
_kernel = cv.getStructuringElement(cv.MORPH_ELLIPSE, (5, 5))


def frame43(frame):
    """Centre-crop wide webcams before scaling so a round pupil stays round."""
    h, w = frame.shape[:2]
    if w * 3 > 4 * h:
        width = 4 * h // 3
        left = (w - width) // 2
        frame = frame[:, left : left + width]
    elif w * 3 < 4 * h:
        height = 3 * w // 4
        top = (h - height) // 2
        frame = frame[top : top + height]
    return cv.resize(frame, (640, 480), interpolation=cv.INTER_AREA)


def _fit(c, gray, binary, dx, dy, margin):
    if len(c) < 10 or cv.contourArea(c) < 480:
        return
    # Remove spurs from lashes and edge lighting and re-fit supported points.
    fit = cv.fitEllipse(c)
    for iteration in range(2):
        (x, y), (a, b), degrees = fit
        if not (21 < a <= b <= 239 and a / b > 0.40):
            return
        theta = np.deg2rad(degrees)
        rot = np.array(
            [[np.cos(theta), -np.sin(theta)], [np.sin(theta), np.cos(theta)]]
        )
        radius = np.array([a, b]) / 2
        local = (c[:, 0, :] - [x, y]) @ rot / radius
        deviation = abs(np.linalg.norm(local, axis=1) - 1)
        inliers = deviation < max(0.10, 4 / a)
        if inliers.sum() < 10 or inliers.mean() < 0.52:
            return
        if iteration == 0:
            fit = cv.fitEllipse(c[inliers])
    if not margin < x + dx < 640 - margin or not margin < y + dy < 480 - margin:
        return
    shape = rot @ (radius[:, None] * _circle)
    centre = np.array([[x], [y]])
    px = np.rint(centre + shape * 0.79).astype(int)
    qx = np.rint(centre + shape * 1.17).astype(int)
    H, W = gray.shape
    valid = (qx[0] >= 0) & (qx[0] < W) & (qx[1] >= 0) & (qx[1] < H)
    if valid.sum() < 51:
        return
    p = px[:, valid]
    q = qx[:, valid]
    change = gray[q[1], q[0]].astype(float) - gray[p[1], p[0]]
    support = np.count_nonzero(change > 5) / 64
    # Require actual contrast around a substantial fraction of the boundary.
    if support < 0.55 or np.median(change) < 7:
        return
    mask = np.zeros_like(binary)
    cv.ellipse(mask, fit, 255, -1)
    coverage = cv.countNonZero(cv.bitwise_and(mask, binary)) / max(
        1, cv.countNonZero(mask)
    )
    if coverage < 0.7:
        return
    edge = float(inliers.mean())
    score = (
        0.4 * support
        + 0.22 * coverage
        + 0.18 * edge
        + 0.12 * min(1, float(np.median(change)) / 28)
        + 0.08 * a / b
    )
    return score, ((x + dx, y + dy), (a, b), degrees)


def find(frame, margin=36, offset=0):
    """Return score and 640×480 ellipse or None. Never reuse a previous centre."""
    gray = cv.GaussianBlur(cv.cvtColor(frame43(frame), cv.COLOR_BGR2GRAY), (5, 5), 1.1)
    # Search local means instead of overflowing uint8 additions on NumPy 2.
    means = cv.boxFilter(gray, cv.CV_32F, (21, 21))
    region = means[margin : 480 - margin : 8, margin : 640 - margin : 8]
    _, high, _, _ = cv.minMaxLoc(region)
    best = None
    for _ in range(3):
        low, _, (sx, sy), _ = cv.minMaxLoc(region)
        if low >= high - 8:
            break
        X, Y = margin + sx * 8, margin + sy * 8
        region[max(0, sy - 12) : sy + 13, max(0, sx - 12) : sx + 13] = 256
        if best and best[0] > 0.88:
            break
        x1, y1 = max(0, X - 125), max(0, Y - 125)
        g = gray[y1 : Y + 125, x1 : X + 125]
        base = int(np.median(gray[Y - 7 : Y + 8, X - 7 : X + 8]))
        for add in (5, 15, 25):
            level = max(0, min(254, base + offset + add))
            binary = cv.threshold(g, level, 255, cv.THRESH_BINARY_INV)[1]
            expanded = cv.morphologyEx(binary, cv.MORPH_CLOSE, _kernel, iterations=2)
            expanded = cv.dilate(expanded, _kernel)
            contours, _ = cv.findContours(
                expanded, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_NONE
            )
            for c in sorted(contours, key=cv.contourArea, reverse=True)[:3]:
                if len(c) < 10:
                    continue
                result = _fit(c, g, expanded, x1, y1, margin)
                if result and (best is None or result[0] > best[0]):
                    best = result
    return best
