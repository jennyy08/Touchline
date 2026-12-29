"""Live toe-tap estimates from ankle approaches relative to the observed ball."""
from dataclasses import dataclass
from math import dist

from .toe_taps import ToeTapConfig


@dataclass
class Foot:
    last_seen: float
    armed: bool = False
    entry: float | None = None
    dip: tuple[float, float, float] | None = None  # time, relative y, image y

    def interrupt(self):
        self.entry = None
        self.dip = None

    def lifted(self, t, dy, image_y, diameter, rules, lower):
        """Require upward movement both in the image and relative to the ball."""
        if self.dip is None or t - self.dip[0] > rules.max_gap_seconds or dy > self.dip[1]:
            self.dip = t, dy, image_y
        _, depth, start_y = self.dip
        return (depth >= lower - 2 * rules.release_margin
                and depth - dy >= .2 and start_y - image_y >= .2 * diameter)


class LiveTapCounter:
    floor = None
    # The ankle sits above and usually farther out than the shoe tip.
    # Coordinates are relative to the ball center in ball diameters.
    switch_window = .5  # seconds after the opposite foot confirms
    max_ground_shift = .2  # ball diameters
    radius = .9
    upper = -1.28
    lower = -.53

    def __init__(self):
        self.rules = ToeTapConfig(max_gap_seconds=.2, min_contact_seconds=.03)
        self.events = []
        self.feet = {}
        self.previous = None
        self.ankles = None
        self.last_tap = None

    def _follow_switch(self, pose, t, diameter):
        """Keep the approach or held contact with the shoe across a label flip."""
        previous = self.ankles
        left, right = pose.get('left_ankle'), pose.get('right_ankle')
        if left is None or right is None:
            self.ankles = None
            return
        self.ankles = t, left, right
        if not previous or len(self.feet) != 2:
            return
        last, old_left, old_right = previous
        if t - last > self.rules.contact_interruption_seconds:
            return
        # Both landmarks must be distinct in both frames. A single jumping
        # landmark or two fused ankles cannot establish a label reversal.
        separation = min(dist(left, right), dist(old_left, old_right))
        direct = min(dist(left, old_left), dist(right, old_right))
        crossed = max(dist(left, old_right), dist(right, old_left))
        if separation > diameter and direct > diameter and crossed < .5 * diameter:
            self.feet['left'], self.feet['right'] = self.feet['right'], self.feet['left']
            # Only remap the live switch cue. Already reported events retain
            # the detector label that was visible when they were confirmed.
            if self.last_tap:
                side, confirmed = self.last_tap
                self.last_tap = ('right' if side == 'left' else 'left', confirmed)

    def _same_ball(self, sample):
        if self.previous is None:
            return False
        px, py, size, segment = self.previous
        ratio = self.rules.ball_reacquisition_size_ratio
        return (sample.get('segment') == segment
                and dist(sample['center'], (px, py)) <= size
                and ratio <= sample['diameter'] / size <= 1 / ratio)

    def pending_ankles(self, t, track):
        """An observed, separated ankle pair awaiting contact confirmation."""
        if not self.ankles or track['status'] != 'observed' or not self._same_ball(track):
            return None
        last, left, right = self.ankles
        if t - last > self.rules.contact_interruption_seconds or dist(left, right) <= track['diameter']:
            return None
        if any(foot.armed and foot.entry is not None for foot in self.feet.values()):
            return left, right
        return None

    def update(self, sample):
        t = sample['time']
        if sample['status'] != 'observed' or not sample.get('center') or not sample.get('diameter'):
            self.ankles = None
            for foot in self.feet.values():
                foot.interrupt()
            return []
        x, y = sample['center']
        d = sample['diameter']
        c = self.rules
        if not self._same_ball(sample):
            self.feet.clear()
            self.ankles = None
            self.last_tap = None
        self.previous = x, y, d, sample.get('segment')
        self._follow_switch(sample['pose'], t, d)
        events = []
        for side in ('left', 'right'):
            point = sample['pose'].get(side + '_ankle')
            if point is None:
                if side in self.feet:
                    self.feet[side].interrupt()
                continue
            foot = self.feet.get(side)
            if foot is None or t - foot.last_seen > c.max_gap_seconds:
                foot = self.feet[side] = Foot(t)
            foot.last_seen = t
            dx, dy = abs(point[0]-x)/d, (point[1]-y)/d
            inside = dx <= self.radius and self.upper <= dy <= self.lower
            other = sample['pose'].get(('right' if side == 'left' else 'left') + '_ankle')
            # In a downward camera view the grounded ankle can sit below
            # the ball center. Keep that perspective offset out of the exit
            # test until a tap has been confirmed. The entry zone stays fixed.
            release = self.lower + c.release_margin
            if (not foot.armed and dx <= self.radius and other is not None
                    and abs(other[0] - x) > self.radius * d):
                release += min(self.max_ground_shift, max(0., (other[1] - y) / d))
            outside = (dx > self.radius + c.release_margin or dy < self.upper - c.release_margin
                       or dy > release)
            # During a switch the departing ankle may only briefly drop
            # below the target while the other shoe obscures it. Require a
            # recent confirmed opposite tap before accepting a shallow exit.
            switching = (self.last_tap is not None and self.last_tap[0] != side
                         and t - self.last_tap[1] <= self.switch_window)
            # Overlapping shoes can hide the full exit. Only rearm from a
            # shallow dip if the other ankle is visibly leaving the target.
            if switching and not foot.armed and dx <= self.radius and other is not None:
                departed = abs(other[0]-x) > d*self.radius or other[1]-y > d*self.lower
                lifted = foot.lifted(t, dy, point[1], d, c, self.lower)
                if inside and departed and lifted:
                    foot.armed = True
                    foot.entry = None
            else:
                foot.dip = None
            # A duplicate from the last contact can still be pending when
            # the ankle drops. Treat that drop as a release for the next tap.
            duplicate = (foot.entry is not None and bool(self.events)
                         and foot.entry - self.events[-1]['time'] < c.debounce_seconds)
            if outside or (switching and dy > self.lower and (not foot.armed or duplicate)):
                foot.entry = None
                foot.armed = True
                continue
            # An approach must start inside. A second measurement in the narrow
            # release margin can corroborate it when landmarks overlap.
            if not inside and (foot.entry is None or t - foot.entry > c.max_gap_seconds):
                foot.entry = None
                continue
            if not foot.armed:
                continue
            if foot.entry is None:
                foot.entry = t
                continue
            if t - foot.entry < c.min_contact_seconds:
                continue
            # Disarm even a suppressed duplicate so a held foot cannot fire later.
            foot.armed = False
            foot.dip = None
            if duplicate:
                continue
            event = dict(time=foot.entry, confirmed_time=t, status='counted',
                         body_part=side+'_foot', reason=side+'_ankle_approach')
            self.last_tap = side, t
            self.events.append(event)
            events.append(event)
        return events

    def finish(self):
        return []

    def result(self):
        return {'estimated_count': len(self.events)}
