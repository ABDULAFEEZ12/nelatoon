"""Export standalone .blend files for use outside the pipeline (e.g. a Colab/Blender workflow).

    python tests/export_blend_assets.py <out_dir>

Writes into out_dir:
  nelatoon_cast.blend  - the six toon-1 cast members in rest pose, lined up, one root empty each (char_<id>)
  street.blend         - the 'street' environment preset, no characters
  campus.blend         - the 'campus' environment preset, no characters
Built with the real compiler + build_scene, so the models match production exactly.
"""
import os
import shutil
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
CAST = ["tunde", "kunle", "zainab", "emeka", "ngozi", "bayo"]


def cast_plan():
    acts = [ActionSpec(actor_id=c, type="idle", start_s=0.0, duration_s=1.0) for c in CAST]
    shot = ShotSpec(id="cast", description="cast export", duration_s=1.0,
                    camera=CameraSpec(shot_type="wide", subject_id=CAST[0]), actions=acts)
    return ScenePlan(title="nelatoon cast", aspect_ratio="16:9", environment=EnvironmentSpec(preset="studio"),
                     characters=[CharacterSpec(id=c, name=c.capitalize(), ref=c, featured=True) for c in CAST],
                     shots=[shot], lighting=LightingSpec(preset="bright"))


def env_plan(preset):
    # one stand-in character is needed to aim the camera; it is removed before the build
    shot = ShotSpec(id="env", description=f"{preset} export", duration_s=1.0,
                    camera=CameraSpec(shot_type="establishing", subject_id="tunde"),
                    actions=[ActionSpec(actor_id="tunde", type="idle", start_s=0.0, duration_s=1.0)])
    return ScenePlan(title=f"nelatoon {preset}", aspect_ratio="16:9", environment=EnvironmentSpec(preset=preset),
                     characters=[CharacterSpec(id="tunde", name="Tunde", ref="tunde", featured=True)],
                     shots=[shot], lighting=LightingSpec(preset="bright"))


def _is_char(o):
    return o.id.startswith("char_")


def build(g, out: Path, name: str):
    g.render.frame_end = 1
    g.render.preview_frames = [1]
    work = out / f"_{name}"
    work.mkdir(parents=True, exist_ok=True)
    gp = work / "scene_graph.json"
    gp.write_text(g.model_dump_json(), encoding="utf-8")
    r = runner.build_scene(BLENDER, gp, work, log_path=work / "blender.log")
    if not r.get("ok"):
        raise SystemExit(f"{name}: build failed, see {work / 'blender.log'}")
    shutil.copyfile(work / "scene.blend", out / f"{name}.blend")
    shutil.copyfile(work / "preview_01.png", out / f"{name}_preview.png")
    print(name, "ok", out / f"{name}.blend")


def main():
    out = Path(sys.argv[1]).resolve()
    out.mkdir(parents=True, exist_ok=True)

    g = compile_plan(cast_plan(), "cast_export", "preview", "EEVEE", "preview")
    for o in g.objects:                       # rest pose: no animation on any character part
        if _is_char(o):
            o.keyframes = []
    for i, cid in enumerate(CAST):
        root = next(o for o in g.objects if o.id == f"char_{cid}")
        root.location, root.rotation = [(i - (len(CAST) - 1) / 2) * 1.15, 0.0, 0.0], [0.0, 0.0, 0.0]
    g.cameras = [Camera(id="cam_lineup", lens_mm=22, keys=[CameraKey(frame=1, location=[0.0, -4.6, 1.0],
                                                                     look_at=[0.0, 0.0, 0.92])])]
    g.camera_cuts = [CameraCut(frame=1, camera_id="cam_lineup")]
    build(g, out, "nelatoon_cast")

    for preset in ("street", "campus"):
        g = compile_plan(env_plan(preset), f"{preset}_export", "preview", "EEVEE", "preview")
        g.objects = [o for o in g.objects if not _is_char(o)]
        g.cameras = [Camera(id="cam_overview", lens_mm=24,
                            keys=[CameraKey(frame=1, location=[0.0, -9.0, 2.2], look_at=[0.0, 4.0, 1.6])])]
        g.camera_cuts = [CameraCut(frame=1, camera_id="cam_overview")]
        build(g, out, preset)


if __name__ == "__main__":
    main()
