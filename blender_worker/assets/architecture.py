"""Room architecture. Walls have real openings, so sunlight enters through windows."""
from __future__ import annotations

from . import asset
from .mesh import Builder


@asset("arch.wall")
def wall(p, q):
    """Local: X along the wall (centred), room face at y=0, wall extends to +Y (outside).
    openings: [[u0, u1, z0, z1]] in local X / Z."""
    L, H, T = p["length"], p["height"], p.get("thickness", 0.18)
    b = Builder("wall")
    plaster = b.slot("plaster", "plaster", p.get("color", "#efe4cc"))
    trim = b.slot("trim", "painted_wood", p.get("trim_color", "#5b4636"))
    ops = sorted(p.get("openings", []), key=lambda o: o[0])
    x = -L / 2
    for u0, u1, z0, z1 in ops:
        if u0 > x:
            b.box((u0 - x, T, H), ((x + u0) / 2, T / 2, H / 2), slot=plaster)
        if z0 > 0:
            b.box((u1 - u0, T, z0), ((u0 + u1) / 2, T / 2, z0 / 2), slot=plaster)
        if z1 < H:
            b.box((u1 - u0, T, H - z1), ((u0 + u1) / 2, T / 2, (z1 + H) / 2), slot=plaster)
        x = u1
    if x < L / 2:
        b.box((L / 2 - x, T, H), ((x + L / 2) / 2, T / 2, H / 2), slot=plaster)
    # skirting board on the room side, interrupted by floor-level openings (doors)
    x = -L / 2
    for u0, u1, z0, z1 in [o for o in ops if o[2] <= 0.05] + [[L / 2, L / 2, 0.0, 0.0]]:
        if u0 > x:
            b.box((u0 - x, 0.014, 0.11), ((x + u0) / 2, -0.007, 0.055), slot=trim, bevel=0.002)
        x = max(x, u1)
    return b


@asset("arch.window")
def window(p, q):
    """Frame that fills a wall opening. Local: room side at y = -wall_offset... we place the frame
    so its inside face sits on the wall's room face (y = room_y) and it spans the wall thickness."""
    w, h, T = p["w"], p["h"], p.get("thickness", 0.18)
    y0 = p.get("room_y", 0.04)            # where the wall's room face is, in this object's frame
    b = Builder("window")
    frame = b.slot("frame", "painted_wood", p.get("color", "#f4f1ea"))
    sill = b.slot("sill", "painted_wood", p.get("sill_color", "#e9e2d4"))
    fw = 0.06
    yc = y0 + T * 0.5
    b.box((w, fw, fw), (0, yc, h - fw / 2), slot=frame, bevel=0.003)
    b.box((w, fw, fw), (0, yc, fw / 2), slot=frame, bevel=0.003)
    for sx in (-1, 1):
        b.box((fw, fw, h), (sx * (w / 2 - fw / 2), yc, h / 2), slot=frame, bevel=0.003)
    b.box((0.035, fw * 0.8, h - 2 * fw), (0, yc, h / 2), slot=frame, bevel=0.002)
    b.box((w - 2 * fw, fw * 0.8, 0.035), (0, yc, h * 0.66), slot=frame, bevel=0.002)
    # interior reveal lining + a deep sill you could put a book on
    for sx in (-1, 1):
        b.box((0.012, T * 0.5, h), (sx * (w / 2 + 0.006), y0 + T * 0.25, h / 2), slot=frame)
    b.box((w + 0.12, T * 0.5 + 0.06, 0.03), (0, y0 + T * 0.25 - 0.03, -0.015), slot=sill, bevel=0.004)
    b.box((w + 0.02, T * 0.5, 0.012), (0, y0 + T * 0.25, h + 0.006), slot=frame)
    return b


@asset("arch.window_glass")
def window_glass(p, q):
    w, h = p["w"], p["h"]
    y = p.get("room_y", 0.04) + p.get("thickness", 0.18) * 0.5
    b = Builder("window_glass")
    glass = b.slot("glass", "glass", "#dfeefc")
    b.box((w - 0.08, 0.006, h - 0.08), (0, y, h / 2), slot=glass)
    return b


@asset("arch.floor")
def floor(p, q):
    b = Builder("floor")
    s = b.slot("floor", p.get("preset", "floor_wood"), p.get("color", "#8a5a36"))
    b.box((p["w"], p["d"], 0.02), (0, 0, -0.01), slot=s)
    return b


@asset("arch.ceiling")
def ceiling(p, q):
    b = Builder("ceiling")
    s = b.slot("ceiling", "plaster", p.get("color", "#f7f3ea"))
    b.box((p["w"], p["d"], 0.02), (0, 0, 0.01), slot=s)
    # shallow beams give the ceiling structure
    n = max(1, int(p["d"] / 3.0))
    for i in range(1, n):
        y = -p["d"] / 2 + i * p["d"] / n
        b.box((p["w"], 0.22, 0.16), (0, y, -0.08), slot=s, bevel=0.004)
    return b


@asset("arch.ceiling_light")
def ceiling_light(p, q):
    w, d = p.get("w", 1.2), p.get("d", 0.3)
    b = Builder("ceiling_light")
    frame = b.slot("frame", "metal", "#d9d9d9")
    diff = b.slot("diffuser", "emissive", p.get("color", "#fff6ea"))
    b.box((w, d, 0.05), (0, 0, -0.025), slot=frame, bevel=0.004)
    b.box((w - 0.04, d - 0.04, 0.004), (0, 0, -0.051), slot=diff)
    return b
