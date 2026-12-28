"""Exercise the browser live counter on exact saved frame sequences and local audio.

Run from the repository root with Node 24 on PATH. Never opens a microphone.
The recorded frame schedule fixes camera drops; it does not measure inference speed.
"""
import argparse
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import av
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from juggling.config import Config
from juggling.evaluation import compare
from juggling.streaming import StreamingCounter
from scripts.benchmark_live import sources, TOTALS


def levels(path):
    """Compute mean absolute first differences in 10 ms bins from the start of video."""
    with av.open(str(path)) as container:
        first = next(container.decode(container.streams.video[0]))
        origin = float(first.time)
    with av.open(str(path)) as container:
        if not container.streams.audio:
            return []
        stream = container.streams.audio[0]
        rate = stream.rate
        start = None
        chunks = []
        for frame in container.decode(stream):
            if start is None:
                start = float(frame.time or 0) - origin
            data = frame.to_ndarray()
            if np.issubdtype(data.dtype, np.integer):
                data = data.astype(float) / (-float(np.iinfo(data.dtype).min))
            channels = len(frame.layout.channels)
            mono = data.mean(0) if data.shape[0] == channels else data.reshape(-1, channels).mean(1)
            chunks.append(mono)
    if not chunks:
        return []
    pcm = np.concatenate(chunks)
    hop = round(rate / 100)
    delta = np.abs(np.diff(pcm, prepend=0.))
    energy = delta[:len(delta) // hop * hop].reshape(-1, hop).mean(1)
    return [[start + (n + 1) * hop / rate, float(v)] for n, v in enumerate(energy)]


def replay(path, cache):
    report = json.loads(cache.read_text())
    if not report.get("samples"):
        raise ValueError(f"Missing observations in {cache}. Run scripts/replay_live.py first.")
    if report.get("feet") != "off":
        raise ValueError("Use ankle-only frame traces (feet off).")
    with path.open("rb") as video:
        digest = hashlib.file_digest(video, "sha256").hexdigest()
    if report.get("video_sha256") is None and report.get("source") != path.name:
        raise ValueError(f"Wrong source file for {cache}")
    if report.get("video_sha256", digest) != digest:
        raise ValueError(f"Wrong source video for {cache}")
    config = replace(Config(), foot_model="", image_size=320, pose_size=320, audio_enabled=False)
    baseline = StreamingCounter(config)
    counter = StreamingCounter(replace(config, live_vision=True))
    frames = []
    for sample in report["samples"]:
        baseline.update(sample)
        events = counter.update(sample)
        frames.append([sample, events, counter.floor])
    counter.finish()
    baseline.finish()
    # Node runs the same TypeScript detector and evidence rules as the live UI.
    result = subprocess.run(["node", "--input-type=module", "-e", """
        import {ImpactDetector, SoundAssist} from "./frontend/src/live-impact.ts";
        import {readFileSync} from "node:fs";
        const {levels, frames} = JSON.parse(readFileSync(0, "utf8"));
        const detector = new ImpactDetector(), session = new SoundAssist();
        let cursor = 0;
        const added = [];
        for (const [sample, events, floor] of frames) {
          while (cursor < levels.length && levels[cursor][0] <= sample.time) {
            const peak = detector.update(...levels[cursor++]);
            if (peak !== null) session.impact(peak);
          }
          added.push(...session.update(sample, events, floor));
        }
        console.log(JSON.stringify(added));
    """], input=json.dumps(dict(frames=frames, levels=levels(path))), text=True,
        capture_output=True, check=True)
    heard = json.loads(result.stdout)
    for event in heard:
        event["frame"] = min(report["samples"], key=lambda s: abs(s["time"] - event["time"]))["frame"]
    visual = counter.result()["estimated_count"]
    return {
        "baseline": baseline.result()["estimated_count"], "visual": visual,
        "assisted": visual + len(heard), "heard": heard, "events": counter.events,
        "sha256": digest, "fps": report["processed_fps"], "p95_ms": report["confirmation_delay"]["p95_ms"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--videos", type=Path, default=Path.home() / "Downloads")
    parser.add_argument("--cache", default=".runtime/live-replay/clip-{}-off-True.json")
    args = parser.parse_args()
    rows = []
    print("clip | reported | prior | visual | assisted | processed fps | impact times (s)")
    for index, path in enumerate(sources(args.videos)):
        row = replay(path, Path(args.cache.format(index)))
        rows.append(row)
        print(index, TOTALS[index], row["baseline"], row["visual"], row["assisted"],
              round(row["fps"], 1), [round(e["time"], 2) for e in row["heard"]])
        if index == 0:
            ref = json.loads(Path("validation/manual-review.json").read_text())
            scored = compare({
                "video": {"sha256": row["sha256"]}, "events": row["events"] + row["heard"],
                "config": {}, "tracking_summary": {}, "runtime_seconds": None,
            }, ref)
            print("Clip 0, ±100 ms:", scored["matched"], "matched,",
                  len(scored["false_positives"]), "unmatched outside uncertain intervals,",
                  len(scored["misses"]), "missed")
    for method in ("baseline", "visual", "assisted"):
        errors = [abs(row[method] - total) for row, total in zip(rows, TOTALS, strict=True)]
        print(method, sum(row[method] for row in rows), "total,", sum(errors), "absolute error,",
              round(float(np.mean(errors)), 2), "MAE")
    delays = [e["confirmedAt"] - e["time"] for row in rows for e in row["heard"]]
    if delays:
        print("Sound decision lag, source clock (ms):", np.round(np.percentile(delays, [50, 95])*1000, 1))
    delays = [e["confirmed_at"] - e["time"] for row in rows for e in row["events"]
              if e["status"] == "counted" and "confirmation_context" not in e]
    if delays:
        print("Visual decision lag, source clock (ms):", np.round(np.percentile(delays, [50, 95])*1000, 1))
    print("Saved socket p95 (ms) for all visual candidates:", [round(row["p95_ms"]) for row in rows])


if __name__ == "__main__":
    main()
