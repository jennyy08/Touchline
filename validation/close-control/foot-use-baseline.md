# Foot-use cue baseline on drill.mov

The first automatic foot-use pass samples YOLO11n-pose and RTMPose foot points
every third observed frame (about 0.1 s at this clip's frame rate). It compares
the detected foot outline to the observed ball in units of ball diameter, groups
nearby observations into intervals, and leaves ambiguous or one-frame evidence
as unclear. The exact rules are in `ContactConfig`. It is a **proximity cue**, not
a contact detector or touch count. The player's review remains separate.

Video SHA-256: `af76987aea6e5b2e8e0e95130cfefe0145aa4f8fc1f89a799008920fc3fad181`.
Full pipeline on this Mac: 117.6 s, versus 82.0 s for the earlier ball-only
close-control run. The result contains 33 replay intervals over 30.5 s, four
of them unclear. The previous result had no pose samples. This is a change in
analysis capability, not an event-accuracy comparison.

| Player's approximate report | Automatic nearby-foot interval | Assessment |
| --- | --- | --- |
| Right, 2.0–2.7 s | Right, 0.8–2.6 s | Overlaps; interval starts earlier than reported. |
| Left, around 3 s | Left, 2.9–3.3 s | Overlaps. |
| Right, after 3 until about 4 s | Right, 3.5–3.9 s | Overlaps; earlier 3.4–3.7 frames were ambiguous. |
| Left, 4–5 s | Left, 4.1–5.1 s | Overlaps; an additional left cue at 5.4–5.5 s may be a duplicate or another use. |
| Right, around 6 s | Right, 5.8–6.6 s | Overlaps. |
| Very brief touch, around 7.3 s, foot not given | Right foot near ball, 6.9–8.3 s | The interval is too broad to isolate the brief touch. Player's foot label remains unclear. |

These windows are not frame-accurate touch references, so overlap does **not**
establish event precision, recall, or correct left/right assignment. A nearby
foot can be planted, the ball can pass in front of it, and the model can swap
foot points. The ball box briefly sat on a foot around 2.8 s; that frame is
predicted rather than used as contact evidence. No break/recovery diagnosis is
generated. The 16.5–17.2 s player-reported control break remains manually marked.

Next useful validation: accept/reject a small sample of cues after replay and
mark missed contacts in the same intervals. Only then should the app summarize
left/right use or give coaching advice. Other camera angles and backgrounds
remain untested for this cue pass.

The review UI now supports those cue decisions and manual missed-touch markers.
Each cue decision means the player saw at least one touch in that interval or
ruled the cue out; long intervals may contain multiple contacts. The UI keeps
decisions separate from automatic results and does not sum them into a session
touch count. A browser smoke test saved a verdict, verified it after reload,
cleared it, added a missed-touch marker at the playhead, and removed that test
marker. The player's earlier 7.3 s and 16.5–17.2 s annotations remained saved.
