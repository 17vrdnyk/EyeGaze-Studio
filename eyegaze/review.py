"""Run the eye detector on the original archive without opening cameras or deserializing .pt files."""

import csv
import re
import time
from pathlib import Path
from zipfile import ZipFile

import cv2 as cv
import numpy as np


def review(archive, detect, output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    rows, thumbs = [], []
    with ZipFile(archive) as source:
        for name in sorted(source.namelist()):
            if not re.fullmatch(
                r"(?:eyeprototype3/)?image_datasets/image_\d{3}\.jpg", name
            ):
                continue
            frame = cv.imdecode(
                np.frombuffer(source.read(name), np.uint8), cv.IMREAD_COLOR
            )
            if frame is None:
                continue
            t = time.perf_counter()
            feature = detect(frame)
            ms = 1000 * (time.perf_counter() - t)
            values = [*feature.xy, feature.score] if feature else ["", "", ""]
            rows.append([Path(name).stem, *values, round(ms, 3)])
            tile = cv.resize(frame, (192, 144))
            color = (140, 225, 110) if feature else (90, 166, 245)
            if feature:
                pos = tuple(np.rint(feature.xy * [192, 144]).astype(int))
                cv.drawMarker(tile, pos, color, cv.MARKER_CROSS, 20, 1)
            label = name[-7:-4] + ("  accepted" if feature else "  held")
            cv.putText(
                tile,
                label,
                (7, 136),
                cv.FONT_HERSHEY_SIMPLEX,
                0.42,
                color,
                1,
                cv.LINE_AA,
            )
            thumbs.append(tile)
    if not rows:
        raise ValueError("No image_datasets/image_NNN.jpg entries in archive.")
    with (output / "detections.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["image", "x_fraction", "y_fraction", "score", "detector_ms"])
        writer.writerows(rows)
    while len(thumbs) % 6:
        thumbs.append(np.zeros_like(thumbs[0]))
    grid = np.vstack([np.hstack(thumbs[i : i + 6]) for i in range(0, len(thumbs), 6)])
    (output / "review.jpg").write_bytes(cv.imencode(".jpg", grid)[1].tobytes())
    print(
        f"Accepted {sum(r[1] != '' for r in rows)}/{len(rows)} images. "
        f"Median detector time {np.median([r[-1] for r in rows]):.2f} ms."
    )
    print("Detection coverage only. No gaze labels are present. Results in", output)
