# Terminal out-of-frame juggling touches

The player reported 20 touches for `juggle2.mov`, 39 for `juggle1.mov`, and 20
for `juggle3.mov` (excluding the initial lift). The first and third clips have
final contacts while the ball is above the camera view. These are player totals,
not frame-level reference annotations.

The earlier audio rule required the ball to return within one second after an
impact sound. That made sense during a continuing run, but it necessarily
missed a legitimate final touch when the ball never came back into view. The
new terminal rule accepts a strong, rhythmic onset only when the final tracked
ball position was clipped by the **top** edge in at least two nearby frames,
there are no later observed ball frames, the onset is within 1.25 seconds of
the last observation, and at least 0.2 seconds of video follows the onset. It
still rejects a sound beside a visibly floor-level ball. These events retain
`reason: heard_ball_out_of_view` and add `terminal_top_exit: true`; they count
as **heard**, not **seen**. Thresholds are in `juggling/config.py`.

| Clip | Player total | Previous estimate | Revised estimate | Revised seen + heard | New terminal onsets, seconds |
|---|---:|---:|---:|---:|---|
| juggle2.mov | 20 | 19 | 20 | 17 + 3 | 10.93 |
| juggle1.mov | 39 | 39 | 39 | 34 + 5 | none |
| juggle3.mov | 20 | 18 | 20 | 15 + 5 | 10.16, 10.72 |

This comparison reran the counter and audio enrichment on the saved timestamped
samples and detected audio onsets for all three clips; it did not rerun YOLO or
pose inference. The prior seven development clips were recalculated the same
way and remained 26, 16, 29, 21, 13, 25, and 23 respectively. Synthetic tests
cover a terminal top exit, a lone top-edge anchor, and a sound too close to the
end of a recording.

## Limits

- A matching total can hide an extra touch that cancels a miss. We have not
  matched every predicted event in these three clips against independently
  labeled touch times.
- The new three events are audio-supported hypotheses. A sound alone cannot
  prove foot versus floor contact while the ball is hidden. The visible top
  exit, rhythm, and absence of floor evidence make them plausible; the review
  UI is still the place to correct them.
- The 0.2-second aftermath requirement helps reject a strong non-touch sound
  in one older clip recorded just before cutoff. It also means a genuine touch
  in the last 0.2 seconds can still be missed.
- This checks one camera setup and these recordings. Different framing, noisy
  backgrounds, or a ball leaving the side rather than top remain unverified.
