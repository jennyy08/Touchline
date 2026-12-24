"""Run: PYTHONPATH=. .venv/bin/python scripts/compare_close_control_review.py RESULT REVIEW"""
import argparse
import json
from pathlib import Path

from juggling.close_control_review_eval import compare_review_to_cues


def main():
    parser = argparse.ArgumentParser(description="Compare close-control replay cues with player touch markers.")
    parser.add_argument("result", type=Path)
    parser.add_argument("review", type=Path)
    parser.add_argument("--tolerance", type=float, default=0.1, help="Interval-edge tolerance in seconds")
    args = parser.parse_args()
    result = json.loads(args.result.read_text(encoding="utf-8"))
    review = json.loads(args.review.read_text(encoding="utf-8"))
    print(json.dumps(compare_review_to_cues(result, review, args.tolerance), indent=2))


if __name__ == "__main__":
    main()
