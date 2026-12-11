"""Stylized hair: readable silhouettes, no strands. Built in the head joint's frame
from the head ellipsoid (rx, ry, rz, centre cz) sent by the Python rig, so hair hugs
the same skull the head builder made. Styles:
low_cut, short_natural, short_curls, afro, puff, ponytail, cornrows, braids, long_braids, locs.
"""
from __future__ import annotations

import math
import random

from mathutils import Vector

from . import asset
from .mesh import Builder, smoothstep


def _scalp(p, az, el, lift=1.03):
    """Point on the (slightly enlarged) skull ellipsoid. az: 0 = front (-Y), +90 = left (+X)."""
    rx, ry, rz, cz = p["rx"], p["ry"], p["rz"], p["cz"]
    a, e = math.radians(az), math.radians(el)
    x = math.sin(a) * math.cos(e) * rx * lift
    y = -math.cos(a) * math.cos(e) * ry * lift * (1.0 + 0.08 * max(0.0, -math.cos(a)))
    z = math.sin(e) * rz * lift + cz
    return Vector((x, y, z))


def _hairline_el(az: float) -> float:
    """Elevation of the hairline at azimuth: high on the forehead, lower at the temples/nape."""
    c = math.cos(math.radians(az))       # 1 at the front, -1 at the back
    return 22.0 * max(c, 0.0) - 8.0 * (1 - abs(c)) - 38.0 * max(-c, 0.0) + 4.0


def _scarf_line_el(az: float) -> float:
    """Headscarf edge: frames the face (forehead -> cheeks), covers ears, sides and nape."""
    c = math.cos(math.radians(az))
    return 30.0 * max(c, 0.0) - 70.0 * (1 - max(c, 0.0)) if c > 0.55 else -75.0


def _cap(b, p, slot, thickness=1.035, bump=0.0, scale=(1, 1, 1), offset=(0, 0, 0), rng=None, segs=24,
         line_fn=None):
    """A hair shell over the skull; vertices below the hairline sink inside the head."""
    rx, ry, rz, cz = p["rx"], p["ry"], p["rz"], p["cz"]
    line_fn = line_fn or _hairline_el

    def deform(v):
        az = math.degrees(math.atan2(v.x, -v.y))
        el = math.degrees(math.asin(max(-1.0, min(1.0, v.z))))
        line = line_fn(az)
        k = 1.0 if el > line else max(0.0, 1.0 - (line - el) / 6.0)
        s = thickness * k + 0.7 * (1 - k)    # deep inside the skull (the face is flatter than the ellipsoid)
        if bump and rng is not None:
            s += bump * (math.sin(v.x * 37 + v.z * 23) * math.sin(v.y * 29 + v.z * 41)) * k
        return Vector((v.x * s * scale[0], v.y * s * scale[1] * (1.0 + 0.08 * max(0.0, v.y)), v.z * s * scale[2]))

    b.sphere(1.0, loc=(offset[0], offset[1], cz + offset[2]), scale=(rx, ry, rz), slot=slot, segs=segs,
             rings=segs - 6, deform=deform)


def _braid(b, slot, path, r, twist_bumps=True):
    radii = []
    for i in range(len(path)):
        radii.append(r * (1.0 + (0.16 * math.sin(i * 2.4) if twist_bumps else 0.0)) * (0.75 if i == len(path) - 1 else 1.0))
    b.tube(path, radii, slot=slot, n=6)


@asset("hair.style", organic=True)
def hair(p, q):
    style = p.get("style", "short_natural")
    b = Builder(f"hair_{style}")
    hair_s = b.slot("hair", "hair", p.get("color", "#120c08"))
    acc = b.slot("accent", "plastic", p.get("accent_color", "#b91c1c"))
    rng = random.Random(p.get("seed", style))
    rx, ry, rz, cz = p["rx"], p["ry"], p["rz"], p["cz"]
    dense = q.get("ring", 12) > 12

    if style in ("low_cut", "short_natural"):
        _cap(b, p, hair_s, thickness=1.02 if style == "low_cut" else 1.045)
    elif style == "short_curls":
        _cap(b, p, hair_s, thickness=1.06, bump=0.025, rng=rng)
    elif style == "afro":
        _cap(b, p, hair_s, thickness=1.0, scale=(1.5, 1.42, 1.38), offset=(0, ry * 0.12, rz * 0.28), bump=0.03, rng=rng)
    elif style == "puff":
        _cap(b, p, hair_s, thickness=1.035)
        b.sphere(rx * 0.85, loc=(0, ry * 0.35, cz + rz * 1.05), scale=(1.0, 0.95, 0.85), slot=hair_s, segs=16, rings=10)
        b.loft([(cz + rz * 0.8, rx * 0.4, rx * 0.36, 0, ry * 0.3), (cz + rz * 0.86, rx * 0.4, rx * 0.36, 0, ry * 0.3)],
               slot=acc, n=12, cap_start=False, cap_end=False)
    elif style == "ponytail":
        _cap(b, p, hair_s, thickness=1.035)
        root = _scalp(p, 180, 40, 1.05)
        path = [root, root + Vector((0, 0.05, -0.01)), root + Vector((0, 0.08, -0.08)), root + Vector((0, 0.07, -0.18))]
        b.tube(path, [rx * 0.32, rx * 0.36, rx * 0.3, rx * 0.12], slot=hair_s, n=10)
        b.sphere(rx * 0.17, loc=root + Vector((0, 0.025, 0)), scale=(1, 0.7, 1), slot=acc, segs=10, rings=6)
    elif style == "cornrows":
        _cap(b, p, hair_s, thickness=1.025)
        rows = 9
        for i in range(rows):
            c = (i / (rows - 1) * 2 - 1) * 0.82          # lateral position, fraction of rx
            k = math.sqrt(max(1 - c * c, 0.05))
            path = []
            for j in range(12):
                th = math.radians(28 + 180 * j / 11)       # forehead -> crown -> nape
                path.append(Vector((c * rx * 1.04, -math.cos(th) * ry * k * 1.05, cz + math.sin(th) * rz * k * 1.05)))
            _braid(b, hair_s, path, rx * 0.055)
    elif style in ("braids", "long_braids", "locs"):
        _cap(b, p, hair_s, thickness=1.03)
        length = p.get("length", 0.32 if style == "braids" else (0.48 if style == "long_braids" else 0.22))
        count = (64 if dense else 40) if style != "locs" else (34 if dense else 24)
        thick = rx * (0.06 if style != "locs" else 0.095)
        back_y = p.get("back_y", 0.15)                   # behind the shoulders/back (from the rig)
        for i in range(count):
            az = rng.uniform(75, 285)                    # sides and back only: nothing over the face
            el = rng.uniform(_hairline_el(az) + 4, 72)
            root = _scalp(p, az, el, 1.04)
            out = Vector((root.x, root.y, root.z - cz)).normalized()
            pos = root + out * thick * 1.5
            pts = [root, pos]
            seg = 9
            for k in range(1, seg + 1):
                u = k / seg
                w = smoothstep(u * 2.2)
                pts.append(Vector((pos.x * (1 - 0.35 * w), pos.y + (max(back_y + 0.02 * u, pos.y) - pos.y) * w,
                                   pos.z - length * u)))
            _braid(b, hair_s, pts, thick, twist_bumps=style != "locs")
        if p.get("tie_back"):
            b.loft([(cz - rz * 0.1, rx * 0.5, rx * 0.4, 0, ry * 1.05), (cz - rz * 0.18, rx * 0.5, rx * 0.4, 0, ry * 1.05)],
                   slot=acc, n=12, cap_start=False, cap_end=False)
    elif style == "headscarf":
        _cap(b, p, hair_s, thickness=1.07, line_fn=_scarf_line_el, segs=28)
        # soft drape around the neck and onto the shoulders
        b.loft([(cz - rz * 0.55, rx * 0.92, ry * 0.95, 0, ry * 0.12), (cz - rz * 1.0, rx * 0.95, ry * 0.95, 0, ry * 0.18),
                (cz - rz * 1.35, rx * 1.4, ry * 1.15, 0, ry * 0.3), (cz - rz * 1.55, rx * 1.75, ry * 1.25, 0, ry * 0.35)],
               slot=hair_s, n=20, cap_start=False, cap_end=False)
    else:
        _cap(b, p, hair_s, thickness=1.04)
    return b
