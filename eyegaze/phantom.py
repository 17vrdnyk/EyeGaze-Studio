"""Deterministic camera test pattern. No recorded eye frames or private assets."""

import cv2 as cv
import numpy as np


class Phantom:
    def __init__(self):
        y, x = np.mgrid[-240:240, -320:320]
        # Smooth two-lid aperture with a pale sclera, rendered once.
        r = (x / 313) ** 2 + (y / 190) ** 2
        light = np.clip(202 - 54 * r + 0.03 * y, 80, 205)
        wall = np.clip(118 - 24 * r, 56, 110)
        self.base = np.stack(
            [
                np.where(r < 1, light + t, wall + s)
                for t, s in [(5, 12), (3, 0), (-6, 5)]
            ],
            axis=2,
        ).astype("uint8")
        for radius, color, weight in [(189, (81, 66, 59), 5), (193, (129, 109, 99), 3)]:
            cv.ellipse(
                self.base,
                (320, 240),
                (311, radius),
                0,
                0,
                360,
                color,
                weight,
                cv.LINE_AA,
            )
        yy, xx = np.mgrid[-105:106, -105:106]
        d = np.hypot(yy, xx)
        phi = np.arctan2(yy, xx)
        noise = np.random.default_rng(3).normal(0, 2, d.shape)
        a = phi + 0.013 * np.sin(d * 0.14 + phi * 9)
        tex = 13 * np.cos(71 * a) + 6 * np.sin(172 * a) + 6 * np.cos(207 * a) + noise
        tone = 100 + tex - 24 * np.cos(0.06 * d) - 38 * np.clip((d - 94) / 9, 0, 1)
        self.iris = (
            np.stack([tone + 11, tone + 2, tone - 18], axis=2)
            .clip(0, 220)
            .astype("uint8")
        )
        self.mask = (d < 104).astype("uint8") * 255
        cv.circle(self.iris, (105, 105), 46, (35, 30, 24), -1, cv.LINE_AA)
        cv.circle(self.iris, (105, 105), 43, (21, 16, 13), -1, cv.LINE_AA)
        cv.circle(self.iris, (69, 61), 10, (229, 237, 239), -1, cv.LINE_AA)
        cv.circle(self.iris, (54, 70), 4, (213, 222, 222), -1, cv.LINE_AA)

    def render(self, xy, glints=False):
        frame = self.base.copy()
        x, y = np.rint(np.clip(xy, 0, 1) * [640, 480]).astype(int)
        left, top = max(0, x - 105), max(0, y - 105)
        right, bottom = min(640, x + 106), min(480, y + 106)
        part = np.s_[top - y + 105 : bottom - y + 105, left - x + 105 : right - x + 105]
        cv.copyTo(self.iris[part], self.mask[part], frame[top:bottom, left:right])
        if glints:
            for angle in np.arange(6) * np.pi / 3:
                pos = (
                    int(x + round(11 * np.cos(angle))),
                    int(y + round(11 * np.sin(angle))),
                )
                cv.circle(frame, pos, 3, (255, 255, 255), -1)
        return frame
