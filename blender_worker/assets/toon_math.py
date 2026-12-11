"""Pure-Python geometry shared by the toon-1 builders (no bpy / mathutils imports).

Mirrors backend/app/core/characters/toon/body.py (head_taper, head_surface_y) so faces,
hair and accessories sit exactly on the head the rig reasons about. tests/test_toon_cast.py
loads this file directly and checks both implementations agree.
"""
from __future__ import annotations

import math


def smooth(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def taper(zu: float, jaw: float, crown: float) -> float:
    k_jaw = smooth((-zu - 0.1) / 0.9)
    k_top = smooth((zu - 0.2) / 0.8)
    return (1.0 + (jaw - 1.0) * k_jaw) * (1.0 + (crown - 1.0) * k_top)


def se_unit(x: float, y: float, z: float, n: float) -> tuple:
    """Direction on the unit sphere -> point on the unit superellipsoid |x|^n+|y|^n+|z|^n = 1."""
    s = (abs(x) ** n + abs(y) ** n + abs(z) ** n) ** (1.0 / n)
    if s < 1e-12:
        return x, y, z
    return x / s, y / s, z / s


def head_point(hp: dict, x: float, y: float, z: float) -> tuple:
    """Unit-sphere direction -> head surface point (head-mesh frame, chin at z = 0)."""
    ux, uy, uz = se_unit(x, y, z, hp["n"])
    k = taper(uz, hp["jaw"], hp["crown"])
    return ux * k * hp["rx"], uy * hp["ry"], uz * hp["rz"] + hp["rz"]


def head_surface_y(hp: dict, x: float, z: float) -> float:
    rx, ry, rz, n = hp["rx"], hp["ry"], hp["rz"], hp["n"]
    zu = (z - rz) / rz
    rxz = rx * taper(zu, hp["jaw"], hp["crown"])
    k = 1.0 - abs(x / rxz) ** n - abs(zu) ** n
    return -ry * (max(k, 0.0) ** (1.0 / n))


def se_ring(hx: float, hy: float, n: float, count: int, cx: float = 0.0, cy: float = 0.0) -> list:
    """Superellipse cross-section (rounded square for n ~ 3-4) as 2D points."""
    pts = []
    e = 2.0 / n
    for i in range(count):
        a = 2 * math.pi * i / count
        c, s = math.cos(a), math.sin(a)
        pts.append((cx + hx * math.copysign(abs(c) ** e, c), cy + hy * math.copysign(abs(s) ** e, s)))
    return pts


def mouth_curves(a: float, c: float, hu: float, hl: float, zc: float, n: int) -> tuple:
    """Graphic mouth outline: upper and lower curves sampled corner to corner.
    a half width, c corner lift (+ smile / - frown), hu/hl upper/lower opening."""
    up, lo = [], []
    for i in range(n):
        s = -1 + 2 * i / (n - 1)
        bf = max(1 - s * s, 0.0) ** 0.75
        mid = zc + c * (s * s - 0.35)
        up.append((a * s, mid + hu * bf))
        lo.append((a * s, mid - hl * bf))
    return up, lo
