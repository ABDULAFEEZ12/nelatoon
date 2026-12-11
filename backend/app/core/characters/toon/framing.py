"""Camera framing bounds for toon-1 characters (camera compatibility layer).

Flow: cast spec -> ToonBody (head size) + hair module -> framing bounds -> the existing
camera solver (camera.Subject.bounds). Legacy characters return None and the camera keeps
its original constants (head top +0.14 m, chin -0.12 m), byte for byte.

Bounds are offsets in metres from the head centre (the point the solver already tracks):
  top    highest point of head + hair (+ a small margin)
  chin   lowest point of the head (- a small margin)
  half   half-width of head + hair across the character's left/right axis (+ margin): big
         side volumes (puffs, afro) must also stay inside a 9:16 close-up
"""
from __future__ import annotations

from typing import Optional

# Hair height above the skull top, as a fraction of head height: base + k * params[name]
# (mirrors blender_worker/assets/toon.py: hair builders; checked in tests/test_toon_framing.py)
HAIR_TOP = {
    "bald": (0.0, None, 0.0, 0.0),
    "low_cut": (0.02, None, 0.0, 0.0),
    "fade": (0.045, None, 0.0, 0.0),
    "braids": (0.04, None, 0.0, 0.0),
    "hijab": (0.065, None, 0.0, 0.0),
    "high_top": (0.045, "height", 1.0, 0.28),
    "afro": (0.05, "size", 1.0, 0.30),
    "twists": (0.06, "length", 0.95, 0.11),
    "puffs": (-0.02, "size", 0.92, 0.17),
    "headwrap": (0.20, None, 0.0, 0.0),
}
# Hair reach beyond the side of the skull, as a fraction of head height (mirrors the hair builders)
HAIR_SIDE = {"puffs": 0.13, "afro": 0.22, "braids": 0.08, "headwrap": 0.06, "hijab": 0.07, "twists": 0.06,
             "high_top": 0.04, "fade": 0.02, "low_cut": 0.02, "bald": 0.0}
SIDE_MARGIN = 0.02     # m
TOP_MARGIN = 0.02      # m
CHIN_MARGIN = 0.015    # m


def hair_top(style: str, params: dict) -> float:
    base, name, k, default = HAIR_TOP[style]
    return base + (k * float(params.get(name, default)) if name else 0.0)


def framing_bounds(hm) -> Optional[tuple[float, float, float]]:
    """(top, chin, half_width) from the head centre for toon-1 characters; None for legacy ones."""
    d = hm.d
    if getattr(d, "system", "legacy") != "toon-1" or not d.toon:
        return None
    h = hm.b.head_h
    hair = d.toon["hair"]
    top = h / 2 + hair_top(hair["style"], hair.get("params", {})) * h + TOP_MARGIN
    chin = -h / 2 - CHIN_MARGIN
    half = hm.b.head_w / 2 + HAIR_SIDE[hair["style"]] * h + SIDE_MARGIN
    return round(top, 4), round(chin, 4), round(half, 4)


def standing_head_centre_z(hm) -> float:
    """Head centre above the floor for a standing toon character (from the body, not the plan)."""
    return hm.b.crown_z() - hm.b.head_h / 2
