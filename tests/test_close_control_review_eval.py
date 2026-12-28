import pytest

from juggling.close_control_review_eval import compare_review_to_cues


def fixture():
    result = {"video": {"sha256": "abc"},
              "samples": [{"time": .5, "status": "predicted"},
                          {"time": 1.5, "status": "observed"}],
              "close_control": {"foot_contacts": {"candidates": [
                  {"id": "one", "start": 1.0, "end": 2.0, "foot": "left"},
                  {"id": "two", "start": 3.0, "end": 3.2, "foot": "unclear"}]}}}
    review = {"video_sha256": "abc", "markers": [
        {"time": .5, "label": "right_foot"},
        {"time": 1.2, "label": "right_foot"},
        {"time": 1.8, "label": "left_foot"},
        {"time": 2.8, "label": "control_break"}]}
    return result, review


def test_interval_coverage_keeps_missing_and_foot_conflict_separate():
    result, review = fixture()
    comparison = compare_review_to_cues(result, review)
    assert comparison["reviewed_contacts"] == 3
    assert comparison["markers_inside_interval"] == 2
    assert comparison["markers_inside_interval_strict"] == 2
    assert comparison["markers_near_interval_edge_only"] == []
    assert comparison["uncovered_markers"] == [
        {"time": .5, "foot": "right_foot", "nearest_track_status": "predicted"}]
    assert comparison["side_disagreements"] == [
        {"time": 1.2, "foot": "right_foot", "cue_ids": ["one"]}]
    assert comparison["multi_marker_cue_ids"] == ["one"]
    assert comparison["no_marker_cue_ids"] == ["two"]


def test_rejects_review_of_different_video():
    result, review = fixture()
    review["video_sha256"] = "other"
    with pytest.raises(ValueError, match="different video"):
        compare_review_to_cues(result, review)


def test_reports_marker_covered_only_by_edge_tolerance():
    result, review = fixture()
    review["markers"] = [{"time": .95, "label": "left_foot"}]
    comparison = compare_review_to_cues(result, review)
    assert comparison["markers_inside_interval"] == 1
    assert comparison["markers_inside_interval_strict"] == 0
    assert comparison["markers_near_interval_edge_only"] == [
        {"time": .95, "foot": "left_foot"}]
