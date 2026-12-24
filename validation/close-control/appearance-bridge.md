# Close-control appearance-bridge trial on drill.mov

The saved baseline used YOLO11s at 640 pixels, not YOLO11n. We tested a higher
960-pixel inference size on frames within ±0.07 s of the five uncovered player
markers. It supplied no new ball detections at those marked frames and dropped
one nearby detection at the right edge. The static-scene motion filter was not
the main cause: the 640-pixel detector itself returned no ball box on the missed
frames. The production inference size remains 640.

We then tested the existing short-lived grayscale appearance bridge for
close-control clips. It uses a recent detector box as an image template and
expires after 0.25 s without a new detector anchor. Its edge-exit guard stays
active, and a predicted Kalman position remains non-evidence. A first loose
version failed on `drill3.mov`: repeated matching shrank the template while
the ball passed behind a leg, then jumped to the couch at 17.30 s. The final
close-control mode keeps the detector-anchored template, requires the next
match within 0.05 s of the previous observation, and rejects a step larger
than 0.65 ball diameters per nominal frame. Existing juggling matching retains
its previous behavior.

| Measure on drill.mov | Revised baseline | Conservative appearance bridge |
| --- | ---: | ---: |
| Observed / predicted / lost frames | 842 / 63 / 11 | 881 / 26 / 9 |
| Detector / appearance observations | 842 / 0 | 836 / 45 |
| Nearby-foot cue intervals | 36 | 35 |
| Player markers strictly inside a cue | 39 / 53 | 42 / 53 |
| Player markers inside a cue with ±0.10 s edge allowance | 48 / 53 | 49 / 53 |
| Clear-foot cue side disagreements | 6 | 7 |
| Visible side changes | 8 | 9 |
| Full analysis runtime on this Mac | 117.6 s | 117.5 s |

The player review has 53 approximate foot markers through 29.04 s and a
reviewed **total** of nine side changes. The added automatic side change is
25.04–25.24 s, in the 23–25 s area previously suspected as the missing turn.
A matching total is not event-level validation: the player's nine turn times
have not been independently marked. The bridge produced 45 image-matched
observations in short runs; adjacent observed positions had no jump above 0.7
ball diameters per frame. This is a limited check on one clip, not proof that
every appearance box is correct.

On the separate `drill3.mov` regression clip, loose matching gave 909 observed
frames and 11 side changes, with six adjacent observed jumps above 0.7 ball
diameters per frame. The conservative run gave 878 observed frames and 10 side
changes, with no such jumps. The archived baseline also listed 10 side changes,
but the player has not provided event times for this clip, so none of these
totals establishes accuracy. The couch jump at 17.30 s is absent in the
conservative run.

The remaining uncovered foot markers (±0.10 s) are 8.44, 8.54, 19.53, and
22.85 s. Their nearest ball samples are predicted or lost near image edges.
The 25.11 s right-foot marker is **only** within the edge allowance of a
left-foot-nearby interval starting at 25.20 s. At 25.10 s the bridge observes
the ball, but both feet are similarly close in one pose sample, so the cue
postprocessor does not create a separate contact cue. This is improved ball
tracking, not a verified touch or correct foot assignment.

The bridge is enabled only for close-control analysis in addition to the modes
that already used it. Side-to-side and toe-tap behavior are unchanged. Further
clips and event-level turn labels are needed before using foot-side or pace
feedback as a coaching judgment.
