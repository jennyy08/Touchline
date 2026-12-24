# Close-control foot-cue review (drill.mov)

This compares the saved analysis with the player's **partial** manual review.
The review contains 21 approximate foot-contact markers from 0.75 to 11.02 s,
plus a control-break marker at 16.5 s and recovery at 17.2 s. It does not label
the remainder of the 30.5 s clip as having no touches. The raw review JSON is
kept outside the repository.

| Cached analysis | Replay cues across clip | Manual markers inside a cue (±0.10 s) | Manual markers outside every cue |
| --- | ---: | ---: | --- |
| Before | 33 | 18/21 | 8.44, 8.54, 10.02 s |
| Revised postprocessing | 36 | 19/21 | 8.44, 8.54 s |

This is **interval coverage**, not event precision or recall. Six cue intervals
contain more than one manual marker, and cues outside the reviewed portion have
not been accepted or rejected. The five new cues are all labeled foot unclear:
6.7–6.8, 9.9–10.1, 17.7–17.9, 20.8–21.4, and 24.2–24.5 s. Only the
9.9–10.1 s cue is supported by a manual marker in its interval; the others
need replay review. Two duplicate one-frame cues inside the new unclear
intervals are suppressed, giving a net increase of three cue rows.

## Investigated windows

- **7.63 s:** The player marked a left-foot touch inside a long right-foot-nearby
  interval. At about 7.60 s, both detected feet are close to the observed ball.
  The UI now flags that moment inside the interval. It does not override the
  player's foot label or claim the model identified the contact.
- **8.44 and 8.54 s:** The ball leaves the left image edge and is only predicted
  or lost at these markers. No contact cue is created from predicted positions.
  They remain manual-only touches and visible tracking limitations.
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
weights changed. The full clip still needs manual event-level review before
foot-use accuracy or coaching feedback can be claimed.
