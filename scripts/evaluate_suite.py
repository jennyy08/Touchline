"""Evaluate a JSON manifest of existing outputs without rerunning expensive models."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from juggling.evaluation import evaluate_clip, summarize_clips


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text())
    reports = []
    for item in manifest['clips']:
        result = json.loads((args.manifest.parent / item['result']).read_text())
        reference = json.loads((args.manifest.parent / item['reference']).read_text())
        # Legacy player-supplied totals have no event times. Keep their meaning explicit.
        if 'touch_count' in reference and 'expected_count' not in reference:
            reference['expected_count'] = reference['touch_count']
        report = evaluate_clip(result, reference, item['drill'], manifest.get('tolerance_seconds', .10))
        report['name'] = item['name']
        reports.append(report)
    output = {'summary': summarize_clips(reports), 'clips': reports}
    rendered = json.dumps(output, indent=2)
    if args.output:
        args.output.write_text(rendered + '\n')
    print(rendered)


if __name__ == '__main__':
    main()
