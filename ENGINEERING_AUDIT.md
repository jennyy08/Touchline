# Touchline engineering audit and implementation plan

This audit covers the repository as it stood before the reliability/evaluation branch changes, plus the work completed on this branch. It does not claim that the vision models are production-accurate.

## Existing system

- **Python/FastAPI:** multipart upload, one local analysis thread, status/result/video routes, and a serialized live WebSocket. `pipeline.py` decodes timestamped frames, invokes YOLO ball/person models and RTMPose feet, tracks the ball, counts or summarizes drill events, and encodes a browser-safe MP4.
- **Four upload drill paths:** juggling, side-to-side, toe taps, and an uncommitted close-control prototype already present in the working tree when this branch was created. Live mode covers juggling only.
- **TypeScript/Vite:** practice library, drill pages, synchronized overlays, editable event review for juggling/toe taps, and guided-session history in browser storage. The UI does not perform inference.
- **Validation:** many focused synthetic tests and existing real-footage reports. The original juggling clip has approximate event timestamps; three additional juggling clips have player-supplied totals but no verified event times. Toe-tap totals have similar limits. The existing `evaluation.py` matched timestamps one to one but had no suite-level count MAE, precision, recall, or F1.

## Findings and priority

| Priority | Finding | Action |
| --- | --- | --- |
| 1 | Upload job state and files were deleted at normal server exit. A crash lost job state. Concurrent uploads were rejected rather than queued. | Persist job records and media under `.runtime/jobs`, bound the queue, add retry/cancel, and mark interrupted jobs retryable. |
| 1 | The old API accepted a file up to 250 MB but did not reject oversized dimensions or duration before model loading. | Validate positive environment limits and reject oversized metadata before model initialization; enforce frame/time limits while decoding. |
| 1 | Matching totals could hide misses and extra events; count-only labels could be mistaken for event accuracy. | Add a clip manifest and separate count-only from timestamp-labeled evaluation. |
| 2 | Model construction repeated for each upload. On a 60-frame excerpt it consumed 1.57 s of the measured cold run. | Cache local model objects by path, size, and modification time in the one-worker process; benchmark cold/warm outputs. |
| 2 | No phase timings, CPU time, or memory measurement were emitted per analysis. | Add lightweight timers and a reproducible cold/warm benchmark script. |
| 2 | No CI or container recipe. | Add GitHub Actions, Dockerfile, and localhost-bound Compose configuration. |
| 3 | One large `pipeline.py` coordinates all drill paths. `api.py` contains mutable process state. | Keep domain counters separate; extract more orchestration only when new drills or scale make it worthwhile. |
| 3 | Results and session history are not queryable across users/devices. The local disk can grow indefinitely. | Defer relational persistence and retention policy until there is an account/sync or multi-user requirement. |

## Architecture choices

**Queue:** a bounded in-process `ThreadPoolExecutor` queue fits one localhost worker and one user. Redis plus Celery/RQ would add a separate service and coordination state without solving a current throughput need. A process crash marks interrupted work `error`; the preserved source can be retried. The queue is not distributed or exactly-once across multiple Uvicorn workers. Run with `--workers 1`.

**Storage:** `juggling/jobs.py` owns durable, atomic JSON job records. `juggling/storage.py` defines the media-store interface and local adapter for source video, result JSON, and playback MP4 under each job ID. Path validation prevents job IDs from traversing the storage root. A future Azure Blob adapter can stage input/output locally and publish media after analysis; no Azure connection is implemented today. Data remains on this computer until manually removed.

**Database:** PostgreSQL would be useful for accounts, cross-device history, multi-user job scheduling, querying sessions/events, and transactional progress updates. This app has none of those requirements yet. A relational schema, migrations, constraints, and indexes would add operational and code complexity without improving the current single-user experience. Job state is durable JSON; guided sessions and manual review remain browser-local. This trade-off should be revisited before multi-user deployment.

**Security/reliability:** uploads have extension, byte, dimension, duration, and decoded-frame limits; the decoder still validates actual content. The server has no authentication and must stay bound to localhost. Browser WebSocket origin checks remain in place. Job IDs are validated before path construction. Job files should not be treated as virus-scanned or safe to expose publicly. A retention/cleanup policy and auth are required before internet deployment.

## Remaining gaps

- Cancellation is cooperative at progress callbacks. A model call already running finishes before cancellation takes effect; it cannot kill a hung native inference call. An external worker process would be needed for hard timeouts and isolation.
- Interrupted jobs are marked retryable, not automatically replayed. This avoids surprise duplicate work after a crash but requires an explicit retry.
- The queue and caches are process-local. Multiple server workers would process jobs independently and invalidate the scheduling assumptions.
- The original juggling clip's event times are approximate and the three other clips are count-only. They cannot establish accuracy across camera angles or drills. No new footage was requested for this engineering pass.
- Docker Compose syntax was validated locally; the full image build and runtime were not exercised. CI is added but has not run on GitHub yet.
- Local storage has no automatic expiry. Large batches can exhaust disk space. Future work should add a user-visible deletion/retention policy.

## Next implementation steps

1. Label event timestamps for held-out clips from each drill, including false detections and tracking gaps. Use the existing review export and suite manifest; do not tune on the same clips used as the final test set.
2. Add a separate worker process and durable scheduling when multiple users or hard execution timeouts become real requirements. Redis/task queues can be reconsidered then.
3. Add relational sessions/progress storage only when cross-device history or accounts are implemented. Keep videos in blob/object storage, not database rows.
4. Measure full-length clips on multiple machines before changing inference cadence. The current cache improves startup, not the per-frame model cost.
