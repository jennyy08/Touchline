"""Local single-worker HTTP adapter. Analysis itself does not know about HTTP."""
from concurrent.futures import ThreadPoolExecutor
from collections import deque
from pathlib import Path
import json
import os
import threading
import uuid
from fastapi import FastAPI, File, HTTPException, UploadFile, Form, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from .pipeline import analyze
from .config import Config
from .dribbling import DrillSetup
from . import jobs as job_store
from .limits import Limits
from .logging_config import job_logger
from .storage import LocalMediaStore

ROOT = Path(__file__).resolve().parents[1]
JOB_ROOT = Path(os.environ.get("TOUCHLINE_JOB_DIR", ROOT / ".runtime" / "jobs"))
app = FastAPI(title="Touchline · local juggling lab")
executor = ThreadPoolExecutor(max_workers=1)
lock = threading.Lock()
jobs = job_store.recover(JOB_ROOT)
cancel_requests = set()
busy = False
live_active = False
active_job_id = None
pending = deque()
uploads_in_progress = 0
MAX_PENDING = Limits.from_env().max_pending_jobs
logger = job_logger()
MAX_BYTES = Limits.from_env().upload_mb * 1024 * 1024


def media():
    # Construct per call so tests and local configuration can switch JOB_ROOT.
    return LocalMediaStore(JOB_ROOT)


class JobCancelled(Exception):
    pass


def run_job(job_id, source, drill_setup=None, drill="juggling"):
    global busy, active_job_id
    def progress(**state):
        with lock:
            if job_id in cancel_requests:
                raise JobCancelled()
            previous_stage = jobs[job_id]["stage"]
            jobs[job_id].update(state)
            jobs[job_id]["status"] = job_store.STATUS[jobs[job_id]["stage"]]
            if state.get("stage") != previous_stage or state.get("frames", 0) % 30 == 0:
                job_store.save(JOB_ROOT, jobs[job_id])
            if state.get("stage") != previous_stage:
                logger.info("Job stage changed", extra={"job_id": job_id, "stage": state["stage"]})
    try:
        progress(stage="loading_models")
        # A retry must not inherit partial artifacts from its previous attempt.
        media().clear_outputs(job_id)
        options = {"drill": drill}
        if drill_setup is not None:
            options["drill_setup"] = drill_setup
        analyze(source, media().workspace(job_id), ROOT / "models", progress=progress, **options)
        if not media().has_outputs(job_id):
            raise RuntimeError("Analysis returned without its result or playback file.")
        try:
            json.loads(media().read_result(job_id))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError("Analysis produced an unreadable result. Retry this job.") from exc
        media().publish(job_id)
        progress(stage="complete")
    except JobCancelled:
        with lock:
            jobs[job_id].update(stage="cancelled", error="Analysis cancelled.")
            job_store.save(JOB_ROOT, jobs[job_id])
            logger.info("Job cancelled", extra={"job_id": job_id, "stage": "cancelled"})
    except Exception as exc:
        logger.exception("Analysis failed", extra={"job_id": job_id, "stage": "error"})
        with lock:
            jobs[job_id].update(stage="error", error=str(exc) if isinstance(exc, ValueError) else
                "Analysis failed unexpectedly. Check the server terminal for details; try a shorter MP4.")
            job_store.save(JOB_ROOT, jobs[job_id])
    finally:
        with lock:
            cancel_requests.discard(job_id)
            busy = False
            active_job_id = None
            schedule_next_locked()


def schedule_next_locked():
    """Call with lock held. The executor serializes all CV work, including live."""
    global busy, active_job_id
    while not busy and not live_active and pending:
        job_id = pending.popleft()
        state = jobs[job_id]
        try:
            setup = DrillSetup.model_validate(state["setup"]) if state.get("setup") else None
            source = media().restore_source(job_id)
            if not source.is_file():
                raise ValueError("The source video is missing. Upload it again.")
            busy = True
            active_job_id = job_id
            executor.submit(run_job, job_id, source, setup, state["drill"])
            return
        except Exception as exc:
            busy = False
            active_job_id = None
            state.update(stage="error", error=str(exc))
            job_store.save(JOB_ROOT, state)
            logger.exception("Could not start queued job", extra={"job_id": job_id, "stage": "error"})


def claim_analysis():
    global busy, live_active
    with lock:
        if busy or pending or uploads_in_progress:
            return False
        busy = True
        live_active = True
        return True


def release_analysis():
    global busy, live_active
    with lock:
        busy = False
        live_active = False
        schedule_next_locked()


@app.post("/api/jobs", status_code=202)
async def create_job(file: UploadFile = File(...), drill: str = Form("juggling"), setup: str = Form("{}")):
    global uploads_in_progress
    if drill not in ("juggling", "side_to_side", "toe_taps", "close_control"):
        await file.close()
        raise HTTPException(422, "Unknown drill.")
    if not (file.filename or "").lower().endswith((".mov", ".mp4", ".m4v")):
        await file.close()
        raise HTTPException(415, "Choose a MOV or MP4 video file.")
    drill_setup = None
    if drill in ("side_to_side", "close_control"):
        try:
            drill_setup = DrillSetup.model_validate_json(setup)
            if drill == "close_control" and drill_setup.markers is None:
                raise ValueError("Select both markers before analysis.")
        except ValueError as exc:
            await file.close()
            raise HTTPException(422, f"Invalid practice setup: {exc}")
    with lock:
        if live_active or (busy and active_job_id is None):
            raise HTTPException(409, "A live session is running. Stop it before uploading.")
        if len(pending) + uploads_in_progress >= MAX_PENDING:
            raise HTTPException(429, "The local job queue is full. Try again after a job finishes.")
        uploads_in_progress += 1
    job_id = uuid.uuid4().hex
    folder = media().workspace(job_id)
    source = media().source(job_id)
    size = 0
    try:
        folder.mkdir()
        with source.open("wb") as target:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise HTTPException(413, f"Video exceeds {MAX_BYTES // (1024 * 1024)} MB. Trim or compress it and retry.")
                target.write(chunk)
        if not size:
            raise HTTPException(400, "The uploaded file is empty.")
        with lock:
            jobs[job_id] = {"id": job_id, "name": Path(file.filename or "Video").name,
                            "drill": drill, "setup": drill_setup.model_dump() if drill_setup else None,
                            "stage": "queued", "frames": 0, "total": 0, "attempt": 1}
            job_store.save(JOB_ROOT, jobs[job_id])
            pending.append(job_id)
            schedule_next_locked()
    except BaseException:
        source.unlink(missing_ok=True)
        raise
    finally:
        with lock:
            uploads_in_progress -= 1
        await file.close()
    return {"id": job_id}


def get_job(job_id):
    try:
        job_store.folder(JOB_ROOT, job_id)
    except ValueError:
        raise HTTPException(404, "Job not found.")
    with lock:
        job = jobs.get(job_id) or job_store.load(JOB_ROOT, job_id)
        if job is None:
            raise HTTPException(404, "Job not found.")
        return dict(job)


@app.post("/api/jobs/{job_id}/cancel")
def cancel(job_id: str):
    with lock:
        state = jobs.get(job_id)
        if state is None:
            raise HTTPException(404, "Job not found.")
        if state["stage"] in job_store.TERMINAL:
            raise HTTPException(409, "This job has already finished.")
        if job_id in pending:
            pending.remove(job_id)
            state.update(stage="cancelled", error="Analysis cancelled before it started.")
            job_store.save(JOB_ROOT, state)
        else:
            cancel_requests.add(job_id)
        return {"id": job_id, "cancellation_requested": True}


@app.post("/api/jobs/{job_id}/retry", status_code=202)
def retry(job_id: str):
    with lock:
        state = jobs.get(job_id) or job_store.load(JOB_ROOT, job_id)
        if state is None:
            raise HTTPException(404, "Job not found.")
        if state["stage"] not in ("error", "cancelled"):
            raise HTTPException(409, "Only failed or cancelled jobs can be retried.")
        if live_active or (busy and active_job_id is None):
            raise HTTPException(409, "A live session is running. Stop it before retrying.")
        if len(pending) + uploads_in_progress >= MAX_PENDING:
            raise HTTPException(429, "The local job queue is full. Try again later.")
        source = media().restore_source(job_id)
        if not source.is_file():
            raise HTTPException(410, "The source video is missing. Upload it again.")
        setup = DrillSetup.model_validate(state["setup"]) if state.get("setup") else None
        state.update(stage="queued", frames=0, total=0, error=None,
                     attempt=state.get("attempt", 1) + 1)
        jobs[job_id] = state
        job_store.save(JOB_ROOT, state)
        pending.append(job_id)
        schedule_next_locked()
    return {"id": job_id}


@app.get("/api/jobs/{job_id}")
def status(job_id: str):
    return get_job(job_id)


@app.get("/api/jobs")
def list_jobs(limit: int = Query(default=50, ge=1, le=100)):
    with lock:
        recent = sorted(jobs.values(), key=lambda state: state.get("updated_at", ""), reverse=True)
        return {"jobs": [dict(state) for state in recent[:limit]]}


@app.delete("/api/jobs/{job_id}", status_code=204)
def delete_job(job_id: str):
    try:
        job_store.folder(JOB_ROOT, job_id)  # Validate before any filesystem operation.
    except ValueError:
        raise HTTPException(404, "Job not found.")
    with lock:
        state = jobs.get(job_id) or job_store.load(JOB_ROOT, job_id)
        if state is None:
            raise HTTPException(404, "Job not found.")
        if state["stage"] not in job_store.TERMINAL or active_job_id == job_id:
            raise HTTPException(409, "Wait for the job to finish before deleting it.")
        media().delete(job_id)
        jobs.pop(job_id, None)
        cancel_requests.discard(job_id)


@app.get("/api/jobs/{job_id}/result")
def result(job_id: str):
    if get_job(job_id)["stage"] != "complete":
        raise HTTPException(409, "The analysis is not complete.")
    try:
        return json.loads(media().read_result(job_id))
    except (OSError, json.JSONDecodeError):
        invalidate_job(job_id, "Saved analysis is unreadable. Retry this job.")


@app.get("/api/jobs/{job_id}/video")
def video(job_id: str):
    if get_job(job_id)["stage"] != "complete":
        raise HTTPException(409, "Playback is available after analysis completes.")
    playback = media().playback(job_id)
    try:
        valid = playback.is_file() and playback.stat().st_size > 0
    except OSError:
        valid = False
    if not valid:
        invalidate_job(job_id, "Saved playback is missing. Retry this job.")
    return FileResponse(playback, media_type="video/mp4")


def invalidate_job(job_id: str, message: str):
    with lock:
        state = jobs.get(job_id) or job_store.load(JOB_ROOT, job_id)
        if state is None:
            raise HTTPException(404, "Job not found.")
        state.update(stage="error", error=message)
        jobs[job_id] = state
        job_store.save(JOB_ROOT, state)
    raise HTTPException(409, message)


@app.get("/api/health")
def health():
    config = Config()
    return {"ok": True, "models_ready": all((ROOT / "models" / name).is_file()
             for name in (config.detector, config.pose_model, config.foot_model) if name)}


@app.get("/api/ready")
def ready():
    config = Config()
    missing = [name for name in (config.detector, config.pose_model, config.foot_model)
               if name and not (ROOT / "models" / name).is_file()]
    if missing:
        raise HTTPException(503, {"ready": False, "missing_models": missing})
    return {"ready": True}


from .live_api import make_router
app.include_router(make_router(claim_analysis, release_analysis, executor, ROOT / "models"))


if (ROOT / "frontend/dist").exists():
    app.mount("/", StaticFiles(directory=ROOT / "frontend/dist", html=True), name="frontend")
