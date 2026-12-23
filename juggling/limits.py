"""Validated local resource limits; override with positive environment variables."""
from dataclasses import dataclass
import os


def positive_int(name, default):
    raw = os.environ.get(name, str(default))
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f'{name} must be a positive integer.') from exc
    if value <= 0:
        raise ValueError(f'{name} must be a positive integer.')
    return value


@dataclass(frozen=True)
class Limits:
    upload_mb: int
    duration_seconds: int
    max_pixels: int
    max_frames: int
    max_pending_jobs: int

    @classmethod
    def from_env(cls):
        return cls(positive_int('TOUCHLINE_MAX_UPLOAD_MB', 250),
                   positive_int('TOUCHLINE_MAX_DURATION_SECONDS', 180),
                   positive_int('TOUCHLINE_MAX_PIXELS', 3840 * 2160),
                   positive_int('TOUCHLINE_MAX_FRAMES', 12000),
                   positive_int('TOUCHLINE_MAX_PENDING_JOBS', 4))
