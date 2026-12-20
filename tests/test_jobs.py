import json
import threading
import time
from collections import deque

import pytest
from fastapi.testclient import TestClient
from juggling import api, jobs
from juggling.evaluation import evaluate_clip, summarize_clips
from juggling.limits import Limits
from juggling.storage import LocalMediaStore
from juggling.video import Frame, PlaybackWriter
from juggling.pipeline import analyze
import numpy as np


def wait_stage(client, job_id, stage):
    for _ in range(100):
        state = client.get(f'/api/jobs/{job_id}').json()
        if state['stage'] == stage:
            return state
        time.sleep(.01)
    pytest.fail(f'Job did not reach {stage}: {state}')


def test_atomic_job_storage_and_crash_recovery(tmp_path):
    identifier = 'a' * 32
    state = {'id': identifier, 'stage': 'analyzing', 'frames': 12}
    jobs.save(tmp_path, state)
    assert jobs.load(tmp_path, identifier) == state
    assert state['status'] == 'processing'
    assert not (tmp_path / identifier / 'job.json.tmp').exists()
    recovered = jobs.recover(tmp_path)
    assert recovered[identifier]['stage'] == 'error'
    assert recovered[identifier]['status'] == 'failed'
    assert 'Retry' in recovered[identifier]['error']
    assert jobs.load(tmp_path, identifier)['stage'] == 'error'
    with pytest.raises(ValueError, match='Invalid job ID'):
        jobs.load(tmp_path, '../outside')
    completed = {'id': 'b' * 32, 'stage': 'complete'}
    jobs.save(tmp_path, completed)
    assert jobs.recover(tmp_path)[completed['id']]['stage'] == 'error'
    scene = {'id': 'd' * 32, 'stage': 'reading_scene'}
    jobs.save(tmp_path, scene)
    assert jobs.load(tmp_path, scene['id'])['status'] == 'processing'
    assert jobs.recover(tmp_path)[scene['id']]['status'] == 'failed'


def test_retry_persists_result_and_rejects_duplicate(monkeypatch, tmp_path):
    monkeypatch.setattr(api, 'JOB_ROOT', tmp_path)
    monkeypatch.setattr(api, 'jobs', {})
    monkeypatch.setattr(api, 'busy', False)
    monkeypatch.setattr(api, 'active_job_id', None)
    monkeypatch.setattr(api, 'live_active', False)
    monkeypatch.setattr(api, 'pending', deque())
    attempts = []

    def analyze(source, output, models, progress, **options):
        attempts.append(1)
        if len(attempts) == 1:
            raise ValueError('Bad decoder')
        (output / 'result.json').write_text(json.dumps({'estimated_count': 2}))
        (output / 'playback.mp4').write_bytes(b'mp4')
        progress(stage='counting', frames=1, total=1)

    monkeypatch.setattr(api, 'analyze', analyze)
    with TestClient(api.app) as client:
        response = client.post('/api/jobs', files={'file': ('video.mov', b'video')})
        assert response.status_code == 202
        identifier = response.json()['id']
        wait_stage(client, identifier, 'error')
        assert client.post(f'/api/jobs/{identifier}/retry').status_code == 202
        assert client.post(f'/api/jobs/{identifier}/retry').status_code == 409
        state = wait_stage(client, identifier, 'complete')
        assert state['status'] == 'completed'
        assert state['attempt'] == 2
        assert jobs.load(tmp_path, identifier)['stage'] == 'complete'
        assert client.get(f'/api/jobs/{identifier}/result').json()['estimated_count'] == 2
        assert client.get('/api/jobs/../result').status_code in (404, 405)


def test_cancel_active_job(monkeypatch, tmp_path):
    monkeypatch.setattr(api, 'JOB_ROOT', tmp_path)
    monkeypatch.setattr(api, 'jobs', {})
    monkeypatch.setattr(api, 'busy', False)
    monkeypatch.setattr(api, 'active_job_id', None)
    monkeypatch.setattr(api, 'live_active', False)
    monkeypatch.setattr(api, 'pending', deque())
    entered, release = threading.Event(), threading.Event()

    def analyze(source, output, models, progress, **options):
        entered.set()
        assert release.wait(2)
        progress(stage='analyzing', frames=1, total=2)

    monkeypatch.setattr(api, 'analyze', analyze)
    with TestClient(api.app) as client:
        response = client.post('/api/jobs', files={'file': ('video.mp4', b'video')})
        identifier = response.json()['id']
        assert entered.wait(2)
        assert client.post(f'/api/jobs/{identifier}/cancel').status_code == 200
        release.set()
        assert wait_stage(client, identifier, 'cancelled')['error'] == 'Analysis cancelled.'
        assert client.get(f'/api/jobs/{identifier}').json()['status'] == 'cancelled'
        assert jobs.load(tmp_path, identifier)['stage'] == 'cancelled'


def test_second_upload_waits_and_can_be_cancelled(monkeypatch, tmp_path):
    monkeypatch.setattr(api, 'JOB_ROOT', tmp_path)
    monkeypatch.setattr(api, 'jobs', {})
    monkeypatch.setattr(api, 'busy', False)
    monkeypatch.setattr(api, 'active_job_id', None)
    monkeypatch.setattr(api, 'live_active', False)
    monkeypatch.setattr(api, 'pending', deque())
    entered, release = threading.Event(), threading.Event()
    calls = []

    def analyze(source, output, models, progress, **options):
        calls.append(source.parent.name)
        entered.set()
        assert release.wait(2)
        (output / 'result.json').write_text('{}')
        (output / 'playback.mp4').write_bytes(b'mp4')

    monkeypatch.setattr(api, 'analyze', analyze)
    with TestClient(api.app) as client:
        first = client.post('/api/jobs', files={'file': ('first.mov', b'video')}).json()['id']
        assert entered.wait(2)
        second_response = client.post('/api/jobs', files={'file': ('second.mov', b'video')})
        assert second_response.status_code == 202
        second = second_response.json()['id']
        assert client.get(f'/api/jobs/{second}').json()['stage'] == 'queued'
        assert client.get(f'/api/jobs/{second}').json()['status'] == 'queued'
        assert client.post(f'/api/jobs/{second}/cancel').status_code == 200
        assert wait_stage(client, second, 'cancelled')['stage'] == 'cancelled'
        release.set()
        wait_stage(client, first, 'complete')
        assert calls == [first]


def test_in_flight_uploads_reserve_queue_capacity(monkeypatch):
    monkeypatch.setattr(api, 'uploads_in_progress', api.MAX_PENDING)
    monkeypatch.setattr(api, 'busy', False)
    monkeypatch.setattr(api, 'live_active', False)
    monkeypatch.setattr(api, 'pending', deque())
    with TestClient(api.app) as client:
        response = client.post('/api/jobs', files={'file': ('clip.mov', b'video')})
        assert response.status_code == 429
    assert api.uploads_in_progress == api.MAX_PENDING


def test_finished_job_can_be_listed_and_deleted(monkeypatch, tmp_path):
    monkeypatch.setattr(api, 'JOB_ROOT', tmp_path)
    identifier = 'e' * 32
    state = {'id': identifier, 'name': 'clip.mov', 'stage': 'complete', 'frames': 5}
    jobs.save(tmp_path, state)
    (tmp_path / identifier / 'source.video').write_bytes(b'source')
    (tmp_path / identifier / 'result.json').write_text('{}')
    (tmp_path / identifier / 'playback.mp4').write_bytes(b'video')
    monkeypatch.setattr(api, 'jobs', {identifier: state})
    monkeypatch.setattr(api, 'active_job_id', None)
    with TestClient(api.app) as client:
        assert client.get('/api/jobs').json()['jobs'][0]['id'] == identifier
        assert client.delete(f'/api/jobs/{identifier}').status_code == 204
        assert client.get(f'/api/jobs/{identifier}').status_code == 404
        assert client.delete(f'/api/jobs/{identifier}').status_code == 404
    assert not (tmp_path / identifier).exists()


def test_active_job_cannot_be_deleted(monkeypatch, tmp_path):
    monkeypatch.setattr(api, 'JOB_ROOT', tmp_path)
    identifier = 'f' * 32
    state = {'id': identifier, 'stage': 'analyzing'}
    jobs.save(tmp_path, state)
    monkeypatch.setattr(api, 'jobs', {identifier: state})
    monkeypatch.setattr(api, 'active_job_id', identifier)
    with TestClient(api.app) as client:
        assert client.delete(f'/api/jobs/{identifier}').status_code == 409
        assert client.delete('/api/jobs/not-a-job-id').status_code == 404
    assert (tmp_path / identifier / 'job.json').exists()


def test_missing_source_does_not_stall_next_queued_job(monkeypatch, tmp_path):
    bad_id, good_id = '1' * 32, '2' * 32
    bad = {'id': bad_id, 'stage': 'queued', 'drill': 'juggling', 'setup': None}
    good = {'id': good_id, 'stage': 'queued', 'drill': 'juggling', 'setup': None}
    jobs.save(tmp_path, bad)
    jobs.save(tmp_path, good)
    (tmp_path / good_id / 'source.video').write_bytes(b'video')
    monkeypatch.setattr(api, 'JOB_ROOT', tmp_path)
    monkeypatch.setattr(api, 'jobs', {bad_id: bad, good_id: good})
    monkeypatch.setattr(api, 'busy', False)
    monkeypatch.setattr(api, 'live_active', False)
    monkeypatch.setattr(api, 'active_job_id', None)
    monkeypatch.setattr(api, 'pending', deque([bad_id, good_id]))

    def analyze(source, output, models, progress, **options):
        (output / 'result.json').write_text('{}')
        (output / 'playback.mp4').write_bytes(b'video')

    monkeypatch.setattr(api, 'analyze', analyze)
    with TestClient(api.app) as client:
        with api.lock:
            api.schedule_next_locked()
        assert wait_stage(client, bad_id, 'error')['status'] == 'failed'
        assert wait_stage(client, good_id, 'complete')['status'] == 'completed'


def test_invalid_analysis_output_never_becomes_complete(monkeypatch, tmp_path):
    monkeypatch.setattr(api, 'JOB_ROOT', tmp_path)
    monkeypatch.setattr(api, 'jobs', {})
    monkeypatch.setattr(api, 'busy', False)
    monkeypatch.setattr(api, 'active_job_id', None)
    monkeypatch.setattr(api, 'live_active', False)
    monkeypatch.setattr(api, 'pending', deque())

    def invalid_output(source, output, models, progress, **options):
        (output / 'result.json').write_text('{bad json')
        (output / 'playback.mp4').write_bytes(b'video')

    monkeypatch.setattr(api, 'analyze', invalid_output)
    with TestClient(api.app) as client:
        identifier = client.post('/api/jobs', files={'file': ('clip.mov', b'video')}).json()['id']
        state = wait_stage(client, identifier, 'error')
        assert state['status'] == 'failed'
        assert 'unreadable result' in state['error']


def test_corrupted_saved_artifacts_are_retryable(monkeypatch, tmp_path):
    monkeypatch.setattr(api, 'JOB_ROOT', tmp_path)
    ids = ('3' * 32, '4' * 32)
    records = {}
    for identifier in ids:
        state = {'id': identifier, 'stage': 'complete', 'drill': 'juggling', 'setup': None}
        jobs.save(tmp_path, state)
        (tmp_path / identifier / 'source.video').write_bytes(b'source')
        records[identifier] = state
    (tmp_path / ids[0] / 'result.json').write_text('{bad json')
    (tmp_path / ids[0] / 'playback.mp4').write_bytes(b'video')
    (tmp_path / ids[1] / 'result.json').write_text('{}')
    (tmp_path / ids[1] / 'playback.mp4').write_bytes(b'')
    monkeypatch.setattr(api, 'jobs', records)
    with TestClient(api.app) as client:
        assert client.get(f'/api/jobs/{ids[0]}/result').status_code == 409
        assert client.get(f'/api/jobs/{ids[1]}/video').status_code == 409
        assert all(client.get(f'/api/jobs/{identifier}').json()['status'] == 'failed'
                   for identifier in ids)


def test_count_only_evaluation_never_invents_event_metrics():
    result = {'estimated_count': 27, 'video': {'sha256': 'clip'}}
    report = evaluate_clip(result, {'video_sha256': 'clip', 'expected_count': 31}, 'toe_taps')
    assert report['counting_error'] == -4
    assert 'events' not in report
    summary = summarize_clips([report])
    assert summary['mean_absolute_count_error'] == 4
    assert summary['precision'] is None and summary['f1'] is None
    with pytest.raises(ValueError, match='different video'):
        evaluate_clip(result, {'video_sha256': 'other', 'expected_count': 31}, 'toe_taps')


def test_environment_limits_are_validated(monkeypatch):
    monkeypatch.setenv('TOUCHLINE_MAX_UPLOAD_MB', '0')
    with pytest.raises(ValueError, match='positive integer'):
        Limits.from_env()
    monkeypatch.setenv('TOUCHLINE_MAX_UPLOAD_MB', '10')
    monkeypatch.setenv('TOUCHLINE_MAX_DURATION_SECONDS', 'not-a-number')
    with pytest.raises(ValueError, match='TOUCHLINE_MAX_DURATION_SECONDS'):
        Limits.from_env()


def test_local_media_store_keeps_source_when_retrying(tmp_path):
    store = LocalMediaStore(tmp_path)
    identifier = 'c' * 32
    store.workspace(identifier).mkdir()
    store.source(identifier).write_bytes(b'original')
    (store.workspace(identifier) / 'result.json').write_text('{}')
    store.playback(identifier).write_bytes(b'video')
    assert store.has_outputs(identifier)
    store.clear_outputs(identifier)
    assert not store.has_outputs(identifier)
    assert store.restore_source(identifier).read_bytes() == b'original'


def test_readiness_names_missing_models(monkeypatch, tmp_path):
    monkeypatch.setattr(api, 'ROOT', tmp_path)
    with TestClient(api.app) as client:
        assert client.get('/api/health').json()['ok'] is True
        response = client.get('/api/ready')
        assert response.status_code == 503
        assert 'yolo11s.pt' in response.json()['detail']['missing_models']


def test_pixel_limit_rejects_before_loading_models(monkeypatch, tmp_path):
    path = tmp_path / 'small.mp4'
    writer = PlaybackWriter(path, 100, 100)
    for index in range(5):
        writer.write(Frame(index, index / 30, np.zeros((100, 100, 3), dtype=np.uint8)))
    writer.close()
    monkeypatch.setenv('TOUCHLINE_MAX_PIXELS', '1000')
    with pytest.raises(ValueError, match='resolution exceeds'):
        analyze(path, tmp_path / 'out', tmp_path / 'missing-models')
