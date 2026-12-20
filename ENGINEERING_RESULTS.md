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

For a **pre-change baseline**, I ran the same excerpt twice on `origin/main` at `c795237` with the same models and audio disabled. Those jobs took **13.89 s** and **10.58 s**. Their two event timestamps/reasons and tracking-state totals matched the new branch. The new warm job took **11.08 s**, 0.50 s longer than the second pre-change job. Therefore this small benchmark does **not** establish an end-to-end speedup from caching. It does show that model construction inside the new process fell from 1.57 s on its cold job to under 0.01 s on its warm job. Inference timing varied enough to outweigh that saving. Larger, repeated benchmarks are needed before claiming a throughput improvement.

Reproduce with:

```sh
.venv/bin/python scripts/benchmark_pipeline.py '/absolute/path/to/original.mov' --frames 60 --output .runtime/benchmark-60
```

The output records Python/platform, input hash, configuration, phase times, count, and a same-output check. For full-clip performance, point the script at a clip and use `--frames` up to 300; long clips should be timed through the CLI or API directly. Model files must already be downloaded.

## Existing-footage evaluation

The suite reads stored results without rerunning inference. On the original juggling clip, the approximate event reference contains 26 touches; the stored prediction has 24 matched events, 0 unmatched counted events, and 2 misses within ±0.10 s. Event precision 1.00, recall 0.923, F1 0.96 apply **only to that one development clip with approximate timestamps**. They are not generalization estimates.

### Full-clip rerun with the current pipeline

I also ran the current code on the **entire original MOV**, with default CPU models and audio settings, after the engineering changes. PyAV decoded 427 frames (the container reports 432). The run took **74.89 s**, or **5.70 decoded frames/s**, with 257.55 s process CPU time and 934 MB peak process RSS. Its phase totals were: model loading 1.29 s, ball detection 22.13 s, pose/feet 40.68 s, tracking 3.29 s, playback encoding 3.27 s, and event counting 0.47 s. Tracking states were 394 observed, 20 briefly predicted, and 13 lost.

This fresh result counted **26 visible touches**, with 0 audio-only additions. All 26 matched the existing approximate reference timestamps within ±0.10 s; mean absolute timing difference was 0.0064 s. There were no unmatched counted events or reference misses under that comparison. Two events at about **6.60 s** and **7.27 s** were absent from the older stored 24-touch result. The current configuration includes detailed foot landmarks and other changes made during earlier development, so this difference must not be attributed to the job-queue or caching work. This is the same clip used repeatedly for development, and the reference timings are not independently certified; the match does **not** establish accuracy on unseen videos.

The full result, evaluation JSON, and annotated playback are local, ignored files under `.runtime/engineering-full-original/`. Reproduce them with:

```sh
.venv/bin/python -m juggling.cli '/absolute/path/to/original.mov' --output .runtime/engineering-full-original
.venv/bin/python scripts/evaluate.py .runtime/engineering-full-original/result.json --reference validation/manual-review.json --output .runtime/engineering-full-original/evaluation.json
```

The committed four-clip suite below intentionally retains its historical 24-touch result. It is a fixed comparison for those stored artifacts; its metrics should not be confused with this fresh full-clip rerun.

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

On a clean checkout of this branch: 168 backend tests passed, 23 frontend tests passed, and Vite production build passed. Focused new tests cover durable job recovery (including `reading_scene`), retry, duplicate rejection, active and queued cancellation, queue-capacity reservations, listing/deleting finished jobs, skipping a damaged queued job, rejecting malformed saved results or empty playback, environment and pixel-limit validation, readiness reporting, local media storage, and count-only evaluation. A real 60-frame excerpt was uploaded through FastAPI: it returned 202 immediately, completed all 60 frames, returned a result with 2 estimated events, and served a 759,282-byte playback MP4 with HTTP 200. A side-to-side API job on the same excerpt also completed through `reading_scene`; this is an API-stage smoke test, not a side-to-side accuracy test. `docker compose config --quiet` passed. The original working tree has additional uncommitted close-control tests (174 backend, 24 frontend), which are intentionally excluded from these branch totals. GitHub Actions CI and the full Docker image could not be run here because the local Docker daemon is not responding.

The current upload app still uses one local worker. `GET /api/jobs/{id}` returns a canonical `status` (`queued`, `processing`, `completed`, `failed`, or `cancelled`) and a more detailed `stage` used by the progress UI. Retry and cancel are available at `POST /api/jobs/{id}/retry` and `/cancel`; the juggling progress screen includes cancel and failed-job retry controls. `GET /api/jobs` lists recent local jobs (up to 100), and `DELETE /api/jobs/{id}` removes a finished job and its source/result/playback files. Jobs persist under `.runtime/jobs` across restarts. A server crash marks interrupted jobs failed and leaves their source for retry. The full source clips and model weights remain outside Git.

## Local setup

The standard Python/Node setup and exact model download sources are in `README.md`. After downloading weights to `models/`, run the app with one worker:

```sh
.venv/bin/python -m uvicorn juggling.api:app --host 127.0.0.1 --port 8000 --workers 1
```

Optional Docker Compose uses the same local weights mounted read-only and binds the browser port to `127.0.0.1`. It has only been syntax-checked here:

```sh
docker compose build
docker compose up
```

Job files go to `.runtime/jobs` by default. Set `TOUCHLINE_JOB_DIR` to an absolute writable path to move them. `TOUCHLINE_MAX_UPLOAD_MB` (default 250), `TOUCHLINE_MAX_DURATION_SECONDS` (180), `TOUCHLINE_MAX_PIXELS` (8,294,400), `TOUCHLINE_MAX_FRAMES` (12,000), and `TOUCHLINE_MAX_PENDING_JOBS` (4) are positive integers validated at startup or analysis start. `GET /api/health` reports process liveness; `GET /api/ready` returns 503 and names missing weights when the default model set is unavailable. Restart the server after changing model weights so the one-worker cache is cleared.

## Walkthrough for explaining the implementation

1. **Upload and durability.** `api.py` checks the upload extension and size, writes the source under a random job ID through `storage.py`, saves an atomic `job.json`, and returns 202. One executor processes jobs in order. Progress callbacks update in-memory state and periodically persist it. Restart recovery marks unfinished jobs retryable, while a cancellation flag is checked between frames. A retry increments the attempt number and removes partial outputs before running again. The media-store interface keeps local staging and future blob publication out of the vision code.
2. **Vision pipeline.** `video.py` yields upright frames with presentation timestamps. `detection.py` finds candidate balls; `pose.py` and `feet.py` supply body/foot landmarks. `tracking.py` associates detections over time and distinguishes observed, predicted, and lost samples. The counting modules use observed ball motion and spatial support, not just a detector hit in one frame. Hidden contacts can remain uncertain. The pipeline also writes a seekable MP4 and result JSON for synchronized overlays.
3. **Performance.** `performance.py` times model loading, detection, pose, tracking, encoding, and counting. Caching the model objects removes most repeat initialization cost, but the measured pose and detector passes still dominate per-frame runtime. The benchmark compares the exact output signature before treating speed as a benefit.
4. **Evaluation.** `evaluation.py` matches predicted and labeled timestamps one to one within a tolerance. The manifest runner aggregates count MAE across clips and event precision/recall/F1 only where event timestamps exist. A player-reported total is useful for count error but cannot identify which touch was missed or spuriously counted. The review UI keeps manual corrections separate from the automatic result.

The strongest engineering trade-off to discuss is why this branch uses a bounded, durable local queue and file storage now, while documenting the limits that would justify Redis, a worker process, PostgreSQL, and blob storage later. The strongest computer-vision lesson is that tracking, temporal evidence, and explicit uncertainty matter more than a single-frame detector score.
