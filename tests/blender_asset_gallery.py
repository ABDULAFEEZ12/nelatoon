"""Asset gallery: build every Blender asset and render contact sheets.

Run:  blender -b --factory-startup -P tests/blender_asset_gallery.py -- <out_dir> [quality]
Fails (exit 1) if any builder raises. Renders gallery_props.png and gallery_char.png.
"""
import math
import os
import sys
import traceback

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "blender_worker"))
import assets  # noqa: E402
from assets import materials  # noqa: E402

out = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else HERE
qname = sys.argv[sys.argv.index("--") + 2] if "--" in sys.argv and len(sys.argv) > sys.argv.index("--") + 2 else "preview"
Q = {"preview": {"subdiv": 1, "ring": 12, "bevel_segments": 1},
     "standard": {"subdiv": 2, "ring": 16, "bevel_segments": 2}}[qname]
os.makedirs(out, exist_ok=True)

HEAD = {"rx": 0.134, "ry": 0.158, "rz": 0.135, "cz": 0.135}
SAMPLES = {
    "props": [
        ("furniture.library_desk", {}), ("furniture.library_chair", {}), ("furniture.table", {}),
        ("furniture.bookshelf", {"seed": "a"}), ("prop.open_book", {}), ("prop.book_page", {}),
        ("prop.book", {}), ("prop.notebook", {}), ("prop.pen", {}), ("prop.laptop", {}),
        ("prop.desk_lamp", {}), ("prop.phone", {}),
        ("arch.wall", {"length": 3.0, "height": 2.8, "openings": [[-0.8, 0.8, 0.9, 2.9]]}),
        ("arch.window", {"w": 1.6, "h": 2.0}), ("arch.ceiling_light", {}),
    ],
    "char": [
        ("char.head", {"w": 0.2, "h": 0.27, "d": 0.235}), ("char.nose", {}), ("char.ear", {}),
        ("char.eye", {"r": 0.02}), ("char.eyelid", {"r": 0.02}), ("char.eyelid", {"r": 0.02, "upper": False}),
        ("char.brow", {}), ("char.mouth", {}),
        ("char.torso", {"L": 0.45, "shoulder": 0.19, "chest_d": 0.21, "waist_w": 0.28, "hip_w": 0.32, "top": "tshirt"}),
        ("char.torso", {"L": 0.45, "shoulder": 0.19, "chest_d": 0.21, "waist_w": 0.28, "hip_w": 0.32, "top": "shirt", "color": "#e5e7eb", "bust": 0.6}),
        ("char.hips", {"w": 0.33, "d": 0.21}), ("char.skirt", {"w": 0.33, "d": 0.21}),
        ("char.limb", {"length": 0.29, "r0": 0.05, "r1": 0.04}), ("char.hand", {"length": 0.18, "width": 0.095}),
        ("char.hand", {"length": 0.18, "width": 0.095, "side": -1, "pose": "flat"}),
        ("char.shoe", {"length": 0.26, "ankle_h": 0.065}), ("char.neck", {"r": 0.054, "length": 0.08}),
    ] + [("hair.style", dict(HEAD, style=s)) for s in
         ("low_cut", "short_curls", "afro", "puff", "ponytail", "cornrows", "braids", "locs")],
}


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    failures = []
    for sheet, items in SAMPLES.items():
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob)
        x = 0.0
        tallest = 0.0
        for i, (name, params) in enumerate(items):
            try:
                am = assets.build(name, params, Q, uid=f"{sheet}{i}")
            except Exception:
                failures.append((name, traceback.format_exc()))
                continue
            ob = bpy.data.objects.new(f"{sheet}_{i}_{name}", am.mesh)
            for k, slot in enumerate(am.slots):
                preset, colour = am.defaults[slot]
                h = colour.lstrip("#")
                rgb = [int(h[j:j + 2], 16) / 255 for j in (0, 2, 4)]
                rgb = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
                ob.material_slots[k].link = "OBJECT"
                ob.material_slots[k].material = materials.make(f"g_{preset}_{colour}", preset, rgb + [1], {})
            for kind, cfg in am.modifiers:
                if kind == "SUBSURF":
                    m = ob.modifiers.new("subsurf", "SUBSURF")
                    m.levels, m.render_levels = cfg["levels"], cfg["render_levels"]
            scene.collection.objects.link(ob)
            dims = ob.dimensions
            ob.location = (x + dims.x / 2, 0, 0)
            ob.rotation_euler = (0, 0, math.radians(-30))
            x += max(dims.x, 0.05) + 0.08
            tallest = max(tallest, dims.z)
        cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
        scene.collection.objects.link(cam)
        cam.data.lens = 50
        cx = x / 2
        dist = max(x, tallest * 2.2) * 1.05
        cam.location = (cx, -dist, tallest * 0.9 + dist * 0.25)
        cam.rotation_euler = (Vector((cx, 0, tallest * 0.4)) - cam.location).to_track_quat("-Z", "Y").to_euler()
        scene.camera = cam
        sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
        sun.data.energy = 3.0
        sun.rotation_euler = (math.radians(50), 0, math.radians(30))
        scene.collection.objects.link(sun)
        fill = bpy.data.objects.new("fill", bpy.data.lights.new("fill", "AREA"))
        fill.data.energy = 300 * dist
        fill.data.size = 3
        fill.location = (cx - dist * 0.5, -dist, tallest * 2)
        fill.rotation_euler = (Vector((cx, 0, 0)) - fill.location).to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(fill)
        if scene.world is None:
            scene.world = bpy.data.worlds.new("w")
        scene.world.color = (0.35, 0.37, 0.4)
        scene.render.engine = "BLENDER_EEVEE_NEXT"
        scene.render.resolution_x, scene.render.resolution_y = 1800, 520
        scene.eevee.taa_render_samples = 16
        scene.render.filepath = os.path.join(out, f"gallery_{sheet}.png")
        bpy.ops.render.render(write_still=True)
        print("GALLERY", sheet, len(items), "items rendered")
    for name, tb in failures:
        print("ASSET FAILED", name, tb)
    print("GALLERY_DONE failures=", len(failures))
    if failures:
        os._exit(1)


main()
