"""Per-session live analysis; model wrappers and the counter remain independent."""
from dataclasses import replace
from math import dist
import time
import cv2
import numpy as np
from .config import Config
from .detection import BallDetector
from .pose import PoseDetector
from .tracking import BallTracker
from .appearance import AppearanceBridge
from .streaming import StreamingCounter
from .live_toe_taps import LiveTapCounter
from .live_settings import FootSchedule, LiveSettings


class LiveAnalyzer:
    def __init__(self, models, feet='off', drill='juggling'):
        self.taps = drill == 'toe_taps'
        if self.taps:
            feet = 'off'
        self.config = replace(Config(), live_vision=True, image_size=320, pose_size=320, audio_enabled=False,
                              foot_model='' if feet == 'off' else Config().foot_model)
        self.counter = LiveTapCounter() if self.taps else StreamingCounter(self.config)
        if self.taps:
            # Keep association alive across a slow camera frame for exactly
            # as long as an ankle approach can survive. Predictions never count.
            self.config = replace(self.config, prediction_seconds=self.counter.rules.max_gap_seconds)
        self.ball = BallDetector(models, self.config)
        self.pose = PoseDetector(models, self.config)
        self.tracker = BallTracker(self.config)
        self.appearance = AppearanceBridge(self.config)
        self.schedule = FootSchedule(LiveSettings(image_size=320, feet=feet))
        self.index = 0
        self.shape = None
        self.feet_runs = 0
        # Initialize inference before telling the client it can start capture.
        blank = np.zeros((360, 640, 3), dtype=np.uint8)
        self.ball.detect(blank)
        self.pose.detect_body(blank)

    def _recover_ankles(self, image, pose, box, diameter, pending=None):
        """Retry the current frame once, keeping one complete person detection."""
        ankles = ('left_ankle', 'right_ankle')
        visible = [name for name in ankles if name in pose]
        if len(visible) == 2:
            # Two labels can collapse onto one shoe on the confirmation frame.
            # Spend one extra pass only for a pending, previously distinct pair.
            if pending is None or dist(pose['left_ankle'], pose['right_ankle']) >= .35 * diameter:
                return pose, box
            detail, detail_box = self.pose.detect_body(image, size=512)
            if (all(name in detail for name in ankles)
                    and dist(detail['left_ankle'], detail['right_ankle']) > diameter
                    and all(dist(detail[name], old) < .5 * diameter
                            for name, old in zip(ankles, pending))):
                return detail, detail_box
            return pose, box

        detail, detail_box = self.pose.detect_body(image, size=448 if visible else 512)
        if not visible:
            return (detail, detail_box) if any(k in detail for k in ankles) else (pose, box)

        # A cropped or overlapping leg can produce two nearly identical ankle
        # points. Require a distinct pair and agreement on the visible side.
        if (all(name in detail for name in ankles)
                and dist(detail[visible[0]], pose[visible[0]]) <= .25 * diameter
                and dist(detail['left_ankle'], detail['right_ankle']) >= .2 * diameter):
            return detail, detail_box
        return pose, box

    def process(self, image, timestamp):
        started = time.perf_counter()
        if self.shape is not None and image.shape != self.shape:
            raise ValueError('Camera dimensions changed. Stop and start a new session.')
        self.shape = image.shape
        proposals = self.tracker.filter_detections(timestamp, self.ball.detect(image))
        if not self.taps:
            proposals = self.appearance.propose(timestamp, image, proposals)
        track = self.tracker.update(timestamp, proposals)
        if not self.taps:
            self.appearance.accept(timestamp, track)
        pose, box = self.pose.detect_body(image)
        if self.taps and track['status'] == 'observed':
            pending = self.counter.pending_ankles(timestamp, track)
            pose, box = self._recover_ankles(image, pose, box, track['diameter'], pending)
        if self.schedule.decide(timestamp, track, pose, box):
            pose.update(self.pose.feet.detect(image, box, self.config.landmark_threshold))
            self.feet_runs += 1
        sample = {'frame':self.index, 'time':timestamp, **track, 'pose':pose}
        self.index += 1
        events = self.counter.update(sample)
        return {'type':'frame', 'sample':sample, 'new_events':events,
                'count':self.counter.result()['estimated_count'], 'floor_y':self.counter.floor,
                'feet_runs':self.feet_runs, 'processing_ms':(time.perf_counter()-started)*1000}

    def finish(self):
        events = self.counter.finish()
        return {'type':'stopped', 'count':self.counter.result()['estimated_count'],
                'new_events':events, 'events':self.counter.events}
