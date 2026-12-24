"""Summarise paired gaze errors. Use a separate results directory per experiment."""

import argparse
import csv
import math
from pathlib import Path
from statistics import median


def summarize(path):
    with path.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != 5:
        raise ValueError(f"{path} needs five complete target records.")
    current = [float(row["error_px"]) for row in rows]
    baseline = [float(row["fixed_error_px"]) for row in rows]
    if not all(math.isfinite(x) and x >= 0 for x in current + baseline):
        raise ValueError(f"{path} has invalid errors.")
    return [
        path.name,
        rows[0]["width_px"],
        rows[0]["height_px"],
        rows[0]["check_passed"],
        round(median(current), 2),
        round(max(current), 2),
        round(median(baseline), 2),
        round(median(baseline) - median(current), 2),
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", nargs="?", type=Path, default=Path("results"))
    args = parser.parse_args()
    rows = [summarize(path) for path in sorted(args.folder.glob("check-*.csv"))]
    if not rows:
        parser.error("No completed check-*.csv files found.")
    out = args.folder / "summary.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "check",
                "width_px",
                "height_px",
                "passed",
                "median_px",
                "worst_px",
                "fixed_median_px",
                "reduction_px",
            ]
        )
        writer.writerows(rows)
    print(
        f"{len(rows)} checks. Positive reduction means a smaller median error. Saved {out}."
    )


if __name__ == "__main__":
    main()
