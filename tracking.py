"""Timing and state for calibration, jitter control and single-fire dwell clicks."""
from collections import deque
from dataclasses import dataclass
from math import dist, exp, isfinite
from statistics import median


class Collector:
    # Start near the centre, then go around the outside in order.
    points = ((.5, .5), (.09, .09), (.5, .09), (.91, .09), (.91, .5),
              (.91, .91), (.5, .91), (.09, .91), (.09, .5))

    def __init__(self, now):
        self.groups = []
        self.samples = []
        self.begin = now
        self.ready = now + 1.8
        self.last = self.first = None
        self.progress = 0.

    @property
    def target(self):
        return self.points[len(self.groups)]

    def push(self, t, sample):
        """Use camera timestamps. A paused camera cannot advance a target."""
        if t < self.ready or (self.last is not None and t <= self.last):
            return False
        if self.last is not None and t - self.last > .36:
            self.samples.clear()
            self.progress = 0.
            self.ready = t + .4
            self.last = None
            return False
        if sample is None or sample.closed:
            return False
        if not self.samples:
            self.first = t
        self.last = t
        self.samples.append(sample)
        self.progress = min(1., (t - self.first) / .96, len(self.samples) / 10)
        if self.progress < 1:
            return False
        self.groups.append((self.target, self.samples))
        self.samples = []
        self.ready = t + .92
        self.progress = 0.
        self.last = None
        return len(self.groups) == len(self.points)


@dataclass(frozen=True)
class Aim:
    point: tuple[int, int]
    progress: float
    fire: bool = False
    locked: bool = False


class Tracker:
    """Points in logical screen pixels. Never reuse a frame as dwell time."""
    def __init__(self, size, smooth=5):
        self.size = size
        self.radius = max(26, min(size) * .054)
        self.smooth = smooth
        self.recent = deque(maxlen=5)
        self.last = self.pos = None
        self.blocked = self.away = None
        self.cancel()

    def cancel(self):
        self.anchor = self.started = None
        self.count = 0

    def lost(self):
        self.cancel()
        self.recent.clear()
        self.last = self.pos = self.away = None
        self.jumped = True
        # Keep blocked through a blink. It must not re-trigger a click.

    def locate(self, t, normalized):
        if normalized is None or not all(map(isfinite, normalized)):
            self.lost()
            return None
        if self.last is not None and t <= self.last:
            return None
        if self.last is not None and t - self.last > .21:
            self.lost()
        raw = tuple(max(0., min(1., v)) * (s - 1) for v, s in zip(normalized, self.size))
        self.recent.append((t, raw))
        while self.recent[0][0] < t - .115:
            self.recent.popleft()
        p = tuple(median(row[1][i] for row in self.recent) for i in (0, 1))
        if self.pos is None:
            self.pos = p
        else:
            tau = .04 + self.smooth * .026
            # Cross the display quickly, but damp noise during a fixation.
            if dist(self.pos, p) > self.radius * 2.4:
                tau *= .42
            alpha = 1 - exp(-(t - self.last) / tau)
            self.pos = tuple(a + alpha * (b - a) for a, b in zip(self.pos, p))
        self.last = t
        self.jumped = dist(raw, self.pos) > self.radius * 2.8
        if self.jumped:
            self.cancel()
        return tuple(round(x) for x in self.pos)

    def dwell(self, t, point, seconds):
        if self.blocked is not None:
            if dist(point, self.blocked) < self.radius * 1.65:
                self.away = None
                return Aim(point, 0, locked=True)
            if self.away is None:
                self.away = t
            if t - self.away < .16:
                return Aim(point, 0)
            self.blocked = self.away = None
        if self.anchor is None or dist(point, self.anchor) > self.radius:
            self.anchor = point
            self.started = t
            self.count = 0
        self.count += 1
        progress = min(1., (t - self.started) / seconds, self.count / 6)
        if progress >= 1:
            self.blocked = point
            self.cancel()
            return Aim(point, 1, True, True)
        return Aim(point, progress)


class ChoiceTimer:
    """Timed gaze on a named overlay target. Leaving a button cancels it."""
    def __init__(self):
        self.clear()

    def clear(self):
        self.choice = self.last = self.start = None
        self.progress = 0.

    def update(self, t, choice, delay):
        if not choice:
            self.clear()
            return False
        if choice != self.choice or t - self.last > .21:
            self.start = t
            self.choice = choice
        self.last = t
        self.progress = min(1., (t - self.start) / delay)
        if self.progress >= 1:
            self.clear()
            return True
        return False
