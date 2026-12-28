"""Live toe-tap estimates from ankle approaches relative to the observed ball."""
from dataclasses import dataclass
from .toe_taps import ToeTapConfig


@dataclass
class Foot:
    last_seen: float
    armed: bool = False
    entry: float | None = None


class LiveTapCounter:
    floor = None
    # The ankle sits above and usually farther out than the shoe tip.
    # Coordinates are relative to the ball center in ball diameters.
    switch_window = .5  # seconds after the opposite foot confirms
    radius = .9
    upper = -1.28
    lower = -.53

    def __init__(self):
        self.rules = ToeTapConfig(max_gap_seconds=.2, min_contact_seconds=.03)
        self.events = []
        self.feet = {}
        self.previous = None
        self.last_tap = None

    def update(self, sample):
        t = sample['time']
        if sample['status'] != 'observed' or not sample.get('center') or not sample.get('diameter'):
            for foot in self.feet.values():
                foot.entry = None
            return []
        x, y = sample['center']
        d = sample['diameter']
        c = self.rules
        if self.previous:
            px, py, size, segment = self.previous
            if (sample.get('segment') != segment or (x-px)**2 + (y-py)**2 > size**2
                    or not c.ball_reacquisition_size_ratio <= d/size <= 1/c.ball_reacquisition_size_ratio):
                self.feet.clear()
                self.last_tap = None
        self.previous = x, y, d, sample.get('segment')
        events = []
        for side in ('left', 'right'):
            point = sample['pose'].get(side + '_ankle')
            if point is None:
                if side in self.feet:
                    self.feet[side].entry = None
                continue
            foot = self.feet.get(side)
            if foot is None or t - foot.last_seen > c.max_gap_seconds:
                foot = self.feet[side] = Foot(t)
            foot.last_seen = t
            dx, dy = abs(point[0]-x)/d, (point[1]-y)/d
            inside = dx <= self.radius and self.upper <= dy <= self.lower
            outside = (dx > self.radius + c.release_margin or dy < self.upper - c.release_margin
                       or dy > self.lower + c.release_margin)
            # During a switch the departing ankle may only briefly drop
            # below the target while the other shoe obscures it. Require a
            # recent confirmed opposite tap before accepting a shallow exit.
            switching = (self.last_tap is not None and self.last_tap[0] != side
                         and t - self.last_tap[1] <= self.switch_window)
            if outside or (switching and dy > self.lower and not foot.armed):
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
            if self.events and foot.entry - self.events[-1]['time'] < c.debounce_seconds:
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
