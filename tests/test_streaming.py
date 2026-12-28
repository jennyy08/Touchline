from dataclasses import replace
import pytest
from juggling.config import Config
from juggling.counting import count_touches
from juggling.streaming import StreamingCounter
from test_counting import trajectory


def test_no_event_before_outgoing_window_and_no_later_revision():
    counter = StreamingCounter(Config())
    samples = trajectory()
    for s in samples[:20]:
        events = counter.update(s)
        assert not events
    events = counter.update(samples[20])
    assert len(events) == 1
    assert events[0]['confirmed_at'] >= events[0]['time'] + .14
    saved = dict(events[0])
    for s in samples[21:]:
        counter.update(s)
    assert counter.events == [saved]


def test_wrapper_and_incremental_identical_with_irregular_source_ids():
    samples = trajectory()
    for s in samples:
        s['frame'] *= 3  # IDs are not a measure of time adjacency.
    counter = StreamingCounter(Config())
    for s in samples:
        counter.update(s)
    counter.finish()
    assert count_touches(samples, Config())['events'] == counter.events
    assert counter.result()['estimated_count'] == 1


def test_future_floor_cannot_reclassify_confirmed_candidate():
    samples = trajectory(pose=False)
    counter = StreamingCounter(Config())
    for s in samples[:21]:
        counter.update(s)
    assert counter.events[0]['reason'] == 'floor_unknown'
    for s in trajectory()[21:]:
        counter.update(s)
    assert counter.events[0]['reason'] == 'floor_unknown'
    assert counter.result()['estimated_count'] == 0


def test_unfinished_tail_is_not_flushed_as_a_touch():
    assert count_touches(trajectory()[:17], Config())['estimated_count'] == 0


def test_timestamp_rejection_and_floor_expires():
    counter = StreamingCounter(Config())
    for s in trajectory():
        counter.update(s)
    assert counter.floor is not None
    with pytest.raises(ValueError):
        counter.update(trajectory()[-1])
    s = trajectory()[-1] | {'time': 7., 'frame': 90, 'pose': {}, 'status': 'lost'}
    counter.update(s)
    assert counter.floor is None
    assert len(counter.samples) == 1


def test_finish_uses_existing_tail_evidence_without_inventing_frames():
    counter = StreamingCounter(Config())
    for s in trajectory()[:19]:
        counter.update(s)
    assert not counter.events
    events = counter.finish()
    assert len(events) == 1
    assert events[0]['confirmation_context'] == 'end_of_stream'
    assert counter.finish() == []
    with pytest.raises(ValueError):
        counter.update(trajectory()[20])


def noisy_ankles():
    # Two still pairs among many jittery estimates. The swinging foot stays
    # close to the ball; the other foot supports a consistent floor.
    samples = trajectory()
    for i, sample in enumerate(samples):
        sample['pose']['left_ankle'][0] += 2 * (i % 2)
        sample['pose']['right_ankle'][0] += 2 * (i % 2)
    for i in (3, 9):
        samples[i]['pose']['right_ankle'] = samples[i-1]['pose']['right_ankle']
    return samples


def test_ankle_only_mode_can_confirm_before_five_stationary_pairs():
    samples = noisy_ankles()
    assert count_touches(samples, Config())['estimated_count'] == 0
    result = count_touches(samples, replace(Config(), live_vision=True, foot_model=''))
    assert result['estimated_count'] == 1
    assert result['events'][0]['confirmed_at'] == samples[20]['time']


def test_early_floor_rejects_predictions_missing_ankles_and_inconsistent_heights():
    from juggling.counting import early_ankle_floor
    samples = noisy_ankles()
    assert early_ankle_floor(samples[:9]) is None
    assert early_ankle_floor([s | {'status': 'predicted'} for s in samples]) is None
    for s in samples:
        s['pose'].pop('right_ankle')
    assert early_ankle_floor(samples) is None
    samples = noisy_ankles()
    for i, s in enumerate(samples):
        s['pose']['right_ankle'] = [150., 180. + i * 3]
    assert early_ankle_floor(samples) is None


def test_early_floor_does_not_turn_floor_bounce_into_touch():
    samples = noisy_ankles()
    for s in samples:
        s['center'][1] += 75
    result = count_touches(samples, replace(Config(), live_vision=True, foot_model=''))
    assert result['estimated_count'] == 0
    assert result['events'][0]['reason'] == 'possible_floor_contact'


def test_sparse_incoming_requires_strong_direct_evidence_and_two_outgoing_frames():
    cfg = replace(Config(), live_vision=True)
    samples = trajectory()
    # A dropped frame before the reversal, but two observations on the way up.
    sparse = [s for s in samples if s['frame'] not in (11, 12, 14)]
    assert count_touches(sparse, Config())['estimated_count'] == 0
    result = count_touches(sparse, cfg)
    assert result['estimated_count'] == 1
    assert 'sparse_incoming' in result['events'][0]['evidence']
    for change in ({'status': 'predicted'}, {'segment': 99}, {'center': [50., 99.]}):
        altered = [s | change if s['frame'] == 13 else s for s in sparse]
        assert count_touches(altered, cfg)['estimated_count'] == 0
    assert count_touches([s for s in sparse if s['frame'] <= 16], cfg)['estimated_count'] == 0
    no_leg = [s | {'pose': {}} if s['frame'] == 15 else s for s in sparse]
    assert count_touches(no_leg, cfg)['estimated_count'] == 0
