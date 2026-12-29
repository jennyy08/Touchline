# Touchline — local soccer practice lab

A study-friendly soccer practice prototype with a four-drill library, guided sessions, and experimental video analysis. Upload a clip to inspect estimated juggling touches, toe taps, side-to-side turns, or close-control movement against the video; live webcam counting is available for juggling and toe taps. Guided-session history stays in your browser and is separate from video analysis. All analysis runs on your computer. No accounts, paid APIs, database, or language-model video service.

**This is an inspection tool, not a validated coaching product.** See [the validation report](validation/RESULTS.md) for measured results and failures on the supplied clip.

## Run it

Tested on Apple Silicon / macOS 15.7.4, Python 3.11, Node 24. Python 3.11 and Node 22.12+ are recommended. CPU inference is the default; no GPU required. Keep a few GB free for the environment and video outputs.

From this directory:

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements-lock.txt
.venv/bin/python scripts/download_models.py --include-small
npm ci --prefix frontend
npm run build --prefix frontend
.venv/bin/python -m uvicorn juggling.api:app --host 127.0.0.1 --port 8000 --ws-max-size 1048576 --ws-max-queue 1
```

Open **http://127.0.0.1:8000**. Stop with Ctrl-C. If `python3.11` is not available but `python3 --version` says 3.11, use `python3` for the first command.

The improved tracker uses the existing OpenCV dependency; no additional model downloads are needed.

`requirements.txt` lists direct dependencies; `requirements-lock.txt` freezes the tested environment. PyAV 16.1 includes FFmpeg libraries and the H.264 encoder in its macOS wheel: no Homebrew FFmpeg installation is needed. If pip tries to compile PyAV, check that your OS/Python combination has a compatible wheel; use Python 3.11 on macOS 14+ for the tested setup. Other operating systems have not been verified.

Setup downloads packages and model weights. Afterwards, the UI uses only local assets and analysis uses local weights; missing models produce an error rather than a silent download. Ultralytics sync is disabled. Do not expose this prototype server to the internet.

### Models and licenses

The explicit download script fetches official Ultralytics assets from its GitHub v8.3.0 release, plus the MMPose RTMPose foot model (zip SHA-256 checked before extraction). Sources and downloaded SHA-256 hashes are recorded in `models/manifest.json`. Weights are not committed.

- `yolo11n.pt`: initial ball-detector baseline.
- `yolo11s.pt`: larger ball detector used in the final comparison/configuration.
- `yolo11n-pose.pt`: person box plus hip/knee/ankle landmarks.
- `rtmpose-x-halpe26.onnx` (~200 MB): heel, big-toe and small-toe landmarks, from the official [MMPose RTMPose](https://github.com/open-mmlab/mmpose/tree/main/projects/rtmpose) ONNX release (Apache-2.0; trained on public pose datasets with their own terms). It runs locally via `onnxruntime` and adds roughly 50–85 ms per frame on CPU. Disable it with `Config(foot_model="")`.

Ultralytics code and these weights use AGPL-3.0; see [official model documentation](https://docs.ultralytics.com/models/yolo11/) and [license information](https://www.ultralytics.com/license). Keep the license implications in mind if you later distribute or commercialize a derivative app. No commercial license or API is needed for this local experiment. This repository's original source is provided under AGPL-3.0 as described in `LICENSE`.

## Live webcam (experimental)

Open **http://127.0.0.1:8000/live.html**, or choose **Live practice** from the
upload page. If you start the server on another port, use that port in the URL.

For **live toe taps**, choose **Toe taps** before starting or open
`/live.html?drill=toe_taps` directly.
Face the camera with both feet on the ground. Each ankle must move from outside
the ball-top region into it. A second observation can confirm the approach near
the edge. During quick switches, a small drop below the region can rearm the
previous foot once the other foot has registered a tap. A hold counts once.
The camera estimates shoe position from ankles to keep up with the drill. Quick
switches, occlusion and low frame rates can cause misses. Use the toe-taps upload
page for detailed shoe tracking. Sound assist is available only for juggling.

For a **30-second challenge**, select **Toe taps** and choose **30-second
challenge** from the mode menu. Click **Start challenge**. The three-second
countdown begins once the camera and local models are ready. Watch the live
pace in taps per minute. The scorecard shows each ten-second split and the
round total. The counter uses the approach time, so a tap just before the
buzzer can still be confirmed in the next frame.

The browser keeps the last five completed rounds and the personal best
separately from guided practice. A tracking gap longer than one second flags
the round and excludes it from personal bests. Canceling early, losing all
tracking for the entire round or missing the final second of camera coverage
leaves the history untouched. Switch to **Free practice** to count without a timer.

1. Click **Start camera** and allow camera access for this localhost page.
2. Keep the ball and both feet in view. The juggling counter needs observed motion and a
   floor estimate; hidden contacts may be missed.
3. Toggle **Show tracking** to switch between the exact last analyzed frame and
   the direct camera preview. This preference is remembered in your browser.
4. **Stop session** releases the camera and closes the last contact window. A
   last supported touch may appear when stopping.

**Sound assist** is optional and resets to off after each session. Check it
before starting the camera to allow microphone access. A browser audio worklet
measures short impacts locally. No audio leaves the browser or gets saved.
Camera frames go to the local live endpoint in memory. Stop releases both tracks.
If you decline microphone permission, restart with sound assist unchecked.

The score shows the visual and sound-assisted contributions separately. After
four visual contacts, the app checks impacts against recent rhythm and tracking
gaps. Other players, claps or floor bounces can fool it. The delay under the
score measures from the estimated contact on the session clock to the UI
update. It includes time waiting for supporting frames. It excludes camera
hardware latency and the screen's next paint. See the [seven-clip comparison
and replay instructions](validation/live-revision/IMPACTS.md).

The server is **localhost-only, with no authentication**. It accepts one live
session or upload job at a time. Live uses CPU, 320 ball/body inputs and no
detailed foot model; uploads retain 640 inputs and detailed feet. Both juggling paths use the
same causal visual counter. The webcam profile adds early floor and sparse-frame
checks. The uploaded-video audio pass uses a separate whole-clip detector.

Read [live validation and limitations](validation/live-revision/LIVE.md),
[streaming-counter regression](validation/live-revision/STREAMING.md), and the
[earlier speed benchmark](validation/live-revision/README.md). Live replay counts
are lower than the offline audio-assisted counts; do not treat them as equivalent.

## Using the upload app

1. Choose one MOV/MP4 video with one player and one ball. Limit: 250 MB and 3 minutes. A stationary camera with the ball and feet visible works best.
2. Wait for local model loading, frame processing, and contact analysis. One job runs at a time; up to four uploads can wait in the local queue.
3. Inspect green detector boxes, teal appearance matches, amber dashed predictions, and blue leg landmarks. “Tracking lost” means no trustworthy current ball observation. Prediction is not contact evidence.
4. Blue outlined timeline spans and “STOPPED” rows mark where the ball was held still for a second or more (e.g. a catch). They never change the count. Click a contact or timeline marker for a short lead-in. Use playback speed and frame buttons to inspect it. Shaded timeline spans show missing observations.
5. In **Your call**, correct times, select touch/floor/pickup/hand/uncertain, delete events, or add one at the playhead. Only `touch` contributes to this separate count. An initial copy of automatic events is **not** a completed human review.
6. Export your review JSON to keep it. The export dialog offers a download and copyable JSON text (useful in embedded browsers that block file downloads). Reviews also save in localStorage, keyed by the original video hash. Import rejects another video's annotations or invalid timestamps. Automatic results never change when you edit a review.

For the supplied clip, import `validation/manual-review.json` to inspect the independent visual reference. It is approximate, agent-authored, and not yet certified by the player. You can correct it in the same UI.

Playback is a silent H.264 copy; original audio is not retained. Uploads, playback files, results, and job metadata persist under `.runtime/jobs` by default. Completed jobs can be reopened after restarting the server. An interrupted job becomes failed with an explicit retry option; its original source stays on disk. Browser review exports remain separate from automatic results. List saved jobs with `GET /api/jobs` and delete a finished job with `DELETE /api/jobs/{id}` when you no longer need it; there is no automatic retention policy. CLI output stays in the directory you specify.

## Development and tests

Backend in one terminal:

```sh
.venv/bin/python -m uvicorn juggling.api:app --host 127.0.0.1 --port 8000 --reload
```

UI in another:

```sh
npm run dev --prefix frontend
```

Open the Vite address printed in the terminal. It proxies `/api` to port 8000. Layout and styles live in `frontend/src`; changes there do not affect detection or counting. Rebuild the frontend for the single-server production-style command above.

```sh
.venv/bin/python -m pytest -q
npm test --prefix frontend
npm run build --prefix frontend
```

Analyze without a browser:

```sh
.venv/bin/python -m juggling.cli '/absolute/path/to/video.mov' --output .runtime/my-clip
.venv/bin/python scripts/evaluate.py .runtime/my-clip/result.json --reference validation/manual-review.json
```

To reproduce the detector-only baseline, add `--no-appearance` to the CLI command. The contact-counting rules stay the same.

Only evaluate against a reference for the **same video**. The evaluator checks the hash. Its matching tolerance is ±0.10 seconds, with one-to-one matching. Full automatic JSON includes frame timestamps, tracking states, landmarks, configuration, gaps, candidates/reasons, and runtime.

## Troubleshooting

- **Missing model:** run the model-download command above from the project root.
- **Certificate error during download:** the script uses certifi's trusted CA bundle; don't disable TLS verification. Check your network certificate configuration if it still fails.
- **Invalid video / no frames:** re-export to H.264 MP4. The original MOV's nominal frame count may differ from its decoded frame count; the app uses actual decoded timestamps.
- **Slow processing:** CPU inference is not real time. Trim the clip. See the report for this machine's measured runtime.
- **Zero/low count:** inspect gaps and candidate reasons. A low estimate does not establish that you made few touches.
- **Interrupted job after restart:** retry with `POST /api/jobs/{id}/retry`, or upload the original clip again. Save your review JSON separately.

[Architecture and learning guide](ARCHITECTURE.md) · [Validation results](validation/RESULTS.md)

[Engineering audit and plan](ENGINEERING_AUDIT.md) · [Measured benchmark, evaluation, and local setup](ENGINEERING_RESULTS.md)

Additional footage: [three player-counted clips and tracking-loss findings](validation/additional-clips/README.md). These use supplied totals, not event-level reference labels.

Tracking revision: [direction-aware edge handling and shoe rejection](validation/tracking-revision/README.md).

Contact revision: [foot reach, no wrist veto, top exits, stop markers](validation/contact-revision/README.md).

Foot revision: [detected heel/toe landmarks](validation/foot-revision/README.md).

Floor revision: [floor line from planted soles, three new clips](validation/floor-revision/README.md).

Latest audio revision: [impact sounds as separate "heard, not seen" evidence](validation/audio-revision/README.md). Add `--no-audio` to the CLI for video-only analysis.

Live implementation: [webcam setup and measured replay results](validation/live-revision/LIVE.md). The earlier [CPU/MPS benchmark](validation/live-revision/README.md) remains a historical comparison.

## Side-to-side dribbling (uploaded clips)

Open `/dribbling.html` on the same local server, or choose **Side to side** on
the upload page. Existing juggling upload and live modes are separate.

1. Choose a stationary-camera clip. Pause the preview and click **Practice area**,
   then two opposite corners. Include the entire actual ball route, including
   beyond the paddles, but exclude mirrors. Cropping too tightly hides turns.
2. Click **Markers** and select the two paddle/cone positions. These create
   vertical image guides. Enable **My goal is to reach both markers** only when
   that was your intention. Going past a marker is allowed.
3. Analyze. Select a turn, trip, or tracking gap to replay it at half speed;
   use the frame buttons for closer inspection. Export JSON to retain evidence.

Pace is horizontal ball displacement in **practice-area widths per second**,
not running speed or km/h. With markers, timed sections measure the middle 70% of the marker spacing
(blue lines), excluding the turns; otherwise they run between visible turns. The app flags a
trip over 25% slower than the median of at least three sections in the same direction.
This is a within-clip observation, not a technique grade or fatigue diagnosis.
Pauses may be intentional. Marker feedback refers to the ball, not the feet.

A ball approaching an image edge and returning inward from that same edge now
counts as an **inferred turn**. Its replay window is shown instead of an exact
turn timestamp. Visible and inferred turns both contribute to the turn total.
Predicted positions alone never support events, and pace never crosses gaps.
Returns after more than six seconds without observations are not joined.
Raw tracking gaps are hidden under **Tracking details (optional)**.
Visible turns near the crop boundary have unassessed marker reach. This first
version has no live dribbling, depth measurement, or automatic drill prescription.
Use a fixed camera: temporal background filtering can reject a ball that stays
still for most of the clip, and moving cameras/lighting changes are unverified.

No additional dependencies or models are required. This mode uses the installed
YOLO11s sports-ball detector at 640, the existing Kalman tracker, and a temporal
median background filter; it does not load pose, foot, or audio models. Setup
coordinates are normalized in the upright video. A second decode pass builds the
background before tracking, so processing takes longer than a single detector pass.
See `validation/dribbling-revision/README.md` for actual results and limitations.

### Practice interface

The side-to-side page opens with a short app introduction and upload. The animated
path is a decorative drill illustration, not analysis of an uploaded clip. Its
caption sits outside the SVG. Scroll motion eases toward its target and stops
rendering when settled or off screen; reduced-motion users see a static path.

After selecting a clip, the page goes directly to setup, then video results.
Turn counts, pace feedback, and event lists stay beside the replay. Playback has
frame stepping, speed controls, tracking, and focus mode (Escape to close).
Setup also accepts keyboard-accessible numeric coordinates.

Edit `frontend/src/session-story.html` and `session-story.css` for the introduction
and visual theme; `session-story.ts` connects motion and playback. Analysis stays
separate. The earlier narrative chapters and browser-history comparison are no
longer shown or written; any previously saved browser summaries remain untouched.

The locally bundled Space Grotesk font comes from Google Fonts' official
`google/fonts` repository (`ofl/spacegrotesk/SpaceGrotesk[wght].ttf`). Its SIL Open
Font License is included at `frontend/public/fonts/OFL.txt`. No remote font request
is needed during use.

## Toe taps (experimental)

Open `/toe-taps.html` after starting the server. Upload a clip with the ball and
both feet visible. Review the estimated taps with native video controls, slow
motion, frame stepping, and ball/foot overlays. The correction list starts as an
**unverified copy** of the automatic events. Add or remove taps, change a label,
or move an event to the current video frame. Edits save in this browser under
the original video's hash, so re-uploading the same file restores them. Export
JSON for a backup or to share the review; imports are checked against that exact
video hash. Browser data can be cleared, and corrections never alter automatic
results.

This uses the existing YOLO11s ball detector, YOLO11n pose and RTMPose Halpe-26
foot landmarks, with the existing dependencies and model downloads. No new
models, APIs, accounts, or training. The counting module is
`juggling/toe_taps.py`: a foot must enter the observed ball-top zone and then
leave it, with at least two in-zone frames. Missing evidence resets the cycle;
predicted ball positions never support a tap. Closely overlapping foot cycles
are review candidates. The thresholds are ball-relative and time-based.
A shoe passing in front of the ball can still look like a contact in 2D.

Offline command-line processing:

```sh
PYTHONPATH=. .venv/bin/python scripts/analyze_toe_taps.py /path/to/taps.mov .runtime/my-taps
```

`drill=toe_taps` on the existing upload endpoint selects this counter; juggling
and side-to-side retain their own counters. `frontend/src/toe-taps.ts` is the
upload/review controller, `toe-taps.css` contains page-specific styles, and the
existing player handles timestamp-aligned overlays. See
`validation/toe-taps/README.md` for results and limits. Live toe taps are not implemented.

Toe-tap revision 2 confirms observed approaches either from sustained in-zone
observations or a quick observed entry/release. A final confirmed hold counts
once; an initial on-ball pose does not. Short toe-only gaps retain state without
adding evidence. Nearby duplicate foot IDs merge into one event; unclear foot
identity is labeled explicitly. See `validation/toe-taps/revision-2/README.md`
for the event-level comparison and remaining misses. The earlier baseline report
and results are retained for comparison.

Toe-tap revision 3 addresses the reported misses near 1.2, 4.75 and 11 seconds:
33 estimated events match the 33 approximate development-reference events at
±0.15s. This is not held-out accuracy. See
[the event-level report](validation/toe-taps/revision-3/README.md), including
unverified changes on the other clips. Video playback now reloads after a
background/foreground transition, and toe-tap replay includes **Refresh video**
to recover a black picture without losing the selected timestamp.

Toe-tap revision 4 adds short, checked image-motion observations and a second
lower-body pose crop. Raw pose observations remain available; supplemental
contacts show dashed teal (motion) or amber (crop) shoe outlines near their
timestamp. This runs the existing local models—no new weights or dependencies.
It is slower because it runs the foot model twice per frame. See
[revision 4 validation](validation/toe-taps/revision-4/README.md) for before/after
comparisons and remaining misses. Older saved jobs keep their original results;
re-upload to analyze with the new implementation.

Toe-tap revision 5 recovers the remaining two development-clip contacts through
short, spatially checked off-ball context and isolated toe-jump rejection.
`taps2` now estimates 31 and `taps1` remains 33, with event-level comparisons
and limitations documented in [revision 5 validation](validation/toe-taps/revision-5/README.md).
The raw observations remain inspectable; hover over a tap timestamp to see its
observed contact interval and departure, when available.

Toe-tap revision 6 merges brief interruptions in a confirmed same-foot contact
and prevents alternate views from counting that held contact again. Development
replays retain 33 for taps1 and 31 for taps2. Taps3 still has missed contacts and
inference variability; see [revision 6 validation](validation/toe-taps/revision-6/README.md).
Restart the backend and analyze a new upload to use these changes.

Toe-tap revision 7 separates nearby sustained alternating contacts when a
visible departure supports the distinction. It recovers the reviewed taps3
contact around 6.97s while retaining the taps1/taps2 event matches. See
[revision 7 validation](validation/toe-taps/revision-7/README.md) for limitations.
New results include model/runtime fingerprints. Compare two runs of the same
original upload with:

```bash
PYTHONPATH=. .venv/bin/python scripts/compare_inference.py first/result.json second/result.json
```

## Practice library

The home page now opens a four-drill library with short local video previews.
Select a drill for setup instructions, camera guidance, an optional 30/60/90s
practice timer, and a link to its existing upload analysis. The timer does not
record video or save progress. Live webcam analysis remains juggling-only.

Edit `frontend/src/drill-catalog.ts` to add or change drill content and links;
edit `frontend/src/library.css` for the presentation. Replace provisional media
in `frontend/public/previews/` when new demonstrations are available. Previews
respect reduced-motion preferences and offer explicit play/pause controls.
Juggling uploads now live at `/juggling.html`; old `/?job=...` links still load
the juggling analysis view. No new computer-vision models are required.

## Guided practice and local history

Open `/session.html` from the home navigation to choose a 5, 10, or 15-minute
practice plan and a drill to focus on. Each plan combines existing drills with
30-second rests. The on-screen timer can be paused or ended early; each step's
timer begins only when the player presses Start. Sessions ended after at least
10 seconds of practice are saved in this browser's local storage and listed on
the same page. The history records practiced time and drill names, not video,
estimated contacts, or a skill score. This is a fixed plan, not an adaptive
recommendation. History can be cleared from the page; there is no account or
cross-device sync, and clearing browser data can remove it.

Edit `frontend/src/practice-session.ts` for plan durations and history rules,
`frontend/src/session.ts` for the guided flow, and `frontend/src/session.css`
for its presentation. The drill catalog remains the source of drill content.

## Close control (uploaded clips)

Open `/close-control.html` or choose **Close control** in the practice library.
Upload a stationary-camera clip, pause the preview, and select the two marker
positions (or enter their horizontal positions as percentages of the frame).
The analysis shows observed left/right ball changes between those markers,
clickable replay intervals, tracking gaps, and the ball overlay. Export the JSON
to inspect the underlying timestamped samples.

The replay also lists time spent crossing the inner 70% of the marker spacing,
with brief unobserved frames flagged. This is an image-based pace comparison,
not metres per second or a judgment of control. **Your review** lets you mark
visible left/right foot contacts, contacts with an unclear foot, control breaks,
and recoveries at video times.
New analyses also list **Foot-use cues**: intervals where a detected foot outline
is near the observed ball. Click one to replay it with ball and foot landmarks.
For close-control clips, short-lived grayscale appearance matching can bridge
detector misses when the ball's image texture still matches. The playback status
names these frames **Ball matched by appearance** and draws a teal box; it does
not treat motion-only predictions as contact evidence. Close-control matching
keeps the most recent detector template, requires consecutive frame evidence,
and rejects large one-frame jumps so room objects do not become the ball.
The cues are neither confirmed touches nor a touch count, and an ambiguous
interval does not force a left/right label. Older saved jobs need reanalysis to
show these cues.
Sustained periods where both feet are similarly close appear as **foot unclear**
intervals. A longer left/right interval also flags the specific observed moments
when both feet appear near the ball; its side describes nearby landmarks, not
the foot responsible for every possible touch inside it. Ball positions that
are only predicted during a tracking gap never create foot-use evidence.
Select a cue, replay it, and choose left touch, right touch, unclear touch, or
no touch. Use **Next unchecked cue** to move through them. Long intervals can
contain several touches, so pause near any touch the cue did not isolate and
choose **Add missed touch at playhead**; its time can be adjusted afterward.
The cue verdicts and manually added touches are saved with your review and
included in its JSON export. A verdict means at least one touch was seen in
that interval; the app does not turn cue verdicts into a session touch total.
To compare an exported review with an analysis without confusing broad cues
for touch events, run
`PYTHONPATH=. .venv/bin/python scripts/compare_close_control_review.py RESULT REVIEW`.
It reports which player markers fall inside cue intervals (±0.10 s by default),
which are only near an interval edge, which fall in tracking gaps, and where a
cue's suggested foot disagrees with the review. This is interval coverage, not
touch accuracy.
It saves locally in this browser by video hash and can be exported/imported as
JSON. These are player annotations, separate from the automatic result; the app
does not yet verify physical touches or diagnose loss of control automatically.

This is a limited first pass for the forward/back and across-the-space drill.
It does **not** count forward/back repetitions, foot touches, or judge control.
Movement is classified only when the ball is observed steadily on both sides
of the selected marker midpoint. Tracking gaps break the evidence; a hidden
change may be missed. Apparent ball size and vertical image position are not
treated as reliable depth measurements. The preview uses a short excerpt of
the supplied `drill1.mov`, but analysis runs on your uploaded file locally.
See [close-control validation](validation/close-control/README.md) for observed
results and limits.
