"""Explainable contact candidates from observed motion, never a black-box count."""
from math import hypot
import numpy as np


def distance_to_segment(point, a, b):
    p, a, b = map(lambda v: np.asarray(v, dtype=float), (point, a, b))
    ab = b - a
    t = np.clip(np.dot(p - a, ab) / max(np.dot(ab, ab), 1e-9), 0, 1)
    return float(np.linalg.norm(p - (a + t * ab)))


def stable_heights(samples, names, offset_diameters):
    """Image heights of landmarks that stay nearly still between frames (a planted foot)."""
    stable = []
    for a, b in zip(samples, samples[1:]):
        dt = b["time"] - a["time"]
        for key in names:
            if key in a["pose"] and key in b["pose"] and b["diameter"]:
                diameter = b["diameter"]
                previous, current = a["pose"][key], b["pose"][key]
                if hypot(current[0] - previous[0], current[1] - previous[1]) < diameter * dt * 0.8:
                    stable.append(b["pose"][key][1] + diameter * offset_diameters)
    return stable


def early_ankle_floor(samples):
    """Provisional floor when noisy webcam poses rarely pass the stillness test.

    Require both ankles across a short observed sequence. The lower ankle is
    usually the supporting leg. Use a conservative percentile and reject
    inconsistent heights, so a single bad pose cannot push the floor down.
    """
    ankle_rows = []
    for s in samples:
        left, right = s["pose"].get("left_ankle"), s["pose"].get("right_ankle")
        if (s["status"] == "observed" and left is not None and right is not None
                and s["diameter"]):
            ankle_rows.append((s["time"], max(left[1], right[1]), s["diameter"]))
    if len(ankle_rows) < 10 or ankle_rows[-1][0] - ankle_rows[0][0] < 0.35:
        return None
    _, heights, diameters = zip(*ankle_rows)
    diameter = float(np.median(diameters))
    mid, low, edge = np.percentile(heights, [50, 80, 95])
    if edge - mid > 0.5 * diameter:
        return None
    return float(low + 0.18 * diameter)


def estimate_floor(samples, *, allow_early=False):
    """Floor height in the image from planted feet; perspective makes this approximate.

    Planted heels and toes sit on the floor, so they give the floor line directly. Ankles sit
    above the sole, so the ankle fallback adds an estimated ankle height.
    """
    sole = [f"{side}_{part}" for side in ("left", "right") for part in ("heel", "big_toe", "small_toe")]
    stable = stable_heights(samples, sole, 0.0)
    if len(stable) < 5:
        stable = stable_heights(samples, ("left_ankle", "right_ankle"), 0.18)
    if len(stable) >= 5:
        return float(np.percentile(stable, 90))
    if allow_early and len(stable) >= 2:
        return early_ankle_floor(samples)
    return None


def foot_distance(point, diameter, ankle, knee, config):
    """Distance from the ball to an estimated foot, not just the ankle point.

    COCO ankles sit at the heel/ankle joint; an extended foot reaches further. Without a
    toe landmark the toe direction is unknown, so the foot is a horizontal segment on both
    sides of the ankle, sized from shin length. It only applies when the ball is below the
    knee and not clearly below the ankle, so a thigh-height ball cannot match a foot.
    """
    if not knee:
        return None
    if point[1] < knee[1] or point[1] > ankle[1] + diameter * 0.5:
        return None
    reach = config.foot_length_shin_ratio * float(np.linalg.norm(np.subtract(ankle, knee)))
    return distance_to_segment(point, [ankle[0] - reach, ankle[1]], [ankle[0] + reach, ankle[1]])


def detected_foot_distance(point, pose, side):
    """Distance to the detected foot outline (heel, big toe, small toe), or None if absent."""
    heel, big, small = (pose.get(f"{side}_{name}") for name in ("heel", "big_toe", "small_toe"))
    edges = [(a, b) for a, b in ((heel, big), (heel, small), (big, small)) if a and b]
    return min(distance_to_segment(point, a, b) for a, b in edges) if edges else None


def leg_distances(sample, config):
    """Every available (distance, body part) option for one observed frame."""
    point, diameter, pose = sample["center"], sample["diameter"], sample["pose"]
    options = []
    for side in ("left", "right"):
        ankle, knee, hip = (pose.get(side + "_" + joint) for joint in ("ankle", "knee", "hip"))
        detected = detected_foot_distance(point, pose, side)
        if detected is not None:
            options.append((detected / diameter, side + "_foot"))
        if ankle:
            options.append((float(np.linalg.norm(np.subtract(point, ankle))) / diameter, side + "_foot"))
            # The ankle-based estimate is only a fallback when heel/toe points are missing.
            foot = foot_distance(point, diameter, ankle, knee, config) if detected is None else None
            if foot is not None:
                options.append((foot / diameter, side + "_foot"))
        if knee:
            options.append((float(np.linalg.norm(np.subtract(point, knee))) / diameter, side + "_knee"))
        if knee and hip:
            options.append((distance_to_segment(point, knee, hip) / diameter, side + "_thigh"))
    return options


def classify(sample, floor, config, neighbors=()):
    """Floor check on the contact frame, then leg support over contact ±0.075 seconds of observed frames.

    Each neighbor is compared with its own ball position, because single-frame landmarks
    jitter or vanish on a fast kicking leg. Wrists are deliberately ignored: a nearby
    projected arm does not establish or block a touch in juggling.
    """
    point, diameter = sample["center"], sample["diameter"]
    if floor is None:
        return "review", "floor_unknown", None
    if point[1] + diameter / 2 >= floor - diameter * 0.12:
        return "review", "possible_floor_contact", None
    options = [o for s in (sample, *neighbors) for o in leg_distances(s, config)]
    if not options:
        return "review", "missing_leg_landmarks", None
    nearest = min(options)
    if nearest[0] > config.contact_diameters:
        return "review", "contact_not_supported", None
    # In a front view a ball on a raised foot also overlaps the knee in 2D, so a supporting
    # foot wins the label. A genuine knee/thigh touch leaves the foot hanging well below.
    feet = [o for o in options if o[1].endswith("_foot") and o[0] <= config.contact_diameters]
    return "counted", "observed_reversal_near_leg", (min(feet) if feet else nearest)[1]


def top_clipped(sample, config):
    return sample["box"][1] <= max(2.0, config.edge_margin_diameters * sample["diameter"])


def top_exit_after(samples, position, after, config):
    """True when the only outgoing observation is cut off by the top edge and the ball then
    leaves view (no further observation). Predictions after the exit are not evidence."""
    if len(after) != 1 or not after[0].get("box") or not top_clipped(after[0], config):
        return False
    following = position[after[0]["frame"]] + 1
    return following >= len(samples) or samples[following]["status"] != "observed"


def find_stops(samples, config):
    """Intervals where the observed ball stays nearly still, e.g. a catch or a ball at rest.

    Purely informational: stops never add or remove counted touches.
    """
    stops, run = [], []

    def close(run):
        if run and run[-1]["time"] - run[0]["time"] >= config.stop_seconds:
            stops.append({"start": run[0]["time"], "end": run[-1]["time"],
                          "start_frame": run[0]["frame"], "end_frame": run[-1]["frame"],
                          "reason": "ball_stationary"})

    for s in samples:
        if s["status"] != "observed":
            continue
        if run and (s["segment"] != run[-1]["segment"] or s["time"] - run[-1]["time"] > config.stop_gap_seconds
                    or np.linalg.norm(np.subtract(s["center"], run[0]["center"]))
                    > config.stop_radius_diameters * run[0]["diameter"]):
            close(run)
            # Restart from the latest still-compatible anchor so slow drifts are not merged.
            run = [s]
        else:
            run.append(s)
    close(run)
    return stops


def contact_candidates(samples, config, floor, *, target_frame=None):
    position = {s["frame"]: i for i, s in enumerate(samples)}
    observed = [s for s in samples if s["status"] == "observed"]
    candidates = []
    for i, sample in enumerate(observed):
        # In a live stream only one sample's outgoing window just closed.
        if target_frame is not None and sample["frame"] != target_frame:
            continue
        t, y, diameter = sample["time"], sample["center"][1], sample["diameter"]
        before = [s for s in observed[max(0, i - 8):i] if t - s["time"] <= config.velocity_window_seconds + 1e-6
                  and s["segment"] == sample["segment"]]
        after = [s for s in observed[i + 1:i + 9] if s["time"] - t <= config.velocity_window_seconds + 1e-6
                 and s["segment"] == sample["segment"]]
        top_exit = top_exit_after(samples, position, after, config)
        # At 15–20 fps, only one incoming frame may fit the 140 ms
        # window. Require a substantial descent and reversal, direct leg
        # support and two outgoing observations. Keep gap and floor vetoes.
        sparse = len(before) == 1
        if sparse and config.live_vision and len(after) >= 2:
            if not (0.05 <= t - before[0]["time"] <= 0.075
                    and y - before[0]["center"][1] >= 0.2 * diameter
                    and y - after[1]["center"][1] >= 0.2 * diameter
                    and classify(sample, floor, config)[0] == "counted"):
                continue
        elif len(before) < 2 or (len(after) < 2 and not top_exit):
            continue
        # A local bottom of the arc, not the upper flight apex.
        if any(s["center"][1] > y for s in before[-2:] + after[:2]):
            continue
        incoming = np.polyfit([s["time"] - t for s in before] + [0.],
                              [s["center"][1] for s in before] + [y], 1)[0] / diameter
        if top_exit:
            # A top-clipped box shrinks from above, dragging its center down; its bottom edge
            # still follows the ball, so measure the outgoing motion from bottom edges.
            outgoing = (after[0]["box"][3] - sample["box"][3]) / (after[0]["time"] - t) / diameter
        else:
            outgoing = np.polyfit([0.] + [s["time"] - t for s in after],
                                  [y] + [s["center"][1] for s in after], 1)[0] / diameter
        if incoming < config.min_velocity_diameters or outgoing > -config.min_velocity_diameters:
            continue
        neighbors = [s for s in (before[-1:] + after[:1]) if abs(s["time"] - t) <= 0.075 + 1e-6]
        status, reason, body_part = classify(sample, floor, config, neighbors)
        evidence = before + [sample] + after
        # A gap surrounding contact means that the reversal is only approximately located.
        if max(b["time"] - a["time"] for a, b in zip(evidence, evidence[1:])) > 0.075:
            status, reason = "review", "gap_near_contact"
        event = {"id": f"event-{sample['frame']}", "frame": sample["frame"], "time": t,
                 "status": status, "reason": reason, "body_part": body_part,
                 "evidence_sources": sorted({s.get("source", "detector") for s in evidence}),
                 "incoming_diameters_per_second": float(incoming),
                 "outgoing_diameters_per_second": float(outgoing)}
        if sparse:
            event["evidence"] = ["sparse_incoming"]
        if top_exit:
            event["evidence"] = ["top_exit"]
        candidates.append(event)
    # Debug view for audio rules: the underlying leg evidence behind a gap flag.
    for event in candidates:
        if event["reason"] == "gap_near_contact":
            i = position[event["frame"]]
            near = [samples[j] for j in (i - 1, i + 1) if 0 <= j < len(samples) and samples[j]["status"] == "observed"]
            event["leg_supported"] = classify(samples[i], floor, config, near)[0] == "counted"
    return candidates

def count_touches(samples, config):
    """Offline adapter to the same causal counter used by the webcam.

    End-of-file closes the outgoing window using actual observations only. Audio enrichment remains an independent offline pass.
    """
    from .streaming import StreamingCounter
    counter = StreamingCounter(config)
    for sample in samples:
        counter.update(sample)
    counter.finish()
    result = counter.result()
    first = next((e["time"] for e in result["events"] if e["status"] == "counted"), None)
    result["stops"] = [s for s in find_stops(samples, config) if first is not None and s["end"] > first]
    return result


def add_audio_evidence(result, samples, heard, config):
    """Combine video candidates with audio onsets [(time, strength)]. Returns a new result.

    Thumps cannot tell a foot from the floor, so audio never overrides a floor flag. It can:
      1. confirm a `gap_near_contact` candidate whose leg evidence was otherwise fine, and
      2. add a "heard, not seen" touch when the ball is out of view, but only if the thump is
         strong, fits the clip's own juggling rhythm, is not at a visibly floor-level ball,
         and the ball comes back into view afterwards (the run continues), or
         two recent observed top-edge anchors support a terminal exit.
    Heard touches are kept apart from seen ones via `seen_count` / `heard_count`.
    """
    events = [dict(e) for e in result["events"]]
    floor = result["floor_y"]
    counted = [e for e in events if e["status"] == "counted"]
    # Sound arrives a little after the video reversal frame; measure that lag on this clip.
    lags = [t - e["time"] for e in counted for t, _ in heard if abs(t - e["time"]) <= config.audio_match_seconds]
    lag = float(np.median(lags)) if len(lags) >= 3 else 0.0
    shifted = [(t - lag, s) for t, s in heard]

    def matched(time):
        return [s for t, s in shifted if abs(t - time) <= config.audio_match_seconds]

    for e in events:
        if e["status"] == "review" and e["reason"] == "gap_near_contact" and e.get("leg_supported") and matched(e["time"]):
            e.update(status="counted", reason="gap_confirmed_by_sound",
                     evidence_sources=sorted(set(e["evidence_sources"]) | {"audio"}))
    intervals = np.diff(sorted(e["time"] for e in events if e["status"] == "counted"))
    beat = float(np.median(intervals)) if len(intervals) >= 3 else None
    observed = [s for s in samples if s["status"] == "observed"]
    heard_events = []

    def terminal_top_exit(time):
        if not samples or time > samples[-1]["time"] - config.audio_tail_min_remaining_seconds:
            return False  # Not enough recording remains to inspect the aftermath.
        if any(s["time"] > time for s in observed):
            return False  # This is not the final tracking gap.
        before = [s for s in observed if s["time"] <= time]
        if not before or time - before[-1]["time"] > config.audio_tail_horizon_seconds:
            return False
        anchor = before[-1]
        recent = [s for s in before if anchor["time"] - config.audio_tail_anchor_window_seconds <= s["time"]
                  and s["segment"] == anchor["segment"] and top_clipped(s, config)]
        return len(recent) >= 2

    if beat:
        for t, strength in shifted:
            if strength < config.audio_min_strength or any(abs(t - e["time"]) <= config.audio_match_seconds
                                                           for e in events):
                continue
            touches = sorted([e["time"] for e in events if e["status"] == "counted"] + [e["time"] for e in heard_events])
            before = [x for x in touches if x < t]
            after = [x for x in touches if x > t]
            if not before or not (config.rhythm_min_beats * beat <= t - before[-1] <= config.rhythm_max_beats * beat):
                continue
            if after and after[0] - t < config.rhythm_min_beats * beat:
                continue
            near = [s for s in observed if abs(s["time"] - t) <= config.audio_match_seconds]
            if floor is not None and any(s["box"][3] >= floor - s["diameter"] * 0.12 for s in near):
                continue  # a thump while the ball is visibly at the floor is a bounce
            returned = any(t < s["time"] <= t + config.audio_return_seconds for s in observed)
            terminal = not returned and terminal_top_exit(t)
            if not returned and not terminal:
                continue
            frame = min(samples, key=lambda s: abs(s["time"] - t))
            heard_events.append({"id": f"heard-{frame['frame']}", "frame": frame["frame"], "time": t,
                                 "status": "counted", "reason": "heard_ball_out_of_view", "body_part": None,
                                 "evidence_sources": ["audio", "terminal_top_exit"] if terminal else ["audio"],
                                 "terminal_top_exit": terminal, "audio_strength": strength})
    events = sorted(events + heard_events, key=lambda e: e["time"])
    total = sum(e["status"] == "counted" for e in events)
    # A sound-confirmed gap flag was still seen; only out-of-view touches are "heard".
    heard_count = sum(e["reason"] == "heard_ball_out_of_view" for e in events)
    return {**result, "events": events, "estimated_count": total, "seen_count": total - heard_count,
            "heard_count": heard_count,
            "audio": {"onsets": [{"time": t, "strength": s} for t, s in heard], "lag_seconds": lag}}
