"""Copy just the known iris export, never run the contents of the archive."""

import argparse
import hashlib
from pathlib import Path
from zipfile import ZipFile


def main():
    p = argparse.ArgumentParser()
    p.add_argument("archive", type=Path)
    args = p.parse_args()
    with ZipFile(args.archive) as z:
        entry = z.getinfo("eyeprototype3/runs (1)/runs/detect/train/weights/best.onnx")
        if entry.file_size != 101360750:
            p.error("Unexpected export size.")
        data = z.read(entry)
    if (
        hashlib.sha256(data).hexdigest()
        != "21d62e59b515af5d27b53f7dc3960cfb618161d7599d821b1d85858993b276cb"
    ):
        p.error("This model differs from the original iris export.")
    with Path("best.onnx").open("xb") as f:
        f.write(data)
    print("Copied the original iris model. Use --detector onnx.")


if __name__ == "__main__":
    main()
