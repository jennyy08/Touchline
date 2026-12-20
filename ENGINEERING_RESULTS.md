# Engineering results and reproducibility

## Data flow

```mermaid
flowchart LR
  A[Local MOV / MP4] --> B[FastAPI upload and limits]
  B --> C[Durable job record + source file]
  C --> D[Single background worker]
  D --> E[Timestamped decode]
  E --> F[YOLO ball + pose / RTMPose]
  F --> G[Ball tracking + drill counter]
  G --> H[result.json + playback.mp4]
  H --> I[TypeScript replay and manual review]
  H --> J[Evaluation suite]
```

```mermaid
stateDiagram-v2
  [*] --> queued: accepted upload / retry
  queued --> loading_models: worker starts
  queued --> cancelled: cancel
  loading_models --> analyzing
  analyzing --> counting
  counting --> complete
  loading_models --> error: failure / restart
  analyzing --> error: failure / restart
  counting --> error: failure / restart
  loading_models --> cancelled: cancel requested
  analyzing --> cancelled: cancel requested
  error --> queued: explicit retry
  cancelled --> queued: explicit retry
```

## Measured benchmark

Source: first 60 decoded frames of the supplied original juggling MOV, re-encoded as a fixed local excerpt. Machine: Apple Silicon Mac, Python 3.11, CPU inference, default YOLO11s + YOLO11n-pose + RTMPose, audio disabled for both runs. The benchmark runs both copies in one fresh process; the warm run reuses loaded models. Outputs stay in `.runtime/benchmark-60/` and are not committed.

| Metric | Cold job | Warm job |
| --- | ---: | ---: |
| Wall time | 13.50 s | 11.08 s |
| Effective processing FPS | 4.44 | 5.42 |
| Model loading | 1.57 s | <0.01 s |
| Ball detection | 4.36 s | 3.35 s |
| Pose/feet | 6.21 s | 6.25 s |
| Tracking | 0.57 s | 0.59 s |
| Playback encoding | 0.41 s | 0.48 s |
| Event counting | 0.02 s | 0.02 s |
| CPU time | 38.12 s | 37.63 s |
| Peak process RSS | 991 MB | 991 MB |

Both runs counted 2 events and produced the same event timestamps/reasons and tracking-state totals. CPU time exceeds wall time because underlying inference uses multiple threads. Peak RSS is a process high-water mark, not incremental memory allocated by each job. Detection and pose times vary between runs; this two-run sample supports a model-load benefit but not a claim that the per-frame inference became faster. There is no accuracy claim from this excerpt.

Reproduce with:

```sh
.venv/bin/python scripts/benchmark_pipeline.py '/absolute/path/to/original.mov' --frames 60 --output .runtime/benchmark-60
```

The output records Python/platform, input hash, configuration, phase times, count, and a same-output check. For full-clip performance, point the script at a clip and use `--frames` up to 300; long clips should be timed through the CLI or API directly. Model files must already be downloaded.

## Existing-footage evaluation

The suite reads stored results without rerunning inference. On the original juggling clip, the approximate event reference contains 26 touches; the stored prediction has 24 matched events, 0 unmatched counted events, and 2 misses within ±0.10 s. Event precision 1.00, recall 0.923, F1 0.96 apply **only to that one development clip with approximate timestamps**. They are not generalization estimates.

The three other player-counted juggling clips have no event timestamps. Their stored predicted/reference totals are 15/16, 24/29, and 18/21. Across all four clips, count MAE is 2.75 touches. Count-only clips contribute to MAE, never to event precision/recall/F1. Their misses and false positives cannot be separated from totals alone. The supplied toe-tap totals also lack full independent event labels and are not folded into this juggling suite.

```sh
.venv/bin/python scripts/evaluate_suite.py validation/evaluation-suite.json --output .runtime/evaluation-suite-result.json
```

## Add new footage

1. Analyze the clip with the app or CLI. Keep its `result.json` and note the original video SHA-256 from `result.video.sha256`. Do not commit a personal source video.
2. In the replay UI, correct events and export a review JSON. Mark only clearly visible contacts as `touch`; label floor/pickup/hand/uncertain separately. Use `uncertain_intervals` where a contact is hidden or timing cannot be established. A total alone can instead use `{"video_sha256":"...", "expected_count":31}`.
3. Put the result and reference JSON under `validation/` or another local folder. Add one entry to `validation/evaluation-suite.json` with `name`, `drill`, relative `result`, and relative `reference` paths. The evaluator checks matching hashes.
4. Run `scripts/evaluate_suite.py` and inspect each clip's unmatched events, not just the aggregate count. Keep clips used for tuning separate from held-out clips used for reporting accuracy.

## Tests and limits

On a clean checkout of this branch: 159 backend tests passed, 23 frontend tests passed, and Vite production build passed. Focused new tests cover durable job recovery, retry, duplicate rejection, active and queued cancellation, environment-limit validation, and count-only evaluation. `docker compose config --quiet` passed. The original working tree has additional uncommitted close-control tests (165 backend, 24 frontend), which are intentionally excluded from these branch totals. GitHub Actions CI and the full Docker image have not been run remotely.

The current upload app still uses one local worker. Retry and cancel are available at `POST /api/jobs/{id}/retry` and `/cancel`; the juggling progress screen includes a cancel control. Jobs persist under `.runtime/jobs` across restarts. A server crash marks interrupted jobs failed and leaves their source for retry. The full source clips and model weights remain outside Git.
