"""Blender agent: a tiny HTTP service that runs on the Blender (cloud) machine.

The web backend sends it a SceneGraph; it runs Blender headless via runner.py and
streams progress back as NDJSON. Outputs stay on this machine under AGENT_WORK_DIR
and are downloaded by the backend through /jobs/{id}/files/{name}.

Run on the Blender machine:
    pip install fastapi uvicorn
    set BLENDER_PATH, BLENDER_AGENT_TOKEN (and optionally AGENT_WORK_DIR)
    uvicorn blender_worker.agent:app --host 0.0.0.0 --port 8765
"""
from __future__ import annotations

import json
import os
import queue
import re
import threading
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, StreamingResponse

from .runner import BlenderError, blender_version, build_scene, render_video

BLENDER_PATH = os.environ.get("BLENDER_PATH", "blender")
TOKEN = os.environ.get("BLENDER_AGENT_TOKEN", "")
WORK = Path(os.environ.get("AGENT_WORK_DIR", "./agent_work")).resolve()
JOB_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
FILE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,128}$")

app = FastAPI(title="Nelavista Blender Agent")
_lock = threading.Lock()  # one Blender at a time on this box


def auth(x_agent_token: str = Header(default="")):
    if not TOKEN or x_agent_token != TOKEN:
        raise HTTPException(401, "bad or missing X-Agent-Token")


def job_dir(job_id: str) -> Path:
    if not JOB_RE.match(job_id):
        raise HTTPException(400, "invalid job id")
    d = WORK / job_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def _stream(fn):
    """Run fn(on_progress) in a thread and stream progress + result as NDJSON."""
    q: queue.Queue = queue.Queue()

    def work():
        with _lock:
            try:
                q.put({"result": fn(lambda p: q.put({"progress": p}))})
            except BlenderError as e:
                q.put({"error": str(e)})
            except Exception as e:  # pragma: no cover
                q.put({"error": f"{type(e).__name__}: {e}"})
        q.put(None)

    threading.Thread(target=work, daemon=True).start()

    def gen():
        while True:
            item = q.get()
            if item is None:
                return
            yield json.dumps(item) + "\n"

    return StreamingResponse(gen(), media_type="application/x-ndjson")


@app.get("/health")
def health():
    return {"ok": True, "blender": blender_version(BLENDER_PATH), "busy": _lock.locked()}


@app.post("/jobs/{job_id}/build", dependencies=[Depends(auth)])
def build(job_id: str, graph: dict):
    d = job_dir(job_id)
    gpath = d / "scene_graph.json"
    gpath.write_text(json.dumps(graph), encoding="utf-8")
    return _stream(lambda cb: build_scene(BLENDER_PATH, gpath, d, log_path=d / "blender.log", on_progress=cb))


@app.post("/jobs/{job_id}/render", dependencies=[Depends(auth)])
def render(job_id: str, overrides: dict):
    d = job_dir(job_id)
    return _stream(lambda cb: render_video(BLENDER_PATH, d, overrides, log_path=d / "blender.log", on_progress=cb))


@app.get("/jobs/{job_id}/files/{name}", dependencies=[Depends(auth)])
def get_file(job_id: str, name: str):
    if not FILE_RE.match(name):
        raise HTTPException(400, "invalid file name")
    p = job_dir(job_id) / name
    if not p.is_file():
        raise HTTPException(404, "not found")
    return FileResponse(p)
