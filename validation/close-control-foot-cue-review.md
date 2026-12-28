# Close-control foot-cue review (drill.mov)

This compares the saved analysis with the player's manual review. The current
review contains 53 approximate foot-contact markers from 0.75 to 29.04 s
(24 left, 28 right, one unclear), plus a control-break marker at 16.5 s and
recovery at 17.2 s. The clip lasts 30.5 s; the absence of later markers is not
assumed to mean no touches. The raw review JSON is kept outside the repository.

| Cached analysis | Replay cues across clip | Manual markers inside a cue (±0.10 s) | Manual markers outside every cue |
| --- | ---: | ---: | --- |
| Before | 33 | 46/53 | 8.44, 8.54, 10.02, 19.53, 21.16, 22.85, 25.11 s |
| Revised postprocessing | 36 | 48/53 | 8.44, 8.54, 19.53, 22.85, 25.11 s |

This is **interval coverage**, not event precision or recall. Twelve revised
cue intervals contain more than one manual marker. Six revised cues have no
manual marker within ±0.10 s, but they are not automatically false events.
The five new cues are all labeled foot unclear:
6.7–6.8, 9.9–10.1, 17.7–17.9, 20.8–21.4, and 24.2–24.5 s. Only the
9.9–10.1, 20.8–21.4, and 24.2–24.5 s cues are near a manual marker;
the 6.7–6.8 and 17.7–17.9 s cues need replay review. Two duplicate one-frame
cues inside the new unclear intervals are suppressed, giving a net increase
of three cue rows.

All five uncovered markers in the revised analysis are nearest to a predicted
or lost ball sample. Six manual foot labels disagree with the side of the
overlapping clear-foot cue at 0.75, 7.63, 10.60, 18.81, 21.89, and 28.15 s.
These are review flags, not proven model errors: the cue side is only the
nearer detected landmark for a broad interval. The 7.63, 10.60, 21.89, and
28.15 s intervals have moments where both feet are near the ball. The 0.75 s
marker is only inside the right cue because of the ±0.10 s edge allowance.

## Investigated windows

- **7.63 s:** The player marked a left-foot touch inside a long right-foot-nearby
  interval. At about 7.60 s, both detected feet are close to the observed ball.
  The UI now flags that moment inside the interval. It does not override the
  player's foot label or claim the model identified the contact.
- **8.44 and 8.54 s:** The ball leaves the left image edge and is only predicted
  at these markers. No contact cue is created from predicted positions. They
  remain manual-only touches and visible tracking limitations.
- **10.02 s:** The ball is observed and both detected feet remain similarly
  close over multiple sampled frames. Earlier suppression dropped these frames
  because they were near clear-foot intervals. The revised logic exposes a
  separate foot-unclear replay interval from 9.9 to 10.1 s.
- **10.60 s:** The player marked a right-foot touch inside a long left-foot-nearby
  interval. Both feet are near the ball at approximately 10.60 s. The UI flags
  this local ambiguity; the cue's left label should not be read as the contact
  foot for the whole interval.
- **0.75 s:** A left-foot marker falls at the edge of a right-foot-nearby cue
  under the loose ±0.10 s coverage rule. The time/foot conflict needs closer
  frame review and should not be counted as a correct foot classification.

The revised code groups unclear observations only when there are at least two
observed pose samples near a clear run. It keeps one-frame ambiguity within a
longer cue as a timestamped caveat, rather than creating many extra cue rows.
This was checked against cached timestamped samples, so no detector or tracker
weights changed. The final portion of the clip and uncertain moments still
need review before foot-use accuracy or coaching feedback can be claimed.

The comparison is reproducible with
`PYTHONPATH=. .venv/bin/python scripts/compare_close_control_review.py RESULT REVIEW`.
The script checks that both files refer to the same video and reports uncovered
markers with the nearest tracking status. A quick experiment splitting cues at
ball-to-foot distance minima created many extra unmatched candidate events;
that heuristic was not added to the app.

A subsequent [appearance-bridge trial](close-control/appearance-bridge.md)
improves ball tracking and records a separate before/after comparison. It does
not establish individual touch accuracy.
