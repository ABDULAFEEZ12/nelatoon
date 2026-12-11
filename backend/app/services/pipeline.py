"""The production pipeline: prompt -> plan -> scene graph -> Blender scene -> video.

One background worker thread processes jobs in order (one Blender at a time is
right for a single operator and a single render box). Every step writes its
output into data/jobs/<job_id>/, so a failed job can be retried from the step
that failed without redoing earlier work.

Job folder layout:
    plan.json          AI director output (ScenePlan)
    scene_graph.json   compiled geometry for Blender
    scene.blend        Blender scene (local provider) / on the agent (remote)
    preview_XX.png     storyboard still per shot
    video.mp4          rendered animation
    job.log            pipeline log;  blender.log  raw Blender output
"""
from __future__ import annotations

import json
import logging
import queue
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from ..config import Settings
from ..core import style
from ..core.compiler import QUALITY, compile_plan, render_resolution
from ..core.plan_schema import ScenePlan
from ..core.plan_validation import sanitize_plan
from ..db import JobStore
from ..providers.ai import AIProviderError, get_ai_provider
from ..providers.ai.mock_provider import smoke_test_plan
from ..providers.render import RenderError, get_render_provider

log = logging.getLogger("nelavista.pipeline")


def new_job_id() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]


class Pipeline:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.jobs_dir = settings.data_dir / "jobs"
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.store = JobStore(settings.data_dir / "nelavista.db")
        self.render_provider = get_render_provider(settings)
        self._ai = None
        self._q: queue.Queue = queue.Queue()
        n = self.store.fail_interrupted()
        if n:
            log.warning("%d job(s) were interrupted by a restart and marked failed", n)
        threading.Thread(target=self._worker, name="pipeline-worker", daemon=True).start()

    # ------------------------------------------------------------ helpers
    @property
    def ai(self):
        if self._ai is None:
            kw = {"model": self.settings.anthropic_model, "effort": self.settings.anthropic_effort,
                  "api_key": self.settings.anthropic_api_key} if self.settings.ai_provider == "anthropic" else {}
            self._ai = get_ai_provider(self.settings.ai_provider, **kw)
        return self._ai

    def job_dir(self, job_id: str) -> Path:
        d = self.jobs_dir / job_id
        d.mkdir(parents=True, exist_ok=True)
        return d

    def jlog(self, job_id: str, msg: str, level: int = logging.INFO) -> None:
        log.log(level, "[%s] %s", job_id, msg)
        with open(self.job_dir(job_id) / "job.log", "a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%H:%M:%S} {logging.getLevelName(level)} {msg}\n")

    def set(self, job_id: str, **fields) -> None:
        self.store.update(job_id, **fields)
        if "message" in fields:
            self.jlog(job_id, f"{fields.get('status', '')} {fields['message']}".strip())

    # ------------------------------------------------------------ public API
    def submit(self, project_name: str, prompt: str, mode: str, aspect_ratio: str, duration_s: Optional[float]) -> dict:
        job_id = new_job_id()
        job = self.store.create(id=job_id, project_name=project_name, prompt=prompt, mode=mode,
                                aspect_ratio=aspect_ratio, duration_s=duration_s, message="Queued")
        self.jlog(job_id, f"created mode={mode} ai={self.settings.ai_provider} render={self.render_provider.name}")
        self._q.put(("generate", job_id, {}))
        return job

    def request_render(self, job_id: str, quality: str) -> None:
        self.set(job_id, status="render_queued", quality=quality, progress=0, error=None, failed_step=None,
                 message=f"Queued {quality} render")
        self._q.put(("render", job_id, {"quality": quality}))

    def retry(self, job_id: str, regenerate_plan: bool = False) -> None:
        job = self.store.get(job_id)
        if job is None:
            raise KeyError(job_id)
        if job["failed_step"] == "render":
            self.request_render(job_id, job["quality"] or "preview")
            return
        if regenerate_plan:
            (self.job_dir(job_id) / "plan.json").unlink(missing_ok=True)
        self.set(job_id, status="queued", error=None, failed_step=None, progress=0, message="Queued (retry)")
        self._q.put(("generate", job_id, {}))

    def load_plan(self, job_id: str) -> Optional[dict]:
        p = self.job_dir(job_id) / "plan.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    # ------------------------------------------------------------ worker
    def _worker(self) -> None:
        while True:
            kind, job_id, args = self._q.get()
            try:
                if kind == "generate":
                    self._generate(job_id)
                else:
                    self._render(job_id, args["quality"])
            except (AIProviderError, RenderError, ValueError) as e:
                self._fail(job_id, kind, str(e))
            except Exception as e:  # unexpected: keep the worker alive, record the trace
                log.exception("job %s crashed", job_id)
                self._fail(job_id, kind, f"{type(e).__name__}: {e}")

    def _fail(self, job_id: str, step: str, error: str) -> None:
        self.jlog(job_id, f"FAILED during {step}: {error}", logging.ERROR)
        self.store.update(job_id, status="failed", failed_step=step, error=error, message="Failed")

    def _progress_cb(self, job_id: str, base: float, span: float):
        def cb(p: dict) -> None:
            done, total = p.get("done"), p.get("total")
            frac = (done / total) if done is not None and total else 0.0
            msg = p.get("message") or (f"{p.get('stage')} {done}/{total}" if total else p.get("stage", ""))
            self.store.update(job_id, progress=round(base + span * frac, 3), message=msg)
            if p.get("message") or (done in (0, total)):
                self.jlog(job_id, f"blender: {msg}")
        return cb

    def _generate(self, job_id: str) -> None:
        job = self.store.get(job_id)
        d = self.job_dir(job_id)
        plan_path = d / "plan.json"
        t0 = time.time()

        if plan_path.exists():
            plan = ScenePlan.model_validate_json(plan_path.read_text(encoding="utf-8"))
            self.set(job_id, status="planning", progress=0.1, message="Reusing existing plan")
        else:
            self.set(job_id, status="planning", progress=0.05,
                     message="Building smoke-test plan" if job["mode"] == "smoke" else f"AI director ({self.ai.name}) is planning")
            if job["mode"] == "smoke":
                plan = smoke_test_plan()
            else:
                plan = self.ai.generate_plan(job["prompt"], aspect_ratio=job["aspect_ratio"],
                                             target_duration_s=job["duration_s"])
            if plan.aspect_ratio != job["aspect_ratio"]:
                self.jlog(job_id, f"plan aspect {plan.aspect_ratio} overridden by job aspect {job['aspect_ratio']}")
                plan.aspect_ratio = job["aspect_ratio"]
            plan, warnings = sanitize_plan(plan, target_duration_s=job["duration_s"])
            for w in warnings:
                self.jlog(job_id, f"plan warning: {w}", logging.WARNING)
            plan_path.write_text(plan.model_dump_json(indent=2), encoding="utf-8")
            self.jlog(job_id, f"plan ready: '{plan.title}' {len(plan.shots)} shots, {plan.duration_s:.1f}s "
                              f"in {time.time() - t0:.1f}s")

        graph = compile_plan(plan, job_id, quality="preview", engine=self.settings.render_engine,
                             asset_quality=self.settings.asset_quality)
        graph_path = d / "scene_graph.json"
        graph_path.write_text(graph.model_dump_json(indent=1), encoding="utf-8")
        self.jlog(job_id, f"scene graph: {len(graph.objects)} objects, {len(graph.lights)} lights, "
                          f"{len(graph.cameras)} cameras, {graph.render.frame_end} frames, {graph.render.resolution}")
        for line in graph.diagnostics:
            bad = any(k in line for k in ("VIOLATED", "OVERLAP", "OUTSIDE", "PROBLEMS", "not satisfied", "touches", "below"))
            self.jlog(job_id, f"check: {line}", logging.WARNING if bad else logging.INFO)

        self.set(job_id, status="building", progress=0.2, message="Blender is building the scene")
        for old in d.glob("preview_*.png"):
            old.unlink()
        result = self.render_provider.build(job_id, graph_path, d, self._progress_cb(job_id, 0.2, 0.8))
        self.set(job_id, status="ready", progress=1.0,
                 message=f"Scene ready ({result.get('blender', 'blender')}, {result.get('seconds', '?')}s)")

    def _render(self, job_id: str, quality: str) -> None:
        job = self.store.get(job_id)
        q = QUALITY.get(quality, QUALITY["preview"])
        # final renders raise geometry/material quality on the same scene.blend
        aq = "cinematic" if quality == "final" else self.settings.asset_quality
        sq = style.quality(aq)
        eevee = "EEVEE" in self.settings.render_engine.upper()
        overrides = {"resolution": render_resolution(job["aspect_ratio"], quality),
                     "samples": sq["eevee_samples"] if eevee else sq["cycles_samples"],
                     "engine": self.settings.render_engine, "quality": sq}
        self.set(job_id, status="rendering", progress=0.0, message=f"Rendering {quality} {overrides['resolution']}")
        d = self.job_dir(job_id)
        (d / "video.mp4").unlink(missing_ok=True)
        result = self.render_provider.render(job_id, d, overrides, self._progress_cb(job_id, 0.0, 1.0))
        self.set(job_id, status="done", progress=1.0,
                 message=f"Rendered {result.get('frames', '?')} frames in {result.get('seconds', '?')}s")

    # ------------------------------------------------------------ views
    def describe(self, job_id: str) -> Optional[dict]:
        job = self.store.get(job_id)
        if job is None:
            return None
        d = self.job_dir(job_id)
        job["files"] = sorted(p.name for p in d.iterdir() if p.is_file())
        job["previews"] = sorted(p.name for p in d.glob("preview_*.png"))
        job["has_video"] = (d / "video.mp4").exists()
        job["plan"] = self.load_plan(job_id)
        logf = d / "job.log"
        job["log_tail"] = logf.read_text(encoding="utf-8").splitlines()[-40:] if logf.exists() else []
        return job
