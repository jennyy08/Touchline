"""Reproducible cold/warm local pipeline benchmark on a fixed video excerpt.

Run in a fresh Python process. The first run loads models; the second reuses the
single-worker model cache. Both process identical frames and produce playback.
"""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from juggling.config import Config
from juggling.pipeline import analyze
from juggling.video import PlaybackWriter, decode


def excerpt(source, target, frames):
    writer = None
    count = 0
    try:
        for frame in decode(source):
            if count >= frames:
                break
            if writer is None:
                height, width = frame.image.shape[:2]
                writer = PlaybackWriter(target, width, height)
            writer.write(frame)
            count += 1
    finally:
        if writer:
            writer.close()
    if count < 5:
        raise ValueError('Benchmark needs at least five decodable frames.')
    return count


def signature(result):
    return {'estimated_count': result['estimated_count'],
            'events': [(round(e['time'], 5), e['status'], e['reason']) for e in result['events']],
            'tracking': result['tracking_summary']}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('video', type=Path)
    p.add_argument('--frames', type=int, default=90)
    p.add_argument('--output', type=Path, default=Path('.runtime/benchmark'))
    args = p.parse_args()
    if not 5 <= args.frames <= 300:
        p.error('--frames must be between 5 and 300')
    args.output.mkdir(parents=True, exist_ok=True)
    with args.video.open('rb') as file:
        original_hash = hashlib.file_digest(file, 'sha256').hexdigest()
    sample = args.output / 'excerpt.mp4'
    frames = excerpt(args.video, sample, args.frames)
    results = []
    for name in ('cold', 'warm'):
        result = analyze(sample, args.output / name, Path('models'), config=Config(audio_enabled=False))
        results.append(result)
        print(f"{name}: {result['performance']['wall_seconds']:.2f}s, "
              f"{result['performance']['effective_fps']:.2f} FPS", flush=True)
    same = signature(results[0]) == signature(results[1])
    report = {'environment': {'python': sys.version.split()[0], 'platform': platform.platform(),
                              'machine': platform.machine()},
              'original_video_sha256': original_hash,
              'excerpt_sha256': results[0]['video']['sha256'], 'excerpt_frames': frames,
              'settings': {'audio_enabled': False, 'config': results[0]['config']},
              'cold': results[0]['performance'], 'warm': results[1]['performance'],
              'same_count_events_and_tracking_summary': same,
              'cold_count': results[0]['estimated_count'], 'warm_count': results[1]['estimated_count']}
    (args.output / 'benchmark.json').write_text(json.dumps(report, indent=2) + '\n')
    if not same:
        raise RuntimeError('Cold and warm results differ; inspect outputs before using this optimization.')


if __name__ == '__main__':
    main()
