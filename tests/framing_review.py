"""Render close-up framing checks (production grade, 9:16): legacy reference, toon before/after.

    python tests/framing_review.py <out_dir>
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from test_toon_framing import seated, standing  # noqa: E402
from backend.app.core import compiler as comp  # noqa: E402
from backend.app.core.compiler import compile_plan  # noqa: E402
from blender_worker import runner  # noqa: E402

BLENDER = os.environ.get("BLENDER_PATH", "C:/Users/PC/nelavista-tools/blender-4.5.17-windows-x64/blender.exe")
CASES = [("legacy_amaka_seated", seated, "amaka", True), ("tunde_seated_before", seated, "tunde", False),
         ("tunde_seated_after", seated, "tunde", True), ("tunde_standing_before", standing, "tunde", False),
         ("tunde_standing_after", standing, "tunde", True), ("ngozi_seated_before", seated, "ngozi", False),
         ("ngozi_seated_after", seated, "ngozi", True)]


def main():
    out = Path(sys.argv[1]).resolve()
    orig = comp.framing_bounds
    only = set(sys.argv[2:])
    for name, mk, cid, hook in CASES:
        if only and name not in only:
            continue
        comp.framing_bounds = orig if hook else (lambda hm: None)
        try:
            g = compile_plan(mk(cid), f"framing_{name}", "preview", "EEVEE", "preview")
        finally:
            comp.framing_bounds = orig
        mid = (g.render.frame_start + g.render.frame_end) // 2
        g.render.preview_frames = [mid]
        g.render.resolution = [720, 1280]
        d = out / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "scene_graph.json").write_text(g.model_dump_json(), encoding="utf-8")
        r = runner.build_scene(BLENDER, d / "scene_graph.json", d, log_path=d / "blender.log")
        print(name, r.get("ok"), next(x for x in g.diagnostics if x.startswith("camera")))


if __name__ == "__main__":
    main()
