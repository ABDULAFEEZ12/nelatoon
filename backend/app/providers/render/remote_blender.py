"""Talks to blender_worker/agent.py running next to Blender on another machine."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import httpx

from .base import ProgressFn, RenderError, RenderProvider


class RemoteBlenderProvider(RenderProvider):
    name = "remote"

    def __init__(self, base_url: str, token: str):
        self.base_url = base_url.rstrip("/")
        self.headers = {"X-Agent-Token": token}

    def _run(self, path: str, body: dict, job_id: str, job_dir: Path, on_progress: Optional[ProgressFn]) -> dict:
        result = None
        try:
            with httpx.Client(timeout=httpx.Timeout(30.0, read=6 * 3600)) as c:
                with c.stream("POST", f"{self.base_url}{path}", json=body, headers=self.headers) as r:
                    if r.status_code != 200:
                        raise RenderError(f"agent HTTP {r.status_code}: {r.read().decode(errors='replace')[:300]}")
                    for line in r.iter_lines():
                        if not line.strip():
                            continue
                        msg = json.loads(line)
                        if "progress" in msg and on_progress:
                            on_progress(msg["progress"])
                        elif "error" in msg:
                            raise RenderError(f"remote: {msg['error']}")
                        elif "result" in msg:
                            result = msg["result"]
                # pull outputs (never the multi-MB .blend unless asked) back into the local job dir
                for name in result.get("files", []) if result else []:
                    if name.endswith(".blend"):
                        continue
                    resp = c.get(f"{self.base_url}/jobs/{job_id}/files/{name}", headers=self.headers)
                    resp.raise_for_status()
                    (job_dir / name).write_bytes(resp.content)
        except httpx.HTTPError as e:
            raise RenderError(f"cannot reach Blender agent at {self.base_url}: {e}") from e
        if result is None:
            raise RenderError("agent closed the stream without a result")
        return result

    def build(self, job_id: str, graph_path: Path, job_dir: Path, on_progress: Optional[ProgressFn] = None) -> dict:
        graph = json.loads(graph_path.read_text(encoding="utf-8"))
        return self._run(f"/jobs/{job_id}/build", graph, job_id, job_dir, on_progress)

    def render(self, job_id: str, job_dir: Path, overrides: dict, on_progress: Optional[ProgressFn] = None) -> dict:
        return self._run(f"/jobs/{job_id}/render", overrides, job_id, job_dir, on_progress)

    def health(self) -> dict:
        try:
            r = httpx.get(f"{self.base_url}/health", timeout=10)
            data = r.json()
            return {"provider": self.name, "ok": bool(data.get("blender")), "blender": data.get("blender"),
                    "url": self.base_url, "busy": data.get("busy")}
        except Exception as e:
            return {"provider": self.name, "ok": False, "error": str(e), "url": self.base_url}
