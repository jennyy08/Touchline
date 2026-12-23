"""One-to-one timestamp matching; count-only references never imply event accuracy."""


def compare(result, reference, tolerance=.10):
    if reference.get("video_sha256") and reference["video_sha256"] != result.get("video", {}).get("sha256"):
        raise ValueError("Reference annotations belong to a different video.")
    intervals = reference.get('uncertain_intervals', [])
    def uncertain(time):
        return any(i['start'] <= time <= i['end'] for i in intervals)
    predictions = sorted([e for e in result['events'] if e['status'] == 'counted'], key=lambda e:e['time'])
    # Known labeled contacts remain evaluable even at an uncertain interval boundary.
    truth = sorted([e for e in reference['events'] if e['label'] == 'touch'], key=lambda e:e['time'])
    # Iterative DP avoids recursion depth and exponential tuple copying on long clips.
    n, m = len(predictions), len(truth)
    table = [[(0, 0.0, None) for _ in range(m + 1)] for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            options = [(table[i + 1][j][0], table[i + 1][j][1], 'p'),
                       (table[i][j + 1][0], table[i][j + 1][1], 't')]
            distance = abs(predictions[i]['time'] - truth[j]['time'])
            if distance <= tolerance + 1e-9:
                future = table[i + 1][j + 1]
                options.append((future[0] + 1, future[1] + distance, 'match'))
            table[i][j] = min(options, key=lambda value: (-value[0], value[1]))
    pairs = []
    i = j = 0
    while i < n and j < m:
        action = table[i][j][2]
        if action == 'match':
            pairs.append((i, j)); i += 1; j += 1
        elif action == 'p':
            i += 1
        else:
            j += 1
    matched_p, matched_t = {i for i,_ in pairs}, {j for _,j in pairs}
    matches = [{'predicted_time': predictions[i]['time'], 'reference_time': truth[j]['time'],
                'predicted_frame': predictions[i]['frame'], 'reference_frame': truth[j].get('frame'),
                'error_seconds': predictions[i]['time'] - truth[j]['time']} for i,j in pairs]
    unmatched = [e for i,e in enumerate(predictions) if i not in matched_p]
    false_positive_count = sum(not uncertain(e['time']) for e in unmatched)
    precision_denominator = len(pairs) + false_positive_count
    precision = len(pairs) / precision_denominator if precision_denominator else None
    recall = len(pairs) / len(truth) if truth else None
    f1 = 2 * precision * recall / (precision + recall) if precision is not None and recall is not None and precision + recall else None
    return {'tolerance_seconds':tolerance,'estimated_count':len(predictions),'reference_visible_count':len(truth),
            'counting_error': len(predictions) - len(truth), 'absolute_counting_error': abs(len(predictions) - len(truth)),
            'precision': precision, 'recall': recall, 'f1': f1,
            'matched':len(pairs),'false_positives':[e for e in unmatched if not uncertain(e['time'])],
            'unverifiable_predictions':[e for e in unmatched if uncertain(e['time'])],
            'misses':[e for j,e in enumerate(truth) if j not in matched_t], 'matches':matches,
            'mean_absolute_timing_error':sum(abs(m['error_seconds']) for m in matches)/len(matches) if matches else None,
            'tracking_summary':result['tracking_summary'], 'runtime_seconds':result['runtime_seconds'],
            'config':result['config'], 'uncertain_intervals':intervals}


def evaluate_clip(result, reference, drill, tolerance=.10):
    """Evaluate timestamps when labeled; otherwise report count error only."""
    if reference.get('video_sha256') and reference['video_sha256'] != result.get('video', {}).get('sha256'):
        raise ValueError('Reference annotations belong to a different video.')
    expected = reference.get('expected_count')
    if expected is None and 'events' in reference:
        expected = sum(event['label'] == 'touch' for event in reference['events'])
    if expected is None or not isinstance(expected, int) or expected < 0:
        raise ValueError('Reference needs a nonnegative expected_count or labeled events.')
    estimated = result.get('estimated_count')
    if not isinstance(estimated, int) or estimated < 0:
        raise ValueError('Result needs a nonnegative estimated_count.')
    report = {'drill': drill, 'estimated_count': estimated, 'reference_count': expected,
              'counting_error': estimated - expected, 'absolute_counting_error': abs(estimated - expected),
              'reference_kind': 'event_timestamps' if 'events' in reference else 'count_only'}
    if 'events' in reference:
        report['events'] = compare(result, reference, tolerance)
    return report


def summarize_clips(clips):
    """Macro count MAE and micro event metrics, only over timestamp-labeled clips."""
    clips = list(clips)
    if not clips:
        raise ValueError('At least one clip is required.')
    labeled = [clip['events'] for clip in clips if 'events' in clip]
    matched = sum(item['matched'] for item in labeled)
    fp = sum(len(item['false_positives']) for item in labeled)
    misses = sum(len(item['misses']) for item in labeled)
    precision = matched / (matched + fp) if matched + fp else None
    recall = matched / (matched + misses) if matched + misses else None
    f1 = 2 * precision * recall / (precision + recall) if precision is not None and recall is not None and precision + recall else None
    timing = [abs(match['error_seconds']) for item in labeled for match in item['matches']]
    by_drill = {}
    for drill in sorted({clip['drill'] for clip in clips}):
        group = [clip for clip in clips if clip['drill'] == drill]
        by_drill[drill] = {'clips': len(group), 'mean_absolute_count_error':
                           sum(clip['absolute_counting_error'] for clip in group) / len(group)}
    return {'clips': len(clips), 'event_labeled_clips': len(labeled),
            'mean_absolute_count_error': sum(clip['absolute_counting_error'] for clip in clips) / len(clips),
            'matched': matched, 'false_positives': fp, 'misses': misses,
            'precision': precision, 'recall': recall, 'f1': f1,
            'mean_absolute_timing_error': sum(timing) / len(timing) if timing else None,
            'by_drill': by_drill}
