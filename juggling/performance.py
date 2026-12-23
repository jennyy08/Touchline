"""Low-overhead phase timers for reproducible local video benchmarks."""
from collections import defaultdict
from contextlib import contextmanager
import os
import resource
import sys
import time


class Performance:
    def __init__(self):
        self.wall_start = time.perf_counter()
        self.cpu_start = time.process_time()
        self.phases = defaultdict(lambda: [0.0, 0])

    @contextmanager
    def phase(self, name):
        started = time.perf_counter()
        try:
            yield
        finally:
            item = self.phases[name]
            item[0] += time.perf_counter() - started
            item[1] += 1

    def report(self, frames):
        wall = time.perf_counter() - self.wall_start
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        # macOS reports bytes; Linux reports KiB. This is process peak, not job delta.
        peak_mb = peak / (1024 * 1024 if sys.platform == 'darwin' else 1024)
        cpu = time.process_time() - self.cpu_start
        return {'wall_seconds': wall, 'cpu_seconds': cpu,
                'cpu_percent_of_one_core': 100 * cpu / wall if wall else None,
                'effective_fps': frames / wall if wall else None,
                'peak_process_rss_mb': peak_mb,
                'phase_seconds': {name: round(value[0], 6) for name, value in self.phases.items()},
                'phase_calls': {name: value[1] for name, value in self.phases.items()},
                'pid': os.getpid()}
