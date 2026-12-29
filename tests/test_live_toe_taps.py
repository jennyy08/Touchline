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


def test_overlapping_switch_with_shallow_departure():
    counter = LiveTapCounter()
    for sample in [frame(0), frame(.05, -.8), frame(.1, -.8),
                   frame(.3, -.8, -.8), frame(.35, -.8, -.8),
                   frame(.4, -.48, -.8), frame(.55, -.8, 0), frame(.6, -.8, 0)]:
        counter.update(sample)
    assert [event['body_part'] for event in counter.events] == ['left_foot', 'right_foot', 'left_foot']


def test_boundary_jitter_alone_cannot_arm_or_start_a_tap():
    counter = LiveTapCounter()
    for i, y in enumerate([0, -.48, -.48, -.8, -.8, -.48, -.8, -.8, -.48, -.8, -.8]):
        counter.update(frame(i*.08, y))
    assert len(counter.events) == 1
    assert counter.events[0]['time'] == .24


def test_edge_support_requires_an_inside_entry_and_real_ball():
    counter = LiveTapCounter()
    for sample in [frame(0), frame(.1, -.48), frame(.15, -.48), frame(.2, -.8)]:
        assert not counter.update(sample)
    assert len(counter.update(frame(.25, -.48))) == 1
    for gap in [frame(.23, None), frame(.23, -.8, status='predicted'), frame(.23, -.8, segment=1)]:
        counter = LiveTapCounter()
        for sample in [frame(0), frame(.2, -.8), gap, frame(.25, -.48)]:
            assert not counter.update(sample)


def test_camera_stall_preserves_only_a_continuous_observed_approach(monkeypatch):
    from types import SimpleNamespace
    from juggling import live

    detections = [{'box': [80, 80, 120, 120], 'score': .9}]
    ball = SimpleNamespace(detect=lambda image: detections)
    landmarks = {}
    pose = SimpleNamespace(detect_body=lambda image: (landmarks, None))
    monkeypatch.setattr(live, 'BallDetector', lambda *args: ball)
    monkeypatch.setattr(live, 'PoseDetector', lambda *args: pose)

    def run(gap, missing=False):
        analyzer = live.LiveAnalyzer(None, drill='toe_taps')
        image = SimpleNamespace(shape=(200, 200, 3))

        def send(t, y):
            landmarks.update(frame(t, y)['pose'])
            return analyzer.process(image, t)

        send(0, 0)
        send(.05, -.8)
        if missing:
            detections.clear()
            assert not send(.1, -.8)['new_events']
            detections.append({'box': [80, 80, 120, 120], 'score': .9})
        return send(.05 + gap, -.8)['count']

    assert run(.17) == 1
    assert run(.25) == 0
    assert run(.17, missing=True) == 0
    assert live.LiveAnalyzer(None).config.prediction_seconds == live.Config().prediction_seconds


def overlap():
    counter = LiveTapCounter()
    for sample in [frame(0, -.8), frame(.15, -.8), frame(.2, -.8, -.8),
                   frame(.25, -.8, -.8), frame(.3, -.6, -.8)]:
        counter.update(sample)
    assert len(counter.events) == 1
    return counter


def test_short_lift_after_overlap_requires_a_second_observation():
    counter = overlap()
    assert not counter.update(frame(.45, -.9))
    assert counter.update(frame(.5, -.9))[0]['body_part'] == 'left_foot'
    assert not counter.update(frame(.65, -.9))


def test_occlusion_or_missing_departure_cannot_support_a_switch():
    for gap in [frame(.35, None), frame(.35, -.7, None),
                frame(.35, -.7, status='predicted'), frame(.35, -.7, segment=1)]:
        counter = overlap()
        for sample in [gap, frame(.45, -.9), frame(.5, -.9)]:
            assert not counter.update(sample)
    for y, other in [(-.9, -.8), (-.65, 0), (-.9, None)]:
        counter = overlap()
        for t in [.45, .5]:
            assert not counter.update(frame(t, y, other))


def test_moving_ball_or_stale_dip_cannot_rearm_stationary_ankle():
    counter = overlap()
    for t in [.45, .5]:
        assert not counter.update(dict(frame(t, -.6), center=[100, 112]))
    counter = overlap()
    for t in [.45, .55, .6]:
        assert not counter.update(frame(t, -.7 if t == .45 else -.9))


def test_pose_retry_requires_observed_ball_and_missing_ankles(monkeypatch):
    from types import SimpleNamespace
    import numpy as np
    from juggling import live

    image = np.zeros((200, 200, 3), dtype=np.uint8)
    proposals = [{'box': [80, 80, 120, 120], 'score': .9}]
    primary = {'left_knee': [101, 45]}
    detail = {'left_ankle': [110, 78], 'right_ankle': [90, 100]}
    calls = []

    def detect(pic, *, size=None):
        if pic is image:
            calls.append(size)
        return (detail if size else primary), None

    monkeypatch.setattr(live, 'BallDetector', lambda *args: SimpleNamespace(detect=lambda pic: proposals))
    monkeypatch.setattr(live, 'PoseDetector', lambda *args: SimpleNamespace(detect_body=detect))
    analyzer = live.LiveAnalyzer(None, drill='toe_taps')
    assert analyzer.process(image, 0)['sample']['pose'] == detail
    assert calls == [None, 512]

    # A failed second pass keeps the original body and never reuses old ankles.
    detail.clear()
    assert analyzer.process(image, .05)['sample']['pose'] == primary
    assert calls == [None, 512, None, 512]
    calls.clear()
    primary['right_ankle'] = [100, 110]
    analyzer.process(image, .1)
    primary.clear()
    proposals.clear()
    assert analyzer.process(image, .15)['sample']['status'] == 'predicted'
    assert calls == [None, 448, None]
    calls.clear()
    proposals.append({'box': [80, 80, 120, 120], 'score': .9})
    live.LiveAnalyzer(None).process(image, 0)
    assert calls == [None]


def test_single_ankle_retry_requires_matching_side_and_distinct_pair():
    from types import SimpleNamespace
    from juggling.live import LiveAnalyzer

    image = object()
    primary = {'left_ankle': [100, 80], 'left_knee': [100, 40]}
    detail = {'left_ankle': [103, 81], 'right_ankle': [117, 95]}
    calls = []

    def detect(pic, *, size):
        assert pic is image
        calls.append(size)
        return detail, 'detail box'

    analyzer = LiveAnalyzer.__new__(LiveAnalyzer)
    analyzer.pose = SimpleNamespace(detect_body=detect)
    assert analyzer._recover_ankles(image, primary, 'original', 40) == (detail, 'detail box')
    for invalid in [{'right_ankle': [117, 95]}, {'left_ankle': [130, 50], 'right_ankle': [117, 95]},
                    {'left_ankle': [100, 80], 'right_ankle': [101, 81]}]:
        detail = invalid
        assert analyzer._recover_ankles(image, primary, 'original', 40) == (primary, 'original')
    assert calls == [448] * 4
    both = dict(primary, right_ankle=[117, 95])
    assert analyzer._recover_ankles(image, both, 'original', 40) == (both, 'original')
    assert len(calls) == 4


def test_paired_label_flip_confirms_a_single_approach_on_the_original_frames():
    counter = LiveTapCounter()
    away = [180, 100]
    start = frame(.05, -.8)
    start['pose']['right_ankle'] = away
    swapped = frame(.1, 0, -.85)
    swapped['pose']['left_ankle'] = away
    assert not counter.update(frame(0))
    assert not counter.update(start)
    event, = counter.update(swapped)
    assert (event['time'], event['confirmed_time']) == (.05, .1)
    assert event['body_part'] == 'right_foot'
    assert not counter.update(dict(swapped, time=.25))
    assert not counter.update(dict(swapped, time=.4))


def test_label_switch_needs_two_separate_visible_ankles_and_continuous_tracking():
    for kind in ['missing', 'merged', 'one_jump', 'gap', 'prediction', 'new_track']:
        counter = LiveTapCounter()
        counter.update(frame(0))
        entry = frame(.05, -.8)
        entry['pose']['right_ankle'] = [180, 100]
        if kind == 'missing':
            del entry['pose']['right_ankle']
        if kind == 'merged':
            # The right ankle stays just outside the target. If both
            # landmarks entered, it could legitimately confirm on its own.
            entry['pose']['left_ankle'] = [100, 78]
            entry['pose']['right_ankle'] = [101, 83]
        assert not counter.update(entry)
        if kind == 'prediction':
            counter.update(frame(.07, status='predicted'))
        exit_frame = frame(.18 if kind == 'gap' else .1, 0, -.8, segment=int(kind == 'new_track'))
        exit_frame['pose']['left_ankle'] = [100 if kind == 'one_jump' else 180, 100]
        assert not counter.update(exit_frame)


def test_suppressed_overlap_can_release_before_the_next_real_switch():
    counter = LiveTapCounter()
    for sample in [frame(0), frame(.1, -.8), frame(.15, -.8, -.8),
                   frame(.25, 0, -.48), frame(.4, 0, -.8), frame(.45, 0, -.8)]:
        counter.update(sample)
    assert [e['time'] for e in counter.events] == [.1, .4]


def held_contact(t, height=-.8, flipped=False, ground=0):
    sample = frame(t)
    target, support = ('right', 'left') if flipped else ('left', 'right')
    sample['pose'][target+'_ankle'] = [100, 100+40*height]
    sample['pose'][support+'_ankle'] = [180, 100+40*ground]
    return sample


def test_reversed_labels_during_a_hold_do_not_fabricate_a_second_approach():
    counter = LiveTapCounter()
    for t in [0, .05, .1, .2, .3, .35, .4, .45, .55]:
        counter.update(held_contact(t, 0 if t == 0 else -.8, flipped=t == .35))
    assert [event['time'] for event in counter.events] == [.05]
    assert counter.events[0]['body_part'] == 'left_foot'
    assert counter.last_tap == ('left', .1)


def test_sustained_label_change_preserves_a_hold_and_allows_a_true_reentry():
    counter = LiveTapCounter()
    for t, y in [(0, 0), (.05, -.8), (.1, -.8), (.2, -.8), (.25, -.8),
                 (.3, -.8), (.4, -.8), (.5, 0), (.6, -.8), (.65, -.8)]:
        counter.update(held_contact(t, y, flipped=t >= .25))
    assert [(e['time'], e['body_part']) for e in counter.events] == [
        (.05, 'left_foot'), (.6, 'right_foot')]


def test_ground_reference_prevents_a_small_dip_from_splitting_a_hold():
    counter = LiveTapCounter()
    for t, y in [(0, 0), (.05, -.8), (.1, -.8), (.2, -.6), (.3, -.4),
                 (.4, -.7), (.45, -.7), (.55, 0), (.65, -.8), (.7, -.8)]:
        counter.update(held_contact(t, y, ground=.2))
    assert [e['time'] for e in counter.events] == [.05, .65]


def test_ground_reference_cannot_expand_entry_or_block_a_full_exit():
    for height in [.25, 2]:
        counter = LiveTapCounter()
        for t, y in [(0, 0), (.05, -.4), (.1, -.4), (.2, -.8), (.25, -.8),
                     (.35, -.1), (.5, -.8), (.55, -.8)]:
            counter.update(held_contact(t, y, ground=height))
        assert [e['time'] for e in counter.events] == [.2, .5]


def test_merged_ankle_retry_confirms_an_observed_approach_once():
    from types import SimpleNamespace
    from juggling.live import LiveAnalyzer

    analyzer = LiveAnalyzer.__new__(LiveAnalyzer)
    counter = LiveTapCounter()
    counter.update(held_contact(0, 0))
    entry = held_contact(.05)
    assert not counter.update(entry)
    sample = held_contact(.1)
    sample['pose'] = {'left_ankle': [150, 100], 'right_ankle': [156, 100]}
    pending = counter.pending_ankles(.1, sample)
    assert pending == ([100, 68], [180, 100])

    calls = []
    detail = {'left_ankle': [102, 70], 'right_ankle': [177, 98]}

    def detect(image, *, size):
        calls.append(size)
        return detail, 'second pass'

    analyzer.pose = SimpleNamespace(detect_body=detect)
    pose, box = analyzer._recover_ankles(None, sample['pose'], 'first pass', 40, pending)
    assert calls == [512]
    assert box == 'second pass'
    event, = counter.update(dict(sample, pose=pose))
    assert (event['time'], event['confirmed_time']) == (.05, .1)
    assert counter.pending_ankles(.14, sample) is None
    assert not counter.update(dict(sample, time=.14, pose=pose))


def test_merged_retry_does_not_bridge_lost_evidence_or_replace_distinct_feet():
    from types import SimpleNamespace
    from juggling.live import LiveAnalyzer

    counter = LiveTapCounter()
    counter.update(held_contact(0, 0))
    assert counter.pending_ankles(.05, frame(.05)) is None
    counter.update(held_contact(.05))
    for change in [dict(status='predicted'), dict(segment=1), dict(center=[190, 100]),
                   dict(diameter=10), dict(time=.18)]:
        sample = dict(frame(.1), **change)
        assert counter.pending_ankles(sample['time'], sample) is None

    pending = counter.pending_ankles(.1, frame(.1))
    analyzer = LiveAnalyzer.__new__(LiveAnalyzer)
    calls = []

    def detect(image, *, size):
        calls.append(size)
        return detail, 'retry'

    analyzer.pose = SimpleNamespace(detect_body=detect)
    merged = {'left_ankle': [150, 100], 'right_ankle': [152, 100]}
    for detail in [{}, {'right_ankle': [180, 100]}, merged,
                   {'left_ankle': [180, 100], 'right_ankle': [100, 68]},
                   {'left_ankle': [100, 68], 'right_ankle': [250, 100]}]:
        assert analyzer._recover_ankles(None, merged, 'original', 40, pending) == (merged, 'original')
    assert calls == [512] * 5
    distinct = held_contact(.1)['pose']
    analyzer._recover_ankles(None, distinct, None, 40, pending)
    analyzer._recover_ankles(None, merged, None, 40)
    assert len(calls) == 5

    counter.update(frame(.08, None, 0))
    assert counter.pending_ankles(.1, frame(.1)) is None
