from __future__ import annotations

from pathlib import Path
from typing import Optional

from blender_worker import runner

from .base import ProgressFn, RenderError, RenderProvider


class LocalBlenderProvider(RenderProvider):
    name = "local"

    def __init__(self, blender_path: str):
        self.blender_path = blender_path

    def build(self, job_id: str, graph_path: Path, job_dir: Path, on_progress: Optional[ProgressFn] = None) -> dict:
        try:
            return runner.build_scene(self.blender_path, graph_path, job_dir,
                                      log_path=job_dir / "blender.log", on_progress=on_progress)
        except runner.BlenderError as e:
            raise RenderError(str(e)) from e

    def render(self, job_id: str, job_dir: Path, overrides: dict, on_progress: Optional[ProgressFn] = None) -> dict:
        try:
            return runner.render_video(self.blender_path, job_dir, overrides,
                                       log_path=job_dir / "blender.log", on_progress=on_progress)
        except runner.BlenderError as e:
            raise RenderError(str(e)) from e

    def health(self) -> dict:
        version = runner.blender_version(self.blender_path)
        return {"provider": self.name, "ok": version is not None, "blender": version,
                "path": runner.resolve_blender(self.blender_path)}
