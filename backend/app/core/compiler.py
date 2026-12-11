"""Compile a ScenePlan (film semantics) into a SceneGraph (explicit geometry).

Pipeline inside the compiler:
    environment kit (room shell + default dressing)      core/environments.py
    -> layout solver: relations -> coordinates            core/layout.py
    -> prop geometry from the asset library               core/assets.py
    -> room architecture + light rigs                     core/stage.py
    -> characters: persistent definitions, skeleton,
       face, pose/IK animation                            core/characters/
    -> whole-body actions (walk/jump/...) on root tracks  (here)
    -> camera solver with framing/composition checks      core/camera.py
Visual constants come from core/style.py only.
Pure Python, deterministic, testable without Blender. Every check result is written
to SceneGraph.diagnostics, which the pipeline copies into the job log.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Literal, Optional

from . import assets, stage, style
from .camera import CameraSolver, Subject
from .characters.toon.framing import framing_bounds, standing_head_centre_z
from .characters import Human
from .environments import Kit, kit_for
from .geom import add, front, lerp, local_to_world, norm, sub
from .layout import Layout, Placement
from .plan_schema import ActionSpec, ScenePlan, ShotSpec
from .scene_graph import (
    CameraCut, Keyframe, Light, Marker, Material, RenderSettings, SceneGraph, SceneObject, World,
)

Quality = Literal["preview", "final"]
AssetQuality = Literal["preview", "standard", "cinematic"]

FPS = 24

BASE_RESOLUTION = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080)}
QUALITY = {
    "preview": {"resolution": {"16:9": (1280, 720), "9:16": (720, 1280), "1:1": (720, 720)}, "samples": 12},
    "final": {"resolution": BASE_RESOLUTION, "samples": 64},
}
ROOT_ACTIONS = {"walk", "run", "move_to", "jump", "turn", "fall", "surprised", "laugh", "cry", "confused",
                "nod", "shake_head", "pick_up", "talk", "wave", "point", "sit", "stand"}


def render_resolution(aspect: str, quality: str) -> list[int]:
    q = QUALITY.get(quality, QUALITY["preview"])
    w, h = q["resolution"].get(aspect, q["resolution"]["16:9"])
    return [w, h]


# Colour words the AI may write instead of hex codes.
NAMED_COLOURS = {
    "black": "#111111", "white": "#f5f5f5", "grey": "#9ca3af", "gray": "#9ca3af", "red": "#dc2626",
    "maroon": "#7f1d1d", "burgundy": "#7f1d1d", "pink": "#ec4899", "orange": "#ea580c", "yellow": "#facc15",
    "mustard": "#d4a017", "gold": "#d4a017", "brown": "#7c4a1e", "beige": "#d6c3a1", "cream": "#f3ead3",
    "green": "#16a34a", "olive": "#6b7a2a", "lime": "#84cc16", "teal": "#0f766e", "turquoise": "#14b8a6",
    "blue": "#2563eb", "navy": "#1e3a8a", "sky": "#38bdf8", "purple": "#7c3aed", "violet": "#7c3aed",
    "lavender": "#a78bfa", "khaki": "#bfa76f", "tan": "#c19a6b", "coral": "#f97362", "peach": "#fdba74",
    "indigo": "#4338ca", "cyan": "#06b6d4", "magenta": "#c026d3", "wine": "#6d1a36", "charcoal": "#374151",
}


def resolve_colour(value: str) -> str:
    """'#aabbcc' stays; 'mustard yellow' -> the most specific known word ('mustard'); unknown -> ''."""
    v = (value or "").strip().lower()
    if v.startswith("#") and len(v) == 7:
        return v
    if len(v) == 6 and all(c in "0123456789abcdef" for c in v):
        return "#" + v
    for word in v.replace("-", " ").split():
        if word in NAMED_COLOURS:
            return NAMED_COLOURS[word]
    return ""


def hex_to_linear(hex_color: str, alpha: float = 1.0) -> list[float]:
    h = (resolve_colour(hex_color) or "#a3a3a3").lstrip("#")
    if len(h) != 6:
        h = "a3a3a3"
    try:
        int(h, 16)
    except ValueError:
        h = "a3a3a3"
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255.0
        out.append(round(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4, 4))
    return out + [alpha]


@dataclass
class Track:
    """Whole-body animation state for one standing character root."""
    loc: list
    rot: list
    scl: list = field(default_factory=lambda: [1.0, 1.0, 1.0])
    keys: dict = field(default_factory=dict)
    last_frame: int = 0

    def key(self, frame: int) -> None:
        self.keys[frame] = Keyframe(frame=frame, location=[round(v, 4) for v in self.loc],
                                    rotation=[round(v, 3) for v in self.rot], scale=list(self.scl))
        self.last_frame = max(self.last_frame, frame)

    def at(self, frame: int, attr: str = "location") -> list:
        if not self.keys:
            return list(self.loc if attr == "location" else self.rot)
        frames = sorted(self.keys)
        get = lambda f: getattr(self.keys[f], attr)
        if frame <= frames[0]:
            return list(get(frames[0]))
        for a, b in zip(frames, frames[1:]):
            if a <= frame <= b:
                return lerp(get(a), get(b), (frame - a) / (b - a))
        return list(get(frames[-1]))


class Compiler:
    def __init__(self, plan: ScenePlan, job_id: str, quality: Quality = "preview", engine: str = "CYCLES",
                 asset_quality: AssetQuality = "preview", performance=None):
        self.plan, self.job_id, self.quality, self.engine = plan, job_id, quality, engine
        self.performance = performance        # voice timing (core/performance); None = no lip pass
        self.asset_quality = asset_quality
        self.materials: dict[str, Material] = {}
        self.objects: list[SceneObject] = []
        self.obj_by_id: dict[str, SceneObject] = {}
        self.lights: list[Light] = []
        self.diag: list[str] = []
        self.humans: dict[str, Human] = {}
        self.tracks: dict[str, Track] = {}
        self.fixtures: list = []
        self.night = plan.environment.time_of_day == "night"

    # ------------------------------------------------------------ helpers
    linear = staticmethod(hex_to_linear)

    def mat(self, hex_color: str, roughness: float = 0.6, emission: float = 0.0) -> str:
        """Legacy flat material (primitive objects)."""
        mid = f"mat_{(hex_color or 'a3a3a3').lstrip('#').lower()}_{int(roughness * 10)}_{int(emission * 10)}"
        if mid not in self.materials:
            self.materials[mid] = Material(id=mid, base_color=hex_to_linear(hex_color), roughness=roughness,
                                           emission_strength=emission)
        return mid

    def pmat(self, preset: str, hex_color: str) -> str:
        """Procedural material from the style library: response from style.MATERIALS[preset]."""
        hx = resolve_colour(hex_color) or "#a3a3a3"
        mid = f"pm_{preset}_{hx.lstrip('#')}"
        if mid not in self.materials:
            params = dict(style.MATERIALS.get(preset, {}))
            self.materials[mid] = Material(id=mid, base_color=hex_to_linear(hx), roughness=params.get("roughness", 0.6),
                                           metallic=params.get("metallic", 0.0), preset=preset, params=params)
        return mid

    def add(self, **kw) -> SceneObject:
        obj = SceneObject(**kw)
        if obj.id in self.obj_by_id:
            raise ValueError(f"duplicate object id {obj.id}")
        self.objects.append(obj)
        self.obj_by_id[obj.id] = obj
        return obj

    def asset_obj(self, oid, asset, params, slots, loc, rot=None, parent=None, **kw) -> SceneObject:
        return self.add(id=oid, primitive="asset", asset=asset, params=params, material_slots=slots,
                        location=[round(v, 4) for v in loc], rotation=rot or [0.0, 0.0, 0.0], parent_id=parent, **kw)

    # ------------------------------------------------------------ props
    def build_props(self, layout: Layout) -> None:
        for p in layout.placed.values():
            if p.kind == "character":
                continue
            e = layout.ents[p.id]
            root = f"prop_{p.id}"
            base = assets.DIMS.get(p.kind)
            s = p.dims.w / base.w if base and base.w else 1.0
            self.add(id=root, primitive="empty", location=[round(v, 4) for v in p.pos], rotation=[0, 0, round(p.yaw, 3)],
                     scale=[s, s, s])
            for part in assets.parts(p.kind, e.color, seed=p.id, night=self.night):
                parent = f"{root}_{part.parent}" if part.parent else root
                if part.primitive == "asset":
                    slots = {k: self.pmat(preset, col) for k, (preset, col) in (part.slots or {}).items()}
                    self.add(id=f"{root}_{part.suffix}", primitive="asset", asset=part.asset, params=part.params or {},
                             material_slots=slots, location=part.loc, rotation=part.rot or [0, 0, 0],
                             parent_id=parent, unique=part.unique, cast_shadow=part.cast_shadow)
                    continue
                mid = None if part.primitive == "empty" else self.mat(part.color, part.roughness, part.emission)
                self.add(id=f"{root}_{part.suffix}", primitive=part.primitive, location=part.loc, scale=part.scale,
                         rotation=part.rot or [0, 0, 0], material_id=mid, parent_id=parent)

    # ------------------------------------------------------------ actions
    def apply_root_action(self, cid: str, a: ActionSpec, f0: int, f1: int, layout: Layout) -> None:
        tr = self.tracks[cid]
        f0 = max(f0, tr.last_frame)
        if f1 - f0 < 2:
            return
        tr.key(f0)
        t = a.type
        base_yaw = tr.rot[2]

        def wiggle(step, apply, reset):
            f, flip = f0 + step, 1
            while f < f1:
                apply(flip)
                tr.key(f)
                f += step
                flip *= -1
            reset()
            tr.key(f1)

        if t in ("walk", "run", "move_to"):
            dest = a.to[:2] if a.to and len(a.to) >= 2 else None
            if dest is None and a.target_id and a.target_id in layout.placed:
                tp = layout.placed[a.target_id].pos
                v = norm([tr.loc[0] - tp[0], tr.loc[1] - tp[1], 0.0])
                dest = [tp[0] + v[0] * 0.9, tp[1] + v[1] * 0.9]
            if dest is None:
                fv = front(base_yaw)
                dist = 4.0 if t == "run" else 2.5
                dest = [tr.loc[0] + fv[0] * dist, tr.loc[1] + fv[1] * dist]
            r = layout.room
            dest = [min(max(dest[0], r.xmin + 0.5), r.xmax - 0.5), min(max(dest[1], r.ymin + 0.5), r.ymax - 0.5)]
            start = list(tr.loc)
            dx, dy = dest[0] - start[0], dest[1] - start[1]
            yaw = math.degrees(math.atan2(dx, -dy)) if (dx or dy) else base_yaw
            tr.rot = [0.0, 0.0, yaw]
            tr.key(min(f0 + 3, f1 - 1))
            step = 4 if t == "run" else 6
            bob = 0.06 if t == "run" else 0.025
            f, up = f0 + step, True
            while f < f1:
                k = (f - f0) / (f1 - f0)
                tr.loc = [lerp(start[0], dest[0], k), lerp(start[1], dest[1], k), bob if up else 0.0]
                tr.rot = [6.0 if t == "run" else 0.0, 0.0, yaw]
                tr.key(f)
                f += step
                up = not up
            tr.loc, tr.rot = [dest[0], dest[1], 0.0], [0.0, 0.0, yaw]
            tr.key(f1)
        elif t == "jump":
            mid = (f0 + f1) // 2
            tr.scl = [1.05, 1.05, 0.92]; tr.key(f0 + 2)
            tr.scl = [1.0, 1.0, 1.0]; tr.loc[2] = 0.5; tr.key(mid)
            tr.loc[2] = 0.0; tr.key(f1)
        elif t == "turn":
            tr.rot[2] += 180.0; tr.key(f1)
        elif t == "fall":
            tr.rot[0] = 80.0; tr.key(f1)
        elif t == "surprised":
            tr.loc[2] = 0.2; tr.key(min(f0 + 5, f1 - 1))
            tr.loc[2] = 0.0; tr.key(f1)
        elif t == "laugh":
            wiggle(4, lambda s: tr.loc.__setitem__(2, 0.04 if s > 0 else 0.0), lambda: tr.loc.__setitem__(2, 0.0))
        elif t in ("cry", "confused"):
            wiggle(8, lambda s: tr.rot.__setitem__(1, 4.0 * s), lambda: tr.rot.__setitem__(1, 0.0))
        elif t == "shake_head":
            wiggle(5, lambda s: tr.rot.__setitem__(2, base_yaw + 8.0 * s), lambda: tr.rot.__setitem__(2, base_yaw))
        elif t == "pick_up":
            mid = (f0 + f1) // 2
            tr.rot[0] = 25.0; tr.key(mid)
            tr.rot[0] = 0.0; tr.key(f1)
        else:  # talk / wave / point / nod / sit / stand: small body accent
            wiggle(8, lambda s: tr.rot.__setitem__(1, 1.5 * s), lambda: tr.rot.__setitem__(1, 0.0))

    # ------------------------------------------------------------ camera subjects
    def subject_for(self, sid: Optional[str], shot: ShotSpec, layout: Layout) -> Subject:
        hero = layout.hero_id
        if sid is None or (sid not in layout.placed and sid not in self.humans):
            sid = hero if shot.camera.shot_type != "establishing" or hero else None
        if sid in self.humans:
            hm = self.humans[sid]
            p = layout.placed[sid]
            own = {sid, p.seat or "", p.desk or ""}
            wide = shot.camera.shot_type in ("establishing", "wide", "medium_wide")
            bounds = framing_bounds(hm)          # None for legacy characters -> original path below
            if bounds is not None:
                return self._bounded_subject(sid, shot, layout, hm, p, own, wide, bounds)
            if hm.seated:
                head = hm.head_world()
                anchor = hm.book.pos if hm.book else (layout.placed[p.desk].pos[:2] + [layout.placed[p.desk].top_z]
                                                      if p.desk else [p.pos[0], p.pos[1], 0.6])
                close = shot.camera.shot_type in ("close_up", "over_the_shoulder")
                focus = head if close else lerp(head, anchor, 0.16 if wide else 0.1)
                pts = [add(head, [0, 0, 0.16]), anchor] if not close else [add(head, [0, 0, 0.14]), add(head, [0, 0, -0.12])]
                if shot.camera.shot_type in ("establishing", "wide") and p.desk:
                    d = layout.placed[p.desk]
                    pts += [local_to_world(d.pos, d.yaw, [sx * d.dims.w / 2, 0, d.top_z]) for sx in (-1, 1)]
                return Subject(sid, lambda f, v=focus: list(v), lambda f, v=pts: v, lambda f, y=p.yaw: y,
                               lambda f, v=head: v, own)
            tr = self.tracks[sid]
            h = layout.ents[sid].height

            def at(f, z):
                l = tr.at(f)
                return [l[0], l[1], z]
            close = shot.camera.shot_type == "close_up"
            fz = h * (0.9 if close else (0.55 if wide else 0.72))
            return Subject(sid, lambda f: at(f, fz),
                           lambda f: [at(f, h + 0.08), at(f, h * 0.75 if close else 0.05)],
                           lambda f: tr.at(f, "rotation")[2], lambda f: at(f, h * 0.92), own)
        if sid and sid in layout.placed:
            p = layout.placed[sid]
            c = [p.pos[0], p.pos[1], p.pos[2] + p.dims.h / 2]
            return Subject(sid, lambda f: c, lambda f: [c], lambda f: (p.yaw + 180.0) if p.kind != "character" else p.yaw,
                           lambda f: c, {sid})
        # whole scene: frame the stage
        r = layout.room
        c = [layout.kit.stage[0], layout.kit.stage[1], 0.9]
        return Subject(None, lambda f: c, lambda f: [c], lambda f: 0.0, lambda f: c, set())

    def _bounded_subject(self, sid, shot: ShotSpec, layout: Layout, hm, p, own, wide, bounds) -> Subject:
        """Camera subject for characters that publish framing bounds (toon-1): same shot logic as
        the legacy path, but head top / chin come from the character's real head and hair, and the
        standing head height comes from its body instead of the plan's height estimate."""
        top, chin, half = bounds

        def sides(c, yaw_deg):   # head + hair horizontal extent: left/right and front/back (3/4 views)
            a = math.radians(yaw_deg)
            ax, ay = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
            return [[c[0] + s * half * v[0], c[1] + s * half * v[1], c[2]] for v in (ax, ay) for s in (-1, 1)]
        if hm.seated:
            head = hm.head_world()
            anchor = hm.book.pos if hm.book else (layout.placed[p.desk].pos[:2] + [layout.placed[p.desk].top_z]
                                                  if p.desk else [p.pos[0], p.pos[1], 0.6])
            close = shot.camera.shot_type in ("close_up", "over_the_shoulder")
            focus = head if close else lerp(head, anchor, 0.16 if wide else 0.1)
            pts = ([add(head, [0, 0, top + 0.02]), anchor] if not close
                   else [add(head, [0, 0, top]), add(head, [0, 0, chin])] + sides(head, p.yaw))
            if shot.camera.shot_type in ("establishing", "wide") and p.desk:
                d = layout.placed[p.desk]
                pts += [local_to_world(d.pos, d.yaw, [sx * d.dims.w / 2, 0, d.top_z]) for sx in (-1, 1)]
            return Subject(sid, lambda f, v=focus: list(v), lambda f, v=pts: v, lambda f, y=p.yaw: y,
                           lambda f, v=head: v, own, bounds[:2])
        tr = self.tracks[sid]
        hz = standing_head_centre_z(hm)
        crown = hz + top

        def at(f, z):
            l = tr.at(f)
            return [l[0], l[1], z]
        close = shot.camera.shot_type == "close_up"
        fz = hz if close else crown * (0.55 if wide else 0.72)
        low = hz + chin - 0.1 if close else 0.05
        def pts(f):
            out = [at(f, crown), at(f, low)]
            return out + sides(at(f, hz), tr.at(f, "rotation")[2]) if close else out
        return Subject(sid, lambda f: at(f, fz), pts, lambda f: tr.at(f, "rotation")[2], lambda f: at(f, hz), own,
                       bounds[:2])

    # ------------------------------------------------------------ lights
    # ------------------------------------------------------------ main
    def compile(self) -> SceneGraph:
        plan = self.plan
        kit = kit_for(plan.environment.preset)
        layout = Layout(plan, kit)
        layout.solve()
        world = World()
        stage.build_room(self, kit, layout)
        self.build_props(layout)

        for c in plan.characters:
            p = layout.placed.get(c.id)
            if p is None:
                self.diag.append(f"character {c.id} could not be placed; skipped")
                continue
            hm = Human(c, p, layout, self.add, self.pmat, FPS)
            hm.build()
            self.humans[c.id] = hm
            if not hm.seated:
                self.tracks[c.id] = Track(loc=[p.pos[0], p.pos[1], 0.0], rot=[0.0, 0.0, p.yaw])
            ident = "persistent" if hm.d.persistent else "extra"
            self.diag.append(f"character {c.id}: {ident} '{hm.d.name}', {hm.d.hair.get('style')} hair, "
                             f"{hm.d.clothing.get('top', {}).get('type')} + {hm.d.clothing.get('bottom', {}).get('type')}")

        # Exact shot boundaries: cumulative rounding so the total is exactly round(total * FPS)
        spans, acc, start = [], 0.0, 1
        for shot in plan.shots:
            acc += shot.duration_s
            end = max(start + 1, round(acc * FPS))
            spans.append((start, end))
            start = end + 1
        total = spans[-1][1]

        per_char: dict[str, list] = {cid: [] for cid in self.humans}
        markers: list[Marker] = []
        for shot, (f0, f1) in zip(plan.shots, spans):
            for a in sorted(shot.actions, key=lambda a: a.start_s):
                if a.actor_id not in self.humans:
                    continue
                af0 = min(f0 + round(a.start_s * FPS), f1 - 1)
                af1 = min(max(af0 + 6, af0 + round(a.duration_s * FPS)), f1)
                per_char[a.actor_id].append((af0, af1, a))
            for d in shot.dialogue:
                markers.append(Marker(frame=f0 + round(d.start_s * FPS), label=f"{d.speaker_id}: {d.text}"[:60]))

        # 1) where everyone goes (root motion), 2) cameras on that blocking, 3) performance with the
        # camera known (Phase D staging). Cameras only use layout, rest-pose heads and root tracks.
        for cid, hm in self.humans.items():
            if not hm.seated:
                for f0, f1, a in per_char[cid]:
                    if a.type in ROOT_ACTIONS:
                        self.apply_root_action(cid, a, f0, f1, layout)
                tr = self.tracks[cid]
                if tr.keys:
                    self.obj_by_id[hm.root_id].keyframes = [tr.keys[f] for f in sorted(tr.keys)]

        solver = CameraSolver(kit.room, layout.boxes(), self._aspect())
        cameras, cuts = [], []
        for idx, (shot, (f0, f1)) in enumerate(zip(plan.shots, spans)):
            subj = self.subject_for(shot.camera.subject_id, shot, layout)
            cam = solver.solve(shot, idx, f0, f1, subj)
            cameras.append(cam)
            cuts.append(CameraCut(frame=f0, camera_id=cam.id))
        cam_at = _camera_lookup(cameras, cuts)

        page_owner: set = set()
        for cid, hm in self.humans.items():
            acts = per_char[cid]
            hm.camera_at = cam_at
            for oid, keys, shapes in hm.animate(acts, 1, total):
                if oid in page_owner and keys:
                    self.diag.append(f"{cid}: {oid} already animated by someone else; skipped")
                    continue
                if oid in self.obj_by_id:
                    if keys:
                        self.obj_by_id[oid].keyframes = keys
                        page_owner.add(oid)
                    if shapes:
                        self.obj_by_id[oid].shape_keys = shapes
            self.diag += [f"{cid}: {w}" for w in hm.warnings]
            self.diag += hm.checks()
            from .animation import motion_qc
            hm.motion_metrics = motion_qc.analyse(getattr(hm, "joint_quats", {}), getattr(hm, "motion_events", []), FPS)
            self.diag += motion_qc.report(cid, hm.motion_metrics)
            if getattr(hm, "staging_stats", None):
                from .animation import staging
                self.diag += staging.report(cid, hm.staging_stats)

        if self.performance is not None:    # performance layer: voice-driven mouth, after the solver
            from .performance import lipsync
            self.diag += lipsync.apply(self.obj_by_id, self.performance, FPS)

        rig = stage.build_lights(self, kit, layout, world)
        self.diag.append(f"lighting rig: {rig}")

        q = QUALITY[self.quality]
        aq = style.quality(self.asset_quality)
        render = RenderSettings(engine=self.engine, samples=aq["eevee_samples"] if "EEVEE" in self.engine.upper()
                                else aq["cycles_samples"],
                                resolution=render_resolution(plan.aspect_ratio, self.quality),
                                fps=FPS, frame_start=1, frame_end=total,
                                preview_frames=[(f0 + f1) // 2 for f0, f1 in spans],
                                asset_quality=self.asset_quality, quality=aq,
                                color={"view_transform": style.LIGHTING["view_transform"],
                                       "look": style.LIGHTING["look"], "exposure": style.LIGHTING["exposure"]},
                                compositing=dict(style.COMPOSITING))
        diagnostics = (["layout: " + w for w in layout.warnings] + ["relation " + r for r in layout.report]
                       + self.diag + solver.report
                       + [f"placed {p.id} ({p.kind}) at ({p.pos[0]:.2f}, {p.pos[1]:.2f}, {p.pos[2]:.2f}) yaw {p.yaw:.0f}"
                          f" via {p.relation} {p.target or ''}".rstrip()
                          for p in layout.placed.values() if layout.ents[p.id].source in ("plan", "auto")])
        graph = SceneGraph(job_id=self.job_id, title=plan.title, render=render, world=world,
                           materials=list(self.materials.values()), objects=self.objects, lights=self.lights,
                           cameras=cameras, camera_cuts=cuts, markers=markers, diagnostics=diagnostics)
        from .qc import scene_checks
        graph.diagnostics += scene_checks(graph)
        return graph

    def _aspect(self) -> float:
        w, h = BASE_RESOLUTION[self.plan.aspect_ratio]
        return w / h


def _camera_lookup(cameras: list, cuts: list):
    """frame -> (camera id, camera location) for the camera live at that frame (keys interpolated linearly)."""
    by_id = {c.id: c for c in cameras}
    order = sorted((c.frame, c.camera_id) for c in cuts)

    def at(f: int):
        cid = order[0][1]
        for fr, c in order:
            if fr <= f:
                cid = c
        keys = sorted(by_id[cid].keys, key=lambda k: k.frame)
        if f <= keys[0].frame:
            return cid, list(keys[0].location)
        for a, b in zip(keys, keys[1:]):
            if a.frame <= f <= b.frame:
                t = (f - a.frame) / max(1, b.frame - a.frame)
                return cid, [x + (y - x) * t for x, y in zip(a.location, b.location)]
        return cid, list(keys[-1].location)
    return at


def compile_plan(plan: ScenePlan, job_id: str, quality: Quality = "preview", engine: str = "CYCLES",
                 asset_quality: AssetQuality = "preview", performance=None) -> SceneGraph:
    if not plan.shots:
        raise ValueError("Plan has no shots")
    return Compiler(plan, job_id, quality, engine, asset_quality, performance).compile()
