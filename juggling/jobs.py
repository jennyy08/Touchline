"""Small, durable job records for the single-process localhost worker.

The source and result files live beside each record. Atomic replacement prevents a
crash from leaving half-written metadata. This is deliberately not a distributed
queue: run one Uvicorn worker for this local application.
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import re

JOB_ID = re.compile(r"^[0-9a-f]{32}$")
ACTIVE = {"queued", "loading_models", "reading_scene", "analyzing", "counting"}
TERMINAL = {"complete", "error", "cancelled"}
STATUS = {"queued": "queued", "loading_models": "processing", "reading_scene": "processing",
          "analyzing": "processing",
          "counting": "processing", "complete": "completed", "error": "failed",
          "cancelled": "cancelled"}


def folder(root: Path, job_id: str) -> Path:
    if not JOB_ID.fullmatch(job_id):
        raise ValueError("Invalid job ID.")
    return root / job_id


def save(root: Path, state: dict) -> None:
    state["status"] = STATUS[state["stage"]]
    now = datetime.now(timezone.utc).isoformat()
    state.setdefault("created_at", now)
    state["updated_at"] = now
    target = folder(root, state["id"])
    target.mkdir(parents=True, exist_ok=True)
    path = target / "job.json"
    temporary = target / "job.json.tmp"
    with temporary.open("w", encoding="utf-8") as file:
        json.dump(state, file, ensure_ascii=False)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, path)


def load(root: Path, job_id: str) -> dict | None:
    path = folder(root, job_id) / "job.json"
    if not path.exists():
        return None
    state = json.loads(path.read_text(encoding="utf-8"))
    state.setdefault("status", STATUS[state["stage"]])
    return state


def recover(root: Path) -> dict[str, dict]:
    """Mark interrupted work retryable; never misreport a partial result as done."""
    root.mkdir(parents=True, exist_ok=True)
    found = {}
    for path in root.glob("*/job.json"):
        try:
            state = load(root, path.parent.name)
            if state is None:
                continue
            if state.get("stage") in ACTIVE:
                state.update(stage="error", error="Server stopped during analysis. Retry this job.")
                save(root, state)
            elif state.get("stage") == "complete" and not all(
                (path.parent / name).is_file() for name in ("result.json", "playback.mp4")
            ):
                state.update(stage="error", error="Completed job files are missing. Retry this job.")
                save(root, state)
            found[state["id"]] = state
        except (ValueError, OSError, json.JSONDecodeError, KeyError):
            # One damaged record must not prevent access to the other jobs.
            continue
    return found
