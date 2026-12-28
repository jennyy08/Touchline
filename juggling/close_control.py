"""Visible left/right transitions for a close-control drill.

This deliberately does not infer depth, count foot touches, or bridge tracking
gaps. A transition requires observed ball positions on both sides of the user-
selected marker midpoint, with a short stable stay on the destination side.
"""
from dataclasses import asdict, dataclass
from statistics import median
from .dribbling import DrillSetup


@dataclass(frozen=True)
class CloseControlConfig:
    max_observation_gap_seconds: float = 0.15
    side_band_fraction: float = 0.08
    side_band_ball_diameters: float = 0.65
    minimum_side_dwell_seconds: float = 0.15
    minimum_side_observations: int = 3
    pace_inset_fraction: float = 0.15
    minimum_pace_seconds: float = 0.25


def measure_pace(samples, width, markers, config):
    """Time the same inner-marker distance using observed ball positions only.

    These are image-plane traversal times, not physical speed or a technique grade.
    Short predicted intervals are flagged; a track break cancels a traversal.
    """
    left, right = (value * width for value in markers)
    inset = (right - left) * config.pace_inset_fraction
    left += inset
    right -= inset
    crossings = []
    previous = None
    pending = None
    for sample in samples:
        if sample["status"] != "observed" or sample.get("center") is None:
            continue
        if previous is None or sample["segment"] != previous["segment"] or (
            sample["time"] - previous["time"] > config.max_observation_gap_seconds
        ):
            pending = None
            previous = sample
            continue
        ax, bx = previous["center"][0], sample["center"][0]
        if ax == bx:
            previous = sample
            continue
        direction = "right" if bx > ax else "left"
        departure, arrival = (left, right) if bx > ax else (right, left)

        def crossing_time(boundary):
            crossed = ax < boundary <= bx if bx > ax else bx <= boundary < ax
            if not crossed:
                return None
            return previous["time"] + (sample["time"] - previous["time"]) * (boundary - ax) / (bx - ax)

        departure_time = crossing_time(departure)
        if departure_time is not None:
            pending = (direction, departure_time)
        arrival_time = crossing_time(arrival)
        if arrival_time is not None and pending and pending[0] == direction:
            duration = arrival_time - pending[1]
            if duration >= config.minimum_pace_seconds:
                missing = sum(p["status"] != "observed" for p in samples
                              if pending[1] <= p["time"] <= arrival_time)
                crossings.append({"id": f"pace-{len(crossings) + 1}", "direction": direction,
                                  "start": pending[1], "end": arrival_time,
                                  "duration_seconds": duration, "unobserved_frames": missing,
                                  "evidence": "observed_endpoints_with_brief_gaps" if missing else "continuous_observations"})
            pending = None
        previous = sample
    return {"crossings": crossings,
            "median_seconds": median(c["duration_seconds"] for c in crossings) if crossings else None,
            "basis": "Time for the observed ball to cross the inner 70% of marker spacing. Brief predicted intervals are flagged; longer gaps cancel a traverse. This is not metres per second."}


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
        "pace": measure_pace(samples, width, setup.markers, c),
        "observed_frames": observed,
        "notes": [
            "Side changes mean the observed ball crossed the selected markers' midpoint and stayed on the other side briefly. They do not prove either marker was reached, nor count foot touches or forward/back repetitions.",
            "The exact crossing time is not measured. Each replay interval runs from the last stable observation on one side to the first stable observation on the other.",
            "Tracking gaps split evidence. Hidden movement and changes near the camera can be missed; changes in apparent ball size do not establish depth or control quality.",
        ],
    }
