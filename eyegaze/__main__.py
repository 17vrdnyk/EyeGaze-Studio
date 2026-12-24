"""Start the dashboard, or check detection against the original photo archive."""

import argparse

from .dashboard import serve


def main():
    p = argparse.ArgumentParser(description="EyeGaze Studio")
    p.add_argument("--port", type=int, default=0)
    p.add_argument("--no-browser", action="store_true")
    sub = p.add_subparsers(dest="command")
    review = sub.add_parser("review", help="Inspect the original archive locally")
    review.add_argument("archive")
    review.add_argument(
        "--detector", choices=("orlosky", "pupil", "ring", "onnx"), default="orlosky"
    )
    review.add_argument("--model", default="best.onnx")
    review.add_argument("--output", default="review")
    args = p.parse_args()
    if args.command == "review":
        from .review import review
        from .vision import detector

        review(args.archive, detector(args.detector, args.model), args.output)
    else:
        serve(args.port, not args.no_browser)


if __name__ == "__main__":
    main()
