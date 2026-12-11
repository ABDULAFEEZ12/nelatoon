"""Body dimensions and the joint hierarchy. All numbers come from style.CHARACTER and
the character definition; the Blender parts are built from these same values.

Joints (empties) — the character's skeleton:
    root -> pelvis -> spine -> neck -> head -> eye_l/r, lid_*_l/r, brow_l/r
                            -> shoulder_l/r -> elbow_l/r -> wrist_l/r
                   -> hip_l/r -> knee_l/r -> ankle_l/r
Front = local -Y, left = +X. Limbs hang along -Z from their joint.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .. import style
from ..geom import Frame, rot_z
from .registry import CharacterDef

SIDES = {"l": 1.0, "r": -1.0}


@dataclass
class Body:
    H: float
    g: float           # girth multiplier
    Lt: float
    Ls: float
    ankle_h: float
    foot_len: float
    L1: float
    L2: float          # elbow -> wrist
    hand_len: float
    hand_w: float
    sh_x: float
    spine_len: float
    neck_len: float
    neck_r: float
    head_w: float
    head_h: float
    head_d: float
    hip_x: float
    thigh_r: float
    chest_d: float
    waist_w: float
    hip_w: float
    pelvis_w: float
    eye_r: float
    eye_dx: float
    bust: float

    @classmethod
    def from_def(cls, d: CharacterDef) -> "Body":
        if d.system == "toon-1" and cls is Body:   # toon-1 cast: same interface, toon proportions
            from .toon.body import ToonBody
            return ToonBody.from_def(d)
        C = style.CHARACTER
        H = d.height_m
        b = C["builds"].get(d.build, C["builds"]["average"])
        g = b["girth"]
        return cls(H=H, g=g, Lt=C["thigh"] * H, Ls=C["shin"] * H, ankle_h=C["ankle_height"] * H,
                   foot_len=C["foot_length"] * H, L1=C["upper_arm"] * H, L2=C["forearm"] * H,
                   hand_len=C["hand_length"] * H, hand_w=C["hand_width"] * H,
                   sh_x=C["shoulder_half_width"] * H * (0.96 + 0.04 * g), spine_len=C["spine_length"] * H,
                   neck_len=C["neck_length"] * H, neck_r=C["neck_radius"] * H * g,
                   head_w=C["head_width"] * H, head_h=C["head_height"] * H, head_d=C["head_depth"] * H,
                   hip_x=C["hip_half_width"] * H * b["hips"], thigh_r=0.045 * H * g * b["hips"],
                   chest_d=C["chest_depth"] * H * b["chest"], waist_w=C["waist_width"] * H * g,
                   hip_w=C["pelvis_width"] * H * b["hips"], pelvis_w=C["pelvis_width"] * H * b["hips"],
                   eye_r=C["eye_radius"] * H, eye_dx=C["eye_spacing"] * H, bust=d.bust)

    # ---- head-local geometry (head joint at the top of the neck) ----------------
    @property
    def head_offset(self) -> list:
        """Where the head mesh origin (chin level) sits in the head joint's frame."""
        return [0.0, -0.012 * self.H / 1.7, -0.22 * self.head_h]

    def head_ellipsoid(self) -> tuple:
        return self.head_w / 2, self.head_d / 2, self.head_h / 2

    def face_y(self, x: float, z: float) -> float:
        """Front surface of the head (head-mesh frame, z from the chin) — matches char.head's
        shape near the eye line closely enough to seat eyes, nose, brows and mouth."""
        rx, ry, rz = self.head_ellipsoid()
        zn = (z - rz) / rz
        k = max(1e-4, 1 - (x / rx) ** 2 - zn ** 2)
        jaw = 1.0 if zn > -0.05 else 1.0
        return -ry * (0.9 + 0.06 * max(zn, 0.0)) * math.sqrt(k) * jaw

    def feature(self, name: str, side: float = 0.0) -> list:
        """Face feature anchor in the head *joint* frame."""
        rx, ry, rz = self.head_ellipsoid()
        ox, oy, oz = self.head_offset
        eye_z = rz * 0.98
        if name == "eye":
            x = side * self.eye_dx
            y = self.face_y(x, eye_z) + self.eye_r * 0.5
            return [ox + x, oy + y, oz + eye_z]
        if name == "brow":
            x = side * (self.eye_dx + 0.002)
            z = eye_z + self.eye_r * 1.75
            return [ox + x, oy + self.face_y(x, z) - 0.001, oz + z]
        if name == "nose":
            z = eye_z - self.eye_r * 0.4
            return [ox, oy + self.face_y(0.0, z) - 0.002, oz + z]
        if name == "mouth":
            z = rz * 0.42
            return [ox, oy + self.face_y(0.0, z) * 0.97 - 0.002, oz + z]
        if name == "ear":
            return [ox + side * rx * 0.97, oy + 0.006, oz + eye_z - 0.012]
        if name == "chin":
            return [ox, oy - ry * 0.62, oz + rz * 0.12]
        raise KeyError(name)


class Joints:
    """Static joint offsets (parent frame) for a body."""

    def __init__(self, b: Body, seated: bool, seat_top: float = 0.44):
        self.b = b
        if seated:
            self.hip_z = seat_top + b.thigh_r
            self.pelvis = [0.0, 0.04, self.hip_z + 0.02]
        else:
            self.hip_z = b.Lt + b.Ls + b.ankle_h
            self.pelvis = [0.0, 0.0, self.hip_z + 0.02]
        self.spine = [0.0, 0.0, 0.03]
        self.neck = [0.0, 0.0, b.spine_len + 0.012]
        self.head = [0.0, 0.0, b.neck_len]

    def shoulder(self, side: str) -> list:
        return [SIDES[side] * self.b.sh_x, 0.0, self.b.spine_len - 0.015]

    def hip(self, side: str) -> list:
        return [SIDES[side] * self.b.hip_x, 0.0, -0.02]


def root_frame(pos, yaw) -> Frame:
    return Frame([pos[0], pos[1], 0.0], rot_z(math.radians(yaw)))
