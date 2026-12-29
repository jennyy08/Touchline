# First live webcam milestone

These are the original camera-only measurements. See [the follow-up](IMPACTS.md) for the current live settings and opt-in browser sound assist.

The app now has a separate **Live practice** page (`/live.html`) with camera
start/stop, an estimated visual count, observed/predicted/lost status, recent
contact/review events, a remembered overlay toggle and processed-FPS/round-trip
readouts. Tracking view uses the exact analyzed frame; plain preview uses the
camera directly. This initial benchmark used the camera alone.

## Live toe taps and slow frames

The toe-tap tracker keeps ball association for the same 200 ms allowed between
ankle observations. A new ball track resets both feet. Predicted ball positions
cannot start or confirm a contact.

With the server below running, replay a short local drill at recording speed:

```sh
.venv/bin/python scripts/replay_live.py --toe-taps /path/to/practice.mov
```

The client skips stale frames while waiting for each reply. Use `--all-frames`
for a slower diagnostic pass. Each run checks that incremental events, the final
score and a second pass over the same observations agree. The ignored
`.runtime/live-replay/` directory holds the observations and timestamps.

### Local check

Replaying the same observed ball boxes and poses through both tracking windows
gave these one-to-one matches within 150 ms of approximate reviewed contacts.
The two practice clips were used during development. The replay cannot recover
detector proposals filtered out in the original run.

| Clip | Reviewed | 150 ms window | 200 ms window | Extra estimates before / after |
| --- | ---: | ---: | ---: | ---: |
| taps1 | 33 | 25 | 27 | 2 / 2 |
| taps2 | 31 | 19 | 20 | 3 / 3 |

A separate 11-second recording through the local WebSocket processed 207 of 333
frames (18.7 FPS). Of 30 approximate visible contacts, 17 matched and one
estimate was unmatched. The 8.15–8.80 s interval was excluded due to occlusion.
Mean confirmation delay was 122 ms from estimated approach to server reply.
This excludes camera encoding and browser rendering. Frame selection depends
on machine load, so real-time runs can give different counts.

### Overlapping feet

When one shoe covers the other, the returning ankle may stay inside the target.
After an opposite-foot tap, the counter checks for a short dip followed by a lift
of at least one fifth of a ball diameter, both in the image and relative to the
ball. The other ankle must be visibly away from the target. A second observation
still has to confirm the approach. Missing landmarks interrupt the dip.

On the same two development replays at 200 ms, matches rose from 27 to 30
on taps1 and from 20 to 22 on taps2. Extra estimates stayed at two and three
respectively. The separate WebSocket recording above stayed at 17 matches and
one extra. These comparisons reuse cached observations and the same 150 ms
matching tolerance. They measure counter changes only.

### Ankle label reversals and quick releases

A detector can exchange the left and right labels midway through an approach.
The live counter transfers pending and held foot state only across consecutive, observed
frames within 80 ms. Both ankle pairs must be more than a ball diameter apart,
both labels must jump more than a diameter, and each point must land within
half a diameter of the opposite point. The foot name follows the confirming
frame's model label. Missing points, a predicted ball or a new track break
the association.

A separate release check handles an ankle that dips below the target during
a suppressed duplicate of the opposite foot's tap. The next approach still
needs two observations. Holding the foot still cannot rearm it.

| Cached observation set | Matched before → after | Extra before → after |
| --- | ---: | ---: |
| taps1 and taps2, fixed frames after pose retries | 52 → 54 of 64 | 5 → 4 |
| Same recordings, alternate frame sampling | 51 → 52 of 64 | 3 → 3 |
| Separate recording, 320-frame camera replay | 23 → 23 of 30 | 3 → 3 |

This compares counter logic on stored detections at the same 150 ms matching
tolerance. The alternate sampling uses the same source recordings. The
development clips informed the rules, so these runs do not establish accuracy
on new footage. The event matching checks timing, not anatomical side accuracy.

### Preventing repeated estimates during a hold

A paired label flip can transfer an already confirmed shoe onto the model's
other side. Keep the release state and the last switch cue with that shoe.
Previously recorded events keep their original labels.

When a held ankle stays over the ball and the other ankle is clearly to
the side, use the other ankle's height below the ball center to adjust the
release boundary by at most 0.2 ball diameters. This accounts for a camera
looking down at the ball. Entry and confirmation still use the same target.
An actual departure to the floor or off the side can start another approach.

Paired replay on the cached observations above, with one-to-one matching
within 150 ms, gave the following results.

| Recording | Matched before → after | Extra before → after |
| --- | ---: | ---: |
| taps1 | 31 → 31 of 33 | 2 → 0 |
| taps2 | 23 → 23 of 31 | 2 → 2 |
| Separate recording | 23 → 23 of 30 | 3 → 3 |

On taps1 the two removed estimates started near 12.57 and 13.04 s.
Repeating with every second and every third observation retained, at each
possible starting offset, preserved the matched totals in all 15 comparisons.
These are sensitivity checks on the same clips. Slower sampling still misses
fast approaches. The separate recording uses the same excluded interval as
above. A new camera angle or player may produce different results.

### Missing ankles

Live toe taps retries pose inference at 512 pixels when the 320-pixel pass
misses both ankles and the ball is observed. Both passes use the same image
and confidence threshold. A successful retry supplies the entire pose for that
frame. Tracking gaps still interrupt a pending approach.

Reprocessing the same 323, 297 and 207 frames from the three recordings triggered
44 retries. On 28 frames the second pass recovered at least one ankle. Retry
inference added an average of 0.90, 1.07 and 1.93 ms per processed frame
respectively, including frames that skipped the retry. The first two clips
kept 30 and 22 matches. On the separate recording, matches rose from 17 to 21
out of 30 with one extra estimate in both cases. The retry size was selected
using these recordings, so this is a development comparison.

A fresh real-time WebSocket run on the separate recording processed 320 of
333 frames at 28.8 FPS with 72 ms mean confirmation delay.
It matched 23 contacts and produced three extra estimates using the same
exclusion interval and tolerance. This run sampled different frames, so use
the fixed-frame comparison above to isolate the retry's effect.

### One visible ankle

If the initial pose shows one ankle and the ball is observed, live toe taps
retries that frame once at 448 pixels. The retry must find both ankles, keep
the visible side within a quarter of a ball diameter of its first position,
and separate the two landmarks by at least a fifth of a diameter. These
checks reduce the risk of switching players or duplicating the visible foot.
A failed retry keeps the initial detection. A 512-pixel retry for two missing
ankles still ends after one pass, even if it only finds one.

On the 320-frame WebSocket sample above, three frames started with one ankle.
The retry restored a distinct pair on two frames and added 0.17 ms per frame
on average across the recording. The same 23 matches and three extra estimates
remained. This is a small landmark-recovery check. The recordings informed
the retry settings, and count accuracy on new footage remains unverified.

### Two ankle labels on one shoe

The live pose detector can put both ankle labels on the same shoe even
when a second shoe is visible. A 512-pixel pose retry runs on that frame
only when a tap is awaiting confirmation and the points are less than
0.35 ball diameters apart. The previous observed ankle pair must be within
80 ms, separated by more than a ball diameter and associated with the same
ball track. Missing or predicted observations break the association.

The retry supplies a complete current-frame pose only if it separates the
ankles by more than a diameter and each landmark is within half a diameter
of its previous same-side position. A failed retry keeps the primary result.
The counter still requires two contact observations.

For a paired check, decode each recording upright at 640 pixels on the long
edge and use quality-85 JPEGs with their original timestamps. Save the primary
pose on frames where this retry replaces it. Replay the observations through
two fresh live counters, restoring the primary poses in one run. Both counters
see the same ball detections, frame times and ordinary missing-ankle retries.
Use the same 150 ms matching tolerance and occlusion exclusion as above.

| All decoded frames | Reviewed | Matched before → after | Extra before → after |
| --- | ---: | ---: | ---: |
| taps1 (423 frames) | 33 | 31 → 31 | 2 → 2 |
| taps2 (414 frames) | 31 | 26 → 27 | 3 → 2 |
| Separate recording (333 frames) | 30 | 24 → 24 | 3 → 3 |

The extra pass ran once across 1,170 frames. In taps2 the second observation
at 1.00 s confirmed the approach at 0.967 s. The previous estimate at 1.133 s
fell outside the tolerance around the approximate 0.95 s label. The score
total stayed the same. The retry took about 25 ms on the affected frame.
The same timing correction appeared on a sparser sampling of the same video.
These are local development replays, with no live scheduling or new players.
The small change depends on approximate event timing and does not measure
general accuracy.

### Browser frame scheduling

The browser encodes the next JPEG while the server analyzes the current frame.
It holds at most one encoded replacement locally, dropping it after 100 ms
or when a newer frame is ready. The server still receives one request at a
time. Each packet keeps its capture timestamp. The overlay uses the frame
that went with that request. Stop discards the waiting image.

A local Chromium smoke test used a synthetic 30 FPS camera and a simulated
WebSocket reply delay. Both builds ran with tracking enabled on the toe-tap
page for about 2.7 seconds per delay. Times come from the binary packets.

| Reply delay | Previous FPS | Updated FPS | 95th percentile frame gap before / after |
| --- | ---: | ---: | ---: |
| 30 ms | 21.2 | 30.0 | 53 / 34 ms |
| 45 ms | 17.6 | 20.7 | 69 / 67 ms |

Each run had at most one unanswered frame and strictly increasing capture
times. These short runs measure browser scheduling. Camera hardware, inference
throughput and tap accuracy require separate measurements.

### Camera timing through the local server

The live client uses the camera capture timestamp, then presentation time
when capture time is unavailable, and finally the local clock. The timestamp
travels with the image through JPEG encoding. The counter requires at least
30 ms between the first and confirming ankle observation. At 30 FPS, a late
browser callback can make those observations appear only 16 ms apart.

For a paired check, three practice videos were decoded upright to 640×426
YUV420 at 30 FPS and supplied to Chromium as a virtual camera. The production
page used the real localhost WebSocket, JPEG encoder and vision models.
The browser recorded callback dispatch and camera capture times for each
frame. After stopping, the live counter replayed the same observations once
per clock. Each event was scored at its original source frame to keep the
reference alignment fixed. The camera-time replay reproduced the server totals.

| Recording | Processed frames | FPS | Reviewed taps | Matched, callback → camera | Extra, callback → camera |
| --- | ---: | ---: | ---: | ---: | ---: |
| taps1 | 423 | 28.2 | 33 | 30 → 32 | 3 → 2 |
| taps2 | 440 | 29.4 | 31 | 26 → 27 | 2 → 3 |
| Separate recording | 326 | 26.9 | 30 | 25 → 25 | 1 → 1 |

For each run, the median time offset from matching every tenth outgoing
JPEG thumbnail to the source aligned the camera clock to the clip. The score
uses the first pass through the video, the 150 ms one-to-one tolerance above
and the same excluded occlusion on the separate recording. The labels are
approximate. The clips have informed development. Hardware camera latency
and accuracy on new players remain unmeasured.

## Start and try it

After installing `requirements-lock.txt` and building the frontend:

```sh
.venv/bin/python -m uvicorn juggling.api:app --host 127.0.0.1 --port 8001 --ws-max-size 1048576 --ws-max-queue 1
```

Open http://127.0.0.1:8001/live.html. Allow camera access after pressing Start.
Stop releases camera tracks and closes the final confirmation window. Use a
current Chrome/Safari browser if an embedded browser cannot access the camera.
The server is **localhost-only, without authentication**; keep the loopback bind.
One live session or uploaded analysis can own the analysis worker at a time.

The new direct dependency is `websockets==15.0.1`; Pillow, already in the lockfile,
is now also listed explicitly because JPEG header dimensions are validated
before decoding. All model inference stays local; no extra model downloads.
Transport follows the documented [FastAPI WebSocket API](https://fastapi.tiangolo.com/advanced/websockets/)
and [websockets 15.0.1 client](https://websockets.readthedocs.io/en/15.0.1/).

## Protocol and boundaries

- Connect `/api/live`; server sends `loading`. Send `{"type":"start","feet":"off"}`;
  server loads/warms models and sends `ready`. Optional `near`/`all` feet are
  benchmark choices, not recommended UI settings.
- Send binary `float64 little-endian timestamp in seconds + JPEG bytes`.
  Timestamp is relative to capture start, strictly increasing, at most one hour.
  JPEG is under 1 MB, at most 1280 pixels per side and 921,600 total pixels.
  UI uses longest edge 640 and quality 0.85. Dimensions cannot change mid-session.
- Wait for each `frame` reply before sending another. It includes the sample,
  new candidate events, estimated count, floor estimate and processing time.
  Predictions remain separate and never supply touch evidence.
- Send `{"type":"stop"}`; the server waits 0.14 seconds, closes remaining windows
  using existing observations, sends `stopped` and closes the socket. Abrupt
  disconnection releases resources but does not produce a final report.
- Local Host and matching browser Origin are checked; CLI clients can omit Origin.
  Bad frames/timestamps, missing models, busy sessions and timeouts have explicit
  errors. Inference runs in the shared single-worker executor, not the async loop.

The live endpoint keeps frame evidence in memory only and does not save video.
The regression script deliberately stores diagnostic samples locally under
ignored `.runtime/live-replay/`. Committed reports contain metrics and events.

## Actual WebSocket replay on this Mac

Apple M4 MacBook Air, 16 GB, macOS 15.7.4, pinned environment. CPU, ball/body input
320, detailed feet off. Camera-like frames were downsized to longest edge 640
and JPEG encoded. Each source was then paced at its timestamps through the
actual localhost WebSocket with one frame in flight; stale source frames were
skipped. This is a **recorded-input live-path test**, not a physical-camera test.
JPEG preparation happened before timing. Browser capture/encoding, rendering,
permission flow and real-world webcam juggling remain unverified.

| Clip | User total | Live visual | Processed / source frames | Processed fps | Mean / p95 round trip ms | Mean / p95 candidate delay ms |
|---|---:|---:|---:|---:|---:|---:|
| Original | 26 | 23 | 381 / 427 | 26.5 | 37 / 45 | 226 / 244 |
| 1 | 16 | 16 | 320 / 329 | 28.8 | 34 / 37 | 221 / 230 |
| 2 | 29 | 26 | 440 / 474 | 27.6 | 36 / 40 | 224 / 260 |
| 3 | 21 | 20 | 340 / 350 | 28.8 | 34 / 37 | 214 / 233 |
| 4 | 13 | 10 | 240 / 252 | 28.1 | 35 / 40 | 219 / 237 |
| 5 | 25 | 21 | 419 / 443 | 28.2 | 34 / 39 | 220 / 241 |
| 6 | 23 | 21 | 386 / 418 | 27.5 | 35 / 42 | 223 / 241 |

Delay means reply arrival minus the candidate's estimated source contact time,
for emitted counted **and review** candidates, including Stop-confirmed tails.
Missed touches have no delay measurement. These single-pass numbers do not prove
sub-0.5-second feedback in a real browser, nor long-session thermal performance.
The current speed result is better than the earlier full-resolution benchmark
partly because tracking/decoding now operate on smaller camera-like JPEG frames.

On the original approximate timestamp reference (±0.10 s), real-time replay has
**23 matches, zero extras, three misses** at 3.00, 10.50 and 14.102 seconds. Mean
absolute matching error is 0.013 seconds. Other clips have user totals only, so
matching/mismatching totals cannot establish their event-level accuracy.

Sending **all 427 frames** of the original through the same JPEG/320 pipeline,
without real-time dropping, gives **24**. Thus both reduced spatial evidence and
frame dropping matter. It is not just a different total-count threshold.
Raw results: `websocket-replay.json`, `websocket-all-frames-original.json`.
On every tested frame sequence, WebSocket events equal the offline wrapper's
outputs on those **same received samples**, including the final Stop events.

## Optional feet: measured failure, left off

The on-demand scheduler is integrated in `LiveAnalyzer` for explicit experiments.
On the original real-time replay, `near` ran RTMPose on **83 / 253 processed
frames (33%)**, but throughput fell to **17.5 fps**, 174 source frames were
skipped, and **zero touches** were counted (one gap candidate required review).
Mean / p95 round trip was 56 / 109 ms. Long processing bursts near contacts
remove outgoing observations and trigger conservative gap rules; the expensive
model can therefore hurt this sequential live loop despite helping offline.
See `websocket-near-original.json`. Do not enable it as a quality upgrade until
its runtime/scheduling and resulting contact evidence improve. No thresholds
were relaxed merely to recover the supplied totals.

## Reproduce and checks

With the server running:

```sh
.venv/bin/python scripts/validate_streaming.py
.venv/bin/python scripts/replay_live.py
.venv/bin/python scripts/replay_live.py --clips 0 --all-frames --output validation/live-revision/websocket-all-frames-original.json
.venv/bin/python scripts/replay_live.py --clips 0 --feet near --output validation/live-revision/websocket-near-original.json
.venv/bin/python -m pytest -q
npm test --prefix frontend
npm run build --prefix frontend
```

87 Python tests, nine frontend tests and production build pass. Transport tests
use deterministic observations to isolate protocol/counting behavior; the replay
above exercises real models. Tests cover counter timing/causality/tails, worker
exclusion, disconnect cleanup, invalid JPEG/size/timestamps, missing weights,
Origin/Host restrictions, binary framing and frontend backpressure. The live
page was visually inspected in the in-app browser. Physical camera capture and
browser permission prompts were not exercised; the user must try that flow.

Remaining work: real webcam validation, stream-friendly audio (offline sound
rules still need future information), optional recording, and the later dribble
mode. The upload model settings remain unchanged; the shared causal counter
preserves the prior seven saved-sample totals ([regression](STREAMING.md)).
