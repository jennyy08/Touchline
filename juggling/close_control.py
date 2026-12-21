"""Visible left/right transitions for a close-control drill.

This deliberately does not infer depth, count foot touches, or bridge tracking
gaps. A transition requires observed ball positions on both sides of the user-
selected marker midpoint, with a short stable stay on the destination side.
"""
from dataclasses import asdict, dataclass
from .dribbling import DrillSetup


@dataclass(frozen=True)
class CloseControlConfig:
    max_observation_gap_seconds: float = 0.15
    side_band_fraction: float = 0.08
    side_band_ball_diameters: float = 0.65
    minimum_side_dwell_seconds: float = 0.15
    minimum_side_observations: int = 3


def analyze_close_control(samples, width: int, setup: DrillSetup, config=None):
    if setup.markers is None:
        raise ValueError("Select both markers before close-control analysis.")
    c = config or CloseControlConfig()
    left, right = (m * width for m in setup.markers)
    midpoint = (left + right) / 2
    marker_width = right - left
    events = []
    stable_side = None
    last_stable_time = None
    pending_side = None
    pending_first = None
    pending_count = 0
    previous = None
    observed = 0

    for sample in samples:
        if sample["status"] != "observed" or sample.get("center") is None:
            continue
        observed += 1
        if previous is not None and (
            sample["segment"] != previous["segment"]
            or sample["time"] - previous["time"] > c.max_observation_gap_seconds
        ):
            stable_side = last_stable_time = pending_side = pending_first = None
            pending_count = 0
        previous = sample
        diameter = sample.get("diameter") or 0
        band = max(marker_width * c.side_band_fraction,
                   diameter * c.side_band_ball_diameters)
        x = sample["center"][0]
        side = "left" if x < midpoint - band else "right" if x > midpoint + band else None
        if side is None:
            pending_side = pending_first = None
            pending_count = 0
            continue
        if side == stable_side:
            last_stable_time = sample["time"]
            pending_side = pending_first = None
            pending_count = 0
            continue
        if side != pending_side:
            pending_side = side
            pending_first = sample
            pending_count = 1
        else:
            pending_count += 1
        if (pending_count < c.minimum_side_observations
                or sample["time"] - pending_first["time"] < c.minimum_side_dwell_seconds):
            continue
        if stable_side is not None:
            events.append({
                "id": f"side-change-{len(events) + 1}",
                "from_side": stable_side,
                "to_side": side,
                "start": last_stable_time,
                "end": pending_first["time"],
                "confirmed_at": sample["time"],
                "time": pending_first["time"],
                "frame": pending_first["frame"],
                "evidence": "observed_ball_positions",
            })
        stable_side = side
        last_stable_time = sample["time"]
        pending_side = pending_first = None
        pending_count = 0

    return {
        "analysis_revision": "visible-side-changes-v1",
        "setup": setup.model_dump(),
        "config": asdict(c),
        "side_changes": events,
        "observed_frames": observed,
        "notes": [
            "Side changes mean the observed ball crossed the selected markers' midpoint and stayed on the other side briefly. They do not prove either marker was reached, nor count foot touches or forward/back repetitions.",
            "The exact crossing time is not measured. Each replay interval runs from the last stable observation on one side to the first stable observation on the other.",
            "Tracking gaps split evidence. Hidden movement and changes near the camera can be missed; changes in apparent ball size do not establish depth or control quality.",
        ],
    }
