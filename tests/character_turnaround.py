"""Character turnaround: build one persistent character standing in the studio and render
front, 3/4, side, back and a face close-up (+ an expression sheet when --expressions).

    python tests/character_turnaround.py <character_id> <out_dir> [--expressions]

Uses the real compiler (so it tests the same parts/joints a scene uses), then swaps the
cameras for fixed turnaround cameras before handing the graph to Blender.
"""
import os
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.core.compiler import compile_plan  # noqa: E402
from backend.app.core.plan_schema import (ActionSpec, CameraSpec, CharacterSpec, EnvironmentSpec,  # noqa: E402
                                          LightingSpec, ScenePlan, ShotSpec)
from backend.app.core.scene_graph import Camera, CameraCut, CameraKey  # noqa: E402
from blender_worker import runner  # noqa: E402

BLENDER = os.environ.get("BLENDER_PATH", "C:/Users/PC/nelavista-tools/blender-4.5.17-windows-x64/blender.exe")


def main():
    cid, out = sys.argv[1], Path(sys.argv[2])
    exprs = "--expressions" in sys.argv
    names = ["neutral", "happy", "sad", "confused", "angry", "shocked", "tired", "laughing"] if exprs else []
    shots = [ShotSpec(id="turn", description="turnaround", duration_s=1.0,
                      camera=CameraSpec(shot_type="medium", subject_id=cid))]
    actions = [ActionSpec(actor_id=cid, type="idle", start_s=0.0, duration_s=1.0, emotion=n)  # type: ignore[arg-type]
               for n in names[:1]]
    total = 1.0 + 0.5 * len(names)
    shots[0].duration_s = total
    for i, n in enumerate(names):
        actions.append(ActionSpec(actor_id=cid, type="idle", start_s=1.0 + 0.5 * i, duration_s=0.45,
                                  emotion=n))  # type: ignore[arg-type]
    shots[0].actions = actions
    plan = ScenePlan(title=f"turnaround {cid}", aspect_ratio="1:1", environment=EnvironmentSpec(preset="studio"),
                     characters=[CharacterSpec(id=cid, name=cid, ref=cid, featured=True)], shots=shots,
                     lighting=LightingSpec(preset="soft_day"))
    g = compile_plan(plan, f"turn_{cid}", "preview", "EEVEE", "preview")
    root = next(o for o in g.objects if o.id == f"char_{cid}")
    x, y = root.location[0], root.location[1]
    hm_h = 1.7
    cams, cuts, frames = [], [], []
    views = [("front", 0), ("three_quarter", 40), ("side", 90), ("back", 180)]
    for i, (name, az) in enumerate(views):
        a = math.radians(az)
        loc = [x + math.sin(a) * 3.4, y - math.cos(a) * 3.4, 1.05]
        cams.append(Camera(id=f"cam_{name}", lens_mm=50, keys=[CameraKey(frame=1, location=loc, look_at=[x, y, 0.88])]))
        cuts.append(CameraCut(frame=1 + i, camera_id=f"cam_{name}"))
        frames.append(1 + i)
    face_z = hm_h * 0.9
    cams.append(Camera(id="cam_face", lens_mm=85, keys=[CameraKey(frame=1, location=[x + 0.25, y - 1.1, face_z + 0.03],
                                                                   look_at=[x, y, face_z])]))
    cuts.append(CameraCut(frame=5, camera_id="cam_face"))
    frames.append(5)
    for i, n in enumerate(names):
        f = 24 + i * 12 + 6
        cuts.append(CameraCut(frame=f, camera_id="cam_face"))
        frames.append(f)
    g.cameras, g.camera_cuts = cams, sorted(cuts, key=lambda c: c.frame)
    g.render.preview_frames = frames
    g.render.resolution = [720, 720]
    out.mkdir(parents=True, exist_ok=True)
    gp = out / "scene_graph.json"
    gp.write_text(g.model_dump_json(), encoding="utf-8")
    r = runner.build_scene(BLENDER, gp, out, log_path=out / "blender.log")
    print("TURNAROUND", r.get("ok"), r.get("files"))
    for d in g.diagnostics:
        if cid in d and not d.startswith("placed"):
            print("  ", d)


if __name__ == "__main__":
    main()
