"""FastAPI backend for ReelForge dashboard (Option 1, Option 2, Batch & Live Render Queue)."""

from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from reelforge.config import (
    AVAILABLE_VOICES,
    DEFAULT_VOICE,
    LOGO_SVG_PATH,
    MUSIC_DIR,
    OUTPUT_DIR,
    SCRIPTS_DIR,
    ensure_dirs,
)
from reelforge.generator import generate_three_scripts
from reelforge.models import Script, list_all_batches, list_all_scripts, load_script, now_iso, save_script
from reelforge.parser import parse_script_input
from reelforge.pipeline import render_script

ensure_dirs()

app = FastAPI(title="ReelForge Dashboard", version="0.1.0")
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent / "templates"))

# Single worker executor ensures FFmpeg encodes cleanly without CPU thrashing
_EXECUTOR = ThreadPoolExecutor(max_workers=1)
_JOBS: dict[str, dict[str, Any]] = {}


class TopicRequest(BaseModel):
    topic: str
    voice: str = DEFAULT_VOICE


class ApproveRequest(BaseModel):
    script: dict[str, Any]
    render_now: bool = True


class FullScriptRequest(BaseModel):
    raw_script: str
    title: str | None = None
    voice: str = DEFAULT_VOICE
    music: str | None = None
    render_now: bool = True


class BatchRenderRequest(BaseModel):
    script_ids: list[str] = []


def _enqueue_render(script: Script, script_path: Path) -> str:
    job_id = uuid.uuid4().hex[:10]
    _JOBS[job_id] = {
        "job_id": job_id,
        "script_id": script.id,
        "title": script.title,
        "status": "queued",
        "step": "queued",
        "percent": 0,
        "message": "Queued for rendering...",
        "output_file": None,
        "duration_sec": None,
        "tts_provider": None,
        "error": None,
        "created_at": now_iso(),
    }

    def _worker() -> None:
        job = _JOBS[job_id]
        job["status"] = "running"

        def on_progress(step: str, pct: int, msg: str) -> None:
            job["step"] = step
            job["percent"] = pct
            job["message"] = msg

        try:
            res = render_script(script, script_path=script_path, on_progress=on_progress)
            job["status"] = "done"
            job["step"] = "done"
            job["percent"] = 100
            job["message"] = f"Ready: {res.output_mp4.name}"
            job["output_file"] = res.output_mp4.name
            job["duration_sec"] = res.duration_sec
            job["tts_provider"] = res.tts_provider
        except Exception as exc:
            job["status"] = "failed"
            job["step"] = "error"
            job["error"] = str(exc)
            job["message"] = f"Error: {exc}"

    _EXECUTOR.submit(_worker)
    return job_id


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "index.html", {"default_voice": DEFAULT_VOICE})


@app.get("/claude.svg")
def serve_logo() -> FileResponse:
    if not LOGO_SVG_PATH.exists():
        raise HTTPException(status_code=404, detail="claude.svg not found")
    return FileResponse(LOGO_SVG_PATH, media_type="image/svg+xml")


@app.get("/api/state")
def api_state() -> dict[str, Any]:
    ensure_dirs()
    outputs = []
    for mp4 in sorted(OUTPUT_DIR.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True):
        stat = mp4.stat()
        outputs.append(
            {
                "filename": mp4.name,
                "size_kb": round(stat.st_size / 1024, 1),
                "url": f"/output/{mp4.name}",
            }
        )
    music_tracks = [p.name for p in sorted(MUSIC_DIR.glob("*.mp3"))]
    jobs_list = sorted(_JOBS.values(), key=lambda j: j["created_at"], reverse=True)[:20]
    return {
        "scripts": list_all_scripts(),
        "batches": list_all_batches()[:10],
        "jobs": jobs_list,
        "outputs": outputs,
        "voices": [{"id": vid, "label": vlabel} for vid, vlabel in AVAILABLE_VOICES],
        "music_tracks": music_tracks,
    }


@app.post("/api/topic")
def api_topic(req: TopicRequest) -> dict[str, Any]:
    topic = req.topic.strip()
    if not topic:
        raise HTTPException(status_code=400, detail="Topic is required.")
    batch_id, options = generate_three_scripts(topic, voice=req.voice or DEFAULT_VOICE)
    return {
        "batch_id": batch_id,
        "topic": topic,
        "options": [opt.to_dict() | {"estimated_duration": opt.estimated_duration()} for opt in options],
    }


@app.post("/api/approve")
def api_approve(req: ApproveRequest) -> dict[str, Any]:
    script = Script.from_dict(req.script)
    script.status = "approved"
    saved_path = save_script(script)
    job_id = _enqueue_render(script, saved_path) if req.render_now else None
    return {
        "script": script.to_dict(),
        "script_path": str(saved_path),
        "job_id": job_id,
    }


@app.post("/api/script")
def api_full_script(req: FullScriptRequest) -> dict[str, Any]:
    if not req.raw_script.strip():
        raise HTTPException(status_code=400, detail="Script text cannot be empty.")
    try:
        script = parse_script_input(
            req.raw_script,
            title=req.title or None,
            voice=req.voice or DEFAULT_VOICE,
            music=req.music or None,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not parse script: {exc}") from exc

    script.status = "approved"
    saved_path = save_script(script)
    job_id = _enqueue_render(script, saved_path) if req.render_now else None
    return {
        "script": script.to_dict(),
        "script_path": str(saved_path),
        "job_id": job_id,
    }


@app.post("/api/render/{script_id}")
def api_render_script(script_id: str) -> dict[str, Any]:
    target = SCRIPTS_DIR / f"{script_id}.json"
    if not target.exists():
        raise HTTPException(status_code=404, detail=f"Script {script_id!r} not found.")
    script = load_script(target)
    if script.status == "pending":
        script.status = "approved"
        save_script(script, target)
    job_id = _enqueue_render(script, target)
    return {"job_id": job_id, "script_id": script.id}


@app.post("/api/batch")
def api_batch(req: BatchRenderRequest) -> dict[str, Any]:
    job_ids: list[str] = []
    if req.script_ids:
        paths = [SCRIPTS_DIR / f"{sid}.json" for sid in req.script_ids]
    else:
        paths = sorted(SCRIPTS_DIR.glob("*.json"))

    for path in paths:
        if not path.exists():
            continue
        script = load_script(path)
        if not req.script_ids and script.status not in {"approved", "pending"}:
            continue
        if script.status == "pending":
            script.status = "approved"
            save_script(script, path)
        job_ids.append(_enqueue_render(script, path))

    return {"queued": len(job_ids), "job_ids": job_ids}


@app.get("/api/jobs/{job_id}")
def api_job_status(job_id: str) -> dict[str, Any]:
    job = _JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return job


@app.get("/output/{filename}")
def serve_output(filename: str) -> FileResponse:
    safe_name = Path(filename).name
    target = OUTPUT_DIR / safe_name
    if not target.exists() or target.suffix.lower() != ".mp4":
        raise HTTPException(status_code=404, detail="MP4 file not found.")
    return FileResponse(target, media_type="video/mp4", filename=safe_name)
