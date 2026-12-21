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
