"""Runs INSIDE Blender (its bundled Python). No third-party imports.

Two modes:

  build : SceneGraph JSON -> scene.blend + one storyboard still per shot
      blender -b --factory-startup --python-exit-code 1 -P build_scene.py -- build <scene_graph.json> <out_dir>

  render: scene.blend -> video.mp4
      blender -b <out_dir>/scene.blend --python-exit-code 1 -P build_scene.py -- render <out_dir> '<json overrides>'

  frames: scene.blend -> <out_dir>/frames/frame_####.png for a frame range (GPU worker, resumable)
      blender -b scene.blend --python-exit-code 1 -P build_scene.py -- frames <out_dir> '<json overrides>'

Progress is printed as lines starting with "NV_PROGRESS " and a final
"NV_RESULT <json>" so the caller can parse them from stdout.
Supports Blender 4.2 LTS through 5.x (version differences are handled below).
"""
import glob
import json
import math
import os
import sys
import time
import traceback

import bmesh
import bpy
from mathutils import Euler, Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assets  # noqa: E402  (Nelatoon asset library: blender_worker/assets)
from assets import materials as matlib  # noqa: E402


def emit(kind, **data):
    print(f"NV_{kind} " + json.dumps(data), flush=True)


# ------------------------------------------------------------------ helpers

def engine_id(name):
    items = {i.identifier for i in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items}
    name = (name or "CYCLES").upper()
    if name.startswith("EEVEE") or name.startswith("BLENDER_EEVEE"):
        for cand in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
            if cand in items:
                return cand
    if name == "WORKBENCH":
        return "BLENDER_WORKBENCH"
    return "CYCLES"


def set_image_output(scene, video):
    s = scene.render.image_settings
    if hasattr(s, "media_type"):  # Blender 5.0+
        s.media_type = "VIDEO" if video else "IMAGE"
    if video:
        s.file_format = "FFMPEG"
        ff = scene.render.ffmpeg
        ff.format = "MPEG4"
        ff.codec = "H264"
        ff.constant_rate_factor = "HIGH"
        ff.ffmpeg_preset = "GOOD"
        ff.audio_codec = "NONE"
    else:
        s.file_format = "PNG"
        s.color_mode = "RGB"


def apply_render_settings(scene, r):
    scene.render.engine = engine_id(r.get("engine"))
    w, h = r["resolution"]
    scene.render.resolution_x, scene.render.resolution_y = int(w), int(h)
    scene.render.resolution_percentage = 100
    scene.render.fps = int(r.get("fps", 24))
    if "frame_start" in r:
        scene.frame_start, scene.frame_end = int(r["frame_start"]), int(r["frame_end"])
    if scene.render.engine == "CYCLES":
        scene.cycles.device = "CPU"
        scene.cycles.samples = int(r.get("samples", 16))
        scene.cycles.use_denoising = True
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.max_bounces = 4
    elif scene.render.engine.startswith("BLENDER_EEVEE"):
        q = r.get("quality") or {}
        for attr, val in (("taa_render_samples", int(r.get("samples", 16))),
                          ("use_raytracing", bool(q.get("eevee_raytracing", False))),
                          ("use_shadows", True), ("shadow_ray_count", 1 if not q.get("eevee_raytracing") else 2),
                          ("shadow_step_count", 6), ("use_gtao", True), ("fast_gi_method", "GLOBAL_ILLUMINATION"),
                          ("shadow_resolution_scale", float(q.get("shadow_scale", 1.0)))):
            try:
                setattr(scene.eevee, attr, val)
            except (AttributeError, TypeError):
                pass
    col = r.get("color") or {}
    try:
        if col.get("view_transform"):
            scene.view_settings.view_transform = col["view_transform"]
        if col.get("look"):
            scene.view_settings.look = col["look"]
        scene.view_settings.exposure = float(col.get("exposure", 0.0))
    except TypeError:
        pass


# ------------------------------------------------------------------ build

_MESHES = {}


def primitive_mesh(kind):
    """Shared unit-size meshes; objects are scaled. One mesh per primitive type."""
    if kind in _MESHES:
        return _MESHES[kind]
    me = bpy.data.meshes.new(f"nv_{kind}")
    bm = bmesh.new()
    smooth = False
    if kind == "cube":
        bmesh.ops.create_cube(bm, size=1.0)
    elif kind == "plane":
        bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=0.5)
    elif kind == "sphere":
        bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=0.5)
        smooth = True
    elif kind == "cylinder":
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=32, radius1=0.5, radius2=0.5, depth=1.0)
        smooth = True
    elif kind == "cone":
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=32, radius1=0.5, radius2=0.0, depth=1.0)
        smooth = True
    else:
        raise ValueError(f"unknown primitive {kind}")
    if smooth:
        for f in bm.faces:
            # keep flat caps flat-shaded for cylinders/cones
            f.smooth = kind == "sphere" or abs(f.normal.z) < 0.99
    bm.to_mesh(me)
    bm.free()
    me.materials.append(None)  # one slot; the actual material is linked per object
    _MESHES[kind] = me
    return me


def make_material(m):
    mat = bpy.data.materials.new(m["id"])
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = m["base_color"]
    bsdf.inputs["Roughness"].default_value = m.get("roughness", 0.6)
    bsdf.inputs["Metallic"].default_value = m.get("metallic", 0.0)
    if m.get("emission_strength"):
        key = "Emission Color" if "Emission Color" in bsdf.inputs else "Emission"
        bsdf.inputs[key].default_value = m["base_color"]
        bsdf.inputs["Emission Strength"].default_value = m["emission_strength"]
    mat.diffuse_color = m["base_color"]  # viewport/workbench colour
    return mat


def _hex_linear(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c] + [1.0]


def rad(v):
    return [math.radians(a) for a in v]


def build(graph_path, out_dir):
    t0 = time.time()
    with open(graph_path, "r", encoding="utf-8") as f:
        g = json.load(f)
    os.makedirs(out_dir, exist_ok=True)

    # Start from an empty scene (factory startup has a cube/camera/light).
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = "Nelavista"
    apply_render_settings(scene, g["render"])
    emit("PROGRESS", stage="build", message="scene reset", blender=bpy.app.version_string)

    # World
    world = bpy.data.worlds.new("World")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = list(g["world"]["color"]) + [1.0]
    bg.inputs["Strength"].default_value = g["world"].get("strength", 1.0)
    scene.world = world

    mats = {m["id"]: (matlib.make(m["id"], m["preset"], m["base_color"], m.get("params"))
                      if m.get("preset") else make_material(m)) for m in g["materials"]}
    quality = g["render"].get("quality") or {"subdiv": 1, "ring": 12, "bevel_segments": 1}
    coll = scene.collection

    objs = {}
    for o in g["objects"]:
        if o["primitive"] == "empty":
            ob = bpy.data.objects.new(o["id"], None)
            ob.empty_display_type = "PLAIN_AXES"
        elif o["primitive"] == "asset":
            am = assets.build(o["asset"], o.get("params") or {}, quality, uid=o["id"])
            ob = bpy.data.objects.new(o["id"], am.mesh)
            for i, slot in enumerate(am.slots):
                mid = (o.get("material_slots") or {}).get(slot)
                if mid:
                    mat = mats[mid]
                else:  # builder default for slots the compiler didn't set
                    preset, colour = am.defaults[slot]
                    mat = matlib.make(f"default_{preset}_{colour}", preset, _hex_linear(colour), {})
                ob.material_slots[i].link = "OBJECT"
                ob.material_slots[i].material = mat
            for kind, cfg in am.modifiers:
                if kind == "SUBSURF":
                    mod = ob.modifiers.new("subsurf", "SUBSURF")
                    mod.levels, mod.render_levels = cfg["levels"], cfg["render_levels"]
        else:
            ob = bpy.data.objects.new(o["id"], primitive_mesh(o["primitive"]))
            if o.get("material_id"):
                slot = ob.material_slots[0]
                slot.link = "OBJECT"
                slot.material = mats[o["material_id"]]
        if not o.get("cast_shadow", True) and hasattr(ob, "visible_shadow"):
            ob.visible_shadow = False
        coll.objects.link(ob)
        objs[o["id"]] = ob
    for o in g["objects"]:  # second pass: parents exist now
        ob = objs[o["id"]]
        if o.get("parent_id"):
            ob.parent = objs[o["parent_id"]]
        ob.location = o["location"]
        quat = o.get("rotation_mode") == "QUATERNION"
        if quat:
            ob.rotation_mode = "QUATERNION"
            ob.rotation_quaternion = Euler(rad(o["rotation"]), "XYZ").to_quaternion()
        else:
            ob.rotation_euler = rad(o["rotation"])
        ob.scale = o["scale"]
        for k in o.get("keyframes", []):
            if k.get("location") is not None:
                ob.location = k["location"]
                ob.keyframe_insert("location", frame=k["frame"])
            if quat and (k.get("quaternion") or k.get("rotation") is not None):
                ob.rotation_quaternion = Quaternion(k["quaternion"]) if k.get("quaternion") \
                    else Euler(rad(k["rotation"]), "XYZ").to_quaternion()
                ob.keyframe_insert("rotation_quaternion", frame=k["frame"])
            elif k.get("rotation") is not None:
                ob.rotation_euler = rad(k["rotation"])
                ob.keyframe_insert("rotation_euler", frame=k["frame"])
            if k.get("scale") is not None:
                ob.scale = k["scale"]
                ob.keyframe_insert("scale", frame=k["frame"])
        sk = o.get("shape_keys") or []
        if sk and ob.data is not None and getattr(ob.data, "shape_keys", None):
            blocks = ob.data.shape_keys.key_blocks
            for kf in sk:
                for name, val in kf["values"].items():
                    if name in blocks:
                        blocks[name].value = val
                        blocks[name].keyframe_insert("value", frame=kf["frame"])
    emit("PROGRESS", stage="build", message=f"{len(objs)} objects, {len(mats)} materials")

    for l in g["lights"]:
        ld = bpy.data.lights.new(l["id"], l["type"])
        ld.energy = l["energy"]
        ld.color = l["color"]
        if l["type"] == "AREA":
            ld.size = l.get("size", 1.0)
        elif l["type"] in ("POINT", "SPOT"):
            ld.shadow_soft_size = l.get("size", 0.25)
        elif l["type"] == "SUN":
            ld.angle = l.get("size", math.radians(3.0)) if l.get("size", 1.0) < 0.5 else math.radians(3.0)
        q = g["render"].get("quality") or {}
        if l.get("fill") and not q.get("fill_shadows", True) and hasattr(ld, "use_shadow"):
            ld.use_shadow = False
        lo = bpy.data.objects.new(l["id"], ld)
        lo.location = l["location"]
        lo.rotation_euler = rad(l["rotation"])
        coll.objects.link(lo)

    cams = {}
    for c in g["cameras"]:
        cd = bpy.data.cameras.new(c["id"])
        cd.lens = c["lens_mm"]
        cd.clip_start = 0.05
        cd.clip_end = 500
        if c.get("fstop"):
            cd.dof.use_dof = True
            cd.dof.aperture_fstop = c["fstop"]
        co = bpy.data.objects.new(c["id"], cd)
        co.rotation_mode = "QUATERNION"
        coll.objects.link(co)
        prev = None
        for k in c["keys"]:
            loc = Vector(k["location"])
            q = (Vector(k["look_at"]) - loc).to_track_quat("-Z", "Y")
            if prev is not None and prev.dot(q) < 0:  # keep quaternions continuous
                q.negate()
            prev = q
            co.location = loc
            co.rotation_quaternion = q
            co.keyframe_insert("location", frame=k["frame"])
            co.keyframe_insert("rotation_quaternion", frame=k["frame"])
            if c.get("fstop") and k.get("focus_distance"):
                cd.dof.focus_distance = k["focus_distance"]
                cd.dof.keyframe_insert("focus_distance", frame=k["frame"])
        cams[c["id"]] = co

    for cut in g["camera_cuts"]:
        m = scene.timeline_markers.new(f"cut_{cut['camera_id']}", frame=cut["frame"])
        m.camera = cams[cut["camera_id"]]
    for mk in g.get("markers", []):
        scene.timeline_markers.new(mk["label"], frame=mk["frame"])
    scene.camera = cams[g["camera_cuts"][0]["camera_id"]]

    blend_path = os.path.join(out_dir, "scene.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path, compress=True)
    emit("PROGRESS", stage="build", message="saved scene.blend")

    # Storyboard stills: one per shot, using that shot's camera.
    set_image_output(scene, video=False)
    stills = []
    cuts = sorted(g["camera_cuts"], key=lambda c: c["frame"])
    frames = g["render"].get("preview_frames") or [scene.frame_start]
    for i, frame in enumerate(frames):
        active = [c for c in cuts if c["frame"] <= frame]
        scene.camera = cams[(active[-1] if active else cuts[0])["camera_id"]]
        scene.frame_set(frame)
        name = f"preview_{i + 1:02d}.png"
        scene.render.filepath = os.path.join(out_dir, name)
        bpy.ops.render.render(write_still=True)
        stills.append(name)
        emit("PROGRESS", stage="preview", done=i + 1, total=len(frames), file=name)

    emit("RESULT", ok=True, mode="build", files=["scene.blend"] + stills,
         seconds=round(time.time() - t0, 2), blender=bpy.app.version_string)


# ------------------------------------------------------------------ render

def apply_overrides(scene, overrides):
    if overrides:
        r = {"engine": scene.render.engine, "fps": scene.render.fps,
             "resolution": [scene.render.resolution_x, scene.render.resolution_y]}
        r.update(overrides)
        apply_render_settings(scene, r)
        q = overrides.get("quality")
        if q:  # same scene.blend, different geometry level
            for ob in scene.objects:
                for mod in ob.modifiers:
                    if mod.type == "SUBSURF":
                        mod.render_levels = q.get("subdiv", mod.render_levels)


def attach_audio(scene, wav_path):
    """Add the scene's final mix as a sound strip and encode it as AAC in the MP4."""
    if not os.path.exists(wav_path):
        raise RuntimeError(f"audio file not found: {wav_path}")
    ed = scene.sequence_editor_create()
    coll = getattr(ed, "strips", None) or getattr(ed, "sequences")
    for st in list(coll):
        if st.type == "SOUND":
            coll.remove(st)
    coll.new_sound("nelatoon_mix", wav_path, 1, scene.frame_start)
    ff = scene.render.ffmpeg
    ff.audio_codec = "AAC"
    ff.audio_channels = "MONO"
    ff.audio_mixrate = 44100
    ff.audio_bitrate = 192
    emit("PROGRESS", stage="audio", message=f"muxing {os.path.basename(wav_path)}")


def render(out_dir, overrides):
    t0 = time.time()
    scene = bpy.context.scene
    apply_overrides(scene, overrides)
    set_image_output(scene, video=True)
    if overrides and overrides.get("audio"):   # opt-in: mux a mixed WAV (performance layer)
        attach_audio(scene, overrides["audio"])
    for old in glob.glob(os.path.join(out_dir, "_render*.mp4")):
        os.remove(old)
    scene.render.filepath = os.path.join(out_dir, "_render")
    total = scene.frame_end - scene.frame_start + 1

    def on_frame(sc, *_):
        emit("PROGRESS", stage="render", done=sc.frame_current - sc.frame_start + 1, total=total)

    bpy.app.handlers.render_write.append(on_frame)
    emit("PROGRESS", stage="render", done=0, total=total,
         message=f"{scene.render.engine} {scene.render.resolution_x}x{scene.render.resolution_y}")
    bpy.ops.render.render(animation=True)

    produced = sorted(glob.glob(os.path.join(out_dir, "_render*.mp4")), key=os.path.getmtime)
    if not produced:
        raise RuntimeError("Blender finished but no MP4 was written")
    final = os.path.join(out_dir, "video.mp4")
    if os.path.exists(final):
        os.remove(final)
    os.replace(produced[-1], final)
    emit("RESULT", ok=True, mode="render", files=["video.mp4"], frames=total,
         seconds=round(time.time() - t0, 2), blender=bpy.app.version_string)


# ------------------------------------------------------------------ frames (GPU worker)

def frames(out_dir, overrides):
    """scene.blend -> <out_dir>/frames/frame_####.png for one frame range.

    Used by kaggle/render_worker.py. Frames that already exist are skipped
    (Blender's no-overwrite rule), which is what makes an interrupted render
    resumable. Extra override keys beyond `render` mode:
      device "GPU"|"CPU", gpu_backends ["CUDA","OPTIX"], require_gpu bool,
      frame_start / frame_end (the chunk), persistent_data bool.
    """
    t0 = time.time()
    scene = bpy.context.scene
    apply_overrides(scene, overrides)
    dev = {"device": "n/a", "engine": scene.render.engine}
    if scene.render.engine == "CYCLES":
        import render_device
        dev.update(render_device.configure(scene, overrides.get("device", "CPU"),
                                           tuple(overrides.get("gpu_backends") or ("CUDA", "OPTIX")),
                                           bool(overrides.get("require_gpu")),
                                           overrides.get("gpu_limit")))
        scene.render.use_persistent_data = bool(overrides.get("persistent_data", True))
    emit("PROGRESS", stage="device", **dev)

    set_image_output(scene, video=False)
    frames_dir = os.path.join(out_dir, "frames")
    os.makedirs(frames_dir, exist_ok=True)
    scene.render.filepath = os.path.join(frames_dir, "frame_####")
    scene.render.use_file_extension = True
    scene.render.use_overwrite = False   # resume: never re-render a finished frame
    scene.render.use_placeholder = False
    total = scene.frame_end - scene.frame_start + 1
    times, started = [], {}

    def on_pre(sc, *_):
        started["t"] = time.time()

    def on_write(sc, *_):
        dt = round(time.time() - started.get("t", time.time()), 2)
        times.append({"frame": sc.frame_current, "seconds": dt})
        emit("PROGRESS", stage="render", frame=sc.frame_current, seconds=dt,
             done=sc.frame_current - sc.frame_start + 1, total=total)

    bpy.app.handlers.render_pre.append(on_pre)
    bpy.app.handlers.render_write.append(on_write)
    emit("PROGRESS", stage="render", done=0, total=total,
         message=f"{scene.render.engine} {dev.get('device')} {scene.render.resolution_x}x{scene.render.resolution_y} "
                 f"frames {scene.frame_start}-{scene.frame_end}")
    bpy.ops.render.render(animation=True)
    emit("RESULT", ok=True, mode="frames", frame_start=scene.frame_start, frame_end=scene.frame_end,
         rendered=times, device=dev, samples=getattr(scene.cycles, "samples", None),
         resolution=[scene.render.resolution_x, scene.render.resolution_y],
         seconds=round(time.time() - t0, 2), blender=bpy.app.version_string)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    try:
        if argv and argv[0] == "build":
            build(argv[1], argv[2])
        elif argv and argv[0] == "render":
            render(argv[1], json.loads(argv[2]) if len(argv) > 2 else {})
        elif argv and argv[0] == "frames":
            frames(argv[1], json.loads(argv[2]) if len(argv) > 2 else {})
        else:
            raise SystemExit("usage: build <graph.json> <out_dir> | render <out_dir> [json] | frames <out_dir> [json]")
    except Exception as e:  # report cleanly, then fail the process
        traceback.print_exc()
        emit("RESULT", ok=False, error=f"{type(e).__name__}: {e}")
        sys.stdout.flush()
        os._exit(1)


main()
