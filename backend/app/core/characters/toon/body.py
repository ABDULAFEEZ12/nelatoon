"""ToonBody: the toon-1 base body expressed in the rig's `Body` interface.

The frozen animation system (human.py: FK/IK, look layers, staging, face controls) only
talks to a `Body` - joint offsets, limb lengths, head size and face feature anchors. A
ToonBody fills the same fields from the character spec, so the same solver animates a
block-proportioned character without changes.

Head geometry is a superellipsoid (blocky but smooth); `head_surface_y` is the exact
front surface, mirrored by blender_worker/assets/toon_math.py (test_toon_cast checks
they agree), so eyes, brows, mouth and hair sit on the real mesh.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from ..rig import Body
from . import library as L

NECK_RATIO = 0.02        # neck joint length / height (the neck hides inside the collar)
CHIN_DROP = 0.06         # head mesh bottom below the head joint / head height


def _smooth(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def head_taper(zu: float, jaw: float, crown: float) -> float:
    """Width factor at unit height zu (-1 chin .. 1 crown). Same formula as toon_math.taper."""
    k_jaw = _smooth((-zu - 0.1) / 0.9)
    k_top = _smooth((zu - 0.2) / 0.8)
    return (1.0 + (jaw - 1.0) * k_jaw) * (1.0 + (crown - 1.0) * k_top)


def head_surface_y(hp: dict, x: float, z: float) -> float:
    """Front (-Y) surface of the head mesh at (x, z), head-mesh frame (z = 0 at the chin)."""
    rx, ry, rz, n = hp["rx"], hp["ry"], hp["rz"], hp["n"]
    zu = (z - rz) / rz
    rxz = rx * head_taper(zu, hp["jaw"], hp["crown"])
    k = 1.0 - abs(x / rxz) ** n - abs(zu) ** n
    return -ry * (max(k, 0.0) ** (1.0 / n))


@dataclass
class ToonBody(Body):
    head_params: dict = field(default_factory=dict)
    face_rules: dict = field(default_factory=dict)
    proportions: dict = field(default_factory=dict)

    @classmethod
    def from_def(cls, d) -> "ToonBody":
        t = d.toon
        P = {**L.PROPORTIONS[t["body"]["preset"]], **t["body"].get("overrides", {})}
        HS = {**L.HEAD_SHAPES[t["head"]["shape"]], **t["head"].get("overrides", {})}
        FR = {**L.FACE, **t["face"].get("overrides", {})}
        T = d.height_m
        g = P["girth"]
        h = P["head"] * T
        hw, hd = h * HS["w"], h * HS["d"]
        hip_z = P["leg"] * T
        ankle = 0.03 * T
        Lt = (hip_z - ankle) * 0.52
        Ls = hip_z - ankle - Lt
        neck_len = NECK_RATIO * T
        # crown = hip_z + 0.05 (pelvis+spine joints) + spine + 0.012 + neck + (1 - CHIN_DROP) * h
        spine = T - hip_z - 0.05 - 0.012 - neck_len - (1.0 - CHIN_DROP) * h
        tw, aw = P["torso_w"] * T * g, P["arm_w"] * T * g
        b = cls(H=T, g=g, Lt=Lt, Ls=Ls, ankle_h=ankle, foot_len=P["foot"] * T, L1=P["upper_arm"] * T,
                L2=P["forearm"] * T, hand_len=P["hand"] * T, hand_w=aw,
                sh_x=tw / 2 + aw * 0.42,             # arms hang just outside the torso block
                spine_len=spine, neck_len=neck_len, neck_r=0.035 * T, head_w=hw, head_h=h, head_d=hd,
                hip_x=tw / 4, thigh_r=tw / 4 * 0.98,  # two leg blocks fill the torso width
                chest_d=P["chest_d"] * T * g, waist_w=tw, hip_w=tw, pelvis_w=tw,
                eye_r=FR["eye_size"] * h, eye_dx=FR["eye_spacing"] * hw, bust=float(t["body"].get("bust", 0.0)))
        b.head_params = {"rx": hw / 2, "ry": hd / 2, "rz": h / 2, "n": HS["n"], "jaw": HS["jaw"], "crown": HS["crown"]}
        b.face_rules = FR
        b.proportions = P
        return b

    # ---- head-local geometry -------------------------------------------------
    @property
    def head_offset(self) -> list:
        return [0.0, 0.0, -CHIN_DROP * self.head_h]

    def head_ellipsoid(self) -> tuple:
        return self.head_w / 2, self.head_d / 2, self.head_h / 2

    def face_y(self, x: float, z: float) -> float:
        return head_surface_y(self.head_params, x, z)

    def eye_mesh(self, side: float) -> list:
        """Eye centre in the head-mesh frame."""
        x = side * self.eye_dx
        z = self.face_rules["eye_height"] * self.head_h
        return [x, self.face_y(x, z) + self.eye_r * (1.0 - self.face_rules["eye_protrude"]), z]

    def brow_mesh(self, side: float) -> list:
        """Brow rest centre in the head-mesh frame (sits on the face)."""
        e = self.eye_mesh(side)
        z = e[2] + self.face_rules["brow_height"] * self.eye_r
        x = side * self.eye_dx * 1.02
        return [x, self.face_y(x, z) - 0.002, z]

    def _j(self, p) -> list:
        o = self.head_offset
        return [o[0] + p[0], o[1] + p[1], o[2] + p[2]]

    def feature(self, name: str, side: float = 0.0) -> list:
        """Face anchors in the head *joint* frame, as the solver expects.

        brow: the brow joints live under a per-side `browrig` empty that sits at the rest
        brow position and is scaled by FACE['brow_gain'], so the shared expression table's
        brow raise (metres, tuned on the old small head) is amplified for the big toon
        head. Inside that frame the rest position is the origin."""
        h = self.head_h
        if name == "eye":
            return self._j(self.eye_mesh(side))
        if name == "brow":
            return [0.0, 0.0, 0.0]
        if name == "nose":
            z = self.face_rules["nose_height"] * h
            return self._j([0.0, self.face_y(0.0, z), z])
        if name == "mouth":
            z = self.face_rules["mouth_height"] * h
            return self._j([0.0, self.face_y(0.0, z), z])
        if name == "ear":
            z = self.face_rules["ear_height"] * h
            rx = self.head_params["rx"] * head_taper((z - h / 2) / (h / 2), self.head_params["jaw"], self.head_params["crown"])
            return self._j([side * rx * 0.98, 0.0, z])
        if name == "chin":
            z = 0.08 * h
            return self._j([0.0, self.face_y(0.0, z) * 0.9, z])
        raise KeyError(name)

    def browrig_location(self, side: float) -> list:
        return self._j(self.brow_mesh(side))

    def crown_z(self) -> float:
        """Skull top above the floor when standing (should equal height_m)."""
        return self.Lt + self.Ls + self.ankle_h + 0.05 + self.spine_len + 0.012 + self.neck_len + (1 - CHIN_DROP) * self.head_h
