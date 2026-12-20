"""Media storage boundary. Analysis always works in a local staging directory.

A future blob adapter can download the source into that staging directory,
publish outputs after success, and cache playback for FileResponse. Job metadata
is a separate concern in jobs.py (or a future relational store).
"""
from pathlib import Path
import shutil
from typing import Protocol
from .jobs import folder


class MediaStore(Protocol):
    def workspace(self, job_id: str) -> Path: ...
    def source(self, job_id: str) -> Path: ...
    def restore_source(self, job_id: str) -> Path: ...
    def clear_outputs(self, job_id: str) -> None: ...
    def publish(self, job_id: str) -> None: ...
    def read_result(self, job_id: str) -> str: ...
    def playback(self, job_id: str) -> Path: ...
    def has_outputs(self, job_id: str) -> bool: ...
    def delete(self, job_id: str) -> None: ...


class LocalMediaStore:
    def __init__(self, root: Path):
        self.root = root

    def workspace(self, job_id: str) -> Path:
        return folder(self.root, job_id)

    def source(self, job_id: str) -> Path:
        return self.workspace(job_id) / 'source.video'

    def restore_source(self, job_id: str) -> Path:
        return self.source(job_id)

    def clear_outputs(self, job_id: str) -> None:
        for name in ('result.json', 'playback.mp4'):
            (self.workspace(job_id) / name).unlink(missing_ok=True)

    def publish(self, job_id: str) -> None:
        # Files already persist on local disk. A remote adapter would upload here.
        pass

    def read_result(self, job_id: str) -> str:
        return (self.workspace(job_id) / 'result.json').read_text(encoding='utf-8')

    def playback(self, job_id: str) -> Path:
        return self.workspace(job_id) / 'playback.mp4'

    def has_outputs(self, job_id: str) -> bool:
        result = self.workspace(job_id) / 'result.json'
        playback = self.playback(job_id)
        return (result.is_file() and result.stat().st_size > 0 and
                playback.is_file() and playback.stat().st_size > 0)

    def delete(self, job_id: str) -> None:
        shutil.rmtree(self.workspace(job_id))
