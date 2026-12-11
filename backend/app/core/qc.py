"""Scene-level quality control on a compiled SceneGraph (no Blender needed).

Layout, character and camera checks run inside their own modules; this file checks the
assembled graph: references, assets, lights, and animation sanity (teleports, joint
snaps). Every line starts with a tag the pipeline can grep: QC-OK / QC-WARN / QC-FAIL.
"""
from __future__ import annotations

import math

from .scene_graph import SceneGraph

KNOWN_ASSETS = {
    "furniture.library_desk", "furniture.table", "furniture.library_chair", "furniture.bookshelf",
    "prop.open_book", "prop.book_page", "prop.book", "prop.notebook", "prop.pen", "prop.laptop", "prop.desk_lamp",
    "prop.phone", "arch.wall", "arch.window", "arch.window_glass", "arch.floor", "arch.ceiling", "arch.ceiling_light",
    "char.head", "char.nose", "char.ear", "char.eye", "char.eyelid", "char.brow", "char.mouth", "char.limb",
    "char.neck", "char.torso", "char.hips", "char.skirt", "char.hand", "char.shoe", "hair.style",
    # toon-1 character system (blender_worker/assets/toon.py)
    "toon.head", "toon.eye", "toon.ear", "toon.nose", "toon.brow", "toon.mouth", "toon.hair", "toon.limb", "toon.torso",
    "toon.hips", "toon.skirt", "toon.hand", "toon.shoe", "toon.backpack", "toon.glasses", "toon.lanyard",
    "toon.headphones",
}
MAX_ROOT_SPEED = 6.0        # m/s: anything faster between keys is a teleport
MAX_JOINT_STEP = 45.0       # degrees between consecutive keys (keys are 2-6 frames apart)


def scene_checks(g: SceneGraph) -> list[str]:
    out: list[str] = []
    ids = {o.id for o in g.objects}
    mats = {m.id for m in g.materials}
    bad_parent = [o.id for o in g.objects if o.parent_id and o.parent_id not in ids]
    bad_mat = [o.id for o in g.objects if o.material_id and o.material_id not in mats]
    bad_slot = [o.id for o in g.objects for m in o.material_slots.values() if m not in mats]
    unknown = sorted({o.asset for o in g.objects if o.primitive == "asset" and o.asset not in KNOWN_ASSETS})
    no_mat = [o.id for o in g.objects if o.primitive not in ("empty", "asset") and not o.material_id]
    for label, lst in (("missing parent", bad_parent), ("missing material", bad_mat), ("missing slot material", bad_slot),
                       ("unknown asset", unknown), ("object without material", no_mat)):
        if lst:
            out.append(f"QC-FAIL {label}: {', '.join(lst[:6])}{' ...' if len(lst) > 6 else ''}")
    if not g.lights:
        out.append("QC-FAIL no lights in the scene")
    cams = {c.id for c in g.cameras}
    if any(c.camera_id not in cams for c in g.camera_cuts):
        out.append("QC-FAIL camera cut references a missing camera")

    fps = g.render.fps
    teleports, snaps = [], []
    for o in g.objects:
        ks = [k for k in o.keyframes]
        for a, b in zip(ks, ks[1:]):
            dt = max(1, b.frame - a.frame) / fps
            if a.location and b.location and o.parent_id is None:
                d = math.dist(a.location, b.location)
                if d / dt > MAX_ROOT_SPEED:
                    teleports.append(f"{o.id}@{b.frame} ({d:.2f} m)")
            if a.rotation and b.rotation and o.primitive == "empty" and o.id.startswith("char_"):
                step = max(abs(x - y) for x, y in zip(a.rotation, b.rotation))
                if step > MAX_JOINT_STEP and not o.id.endswith(("_lid_up_l", "_lid_up_r")):
                    snaps.append(f"{o.id.split('_', 2)[-1]}@{b.frame} ({step:.0f} deg)")
    if teleports:
        out.append(f"QC-WARN teleport-like motion: {', '.join(teleports[:5])}")
    if snaps:
        out.append(f"QC-WARN joint snaps: {', '.join(snaps[:5])}")
    n_assets = sum(1 for o in g.objects if o.primitive == "asset")
    out.append(f"QC-OK {len(g.objects)} objects ({n_assets} library assets), {len(g.materials)} materials, "
               f"{len(g.lights)} lights, {len(g.cameras)} cameras")
    return out
