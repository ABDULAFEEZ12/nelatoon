from __future__ import annotations

import re
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api")
FILE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,128}$")


class CreateJob(BaseModel):
    project_name: str = Field(default="Untitled", max_length=120)
    prompt: str = Field(default="", max_length=8000)
    mode: Literal["ai", "smoke"] = "ai"
    aspect_ratio: Literal["16:9", "9:16", "1:1"] = "16:9"
    duration_s: Optional[float] = Field(default=None, ge=2, le=120)


class RenderReq(BaseModel):
    quality: Literal["preview", "final"] = "preview"


class RetryReq(BaseModel):
    regenerate_plan: bool = False


def _pl(request: Request):
    return request.app.state.pipeline


def _job_or_404(request: Request, job_id: str) -> dict:
    job = _pl(request).describe(job_id)
    if job is None:
        raise HTTPException(404, "job not found")
    return job


@router.get("/health")
def health(request: Request):
    pl = _pl(request)
    return {"ai_provider": pl.settings.ai_provider, "render": pl.render_provider.health(),
            "engine": pl.settings.render_engine}


@router.get("/jobs")
def list_jobs(request: Request):
    return _pl(request).store.list()


@router.post("/jobs")
def create_job(body: CreateJob, request: Request):
    if body.mode == "ai" and not body.prompt.strip():
        raise HTTPException(400, "prompt is required")
    return _pl(request).submit(body.project_name.strip() or "Untitled", body.prompt.strip(), body.mode,
                               body.aspect_ratio, body.duration_s)


@router.get("/jobs/{job_id}")
def get_job(job_id: str, request: Request):
    return _job_or_404(request, job_id)


@router.post("/jobs/{job_id}/render")
def render_job(job_id: str, body: RenderReq, request: Request):
    job = _job_or_404(request, job_id)
    if job["status"] in ("queued", "planning", "building", "render_queued", "rendering"):
        raise HTTPException(409, f"job is busy ({job['status']})")
    if "scene_graph.json" not in job["files"]:
        raise HTTPException(409, "generate the scene first")
    _pl(request).request_render(job_id, body.quality)
    return {"ok": True}


@router.post("/jobs/{job_id}/retry")
def retry_job(job_id: str, body: RetryReq, request: Request):
    job = _job_or_404(request, job_id)
    if job["status"] != "failed" and not body.regenerate_plan:
        raise HTTPException(409, "only failed jobs can be retried")
    _pl(request).retry(job_id, body.regenerate_plan)
    return {"ok": True}


@router.get("/jobs/{job_id}/files/{name}")
def job_file(job_id: str, name: str, request: Request):
    if not FILE_RE.match(name) or not FILE_RE.match(job_id):
        raise HTTPException(400, "bad name")
    p = _pl(request).jobs_dir / job_id / name
    if not p.is_file():
        raise HTTPException(404, "not found")
    return FileResponse(p, headers={"Cache-Control": "no-store"})
