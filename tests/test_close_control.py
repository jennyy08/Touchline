from juggling.close_control import analyze_close_control
from juggling.dribbling import DrillSetup


SETUP = DrillSetup(markers=(0.2, 0.8), require_markers=True)


def observed(time, x, frame, segment=0):
    return {"time": time, "frame": frame, "status": "observed",
            "center": [x, 80], "diameter": 20, "segment": segment}


def test_sustained_opposite_side_counts_once_not_center_jitter():
    samples = [
        observed(0, 25, 0), observed(.08, 28, 1), observed(.16, 27, 2),
        observed(.24, 49, 3), observed(.32, 51, 4),
        observed(.40, 75, 5), observed(.48, 78, 6), observed(.56, 76, 7),
        observed(.64, 77, 8),
    ]
    result = analyze_close_control(samples, 100, SETUP)
    assert len(result["side_changes"]) == 1
    event = result["side_changes"][0]
    assert event["from_side"] == "left" and event["to_side"] == "right"
    assert event["start"] == .16 and event["end"] == .40


def test_tracking_gap_and_reacquisition_do_not_invent_a_change():
    samples = [
        observed(0, 25, 0), observed(.08, 27, 1), observed(.16, 26, 2),
        {"time": .30, "frame": 3, "status": "lost"},
        observed(.75, 76, 4, 1), observed(.83, 76, 5, 1),
        observed(.91, 77, 6, 1),
    ]
    assert analyze_close_control(samples, 100, SETUP)["side_changes"] == []


def test_pace_uses_equal_marker_distance_and_observed_frames_only():
    samples = [observed(i * .1, x, i) for i, x in
               enumerate((20, 25, 30, 40, 50, 60, 70, 75, 80))]
    pace = analyze_close_control(samples, 100, SETUP)["pace"]
    assert len(pace["crossings"]) == 1
    assert pace["crossings"][0]["direction"] == "right"
    assert abs(pace["crossings"][0]["duration_seconds"] - .44) < .001


def test_pace_does_not_bridge_a_tracking_gap():
    samples = [observed(0, 20, 0), observed(.1, 40, 1),
               {"time": .2, "frame": 2, "status": "predicted"},
               observed(.5, 80, 3, 1), observed(.6, 90, 4, 1)]
    pace = analyze_close_control(samples, 100, SETUP)["pace"]
    assert pace["crossings"] == []
    assert pace["median_seconds"] is None


def test_pace_flags_a_short_predicted_interval():
    samples = [observed(i * .05, 20 + 60 * i / 16, i) for i in range(17)]
    samples[8].update(status="predicted")
    crossing = analyze_close_control(samples, 100, SETUP)["pace"]["crossings"][0]
    assert crossing["unobserved_frames"] == 1
    assert crossing["evidence"] == "observed_endpoints_with_brief_gaps"


def test_short_opposite_visit_does_not_count_and_irregular_times_do():
    samples = [
        observed(0, 25, 0), observed(.04, 25, 1), observed(.16, 25, 2),
        observed(.20, 75, 3), observed(.24, 75, 4),
        observed(.28, 25, 5),
        observed(.34, 75, 6), observed(.42, 75, 7),
        observed(.50, 75, 8),
    ]
    result = analyze_close_control(samples, 100, SETUP)
    assert len(result["side_changes"]) == 1
    assert result["side_changes"][0]["time"] == .34


def test_requires_markers():
    try:
        analyze_close_control([], 100, DrillSetup())
    except ValueError as exc:
        assert "markers" in str(exc)
    else:
        raise AssertionError("Markers must be selected")


def test_pipeline_rejects_close_control_without_setup_before_loading_models(tmp_path):
    from juggling.pipeline import analyze
    try:
        analyze(tmp_path / "missing.mov", tmp_path / "output", tmp_path / "models",
                drill="close_control")
    except ValueError as exc:
        assert "markers" in str(exc)
    else:
        raise AssertionError("Pipeline must require close-control setup")
