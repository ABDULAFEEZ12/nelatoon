"""toon-1 cast review renders (9:16): turnaround, face close-up, expression sheet, lineup,
and a solid-black silhouette lineup. Uses the real compiler, then swaps in fixed cameras.

    python tests/toon_review.py <out_dir> <id> [<id> ...] [--expressions] [--lineup]

Writes PNGs + contact sheets (sheet_*.png) into out_dir.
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
EXPRESSIONS = ["neutral", "happy", "smug", "laughing", "surprised", "shocked", "disbelief", "confused", "suspicious",
               "annoyed", "angry", "shouting", "embarrassed", "worried", "sad", "crying", "bored", "tired",
               "excited", "disappointed"]
HOLD = 0.5


def plan_for(ids, exprs):
    total = 1.0 + HOLD * len(exprs)
    actions = []
    for cid in ids:
        actions.append(ActionSpec(actor_id=cid, type="idle", start_s=0.0, duration_s=1.0))
        for i, e in enumerate(exprs):
            actions.append(ActionSpec(actor_id=cid, type="idle", start_s=1.0 + HOLD * i, duration_s=HOLD - 0.05,
                                      emotion=e))  # type: ignore[arg-type]
    shot = ShotSpec(id="review", description="cast review", duration_s=total,
                    camera=CameraSpec(shot_type="medium", subject_id=ids[0]), actions=actions)
    return ScenePlan(title="toon review", aspect_ratio="9:16", environment=EnvironmentSpec(preset="studio"),
                     characters=[CharacterSpec(id=c, name=c, ref=c, featured=True) for c in ids], shots=[shot],
                     lighting=LightingSpec(preset="bright"))


def cam(cid, loc, at, lens):
    return Camera(id=cid, lens_mm=lens, keys=[CameraKey(frame=1, location=loc, look_at=at)])


def sheet(out: Path, files, cols, name, labels=None):
    from PIL import Image, ImageDraw
    ims = [Image.open(f) for f in files]
    w, h = ims[0].size
    s = 0.5
    W, H = int(w * s), int(h * s)
    rows = math.ceil(len(ims) / cols)
    sh = Image.new("RGB", (cols * W, rows * H), "white")
    d = ImageDraw.Draw(sh)
    for i, im in enumerate(ims):
        x, y = (i % cols) * W, (i // cols) * H
        sh.paste(im.convert("RGB").resize((W, H)), (x, y))
        if labels:
            d.rectangle([x, y, x + 8 * len(labels[i]) + 8, y + 16], fill="black")
            d.text((x + 4, y + 2), labels[i], fill="yellow")
    sh.save(out / name)
    return out / name


def main():
    out = Path(sys.argv[1]).resolve()
    ids = [a for a in sys.argv[2:] if not a.startswith("--")]
    exprs = EXPRESSIONS if "--expressions" in sys.argv else []
    lineup = "--lineup" in sys.argv or len(ids) > 1
    g = compile_plan(plan_for(ids, exprs), "toon_review", "preview", "EEVEE", "preview")
    roots = {cid: next(o for o in g.objects if o.id == f"char_{cid}") for cid in ids}
    heights = {}
    from backend.app.core.characters.registry import definitions
    for cid in ids:
        heights[cid] = definitions()[cid].height_m
    # line the cast up facing the camera (-Y), 0.95 m apart
    sp = 1.15
    for i, cid in enumerate(ids):
        roots[cid].location = [(i - (len(ids) - 1) / 2) * sp, 0.0, 0.0]
        roots[cid].rotation = [0.0, 0.0, 0.0]
        roots[cid].keyframes = []
    cams, cuts, frames, labels = [], [], [], []
    f = 1
    c0 = ids[0]
    x0 = roots[c0].location[0]
    H0 = heights[c0]
    if not lineup or len(ids) == 1:
        for name, az in (("front", 0), ("three_quarter", 35), ("side", 90), ("back", 180)):
            a = math.radians(az)
            d = 4.2
            cams.append(cam(f"cam_{name}", [x0 + math.sin(a) * d, -math.cos(a) * d, H0 * 0.55],
                            [x0, 0.0, H0 * 0.52], 40))
            cuts.append(CameraCut(frame=f, camera_id=f"cam_{name}"))
            frames.append(f)
            labels.append(name)
            f += 1
        fz = H0 * 0.86
        cams.append(cam("cam_face", [x0 + 0.35, -1.45, fz + 0.04], [x0, 0.0, fz], 50))
        cams.append(cam("cam_low", [x0 + 0.5, -1.5, 0.55], [x0, 0.0, H0 * 0.68], 24))
        for c in ("cam_face", "cam_low"):
            cuts.append(CameraCut(frame=f, camera_id=c))
            frames.append(f)
            labels.append(c[4:])
            f += 1
    else:
        cams.append(cam("cam_lineup", [0.0, -4.6, 1.0], [0.0, 0.0, 0.92], 22))
        cams.append(cam("cam_lineup_low", [0.0, -3.4, 0.4], [0.0, 0.0, 1.0], 18))
        for c in ("cam_lineup", "cam_lineup_low"):
            cuts.append(CameraCut(frame=f, camera_id=c))
            frames.append(f)
            labels.append(c[4:])
            f += 1
    fps = g.render.fps
    if exprs:
        fz = H0 * 0.86
        cams.append(cam("cam_expr", [x0 + 0.2, -1.3, fz + 0.03], [x0, 0.0, fz - 0.02], 50))
        for i, e in enumerate(exprs):
            fr = int(round((1.0 + HOLD * i + HOLD - 0.12) * fps)) + 1
            cuts.append(CameraCut(frame=fr, camera_id="cam_expr"))
            frames.append(fr)
            labels.append(e)
    g.cameras, g.camera_cuts = cams, sorted(cuts, key=lambda c: c.frame)
    order = sorted(range(len(frames)), key=lambda i: frames[i])
    frames = [frames[i] for i in order]
    labels = [labels[i] for i in order]
    g.render.preview_frames = frames
    g.render.resolution = [720, 1280] if len(ids) == 1 else [1600, 900]
    # review look: punchier grade for the toon palette (production grade unchanged; see docs)
    g.render.color = {**g.render.color, "look": "AgX - Punchy"}
    out.mkdir(parents=True, exist_ok=True)
    gp = out / "scene_graph.json"
    gp.write_text(g.model_dump_json(), encoding="utf-8")
    for dmsg in g.diagnostics:
        if any(c in dmsg for c in ids) and not dmsg.startswith("placed"):
            print("  DIAG", dmsg)
    r = runner.build_scene(BLENDER, gp, out, log_path=out / "blender.log")
    files = sorted(out / p for p in r.get("files", []) if p.startswith("preview_"))
    print("RENDER", r.get("ok"), len(files))
    if "--silhouette" in sys.argv and files:
        # second pass: every character material black, everything else white
        char_mats = set()
        for o in g.objects:
            if o.id.startswith("char_"):
                char_mats.update(o.material_slots.values())
                if o.material_id:
                    char_mats.add(o.material_id)
        for m in g.materials:
            black = m.id in char_mats
            m.preset = "emissive"
            m.base_color = [0.0, 0.0, 0.0, 1.0] if black else [1.0, 1.0, 1.0, 1.0]
            m.params = {"strength": 0.0 if black else 1.0, "specular": 0.0, "roughness": 1.0}
        g.render.preview_frames = frames[:1]
        so = out / "silhouette"
        so.mkdir(exist_ok=True)
        (so / "scene_graph.json").write_text(g.model_dump_json(), encoding="utf-8")
        rs = runner.build_scene(BLENDER, so / "scene_graph.json", so, log_path=so / "blender.log")
        print("SILHOUETTE", rs.get("ok"), rs.get("files"))
    if files:
        seq = files                       # preview_NN follows the sorted preview_frames order
        n_views = len(frames) - len(exprs)
        if n_views:
            print("SHEET", sheet(out, seq[:n_views], min(n_views, 6), "sheet_views.png", labels[:n_views]))
        if exprs:
            print("SHEET", sheet(out, seq[n_views:], 5, "sheet_expressions.png", labels[n_views:]))


if __name__ == "__main__":
    main()


def sheets_only(out: Path, labels, n_views):
    files = sorted(out.glob("preview_*.png"))
    if n_views:
        sheet(out, files[:n_views], min(n_views, 6), "sheet_views.png", labels[:n_views])
    if len(files) > n_views:
        sheet(out, files[n_views:], 5, "sheet_expressions.png", labels[n_views:])
