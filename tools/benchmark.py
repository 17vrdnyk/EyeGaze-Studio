"""Compare built-in detectors locally without writing out images or frame data."""

import argparse
from pathlib import Path
import statistics
import sys
import time

import cv2 as cv
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from eyegaze.orlosky import frame43
from eyegaze.vision import orlosky, pupil, ring


def compare(video, count, detectors, threshold):
    cap = cv.VideoCapture(str(video))
    try:
        n = int(cap.get(cv.CAP_PROP_FRAME_COUNT))
        if not cap.isOpened() or n <= 0:
            raise ValueError(
                "A readable local video with a known frame count is required."
            )
        selected = set(np.linspace(0, n - 1, min(n, count), dtype=int))
        scores = {name: [] for name in detectors}
        elapsed = {name: [] for name in detectors}
        for i in range(n):
            if not cap.grab():
                raise RuntimeError(f"Could not read frame {i}.")
            if i not in selected:
                continue
            ok, image = cap.retrieve()
            if not ok:
                raise RuntimeError(f"Could not decode frame {i}.")
            frame = frame43(image)
            for name, method in detectors.items():
                start = time.perf_counter()
                feature = method(frame)
                elapsed[name].append(1000 * (time.perf_counter() - start))
                scores[name].append(bool(feature and feature.score >= threshold))
        for name in detectors:
            print(
                f"{name}  {sum(scores[name])}/{len(scores[name])}  median detector time {statistics.median(elapsed[name]):.2f} ms"
            )
        print(
            "Detection coverage only. No gaze error or end-to-end latency is measured."
        )
    finally:
        cap.release()


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("video", type=Path)
    args.add_argument("--frames", type=int, default=240)
    args.add_argument("--score", type=float, default=0.58)
    options = args.parse_args()
    if options.frames < 1 or not 0 <= options.score <= 1:
        args.error("Use a positive frame count and a score from 0 to 1.")
    compare(
        options.video,
        options.frames,
        {"pupil": pupil, "orlosky": orlosky, "ring": ring},
        options.score,
    )
