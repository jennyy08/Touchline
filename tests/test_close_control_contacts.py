from juggling.close_control_contacts import contact_candidates


def sample(time, frame, x=50, side="left", status="observed", segment=0):
    foot_x = x
    return {"time": time, "frame": frame, "status": status, "segment": segment,
            "center": [x, 100], "diameter": 20,
            "pose": {f"{side}_heel": [foot_x - 10, 105],
                     f"{side}_big_toe": [foot_x + 10, 105]}}


def test_two_observed_proximity_frames_yield_one_review_candidate():
    result = contact_candidates([sample(0, 0), sample(.1, 3), sample(.2, 6)])
    assert len(result["candidates"]) == 1
    assert result["candidates"][0]["foot"] == "left"
    assert result["candidates"][0]["observed_frames"] == 3


def test_one_frame_and_both_feet_near_are_unclear():
    both = sample(.5, 15)
    both["pose"].update(right_heel=[40, 105], right_big_toe=[60, 105])
    candidates = contact_candidates([sample(0, 0), both])["candidates"]
    assert [item["foot"] for item in candidates] == ["unclear", "unclear"]


def test_predicted_ball_and_long_gap_do_not_join_contact_evidence():
    frames = [sample(0, 0), sample(.1, 3, status="predicted"),
              sample(.35, 10), sample(.45, 13, segment=1)]
    candidates = contact_candidates(frames)["candidates"]
    assert len(candidates) == 3
    assert all(item["foot"] == "unclear" for item in candidates)


def test_foot_assignment_changes_split_episodes():
    frames = [sample(0, 0), sample(.1, 3), sample(.2, 6, side="right"),
              sample(.3, 9, side="right")]
    candidates = contact_candidates(frames)["candidates"]
    assert [item["foot"] for item in candidates] == ["left", "right"]


def test_sustained_ambiguous_gap_between_clear_episodes_is_reviewable():
    frames = [sample(0, 0), sample(.1, 3),
              sample(.2, 6), sample(.3, 9), sample(.4, 12),
              sample(.5, 15), sample(.6, 18)]
    for item in frames[2:5]:
        item["pose"].update(right_heel=[40, 105], right_big_toe=[60, 105])
    candidates = contact_candidates(frames)["candidates"]
    assert [(cue["start"], cue["end"], cue["foot"]) for cue in candidates] == [
        (0, .1, "left"), (.2, .4, "unclear"), (.5, .6, "left")]


def test_both_feet_near_inside_long_interval_is_flagged_locally():
    frames = [sample(0, 0), sample(.1, 3), sample(.2, 6)]
    frames[1]["pose"].update(right_heel=[42, 105], right_big_toe=[62, 105])
    candidate = contact_candidates(frames)["candidates"][0]
    assert candidate["foot"] == "left"
    assert candidate["both_feet_near_times"] == [.1]
    assert candidate["ambiguous_times"] == [.1]


def test_ambiguous_prediction_cannot_create_replay_cue():
    frame = sample(.1, 3, status="predicted")
    frame["pose"].update(right_heel=[40, 105], right_big_toe=[60, 105])
    assert contact_candidates([frame])["candidates"] == []


def test_one_clear_sample_inside_unclear_run_does_not_duplicate_cue():
    frames = [sample(.1, 3), sample(.2, 6), sample(.3, 9), sample(.4, 12)]
    for item in (frames[0], frames[1], frames[3]):
        item["pose"].update(right_heel=[40, 105], right_big_toe=[60, 105])
    candidates = contact_candidates(frames)["candidates"]
    assert len(candidates) == 1
    assert candidates[0]["foot"] == "unclear"
    assert (candidates[0]["start"], candidates[0]["end"]) == (.1, .4)
