"""Compare player touch markers with broad close-control replay cues.

This measures interval coverage, never event precision or recall: one cue can
contain several touches, and an unmarked cue is not necessarily a false touch.
"""


def compare_review_to_cues(result, review, tolerance_seconds=0.1):
    if result["video"]["sha256"] != review["video_sha256"]:
        raise ValueError("Review JSON belongs to a different video.")
    if tolerance_seconds < 0:
        raise ValueError("Tolerance must be nonnegative.")
    cues = result["close_control"]["foot_contacts"]["candidates"]
    samples = result["samples"]
    markers = sorted((marker for marker in review["markers"]
                      if marker["label"] in {"left_foot", "right_foot", "unclear_foot"}),
                     key=lambda marker: marker["time"])

    def matched_cues(marker):
        return [cue for cue in cues if cue["start"] - tolerance_seconds <= marker["time"]
                <= cue["end"] + tolerance_seconds]

    uncovered = []
    side_disagreements = []
    strict_coverage = 0
    edge_only = []
    for marker in markers:
        matches = matched_cues(marker)
        if any(cue["start"] <= marker["time"] <= cue["end"] for cue in cues):
            strict_coverage += 1
        elif matches:
            edge_only.append({"time": marker["time"], "foot": marker["label"]})
        if not matches:
            nearest = min(samples, key=lambda sample: abs(sample["time"] - marker["time"])) if samples else None
            uncovered.append({"time": marker["time"], "foot": marker["label"],
                              "nearest_track_status": nearest["status"] if nearest else "unknown"})
        elif marker["label"] != "unclear_foot" and all(
                cue["foot"] != "unclear" and cue["foot"] != marker["label"].split("_")[0]
                for cue in matches):
            side_disagreements.append({"time": marker["time"], "foot": marker["label"],
                                       "cue_ids": [cue["id"] for cue in matches]})

    multi_marker_cues = [cue["id"] for cue in cues if sum(
        cue["start"] - tolerance_seconds <= marker["time"] <= cue["end"] + tolerance_seconds
        for marker in markers) > 1]
    no_marker_cues = [cue["id"] for cue in cues if not any(
        cue["start"] - tolerance_seconds <= marker["time"] <= cue["end"] + tolerance_seconds
        for marker in markers)]
    return {
        "tolerance_seconds": tolerance_seconds,
        "reviewed_contacts": len(markers),
        "review_last_contact_seconds": markers[-1]["time"] if markers else None,
        "cue_intervals": len(cues),
        "markers_inside_interval_strict": strict_coverage,
        "markers_inside_interval": len(markers) - len(uncovered),
        "markers_near_interval_edge_only": edge_only,
        "uncovered_markers": uncovered,
        "side_disagreements": side_disagreements,
        "multi_marker_cue_ids": multi_marker_cues,
        "no_marker_cue_ids": no_marker_cues,
        "basis": "Interval coverage of player markers, not event precision/recall or a verified touch count. "
                 "A cue can contain multiple touches; an unmarked cue is not necessarily a false event.",
    }
