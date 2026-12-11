"""A Nelatoon character in a scene: skeleton + designed parts + pose/face animation.

Geometry: emitted as asset references (char.head, char.hand, hair.style...) attached to
skeleton joints; Blender builds them (blender_worker/assets). Animation: computed here
with forward kinematics + analytic IK, so contacts (hands on the book, feet on the floor,
hips on the seat) are exact and checkable. Faces: see face.py.
"""
from __future__ import annotations

import math
from typing import Callable, Optional

from .. import style
from ..geom import (Frame, add, cross, dot, euler_xyz, hanging_euler, is_matrix, length, lerp, local_to_world,
                    mat_mul, mat_to_euler_xyz, mat_to_quat, mat_vec, min_arc, mul, norm, rot_z, smoothstep, sub,
                    transpose)
from ..scene_graph import Keyframe, SceneObject, ShapeKeyFrame
from . import face as F
from ..animation import Track
from ..animation import behaviour as BH
from ..animation import staging
from ..animation.curves import Ease, arc, progress

LOOK_EASE = Ease(2.2, 2.6, anticipation=0.12, ant_frac=0.25, overshoot=0.03)     # dip down, rise, settle
REACH_EASE = Ease(1.8, 2.4, anticipation=0.08, ant_frac=0.3)                      # small pull-back first
RETURN_EASE = Ease(2.0, 2.8, overshoot=0.02)
from .registry import CharacterDef, resolve
from .rig import SIDES, Body, Joints, root_frame

ACTION_EXPRESSION = {"read": "focused", "write": "focused", "turn_page": "focused", "look_up": "thoughtful",
                     "notice": "surprised", "glance": "neutral",
                     "pause": "thoughtful", "laugh": "laughing", "surprised": "surprised", "confused": "confused",
                     "cry": "sad", "think": "thoughtful", "shrug": "confused", "facepalm": "embarrassed"}

# book geometry shared with the Blender open_book builder (params are passed explicitly)
BOOK = {"page_w": 0.165, "page_d": 0.232, "hinge_z": 0.017}


def two_bone(S, T, L1, L2, pole):
    v = sub(T, S)
    d = length(v)
    reached = d <= L1 + L2 - 1e-3
    d = min(max(d, abs(L1 - L2) + 1e-3), L1 + L2 - 1e-3)
    u = norm(v)
    a = (L1 * L1 - L2 * L2 + d * d) / (2 * d)
    h = math.sqrt(max(L1 * L1 - a * a, 0.0))
    p = sub(pole, mul(u, dot(pole, u)))
    p = norm(p) if length(p) > 1e-6 else norm(cross(u, [1.0, 0.0, 0.0]))
    return add(add(S, mul(u, a)), mul(p, h)), reached


def _soft_clamp(x: float, lo: float, hi: float, knee: float = 8.0) -> float:
    """Clamp with rounded corners (continuous slope), so limits never cause sticking/jumps."""
    if lo + knee <= x <= hi - knee:
        return x
    if x > hi - knee:
        e = x - (hi - knee)
        return hi - knee + knee * math.tanh(e / knee)
    e = (lo + knee) - x
    return lo + knee - knee * math.tanh(e / knee)


def _smooth_need(need: dict) -> dict:
    """Temporal smoothing of the elbow-lift need: dilate (start lifting early), then average,
    never going below the original need."""
    fs = sorted(need)
    if not fs:
        return {}
    vals = [need[f] for f in fs]
    dil = [max(vals[max(0, i - 4):i + 5]) for i in range(len(vals))]
    avg = [sum(dil[max(0, i - 3):i + 4]) / len(dil[max(0, i - 3):i + 4]) for i in range(len(dil))]
    return {f: max(v, a) for f, v, a in zip(fs, vals, avg)}


def _axes_to_R(X, Y, Z):
    return [[X[0], Y[0], Z[0]], [X[1], Y[1], Z[1]], [X[2], Y[2], Z[2]]]


class Human:
    def __init__(self, spec, place, layout, add_obj: Callable[..., SceneObject], pmat: Callable[..., str], fps: int):
        self.c, self.p, self.layout, self.add_obj, self.pmat, self.fps = spec, place, layout, add_obj, pmat, fps
        self.d: CharacterDef = resolve(spec)
        self.b = Body.from_def(self.d)
        self.root_id = f"char_{spec.id}"
        self.j: dict[str, SceneObject] = {}
        self.parts: dict[str, SceneObject] = {}
        self.warnings: list[str] = []
        self.seated = place.pose == "sitting"
        seat = layout.placed.get(place.seat) if place.seat else None
        self.seat_top = seat.top_z if seat else 0.44
        self.J = Joints(self.b, self.seated, self.seat_top)
        self.hip_z = self.J.hip_z
        self.phase = (F._hash(spec.id) % 1000) / 1000.0 * 2 * math.pi
        self.desk = layout.placed.get(place.desk) if place.desk else None
        self.book = self.notebook = None
        if self.desk:
            items = layout.items_on(self.desk.id)
            self.book = next((i for i in items if i.kind == "open_book"), None) or \
                next((i for i in items if i.kind in ("book", "laptop")), None)
            self.notebook = next((i for i in items if i.kind == "notebook"), None)
        self.hand_pose = "relaxed"
        self.contact_log: list[float] = []

    # ================================================================ geometry
    def build(self) -> None:
        if self.d.system == "toon-1":   # toon-1 cast: same joints and face controls, toon parts
            from .toon.build import build_toon
            return build_toon(self)
        b, d = self.b, self.d
        s = b.H / 1.7
        cl = d.clothing
        top, bottom, shoes = cl.get("top", {}), cl.get("bottom", {}), cl.get("shoes", {})
        skin = self.pmat("skin", d.skin)
        top_m = self.pmat(top.get("material", "cotton"), top.get("color", "#3b82f6"))
        bot_m = self.pmat(bottom.get("material", "denim"), bottom.get("color", "#1e3a5f"))
        hair_m = self.pmat("fabric" if d.hair.get("style") == "headscarf" else "hair", d.hair.get("color", "#120c08"))
        brow_m = self.pmat("hair", "#120c08" if d.hair.get("style") == "headscarf" else d.hair.get("color", "#120c08"))
        fc = d.face
        x, y = self.p.pos[0], self.p.pos[1]
        self.add_obj(id=self.root_id, primitive="empty", location=[x, y, 0.0], rotation=[0.0, 0.0, self.p.yaw])

        def joint(name, parent, loc, rot=None):
            o = self.add_obj(id=f"{self.root_id}_{name}", primitive="empty", location=[round(v, 5) for v in loc],
                             rotation=rot or [0.0, 0.0, 0.0], parent_id=parent, rotation_mode="QUATERNION")
            self.j[name] = o
            return o.id

        def part(name, parent, asset, params, slots, loc=None, rot=None, uid=False):
            o = self.add_obj(id=f"{self.root_id}_{name}", primitive="asset", asset=asset, params=params,
                             material_slots=slots, location=[round(v, 5) for v in (loc or [0, 0, 0])],
                             rotation=rot or [0.0, 0.0, 0.0], parent_id=parent, unique=uid)
            self.parts[name] = o
            return o

        J = self.J
        pelvis = joint("pelvis", self.root_id, J.pelvis)
        spine = joint("spine", pelvis, J.spine)
        neck = joint("neck", spine, J.neck)
        head = joint("head", neck, J.head)

        btype = bottom.get("type", "trousers")
        part("hips", pelvis, "char.hips", {"w": b.hip_w, "d": b.chest_d * 0.98, "bottom": btype},
             {"cloth": bot_m, "belt": self.pmat("leather", "#2a1a10")})
        if btype == "skirt":
            part("skirt", pelvis, "char.skirt", {"w": b.hip_w, "d": b.chest_d, "length": 0.27 * b.H,
                                                 "seated": self.seated}, {"cloth": bot_m})
        ttype = top.get("type", "tshirt")
        part("torso", spine, "char.torso", {"L": b.spine_len, "shoulder": b.sh_x + 0.022 * s, "chest_d": b.chest_d,
                                            "waist_w": b.waist_w, "hip_w": b.hip_w, "bust": b.bust, "top": ttype},
             {"cloth": top_m, "trim": top_m, "buttons": self.pmat("plastic", "#efe9dc")})
        part("neck_mesh", neck, "char.neck", {"r": b.neck_r, "length": b.neck_len}, {"skin": skin})

        part("head_mesh", head, "char.head", {"w": b.head_w, "h": b.head_h, "d": b.head_d, "jaw": fc.get("jaw", 0.78),
                                              "chin": fc.get("chin", 0.1), "cheek": fc.get("cheek", 0.06),
                                              "cranium_back": fc.get("cranium_back", 0.08)},
             {"skin": skin}, loc=b.head_offset)
        part("nose", head, "char.nose", {"w": fc.get("nose_w", 0.034) * s, "l": fc.get("nose_l", 0.029) * s},
             {"skin": skin}, loc=b.feature("nose"))
        for side, sx in SIDES.items():
            part(f"ear_{side}", head, "char.ear", {"size": 0.056 * s}, {"skin": skin}, loc=b.feature("ear", sx))
            eye = joint(f"eye_{side}", head, b.feature("eye", sx))
            part(f"eyeball_{side}", eye, "char.eye", {"r": b.eye_r, "iris_ratio": style.CHARACTER["iris_ratio"],
                                                       "pupil_ratio": style.CHARACTER["pupil_ratio"]},
                 {"sclera": self.pmat("eye_sclera", "#f2ece2"), "iris": self.pmat("eye_iris", fc.get("iris", "#3b2314")),
                  "pupil": self.pmat("eye_pupil", "#050505")})
            lu = joint(f"lid_up_{side}", head, b.feature("eye", sx), [F.LID_UP_REST, 0, 0])
            part(f"lidmesh_up_{side}", lu, "char.eyelid", {"r": b.eye_r, "upper": True},
                 {"skin": skin, "lash": self.pmat("hair", "#0b0806")})
            ll = joint(f"lid_lo_{side}", head, b.feature("eye", sx), [F.LID_LO_REST, 0, 0])
            part(f"lidmesh_lo_{side}", ll, "char.eyelid", {"r": b.eye_r, "upper": False}, {"skin": skin, "lash": skin})
            br = joint(f"brow_{side}", head, b.feature("brow", sx))
            part(f"browmesh_{side}", br, "char.brow", {"side": sx, "length": 0.036 * s,
                                                       "thickness": fc.get("brow_thickness", 0.0045) * s,
                                                       "arch": fc.get("brow_arch", 0.004)}, {"hair": brow_m})
        part("mouth", head, "char.mouth", {"w": 0.05 * s, "full": fc.get("lip_full", 1.0), "curve": 0.012 * s},
             {"lips": self.pmat("lips", fc.get("lip_color", "#5a2e24")), "inside": self.pmat("rubber", "#2a0f0c"),
              "teeth": self.pmat("ceramic", "#f3efe6")}, loc=b.feature("mouth"), uid=True)
        rx, ry, rz = b.head_ellipsoid()
        hstyle = d.hair.get("style", "short_natural")
        part("hair", head, "hair.style", {"style": hstyle, "rx": rx, "ry": ry, "rz": rz, "cz": rz,
                                          "length": d.hair.get("length", 0.3), "seed": d.id,
                                          "back_y": b.chest_d * 0.5 + 0.05 - b.head_offset[1]},
             {"hair": hair_m, "accent": self.pmat("plastic", d.hair.get("accent", "#b91c1c"))}, loc=b.head_offset)

        long_sleeve = ttype in ("shirt", "hoodie", "blouse")
        skirt = btype == "skirt"
        for side, sx in SIDES.items():
            sh = joint(f"shoulder_{side}", spine, J.shoulder(side))
            part(f"sleeve_{side}", sh, "char.limb", {"length": b.L1 * (1.0 if long_sleeve else 0.46), "r0": 0.045 * s * b.g,
                                                      "r1": (0.04 if long_sleeve else 0.043) * s * b.g,
                                                      "preset": top.get("material", "cotton"), "cuff": not long_sleeve,
                                                      "round": False, "start": -0.012},
                 {"main": top_m})
            if not long_sleeve:
                part(f"upper_arm_{side}", sh, "char.limb", {"length": b.L1, "r0": 0.038 * s * b.g, "r1": 0.032 * s * b.g,
                                                              "round": False, "start": -0.02}, {"main": skin})
            el = joint(f"elbow_{side}", sh, [0, 0, -b.L1])
            if long_sleeve:
                part(f"forearm_sleeve_{side}", el, "char.limb", {"length": b.L2 * 0.93, "r0": 0.041 * s * b.g,
                                                                  "r1": 0.034 * s, "preset": top.get("material", "cotton"),
                                                                  "cuff": True}, {"main": top_m})
            part(f"forearm_{side}", el, "char.limb", {"length": b.L2, "r0": 0.033 * s * b.g, "r1": 0.026 * s},
                 {"main": skin})
            wr = joint(f"wrist_{side}", el, [0, 0, -b.L2])
            part(f"hand_{side}", wr, "char.hand", {"length": b.hand_len, "width": b.hand_w, "side": sx,
                                                    "pose": self.hand_pose}, {"skin": skin})
            hp = joint(f"hip_{side}", pelvis, J.hip(side))
            leg_m = skin if skirt else bot_m
            leg_p = "skin" if skirt else bottom.get("material", "denim")
            part(f"thigh_{side}", hp, "char.limb", {"length": b.Lt, "r0": b.thigh_r * 1.05, "r1": 0.05 * s * b.g,
                                                     "preset": leg_p}, {"main": leg_m})
            kn = joint(f"knee_{side}", hp, [0, 0, -b.Lt])
            part(f"shin_{side}", kn, "char.limb", {"length": b.Ls, "r0": 0.05 * s * b.g, "r1": 0.036 * s,
                                                    "preset": leg_p, "cuff": not skirt}, {"main": leg_m})
            an = joint(f"ankle_{side}", kn, [0, 0, -b.Ls])
            stype = shoes.get("type", "sneaker")
            part(f"shoe_{side}", an, "char.shoe", {"length": b.foot_len, "ankle_h": b.ankle_h,
                                                    "kind": "leather" if stype == "leather" else stype,
                                                    "color": shoes.get("color", "#f5f5f4")},
                 {"upper": self.pmat("fabric" if stype == "sneaker" else "leather", shoes.get("color", "#f5f5f4")),
                  "sole": self.pmat("rubber", "#ece9e4" if stype == "sneaker" else "#2b211b"),
                  "lace": self.pmat("cotton", "#fafaf9")})

    # ================================================================ kinematics
    def root(self) -> Frame:
        return root_frame(self.p.pos, self.p.yaw)

    def spine_frame(self, spine_rot) -> Frame:
        return self.root().child(self.J.pelvis, [0, 0, 0]).child(self.J.spine, spine_rot)

    def head_frame(self, spine_rot, neck_rot, head_rot) -> Frame:
        return self.spine_frame(spine_rot).child(self.J.neck, neck_rot).child(self.J.head, head_rot)

    def head_world(self, spine_rot=(13.0, 0.0, 0.0)) -> list:
        hf = self.head_frame(list(spine_rot), [0, 0, 0], [0, 0, 0])
        return hf.to_world(add(self.b.head_offset, [0, 0, self.b.head_h * 0.5]))

    def leg_pose(self, side: str, swing_deg: float = 0.0) -> dict:
        b, sx = self.b, SIDES[side]
        if not self.seated:
            th = [swing_deg, 0.0, 0.0]
            kn = [max(0.0, -swing_deg) * 0.8, 0.0, 0.0]
            R = mat_mul(euler_xyz(th), euler_xyz(kn))
            return {f"hip_{side}": th, f"knee_{side}": kn, f"ankle_{side}": mat_to_euler_xyz(transpose(R))}
        drop_needed = self.hip_z - b.ankle_h - 0.985 * b.Ls
        phi = math.asin(min(max(drop_needed / b.Lt, 0.0), 0.4))
        tdir = norm([sx * 0.08, -math.cos(phi), -math.sin(phi)])
        th = hanging_euler(tdir)
        Rt = euler_xyz(th)
        knee_z = self.hip_z - b.Lt * math.sin(phi)
        drop = knee_z - b.ankle_h
        horiz = math.sqrt(max(b.Ls * b.Ls - drop * drop, 0.0))
        sdir = norm([sx * 0.02, -horiz, -drop])
        kn = hanging_euler(mat_vec(transpose(Rt), sdir))
        R = mat_mul(Rt, euler_xyz(kn))
        return {f"hip_{side}": th, f"knee_{side}": kn, f"ankle_{side}": mat_to_euler_xyz(transpose(R))}

    def _elbow_clear(self, elbow_world) -> bool:
        dl = self.desk
        if dl is None:
            return True
        loc = Frame([dl.pos[0], dl.pos[1], 0], rot_z(math.radians(dl.yaw))).to_local(elbow_world)
        over = abs(loc[0]) < dl.dims.w / 2 + 0.02 and abs(loc[1]) < dl.dims.d / 2 + 0.02
        return not over or elbow_world[2] >= dl.top_z + 0.045

    POLE_RELAXED, POLE_LIFTED = [0.7, 0.5, -0.5], [1.0, 0.1, 0.25]

    def _pole(self, t: float) -> list:
        return [a + (b - a) * t for a, b in zip(self.POLE_RELAXED, self.POLE_LIFTED)]

    def arm_to(self, side: str, spine_rot, palm_world, palm_normal=(0, 0, -1), hand_fwd=None, f: int = 0) -> dict:
        """IK so the palm centre lands on `palm_world` with the palm facing `palm_normal`."""
        b, sx = self.b, SIDES[side]
        sf = self.spine_frame(spine_rot)
        S_local = self.J.shoulder(side)
        S_world = sf.to_world(S_local)
        n = norm(list(palm_normal))
        if hand_fwd is None:
            hv = sub(palm_world, S_world)
            hv = sub(hv, mul(n, dot(hv, n)))
            hand_fwd = norm(hv) if length(hv) > 1e-6 else [0, -1, 0]
        hand_fwd = norm(sub(hand_fwd, mul(n, dot(hand_fwd, n))))
        palm_t = b.hand_w * 0.24
        wrist_world = sub(sub(palm_world, mul(hand_fwd, b.hand_len * 0.3)), mul(n, palm_t))
        T = sf.to_local(wrist_world)
        # Elbow direction: a continuous family from relaxed (out/back/down) to lifted. Pass 1 records the
        # least lift that clears the desk per frame; pass 2 uses that need smoothed over time (no snaps).
        plan = getattr(self, "_pole_plan", None)
        if plan is None:
            need = 1.5
            for k in range(16):           # t > 1 extrapolates past the lifted pose
                pole = self._pole(k / 10)
                E, ok = two_bone(S_local, T, b.L1, b.L2, [sx * pole[0], pole[1], pole[2]])
                if self._elbow_clear(sf.to_world(E)):
                    need = k / 10
                    break
            self._pole_need.setdefault(side, {})[f] = need
        pole = self._pole(plan[side].get(f, 0.0) if plan else self._pole_need[side][f])
        E, ok = two_bone(S_local, T, b.L1, b.L2, [sx * pole[0], pole[1], pole[2]])
        if not ok and f"{side} hand cannot reach its target" not in self.warnings:
            self.warnings.append(f"{side} hand cannot reach its target")
        # Shortest-arc posing: rotate last frame's bone onto the new direction, so the twist about the
        # bone never flips between keys (a fresh euler decomposition would whip the forearm).
        Rs = self._follow(f"shoulder_{side}", norm(sub(E, S_local)))
        Re = self._follow(f"elbow_{side}", mat_vec(transpose(Rs), norm(sub(T, E))))
        # wrist: fingers along hand_fwd, palm facing n
        el_frame = sf.child(S_local, Rs).child([0, 0, -b.L1], Re)
        Z = mul(hand_fwd, -1.0)
        Y = mul(n, -1.0)
        X = norm(cross(Y, Z))
        Y = cross(Z, X)
        Rw = mat_mul(transpose(el_frame.R), _axes_to_R(X, Y, Z))
        return {f"shoulder_{side}": Rs, f"elbow_{side}": Re, f"wrist_{side}": Rw}

    def _follow(self, joint: str, direction) -> list:
        """Local rotation pointing the joint's -Z bone along `direction`, continuous with the last frame."""
        prev = self._prevR.get(joint)
        if prev is None:
            return euler_xyz(hanging_euler(direction))
        axis = [-prev[0][2], -prev[1][2], -prev[2][2]]          # current bone direction (-Z column)
        return mat_mul(min_arc(axis, direction), prev)

    def arm_hang(self, side: str, swing_deg: float = 0.0) -> dict:
        sx = SIDES[side]
        sh = hanging_euler(norm([sx * 0.1, 0.0, -1.0]))
        sh[0] += swing_deg
        return {f"shoulder_{side}": sh, f"elbow_{side}": [-10.0 - max(0.0, -swing_deg) * 0.5, 0.0, 0.0],
                f"wrist_{side}": [0.0, 0.0, sx * 90.0]}

    # ================================================================ book helpers
    def _book_point(self, local) -> list:
        bk = self.book
        return local_to_world([bk.pos[0], bk.pos[1], bk.pos[2]], bk.yaw, local)

    def _rest_targets(self):
        if self.book and self.book.kind == "open_book":
            top = self.book.dims.h
            return (self._book_point([0.16, 0.06, top + 0.004]), self._book_point([-0.165, 0.06, top + 0.004]))
        if self.desk:
            fwd = [math.sin(math.radians(self.p.yaw)), -math.cos(math.radians(self.p.yaw)), 0.0]
            edge = [self.p.pos[0] + fwd[0] * 0.42, self.p.pos[1] + fwd[1] * 0.42, self.desk.top_z + 0.002]
            return (local_to_world(edge, self.p.yaw, [0.16, 0, 0]), local_to_world(edge, self.p.yaw, [-0.16, 0, 0]))
        knee = local_to_world([self.p.pos[0], self.p.pos[1], self.hip_z + 0.09], self.p.yaw, [0, -0.3, 0])
        return (local_to_world(knee, 0, [0.06, 0, 0]), local_to_world(knee, 0, [-0.06, 0, 0]))

    def page_grab(self, theta_deg: float) -> list:
        t = math.radians(theta_deg)
        r = BOOK["page_w"] * 0.85
        return self._book_point([-r * math.cos(t), 0.05, BOOK["hinge_z"] + r * math.sin(t) + 0.004])

    # ================================================================ animation
    def animate(self, actions: list, f_start: int, f_end: int) -> list:
        """Key the skeleton and face. Returns extra keyed objects: [(object_id, keyframes, shape_keys)].

        Three stages (core/animation):
          1. intent  - the actions write per-body-part channels (attention, eye target, head target,
                       lean, chest yaw, hands, expression, blink, page) for every frame
          2. layers  - per-channel timing: delays, springs, micro-motion (body parts decouple here)
          3. solve   - IK, face and constraints read the processed channels at the key frames
        """
        ch = self._intent(actions, f_start, f_end)
        self._layers(ch, actions, f_start, f_end)
        return self._solve(ch, f_start, f_end)

    # ---------------------------------------------------------------- 1. intent
    def _intent(self, actions: list, f_start: int, f_end: int) -> dict:
        fps = self.fps
        turns = [(f0, f1) for f0, f1, a in actions if a.type == "turn_page"]
        writes = [(f0, f1) for f0, f1, a in actions if a.type == "write"]
        walks = [(f0, f1, a) for f0, f1, a in actions if a.type in ("walk", "run", "move_to")]
        lookups = [(f0, f1) for f0, f1, a in actions if a.type in ("look_up", "think")]
        pauses = [(f0, f1) for f0, f1, a in actions if a.type in ("pause", "idle")]
        nods = [(f0, f1, a.type) for f0, f1, a in actions if a.type in ("nod", "shake_head")]
        talks = [(f0, f1) for f0, f1, a in actions if a.type in ("talk", "laugh")]
        notices = [(f0, f1, a) for f0, f1, a in actions if a.type in ("notice", "glance")]
        can_turn = self.seated and self.book is not None and self.book.kind == "open_book"
        if turns and not can_turn:
            self.warnings.append("turn_page needs the character seated at a desk with an open_book")
        first_turn = turns[0] if (turns and can_turn) else None
        look_layer = style.ANIMATION["layers_enabled"]["look"]
        overlap = style.ANIMATION["layers_enabled"]["overlap"]
        fixations = BH.reading_fixations(self.c.id, f_start, f_end, fps,
                                         lambda x, y: self._book_point([x, y, 0.03])) \
            if (look_layer and self.seated and self.book) else {}

        expr = F.ExpressionTrack(default=self.d.default_expression)
        for f0, f1, a in actions:
            name = a.emotion if a.emotion and a.emotion != "neutral" else ACTION_EXPRESSION.get(a.type)
            if name:
                expr.events.append((f0, f1 if a.type not in ("look_up", "think") else f_end, name))

        rest_l, rest_r = self._rest_targets() if self.seated else (None, None)
        T = lambda init: Track(f_start, f_end, init)
        ch = {"lean": T(0.0), "chest_yaw": T(0.0), "swing": T(0.0), "hand_l": T([0.0, 0.0, 0.0]),
              "hand_r": T([0.0, 0.0, 0.0]), "attention": T([0.0, 0.0, 0.0]), "head_pos": T([0.0, 0.0, 0.0]),
              "nod_pitch": T(0.0), "nod_yaw": T(0.0), "blink": T(0.0), "page": T(0.0)}
        ch["expr"] = {}
        ch["mouth_talk"] = {}
        ch["meta"] = {"first_turn": first_turn, "actions": actions, "expr": expr}
        for f in range(f_start, f_end + 1):
            t = f / fps
            breath = math.sin(2 * math.pi * t / 3.6 + self.phase)
            ch["expr"][f] = expr.at(f)
            look_w = 0.0
            for f0, f1 in lookups:
                if f >= f0:
                    u = (f - f0) / max(1, (f1 - f0))
                    look_w = max(look_w, progress(u, LOOK_EASE) if overlap else smoothstep(u))
            paused = any(f0 <= f <= f1 for f0, f1 in pauses)
            if self.seated:
                lean = 13.0 + 0.8 * breath - 6.0 * look_w
                hand_l, hand_r = list(rest_l), list(rest_r)
                reading = not (paused or look_w > 0.5)
                if fixations and reading:
                    gaze = fixations[f]                     # saccadic reading along lines of text
                else:
                    scan = 0.05 * math.sin(2 * math.pi * t / 2.4 + self.phase) if reading else 0.0
                    gaze = self._book_point([scan, 0.0, 0.03]) if self.book else lerp(hand_l, hand_r, 0.5)
                for f0, f1 in turns:
                    if f0 <= f <= f1:
                        u = (f - f0) / max(1, f1 - f0)
                        lean += 1.5 * math.sin(math.pi * u)
                        if can_turn:
                            theta = 180.0 * smoothstep((u - 0.2) / 0.6)
                            if u < 0.2:
                                if overlap:   # reach: tiny pull-back, then an arc onto the page corner
                                    p_ = progress(u / 0.2, REACH_EASE)
                                    hand_r = arc(rest_r, self.page_grab(0.0), max(p_, 0.0), [0.0, 0.0, 0.03])
                                    if p_ < 0:
                                        hand_r = add(rest_r, mul(sub(self.page_grab(0.0), rest_r), p_))
                                else:
                                    hand_r = lerp(rest_r, self.page_grab(0.0), smoothstep(u / 0.2))
                                    hand_r[2] += 0.025 * math.sin(math.pi * u / 0.2)
                            elif u < 0.62:
                                hand_r = self.page_grab(theta)
                            else:
                                if overlap:   # release: arc back down, settle onto the book
                                    k = progress((u - 0.62) / 0.38, RETURN_EASE)
                                    hand_r = arc(self.page_grab(180.0 * smoothstep(0.42 / 0.6)), rest_r, k, [0.0, 0.0, 0.04])
                                else:
                                    k = smoothstep((u - 0.62) / 0.38)
                                    hand_r = lerp(self.page_grab(180.0 * smoothstep(0.42 / 0.6)), rest_r, k)
                                    hand_r[2] += 0.035 * math.sin(math.pi * k)
                            gaze = self.page_grab(min(theta, 140.0))
                for f0, f1 in writes:
                    if f0 <= f <= f1 and self.notebook:
                        nb = self.notebook
                        k = 2 * math.pi * (f - f0) / (0.6 * fps)
                        hand_r = local_to_world([nb.pos[0], nb.pos[1], nb.top_z + 0.004], nb.yaw,
                                                [0.03 * math.sin(k), 0.01 * math.sin(2 * k), 0.0])
                        gaze = [nb.pos[0], nb.pos[1], nb.top_z]
                head_pos = self.head_world([lean, 0.0, 0.0])
                if look_w > 0:
                    fwd = [math.sin(math.radians(self.p.yaw)), -math.cos(math.radians(self.p.yaw)), 0.0]
                    up_target = add(head_pos, add(mul(fwd, 2.0), [0, 0, 0.35]))
                    gaze = lerp(gaze, up_target, look_w)
                ch["hand_l"].set(f, hand_l)
                ch["hand_r"].set(f, hand_r)
            else:
                swing = 0.0
                for f0, f1, a in walks:
                    if f0 <= f <= f1:
                        rate = 1.6 if a.type == "run" else 1.0
                        swing = (30.0 if a.type == "run" else 20.0) * math.sin(2 * math.pi * rate * (f - f0) / fps)
                lean = 1.0 + 0.6 * breath
                head_pos = self.head_world([lean, 0.0, 0.0])
                fwd = [math.sin(math.radians(self.p.yaw)), -math.cos(math.radians(self.p.yaw)), 0.0]
                gaze = add(head_pos, add(mul(fwd, 3.0), [0, 0, -0.1 + 0.4 * look_w]))
                ch["swing"].set(f, swing)
            for f0, f1, a in notices:                      # attention captured by something
                if f0 <= f <= f1:
                    gaze = self._notice_point(a, head_pos)
            ch["lean"].set(f, lean)
            ch["head_pos"].set(f, head_pos)
            ch["attention"].set(f, gaze)
            np_, ny_ = 0.0, 0.0
            for f0, f1, kind in nods:
                if f0 <= f <= f1:
                    w = math.sin(2 * math.pi * (f - f0) / (0.45 * fps)) * math.sin(math.pi * (f - f0) / max(1, f1 - f0))
                    if kind == "nod":
                        np_ += 9.0 * w
                    else:
                        ny_ += 14.0 * w
            ch["nod_pitch"].set(f, np_)
            ch["nod_yaw"].set(f, ny_)
            ch["blink"].set(f, F.blink_amount(self.c.id, f, fps, f_start, f_end))
            mo = 0.0
            for f0, f1 in talks:
                if f0 <= f <= f1:
                    mo = max(mo, 0.25 + 0.25 * math.sin(2 * math.pi * (f - f0) / 5.0))
            ch["mouth_talk"][f] = mo
            if first_turn:
                f0, f1 = first_turn
                u = (f - f0) / max(1, f1 - f0)
                ch["page"].set(f, 0.0 if f < f0 else (1.0 if f > f1 else smoothstep((u - 0.2) / 0.6)))
        # by default every body part follows the same intent; layers decouple them
        ch["eye_target"] = ch["attention"]
        ch["head_target"] = ch["attention"]
        return ch

    # ---------------------------------------------------------------- 2. layers
    def _layers(self, ch: dict, actions: list, f_start: int, f_end: int) -> None:
        """Per-body-part timing: the same intent drives eyes, head, chest and face at different times."""
        A = style.ANIMATION
        on = A["layers_enabled"]
        self.staging_stats = None
        if style.STAGING["enabled"] and getattr(self, "camera_at", None):
            # Phase D: pull outward looks toward the lens before any body part reacts to them
            ch["attention"], self.staging_stats = staging.cheat_attention(
                ch["attention"], ch["head_pos"], self.camera_at, self._on_other_character)
            if not on["look"]:
                ch["eye_target"] = ch["head_target"] = ch["attention"]
        if on["look"]:
            # eyes lead (saccades, micro-saccades), the head follows later and only for big shifts
            ch["eye_target"], big = BH.saccadic(ch["attention"], ch["head_pos"], self.c.id, self.fps, [])
            ch["head_target"] = BH.head_follow(ch["attention"], ch["head_pos"], self.fps, self.c.id)
            # the chest turns a fraction of the way, later and softer
            C = A["chest"]
            yaw = Track(f_start, f_end, 0.0)
            root = self.root()
            for f in range(f_start, f_end + 1):
                v = root.dir_to_local(sub(ch["attention"].at(f), ch["head_pos"].at(f)))
                y = math.degrees(math.atan2(v[0], -v[1]))
                m = abs(y)
                yaw.set(f, math.copysign(min(C["yaw_max"], max(C["share_yaw"] * min(m, 70.0), m - C["excess_from_deg"])), y)
                        if m > A["head"]["threshold_deg"] else 0.0)
            ch["chest_yaw"] = yaw.delayed(A["head"]["lag_frames"] + C["lag_frames"]).followed(self.fps, C["freq"], C["zeta"])
            triggers = list(big)
        else:
            triggers = []
        if on["overlap"]:
            # chest pitch (lean) follows the intent later and softer; head turns leave a small roll sway
            L, C = A["springs"]["lean"], A["chest"]
            ch["lean"] = ch["lean"].delayed(3).followed(self.fps, L["freq"], L["zeta"])
            yaw = ch["chest_yaw"]
            roll = Track(f_start, f_end, 0.0)
            for f in range(f_start + 1, f_end + 1):
                roll.set(f, -0.35 * (yaw.at(f) - yaw.at(f - 1)) * self.fps / 10.0)
            ch["chest_roll"] = roll.followed(self.fps, 1.6, 0.55)
        if on["expression_beats"]:
            E = A["expression"]
            base = ch["meta"]["expr"]
            groups = {}
            for name, off in (("expr_brows", E["brow_lead"]), ("expr_lids", E["eye_lag"]), ("expr_mouth", E["mouth_lag"])):
                tr = F.ExpressionTrack(default=base.default, events=[(a + off, b + off, n) for a, b, n in base.events],
                                       ramp=E["ramp_frames"])
                groups[name] = {f: tr.at(f) for f in range(f_start, f_end + 1)}
            ch.update(groups)
            if A["blink"]["on_expression"]:
                triggers += [a for a, b, n in base.events if a > f_start + 2 and n not in ("focused",)]
        if triggers:
            ch["blink"] = BH.triggered_blinks(self.c.id, f_start, f_end, self.fps, triggers)

    # ---------------------------------------------------------------- 3. solve
    def _solve(self, ch: dict, f_start: int, f_end: int) -> list:
        first_turn = ch["meta"]["first_turn"]
        frames = sorted(set(range(f_start, f_end + 1, 2)) | {f_end})
        keys: dict[str, dict[int, list]] = {}
        brow_loc: dict[str, dict[int, list]] = {}
        mouth_keys: list[ShapeKeyFrame] = []
        page_keys, page_shape = [], []
        eye_issues = set()
        max_pitch = style.CHARACTER["seated_head_pitch_max"]
        share = style.CHARACTER["neck_share"]

        self._pole_plan, self._pole_need = None, {}
        for pass_ in (0, 1):
            self._prevR = {}
            quats: dict[str, dict[int, list]] = {}
            if pass_ == 1:
                self._pole_plan = {s: _smooth_need(self._pole_need.get(s, {})) for s in ("l", "r")}
                keys, brow_loc, mouth_keys, page_keys, page_shape = {}, {}, [], [], []
                eye_issues = set()
            for f in frames:
                pose: dict[str, list] = {}
                ex = ch["expr"][f]
                spine = [ch["lean"].at(f), ch["chest_roll"].at(f) if "chest_roll" in ch else 0.0, ch["chest_yaw"].at(f)]
                if self.seated:
                    pose["spine"] = spine
                    pose.update(self.arm_to("l", spine, ch["hand_l"].at(f), f=f))
                    pose.update(self.arm_to("r", spine, ch["hand_r"].at(f), f=f))
                    pose.update(self.leg_pose("l"))
                    pose.update(self.leg_pose("r"))
                else:
                    swing = ch["swing"].at(f)
                    pose["spine"] = spine
                    pose.update(self.arm_hang("l", swing))
                    pose.update(self.arm_hang("r", -swing))
                    pose.update(self.leg_pose("l", -swing))
                    pose.update(self.leg_pose("r", swing))
                head_pos = ch["head_pos"].at(f)
                head_target = ch["head_target"].at(f)
                gaze = ch["eye_target"].at(f)

                # ---- head / neck aim at the head target (the eyes do the fine work)
                sf = self.spine_frame(spine)

                def aim(target):
                    dv = sub(sf.to_local(target), sf.to_local(head_pos))
                    # same yaw/elevation convention the head moves are designed in (behaviour.to_angles)
                    dl = max(math.sqrt(dv[0] ** 2 + dv[1] ** 2 + dv[2] ** 2), 1e-6)
                    p_ = math.degrees(math.asin(max(-1.0, min(1.0, -dv[2] / dl)))) * 0.75
                    yr = math.degrees(math.atan2(dv[0], -dv[1]))
                    # the head takes 80% of a turn, but on big turns leaves the eyes at most eye_comfort_deg
                    y_ = math.copysign(max(0.8 * abs(yr), abs(yr) - style.ANIMATION["head"]["eye_comfort_deg"]), yr)
                    # soft limits: a hard clamp makes the head stick and then jump when it releases
                    ym = style.ANIMATION["head"]["yaw_max"]
                    return _soft_clamp(p_, -15.0, max_pitch), _soft_clamp(y_, -ym, ym)
                pitch, yaw = aim(head_target)
                if style.ANIMATION["layers_enabled"]["overlap"]:
                    pn, yn = aim(ch["head_target"].at(f + style.ANIMATION["neck"]["lead_frames"]))
                    ch.setdefault("neck_lead", {})[f] = (pn - pitch, yn - yaw)
                pitch, yaw = self._head_adjust(ch, f, pitch, yaw)
                hx, roll = ex["head"]
                pitch += hx + ch["nod_pitch"].at(f)
                yaw += ch["nod_yaw"].at(f)
                # chin-clearance constraint as a *soft* limit: find the highest clear pitch L, then
                # approach it with a rounded knee so the head never stops dead against it
                knee = 5.0
                lim = pitch + knee * 2
                for _ in range(120):
                    nr, hr = self._neck_head(ch, f, lim, yaw, roll, share)
                    chin = sf.to_local(self.head_frame(spine, nr, hr).to_world(self.b.feature("chin")))
                    front = self.torso_front_y(chin[2])
                    if front is None or chin[1] <= front - 0.008:
                        break
                    lim -= 0.5
                if pitch > lim - knee:
                    pitch = lim - knee + knee * math.tanh((pitch - (lim - knee)) / knee)
                neck_rot, head_rot = self._neck_head(ch, f, pitch, yaw, roll, share)
                pose["neck"] = neck_rot
                pose["head"] = head_rot

                # ---- eyes (re-solved against the actual head every frame), lids, brows, mouth
                hf = self.head_frame(spine, neck_rot, head_rot)
                ang = {}
                for side, sx in SIDES.items():
                    ew = hf.to_world(self.b.feature("eye", sx))
                    ang[side] = F.eye_angles(ew, gaze, hf.R)
                    pose[f"eye_{side}"] = [ang[side][0], 0.0, ang[side][1]]
                eye_mid = hf.to_world(add(self.b.head_offset, [0, -self.b.head_d * 0.4, self.b.head_h * 0.49]))
                for issue in F.validate_eyes(ang["l"], ang["r"], length(sub(gaze, eye_mid)), self.b.eye_dx):
                    eye_issues.add(issue)
                blink = ch["blink"].at(f)
                exl = ch.get("expr_lids", {}).get(f, ex)
                exb = ch.get("expr_brows", {}).get(f, ex)
                exm = ch.get("expr_mouth", {}).get(f, ex)
                for side, sx in SIDES.items():
                    rest_up = F.LID_UP_REST + exl["lid_up"] + 0.55 * max(ang[side][0], 0.0)
                    pose[f"lid_up_{side}"] = [rest_up + blink * max(F.LID_UP_CLOSED - rest_up, 0.0), 0.0, 0.0]
                    pose[f"lid_lo_{side}"] = [F.LID_LO_REST + exl["lid_lo"] - 0.25 * max(-ang[side][0], 0.0), 0.0, 0.0]
                    asym = exb.get("asym", 0.0) * (1 if sx > 0 else -0.4)
                    base = self.b.feature("brow", sx)
                    brow_loc.setdefault(side, {})[f] = [base[0], base[1], base[2] + exb["brow_raise"] + asym]
                    pose[f"brow_{side}"] = [0.0, sx * exb["brow_tilt"], 0.0]
                mouth = dict(exm["mouth"])
                mo = ch["mouth_talk"].get(f, 0.0)
                if mo:
                    mouth["open"] = max(mouth.get("open", 0.0), mo)
                mouth_keys.append(ShapeKeyFrame(frame=f, values={k: round(min(max(v, 0.0), 1.0), 3) for k, v in mouth.items()}))

                for name, rot in pose.items():
                    R = rot if is_matrix(rot) else euler_xyz(rot)
                    self._prevR[name] = R
                    q = mat_to_quat(R)
                    qk = quats.setdefault(name, {})
                    if qk and sum(a * b for a, b in zip(q, qk[max(qk)])) < 0:   # stay in one hemisphere
                        q = [-v for v in q]
                    qk[f] = [round(v, 5) for v in q]
                    eul = mat_to_euler_xyz(R)
                    fk = keys.setdefault(name, {})
                    if fk:  # eulers kept for analysis; continuous where possible
                        prev = fk[max(fk)]
                        eul = [v + 360.0 * round((p - v) / 360.0) for v, p in zip(eul, prev)]
                    fk[f] = [round(v, 3) for v in eul]

                if first_turn:
                    prog = ch["page"].at(f)
                    page_keys.append(Keyframe(frame=f, rotation=[0.0, round(180.0 * prog, 3), 0.0]))
                    page_shape.append(ShapeKeyFrame(frame=f, values={"land": round(smoothstep((prog - 0.35) / 0.5), 3),
                                                                     "curl": round(0.9 * math.sin(math.pi * prog), 3)}))

        for name, fk in keys.items():
            obj = self.j.get(name)
            if obj is None:
                continue
            obj.rotation = fk[min(fk)]
            obj.keyframes = [Keyframe(frame=f, rotation=r, quaternion=quats[name][f]) for f, r in sorted(fk.items())]
        for side, fk in brow_loc.items():
            obj = self.j[f"brow_{side}"]
            by = {k.frame: k for k in obj.keyframes}
            obj.keyframes = [Keyframe(frame=f, location=[round(v, 5) for v in loc],
                                      rotation=by[f].rotation if f in by else None,
                                      quaternion=by[f].quaternion if f in by else None)
                             for f, loc in sorted(fk.items())]
        self.parts["mouth"].shape_keys = mouth_keys
        self.warnings += sorted(eye_issues)
        self.motion_events = sorted({f0 for f0, f1, a in ch["meta"]["actions"] if f0 > f_start})
        self.joint_quats = quats
        extra = []
        if first_turn:
            extra.append((f"prop_{self.book.id}_hinge", page_keys, None))
            extra.append((f"prop_{self.book.id}_page", None, page_shape))
        return extra

    def _on_other_character(self, point) -> bool:
        """True if a look target sits on another character (eyelines between characters are never cheated)."""
        r = style.STAGING["protect_radius_m"]
        for pid, p in self.layout.placed.items():
            if p.kind == "character" and pid != self.c.id and math.hypot(point[0] - p.pos[0], point[1] - p.pos[1]) < r:
                return True
        return False

    def _notice_point(self, a, head_pos) -> list:
        """Where a notice/glance sends attention: an object, a floor point [x, y], or off to one side."""
        tp = self.layout.placed.get(a.target_id) if a.target_id else None
        if tp is not None:
            return [tp.pos[0], tp.pos[1], tp.pos[2] + tp.dims.h * 0.6]
        if a.to and len(a.to) >= 2:
            return [a.to[0], a.to[1], a.to[2] if len(a.to) > 2 else head_pos[2] + 0.05]
        side = local_to_world([self.p.pos[0], self.p.pos[1], 0.0], self.p.yaw, [2.5, -1.0, 0.0])
        return [side[0], side[1], head_pos[2]]

    def _head_adjust(self, ch: dict, f: int, pitch: float, yaw: float) -> tuple:
        """Hook for head-specific timing (Phase B/C layers write ch['head_adjust'])."""
        return pitch, yaw

    def _neck_head(self, ch: dict, f: int, pitch: float, yaw: float, roll: float, share: float) -> tuple:
        """Split the head aim between neck and head. With overlap on, the neck leads: it takes its share
        from where the head will be a frame later (successive breaking of joints)."""
        lead = ch.get("neck_lead", {}).get(f)
        if lead is not None:
            dp, dy = lead
            return [(pitch + dp) * share, 0.0, (yaw + dy) * 0.5], [pitch * (1 - share) - dp * share, roll,
                                                                  yaw * 0.5 - dy * 0.5]
        return [pitch * share, 0.0, yaw * 0.5], [pitch * (1 - share), roll, yaw * 0.5]

    # ================================================================ checks
    def _frames(self, f):
        """Recompute world frames for keyed pose at frame f (from the stored keys)."""
        def rot(name):
            o = self.j.get(name)
            if o is None:
                return [0.0, 0.0, 0.0]
            for k in o.keyframes:
                if k.frame == f and k.rotation is not None:
                    return k.rotation
            return o.rotation
        return rot

    def torso_front_y(self, z: float):
        """Front (-Y) surface of the torso at height z in the spine frame, or None above it."""
        L, cd, bust = self.b.spine_len, self.b.chest_d, self.b.bust
        prof = [(L * 0.55, cd * (0.47 + 0.08 * bust) + 0.006 + 0.012 * bust), (L * 0.78, cd * (0.5 + 0.06 * bust) + 0.006),
                (L * 0.93, cd * 0.42), (L * 1.02, cd * 0.32 - 0.004), (L * 1.07, cd * 0.24 - 0.006)]
        if z > prof[-1][0] or z < prof[0][0]:
            return None
        for (z0, d0), (z1, d1) in zip(prof, prof[1:]):
            if z0 <= z <= z1:
                return -(d0 + (d1 - d0) * (z - z0) / (z1 - z0))
        return None

    def checks(self) -> list[str]:
        """Contact, clearance and posture checks on the keyed animation."""
        out = []
        b = self.b
        frames = [k.frame for k in self.j["spine"].keyframes] or [1]
        worst_contact, chin_hit, elbow_hit, wrist_bad = 0.0, None, None, None
        for f in frames[::2]:
            rot = self._frames(f)
            sf = self.spine_frame(rot("spine"))
            hf = sf.child(self.J.neck, rot("neck")).child(self.J.head, rot("head"))
            # chin vs the shirt front (same profile the torso builder uses)
            chin = sf.to_local(hf.to_world(b.feature("chin")))
            front = self.torso_front_y(chin[2])
            if front is not None and chin[1] > front - 0.006:
                chin_hit = chin_hit or f
            for side, sx in SIDES.items():
                shf = sf.child(self.J.shoulder(side), rot(f"shoulder_{side}"))
                elf = shf.child([0, 0, -b.L1], rot(f"elbow_{side}"))
                if self.seated and self.desk and not self._elbow_clear(elf.origin):
                    elbow_hit = elbow_hit or f"{side}@{f}"
                wr = rot(f"wrist_{side}")
                if max(abs(wr[0]), abs(wr[1])) > 80:
                    wrist_bad = wrist_bad or f"{side}@{f} ({wr[0]:.0f},{wr[1]:.0f})"
                if self.seated and self.desk:
                    wf = elf.child([0, 0, -b.L2], wr)
                    palm = wf.to_world([0, -b.hand_w * 0.24, -b.hand_len * 0.3])
                    surface = self.desk.top_z + (self.book.dims.h if self.book else 0.0)
                    if palm[2] < self.desk.top_z - 0.003:
                        worst_contact = min(worst_contact, palm[2] - self.desk.top_z)
        if chin_hit:
            out.append(f"{self.c.id}: chin meets the chest (frame {chin_hit})")
        if elbow_hit:
            out.append(f"{self.c.id}: elbow touches desk ({elbow_hit})")
        if wrist_bad:
            out.append(f"{self.c.id}: excessive wrist rotation {wrist_bad}")
        if worst_contact < 0:
            out.append(f"{self.c.id}: palm sinks {abs(worst_contact) * 100:.1f} cm into the desk")
        return out
