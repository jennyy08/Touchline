# Close-control first pass — 2026-11-06

The four supplied `drill1.mov`–`drill4.mov` clips show forward/back ball
movement and transfers between two black remotes. The camera is low, so image
height and apparent ball size change with perspective. Neither reliably gives
a physical depth distance without calibration. This first pass reports **visible
left/right ball changes**, not completed drill repetitions, touches, control
quality, or a speed grade.

The implementation reuses YOLO11s at 640, the fixed-camera temporal background
filter, and the Kalman ball tracker. It requires the user to select the two
remote positions in the video. The separate `close_control.py` rule waits for
at least three observed ball positions over 0.15 seconds on a new side of their
midpoint. A center band (8% of marker spacing or 0.65 ball diameters, whichever
is larger) suppresses jitter. A new track segment or more than 0.15 seconds
between observations resets side state. Predicted positions never support a
change. Parameters are in `CloseControlConfig`, not clip event times.

For this development check, approximate marker positions from the first frame
were x=0.296 and x=0.630 of the 1620-pixel frame. The same static camera and
marker positions appear in all four clips. The player can adjust them per
upload. `drill1` was tracked through the existing ground-drill pipeline and
reanalyzed with the new rule; clips 2–4 ran through the complete new mode.

| Clip | Decoded frames | Observed / predicted / lost | Automatic side changes | Player-reviewed total | Runtime on this Mac |
| --- | ---: | ---: | ---: | ---: | ---: |
| drill1 | 933 | 927 / 6 / 0 | 11 | — | 71.1 s |
| drill2 | 914 | 903 / 11 / 0 | 14 | — | 72.2 s |
| drill3 | 927 | 852 / 48 / 27 | 10 | — | 71.5 s |
| drill4 | 767 | 750 / 10 / 7 | 8 | — | 65.0 s |
| drill.mov (orange markers) | 916 | 842 / 63 / 11 | 8 | 9 | 82.0 s |

The table records the original baseline. A later [appearance-bridge trial](appearance-bridge.md)
on `drill.mov` recovers the suspected 25-second crossing and reports its
remaining event-level uncertainty separately.

The later `drill.mov` clip has two orange markers, at approximately x=0.293
and x=0.662 of the frame. The same marker-selection UI supports these and the
earlier black remotes; marker color is not an input to the algorithm. I
reviewed frames at the start, destination, and confirmation of all eight
proposed changes: the boxes were on the ball and showed movement across the
marker midpoint. These are not eight verified drill repetitions. In particular,
the ball moves rightward near 23–25 seconds, but it becomes large close to the
camera and tracking breaks at about 25.1–25.2 seconds. The rule does not
confirm a left-to-right change there, so the later right-to-left change at
28.1 seconds has no preceding counterpart in the list. The player independently
confirmed **nine** side changes, so the current estimate misses one overall;
the 23–25 second movement is the leading suspected miss, not a verified event
timestamp. A full independent timestamp reference for this clip is still absent.
The player also reported a loss of control at approximately **16.5–17.2 s**
after hitting the left orange marker. Local frames show the ball overlapping
that marker around 16.3–16.5 s, then moving away; they do not by themselves
prove precisely when control was regained. The approximate interval was saved
as a player review annotation, not an automatic detection.

The first coaching-feedback slice times each ball traversal across the inner
70% of the selected marker spacing. On `drill.mov` it finds seven traversals:
1.42, 1.75, 0.78, 1.75, 2.26, 1.59, and 0.43 seconds. Five include one to four
unobserved frames and are marked accordingly; a longer tracking gap cancels a
traversal. These are **image-based crossing times**, not physical speed or a
technique grade. The clip mixes forward/back and lateral movement, so a slower
crossing need not mean worse control. The missing ninth side change also makes
this an incomplete pace sample.

The review panel now lets a player label visible left/right/unclear contacts and pair
loss-of-control moments with recoveries. A local browser test added a right-foot
marker, retimed it, confirmed it persisted after reload, and removed it; no
test marker remains in the saved review. These labels are manual and are not
included in the automatic side-change or pace calculations. Import validates
the video hash and timestamps; export provides a portable JSON copy.
The player's approximate foot-use windows for this clip are recorded in
[`foot-use-drill.md`](foot-use-drill.md); they are not exact contact labels.
The first automatic foot-use cue pass and its limits are in
[`foot-use-baseline.md`](foot-use-baseline.md).

I inspected the 11 proposed event frames in clip 1 and three spaced event
frames each in clips 2–4. The detector boxes in those sampled frames were on
the ball. This checks ball identity at those instants only. There is **no
independent full-clip event reference**, so the numbers above are estimates,
not accuracy results. Clip 3 has tracking gaps around 6.97–7.20, 11.44–11.67,
and 28.50–28.74 seconds; the rule may omit side changes around those intervals.
No claim is made that a side change was a controlled touch or a full route.

Synthetic tests cover sustained changes, center jitter, brief visits, irregular
timestamps, gaps/reacquisition, and missing marker setup. A local HTTP smoke
test uploaded the 3-second preview, reached `complete`, returned a
`close_control` result, and served an H.264 playback file. The later orange
marker clip was also uploaded through the in-app browser, analyzed to
completion, reopened at its saved job URL, and its 16.6–18.2 s event button
sought playback to 16.235 s. The overlay showed the ball box, the two selected
marker lines, and a dashed midpoint. Backend tests and the TypeScript
production build pass. Marker selection by clicking directly on the preview
was not separately exercised; numeric position entry was used.

Next validation needs the player to inspect each proposed side change and mark
missed or extra changes in fresh clips. Counts alone can hide offsetting errors.
An elevated camera would make depth easier to inspect, but this version still
does not claim to measure forward/back travel.
