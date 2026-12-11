"""Launch Blender headless as a subprocess and stream its progress.

Pure standard library: used by the backend's local render provider AND by the
remote agent that runs next to Blender on the cloud machine.

Why a subprocess per job (instead of a long-lived Blender server):
a crash, memory leak or stuck render only kills that job, every job starts from
a clean Blender, and there is no Blender main-thread/event-loop plumbing to maintain.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable, Optional

SCRIPT = Path(__file__).with_name("build_scene.py")

ProgressFn = Callable[[dict], None]


class BlenderError(RuntimeError):
    pass


def resolve_blender(path: str) -> Optional[str]:
    if path and os.path.isfile(path):
        return path
    return shutil.which(path or "blender")


def blender_version(path: str) -> Optional[str]:
    exe = resolve_blender(path)
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "-b", "--factory-startup", "--version"], capture_output=True, text=True, timeout=60)
        return out.stdout.strip().splitlines()[0] if out.stdout else None
    except Exception:
        return None


def run_blender(blender_path: str, args: list[str], *, log_path: Path,
                on_progress: Optional[ProgressFn] = None, timeout_s: int = 3600) -> dict:
    """Run Blender with build_scene.py; return the NV_RESULT payload or raise BlenderError."""
    exe = resolve_blender(blender_path)
    if not exe:
        raise BlenderError(f"Blender executable not found (BLENDER_PATH={blender_path!r})")

    cmd = [exe, *args[:args.index("--")], "--python-exit-code", "1", "-P", str(SCRIPT), *args[args.index("--"):]] \
        if "--" in args else [exe, *args]
    result: dict = {}
    log_path.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    with open(log_path, "a", encoding="utf-8") as log:
        log.write(f"\n$ {' '.join(cmd)}\n")
        log.flush()
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace", bufsize=1)
        timer = threading.Timer(timeout_s, proc.kill)
        timer.start()
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                log.write(line)
                if line.startswith("NV_PROGRESS "):
                    if on_progress:
                        try:
                            on_progress(json.loads(line[12:]))
                        except Exception:
                            pass
                elif line.startswith("NV_RESULT "):
                    result = json.loads(line[10:])
            code = proc.wait()
        finally:
            timer.cancel()
        log.write(f"[exit {code} after {time.time() - started:.1f}s]\n")

    if code != 0 or not result.get("ok"):
        err = result.get("error") or f"Blender exited with code {code}"
        if time.time() - started >= timeout_s:
            err = f"Blender timed out after {timeout_s}s"
        raise BlenderError(f"{err} (see {log_path.name})")
    return result


def build_scene(blender_path: str, graph_json: Path, out_dir: Path, *, log_path: Path,
                on_progress: Optional[ProgressFn] = None) -> dict:
    return run_blender(blender_path, ["-b", "--factory-startup", "--", "build", str(graph_json), str(out_dir)],
                       log_path=log_path, on_progress=on_progress, timeout_s=1800)


def render_video(blender_path: str, out_dir: Path, overrides: dict, *, log_path: Path,
                 on_progress: Optional[ProgressFn] = None) -> dict:
    blend = out_dir / "scene.blend"
    if not blend.exists():
        raise BlenderError("scene.blend missing; run Generate Scene first")
    return run_blender(blender_path, ["-b", str(blend), "--", "render", str(out_dir), json.dumps(overrides)],
                       log_path=log_path, on_progress=on_progress, timeout_s=6 * 3600)


def render_frames(blender_path: str, blend: Path, out_dir: Path, overrides: dict, *, log_path: Path,
                  on_progress: Optional[ProgressFn] = None, timeout_s: int = 6 * 3600) -> dict:
    """Render one frame range of an existing scene.blend to out_dir/frames/frame_####.png (skips finished frames)."""
    if not Path(blend).exists():
        raise BlenderError(f"{blend} missing")
    return run_blender(blender_path, ["-b", str(blend), "--", "frames", str(out_dir), json.dumps(overrides)],
                       log_path=log_path, on_progress=on_progress, timeout_s=timeout_s)
