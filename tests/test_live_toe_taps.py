from juggling.live_toe_taps import LiveTapCounter


def frame(t, left=0, right=0, status='observed', segment=0):
    pose = {side+'_ankle': [100, 100+40*y] for side, y in
            [('left', left), ('right', right)] if y is not None}
    return dict(time=t, status=status, center=[100,100], diameter=40, segment=segment, pose=pose)


def test_opening_hold_alternation_and_release():
    counter = LiveTapCounter()
    for t, left, right in [(0,-.8,0), (.1,-.8,0), (.2,0,0), (.3,-.8,0),
                           (.4,-.8,0), (.5,-.8,0), (.6,0,-.8), (.7,0,-.8)]:
        counter.update(frame(t, left, right))
    assert [e['reason'] for e in counter.events] == ['left_ankle_approach', 'right_ankle_approach']
    assert counter.finish() == []
    assert counter.result()['estimated_count'] == 2


def test_gaps_and_predictions_cannot_confirm_an_entry():
    for gap in [frame(.15, None), frame(.15, -.8, status='predicted'),
                frame(.15, -.8, segment=1), frame(.4, -.8)]:
        counter = LiveTapCounter()
        for sample in [frame(0), frame(.1,-.8), gap, frame(.45,-.8)]:
            assert not counter.update(sample)


def test_duplicate_landmarks_hold_and_single_frame_noise():
    counter = LiveTapCounter()
    for sample in [frame(0), frame(.05,-.8), frame(.1), frame(.2,-.8,-.8),
                   frame(.25,-.8,-.8), frame(.4,-.8,-.8), frame(.5,-.8,-.8)]:
        counter.update(sample)
    assert len(counter.events) == 1
    assert not LiveTapCounter().events


def test_new_segment_or_long_gap_requires_fresh_departure():
    for sample in [frame(.1, -.8, segment=1), frame(.4, -.8)]:
        counter = LiveTapCounter()
        counter.update(frame(0))
        counter.update(sample)
        assert not counter.update(dict(sample, time=sample['time']+.05))
