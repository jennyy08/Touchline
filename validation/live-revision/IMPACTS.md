# Live juggling with optional sound assist

Open `/live.html` on localhost. Camera-only is the default. Check **Sound assist** before pressing Start to request the microphone for one session. The score shows how many estimates used each source. The impact detector runs in the browser. It sends no sound, timestamps of impacts or audio levels to the server. Stopping releases the tracks, closes the audio context and clears the checkbox.

## What changed

The counter used to wait for five stationary landmark pairs before deciding whether a reversal was safely above the floor. Five of the 16 missing touches in the original seven replays had a reversal with an unknown floor. The live ankle-only profile now accepts a provisional estimate with at least two stable pairs and ten observed two-ankle samples spanning 350 ms. A wide spread of supporting ankle heights vetoes it. Once five stable pairs are available the original estimator takes precedence.

At lower frame rates a 140 ms motion window can lack a second incoming observation. In live practice a single descending observation 50–75 ms earlier can support a reversal with direct leg evidence, at least 0.2 ball diameters of travel each way and two observed outgoing points in the same segment. Existing floor, direction, gap and duplicate checks still apply. The live counter now evaluates only the frame being confirmed. Uploads retain their original motion requirements.

The microphone worklet sends one number to the page per 10 ms of input. A sharp rise above the recent background can contribute a touch only after four recent visual touches establish a rhythm. The ball must be missing or top-clipped around the impact, with evidence of a return or a supported top exit. Visible contacts, review flags and likely floor bounces block sound estimates. At most two consecutive impacts can be credited before another visual confirmation. A 400 ms wait allows the visual decision to arrive first. A late peak, a stale frame, or an incomplete window at Stop can leave a touch uncounted. Neither a rhythm match nor a sharp sound identifies the player or proves a contact.

## Paired development replays

For each row the same frame timestamps, ball observations and poses went to the original and revised visual rules. Audio came from the source video. The script feeds the browser's TypeScript detector and counter only observations already available at each frame timestamp. It does not use the whole-clip audio detector. Reference totals are used only for scoring.

| Clip | Player total | Original visual | Revised visual | Sound assist on |
| --- | ---: | ---: | ---: | ---: |
| Original | 26 | 23 | 23 | 24 |
| 1 | 16 | 16 | 16 | 16 |
| 2 | 29 | 26 | 27 | 27 |
| 3 | 21 | 20 | 21 | 21 |
| 4 | 13 | 10 | 12 | 13 |
| 5 | 25 | 21 | 21 | 22 |
| 6 | 23 | 21 | 21 | 21 |
| Total | 153 | 137 | 141 | 144 |

For the previously saved 26.5–28.8 fps WebSocket traces, mean absolute count error per clip fell from 2.29 to 1.71 with camera changes alone and 1.29 with sound enabled. Summed absolute count error fell from 16 to 9 (43.75%). Only the original has approximate hand-labeled contact timestamps. With assist, 24 events matched within 100 ms, two were missed and none were unmatched outside uncertain intervals. On the other six, extra and missed contacts could cancel. These seven clips guided development. A new player, venue or microphone may give different results.

Three additional localhost replays used the same seven recordings with new frame drops. Each row compares both counters on identical saved observations. Thread count was varied for a diagnostic run. Frame schedules, machine load and input timing also changed, so this cannot rank the thread settings.

| Frame schedule | Processed fps | Prior visual | Revised visual | Assisted | Assisted mean absolute error |
| --- | ---: | ---: | ---: | ---: | ---: |
| First local replay | 19.2–20.7 | 88 | 100 | 107 | 6.57 |
| Four CPU threads | 16.4–20.3 | 99 | 103 | 107 | 6.57 |
| Final WebSocket replay | 15.6–19.0 | 101 | 109 | 115 | 5.43 |

The final WebSocket pass checked the revised visual counter against the offline wrapper on every received sample. Visual and stop events agreed on all seven streams. The subsequent paired comparison ran recorded sound levels through the browser's TypeScript detector in Node and reduced summed absolute error from 52 to 38 (27%) on this slower schedule. Clip 0 matched 21 of 26, with five misses and zero additional predictions outside uncertain intervals.

Frame drops remain a major source of misses. This is a development benchmark with repeated footage. The realtime server received JPEGs and timestamps. The audio replay uses the source file’s sound levels on the saved schedule. Synthetic Chromium media exercised permission choices, worklet startup, JPEG-only frame transport, restart and track cleanup. Physical webcam and microphone sync, ambient noise and independent players still need testing.

## Timing

On the original saved schedule, the median and p95 time from visual reversal to confirmation were 167 and 200 ms. Sound-supported decisions took 417 and 424 ms across three additions. These are source-clock differences and exclude browser rendering, microphone latency, camera encoding and socket overhead. The page shows a separate timer from the estimated touch to the scoreboard update. Historical socket timing includes uncertain candidates too.

## Repeat locally

From the repository root with Node 24 and the pinned Python environment, start the server as described in [LIVE.md](LIVE.md). Keep source clips in the original local folder. Pick a fresh cache directory for each timing run.

```sh
.venv/bin/python scripts/replay_live.py --cache-dir .runtime/paired --output .runtime/paired/run.json
.venv/bin/python scripts/replay_impacts.py --cache ".runtime/paired/clip-{}-off-True.json"
.venv/bin/python -m pytest -q
npm test --prefix frontend
npm run build --prefix frontend
```

Use `--videos /path/to/clips` on both scripts to select a different source directory. The replay uses the seven development filenames and totals. Frame caches stay in the ignored runtime folder. New runs drop different frames and can yield different counts.
