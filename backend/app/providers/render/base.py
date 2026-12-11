"""RenderProvider interface: SceneGraph -> .blend + stills -> video.

Implementations: LocalBlenderProvider (Blender on this machine) and
RemoteBlenderProvider (Blender agent on a cloud box). Both leave the outputs
(preview_XX.png, video.mp4) in the job's local directory.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Callable, Optional

ProgressFn = Callable[[dict], None]


class RenderError(RuntimeError):
    pass


class RenderProvider(ABC):
    name = "base"

    @abstractmethod
    def build(self, job_id: str, graph_path: Path, job_dir: Path, on_progress: Optional[ProgressFn] = None) -> dict:
        """Create the scene (.blend) and storyboard stills. Returns {'files': [...], ...}."""

    @abstractmethod
    def render(self, job_id: str, job_dir: Path, overrides: dict, on_progress: Optional[ProgressFn] = None) -> dict:
        """Render the saved scene to video.mp4. Returns {'files': [...], ...}."""

    @abstractmethod
    def health(self) -> dict:
        ...
