"""Reviewable ground-ball/foot proximity episodes, not verified touch counts.

Only fresh, observed ball positions and same-frame detected heel/toe points
can start an episode. A nearby foot is a useful replay cue, but 2-D overlap
cannot establish that a physical touch occurred.
"""
from dataclasses import asdict, dataclass

from .counting import detected_foot_distance


@dataclass(frozen=True)
class ContactConfig:
    pose_every_n_frames: int = 3
    near_ball_diameters: float = 0.7
    episode_gap_seconds: float = 0.3
    distinct_side_margin_diameters: float = 0.2
    minimum_side_observations: int = 2
    minimum_ambiguous_observations: int = 2


def contact_candidates(samples, config=None):
    """Return one replay cue per continuous near-ball foot episode."""
    c = config or ContactConfig()
    observations = []
    for sample in samples:
        if sample.get("status") != "observed" or not sample.get("center") or not sample.get("diameter"):
            continue
        pose = sample.get("pose") or {}
        distances = {}
        for side in ("left", "right"):
            distance = detected_foot_distance(sample["center"], pose, side)
            if distance is not None:
                distances[side] = distance / sample["diameter"]
        near = {side: distance for side, distance in distances.items()
                if distance <= c.near_ball_diameters}
        if not near:
            continue
        ranked = sorted(near, key=near.get)
        side = ranked[0] if len(ranked) == 1 or (
            near[ranked[1]] - near[ranked[0]] >= c.distinct_side_margin_diameters
        ) else "unclear"
        observations.append((sample, side, near))

    # Keep clear-foot runs separate. An unclear frame inside a run marks local
    # uncertainty; it does not erase the whole run's useful nearby-foot cue.
    clear = [item for item in observations if item[1] != "unclear"]
    ambiguous = [item for item in observations if item[1] == "unclear"]
    episodes = []
    current = []
    for observation in clear:
        sample, side, _ = observation
        if current:
            last, last_side, _ = current[-1]
            if (sample.get("segment") != last.get("segment") or
                    sample["time"] - last["time"] > c.episode_gap_seconds or
                    side != last_side):
                episodes.append(current)
                current = []
        current.append(observation)
    if current:
        episodes.append(current)

    clear_episodes = episodes[:]
    # A sustained unclear run between clear episodes is still a replayable
    # interval. Single unclear samples near a clear run are usually pose jitter.
    def near_clear(item):
        return any(nearby[0].get("segment") == item[0].get("segment") and
                   abs(nearby[0]["time"] - item[0]["time"]) <= c.episode_gap_seconds
                   for nearby in clear)

    uncovered = [item for item in ambiguous if not any(
        episode[0][0].get("segment") == item[0].get("segment") and
        episode[0][0]["time"] <= item[0]["time"] <= episode[-1][0]["time"]
        for episode in clear_episodes)]
    current = []
    for observation in uncovered:
        sample = observation[0]
        if current and (sample.get("segment") != current[-1][0].get("segment") or
                        sample["time"] - current[-1][0]["time"] > c.episode_gap_seconds):
            if len(current) >= c.minimum_ambiguous_observations or not near_clear(current[0]):
                episodes.append(current)
            current = []
        current.append(observation)
    if current:
        if len(current) >= c.minimum_ambiguous_observations or not near_clear(current[0]):
            episodes.append(current)

    unclear_episodes = [episode for episode in episodes if episode[0][1] == "unclear"]
    episodes = [episode for episode in episodes if not (
        episode[0][1] != "unclear" and len(episode) < c.minimum_side_observations and
        any(unclear[0][0].get("segment") == episode[0][0].get("segment") and
            unclear[0][0]["time"] <= episode[0][0]["time"] <= unclear[-1][0]["time"]
            for unclear in unclear_episodes))]

    candidates = []
    for episode in episodes:
        side = episode[0][1]
        best_sample, _, best_distances = min(episode, key=lambda item: min(item[2].values()))
        label = side if side != "unclear" and len(episode) >= c.minimum_side_observations else "unclear"
        candidates.append({
            "id": f"foot-candidate-{len(candidates) + 1}",
            "time": best_sample["time"], "frame": best_sample["frame"],
            "start": episode[0][0]["time"], "end": episode[-1][0]["time"],
            "foot": label, "observed_frames": len(episode),
            "distance_diameters": round(min(best_distances.values()), 3),
            "reason": "near_ball_foot_landmarks" if label != "unclear" else "foot_assignment_unclear",
            "ambiguous_times": [round(item[0]["time"], 3) for item in ambiguous
                                if item[0].get("segment") == episode[0][0].get("segment") and
                                episode[0][0]["time"] <= item[0]["time"] <= episode[-1][0]["time"]],
            "both_feet_near_times": [round(item[0]["time"], 3) for item in observations
                                     if len(item[2]) == 2 and
                                     item[0].get("segment") == episode[0][0].get("segment") and
                                     episode[0][0]["time"] <= item[0]["time"] <= episode[-1][0]["time"]],
        })
    candidates.sort(key=lambda item: item["time"])
    for index, candidate in enumerate(candidates, 1):
        candidate["id"] = f"foot-candidate-{index}"
    return {"candidates": candidates, "config": asdict(c),
            "basis": "Same-frame observed ball and foot landmarks are close in the image. These are review cues, not verified touches or a touch count."}
