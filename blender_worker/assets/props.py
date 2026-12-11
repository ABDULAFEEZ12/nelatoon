"""Small props. Local frame: origin at the centre of the item's base, resting on z=0.
For desk items the reader sits on the +Y side (items face the reader)."""
from __future__ import annotations

import math

from mathutils import Vector

from . import asset
from .mesh import Builder


def book_profile(u: float, p: dict) -> float:
    """Top height of one page stack, u: 0 = outer edge -> 1 = spine (relative to the book base)."""
    base, thick, bulge = p["cover_t"], p["stack_t"], p["bulge"]
    z = base + thick * (0.82 + 0.18 * u) + bulge * math.sin(math.pi * min(u, 0.9) / 0.9 * 0.5)
    if u > 0.9:  # dip into the gutter
        z -= bulge * 1.4 * (u - 0.9) / 0.1
    return z


def _book_params(p):
    return {"pw": p.get("page_w", 0.165), "pd": p.get("page_d", 0.232), "cover_t": p.get("cover_t", 0.004),
            "stack_t": p.get("stack_t", 0.014), "bulge": p.get("bulge", 0.006), "hinge_z": p.get("hinge_z", 0.017)}


@asset("prop.open_book")
def open_book(p, q):
    bp = _book_params(p)
    pw, pd = bp["pw"], bp["pd"]
    b = Builder("open_book")
    cover = b.slot("cover", "cardboard", p.get("color", "#7f1d1d"))
    paper = b.slot("paper", "paper", "#efe6cf")
    text = b.slot("text", "paper_text", "#f6f0e0")
    nx = 10 if q.get("ring", 12) <= 12 else 16
    for side in (1, -1):  # +X = reader's left page, -X = reader's right page
        b.box((pw + 0.006, pd + 0.008, bp["cover_t"]), (side * (pw / 2 + 0.002), 0, bp["cover_t"] / 2), slot=cover,
              bevel=0.0015)

        def h(u, v, s=side):
            uu = (u + 0.5) if s < 0 else (0.5 - u)      # 0 at outer edge, 1 at spine
            return book_profile(uu, bp)
        b.grid(pw, pd, nx, 3, height_fn=h, loc=(side * (pw / 2 + 0.002), 0, 0), slot=text, thickness=bp["stack_t"] * 0.9)
    b.tube([Vector((0, -pd / 2 - 0.004, 0.006)), Vector((0, pd / 2 + 0.004, 0.006))], 0.006, slot=cover, n=8)
    return b


@asset("prop.book_page", unique=True)
def book_page(p, q):
    """The turnable page, modelled lying on the right-hand stack, relative to the hinge (spine).
    Shape keys: 'land' mirrors its curvature so after a 180 deg turn it rests on the left stack;
    'curl' bends the free edge for a natural turn."""
    bp = _book_params(p)
    pw, pd, hz = bp["pw"], bp["pd"], bp["hinge_z"]
    b = Builder("book_page")
    text = b.slot("text", "paper_text", "#fbf6ea")
    nx, ny = 12, 3

    def h(u, v):
        uu = u + 0.5                  # grid spans x in [-pw, 0]: 0 = free edge, 1 = spine
        return book_profile(uu, bp) + 0.0012 - hz
    verts = b.grid(pw, pd, nx, ny, height_fn=lambda u, v: h(u, v), loc=(-pw / 2, 0, 0), slot=text)
    land, curl = {}, {}
    for row in verts:
        for v in row:
            dz = v.co.z
            land[v] = Vector((0, 0, -2 * dz))
            dist = -v.co.x / pw          # 0 at spine, 1 at free edge
            curl[v] = Vector((dist * 0.02, 0, 0.05 * dist * dist))
    b.add_shape_key("land", land)
    b.add_shape_key("curl", curl)
    return b


@asset("prop.book")
def closed_book(p, q):
    w, d, t = p.get("w", 0.17), p.get("d", 0.24), p.get("t", 0.04)
    b = Builder("book")
    cover = b.slot("cover", "cardboard", p.get("color", "#1e3a8a"))
    paper = b.slot("paper", "paper", "#efe6cf")
    b.box((w, d, 0.004), (0, 0, 0.002), slot=cover, bevel=0.001)
    b.box((w, d, 0.004), (0, 0, t - 0.002), slot=cover, bevel=0.001)
    b.box((0.006, d, t), (w / 2 - 0.003, 0, t / 2), slot=cover, bevel=0.002)
    b.box((w - 0.01, d - 0.008, t - 0.008), (-0.002, 0, t / 2), slot=paper)
    return b


@asset("prop.notebook")
def notebook(p, q):
    w, d = p.get("w", 0.2), p.get("d", 0.27)
    b = Builder("notebook")
    cover = b.slot("cover", "cardboard", p.get("color", "#1d4ed8"))
    text = b.slot("text", "paper_text", "#fafafa")
    metal = b.slot("metal", "metal", "#b8bcc4")
    b.box((w, d, 0.003), (0, 0, 0.0015), slot=cover, bevel=0.001)
    b.box((w - 0.012, d - 0.01, 0.008), (0.004, 0, 0.007), slot=text)
    n = 14
    for i in range(n):
        y = -d / 2 + 0.02 + i * (d - 0.04) / (n - 1)
        pts = [Vector((w / 2 - 0.008 + 0.009 * math.cos(a), y, 0.007 + 0.009 * math.sin(a)))
               for a in [math.pi * k / 6 - math.pi / 2 for k in range(7)]]
        b.tube(pts, 0.0012, slot=metal, n=5)
    return b


@asset("prop.pen")
def pen(p, q):
    length = p.get("length", 0.14)
    b = Builder("pen")
    body = b.slot("body", "plastic", p.get("color", "#1f2937"))
    cap = b.slot("cap", "plastic", p.get("cap_color", "#2563eb"))
    metal = b.slot("metal", "metal", "#c0c4cc")
    r = 0.0055
    b.loft([(-length / 2, 0.0005, 0.0005, 0, 0), (-length / 2 + 0.012, r * 0.7, r * 0.7, 0, 0),
            (-length / 2 + 0.02, r, r, 0, 0), (length / 2 - 0.035, r, r, 0, 0)],
           slot=body, n=12, axis="X", matrix=None)
    b.loft([(length / 2 - 0.036, r * 1.08, r * 1.08, 0, 0), (length / 2, r * 1.0, r * 1.0, 0, 0)], slot=cap, n=12, axis="X")
    b.box((0.03, 0.002, 0.004), (length / 2 - 0.02, 0, r + 0.002), slot=metal)
    b.loft([(-length / 2 - 0.004, 0.0003, 0.0003, 0, 0), (-length / 2 + 0.001, 0.0012, 0.0012, 0, 0)], slot=metal, n=8, axis="X")
    # resting on the desk: lift the whole pen by its radius
    for v in b.bm.verts:
        v.co.z += r
    return b


@asset("prop.laptop")
def laptop(p, q):
    w, d = p.get("w", 0.33), p.get("d", 0.23)
    open_deg = p.get("open_deg", 110.0)
    b = Builder("laptop")
    shell = b.slot("shell", "metal", p.get("color", "#9ca3af"))
    keys = b.slot("keys", "plastic", "#1f2937")
    screen = b.slot("screen", "screen", p.get("screen_color", "#9ec5ff"))
    bezel = b.slot("bezel", "plastic", "#111827")
    t = 0.016
    b.box((w, d, t), (0, 0, t / 2), slot=shell, bevel=0.004, segments=2)
    b.box((w - 0.04, d * 0.45, 0.002), (0, -d * 0.12 + 0.02, t + 0.0005), slot=keys)
    b.box((w * 0.35, d * 0.22, 0.001), (0, d * 0.3, t + 0.0003), slot=keys)
    # lid hinged at the far edge (-Y), opened toward the reader (+Y side faces the reader)
    a = math.radians(open_deg - 90.0)
    lid_h = d - 0.01
    cy, cz = -d / 2 - math.sin(a) * lid_h / 2, t + math.cos(a) * lid_h / 2
    b.box((w, 0.007, lid_h), (0, cy, cz), rot=(-(open_deg - 90.0), 0, 0), slot=shell, bevel=0.003, segments=2)
    b.box((w - 0.02, 0.002, lid_h - 0.03), (0, cy + 0.0045 * math.cos(a), cz + 0.0045 * math.sin(a) * 0 + 0.004),
          rot=(-(open_deg - 90.0), 0, 0), slot=bezel)
    b.box((w - 0.035, 0.002, lid_h - 0.05), (0, cy + 0.0055 * math.cos(a), cz + 0.006),
          rot=(-(open_deg - 90.0), 0, 0), slot=screen)
    return b


@asset("prop.desk_lamp")
def desk_lamp(p, q):
    b = Builder("desk_lamp")
    body = b.slot("body", "metal", p.get("color", "#1f2937"))
    bulb = b.slot("bulb", "emissive", "#fff1c9")
    inner = b.slot("inner", "plastic", "#f5efe3")
    b.loft([(0.0, 0.08, 0.08, 0, 0), (0.012, 0.08, 0.08, 0, 0), (0.02, 0.06, 0.06, 0, 0), (0.024, 0.015, 0.015, 0, 0)],
           slot=body, n=24)
    j1 = Vector((0, 0.02, 0.024))
    j2 = Vector((0, 0.06, 0.33))
    j3 = Vector((0, -0.12, 0.43))
    b.tube([j1, j2], 0.009, slot=body, n=10)
    b.tube([j2, j3], 0.008, slot=body, n=10)
    b.sphere(0.014, loc=j2, slot=body, segs=12, rings=8)
    # shade: open cone pointing down-forward, toward the reader's reading area
    from mathutils import Matrix
    m = Matrix.Translation(j3) @ Matrix.Rotation(math.radians(-40), 4, "X")
    b.loft([(0.0, 0.02, 0.02, 0, 0), (-0.03, 0.035, 0.035, 0, 0), (-0.09, 0.075, 0.075, 0, 0)],
           slot=body, n=24, cap_start=True, cap_end=False, matrix=m)
    b.loft([(-0.002, 0.018, 0.018, 0, 0), (-0.086, 0.071, 0.071, 0, 0)], slot=inner, n=24, cap_start=True,
           cap_end=False, matrix=m)
    b.sphere(0.022, loc=(0, 0, -0.05), slot=bulb, segs=12, rings=8, matrix=m)
    return b


@asset("prop.phone")
def phone(p, q):
    b = Builder("phone")
    shell = b.slot("shell", "plastic", p.get("color", "#111111"))
    screen = b.slot("screen", "screen", "#1e293b")
    b.box((0.075, 0.155, 0.008), (0, 0, 0.004), slot=shell, bevel=0.006, segments=3)
    b.box((0.066, 0.142, 0.001), (0, 0, 0.0083), slot=screen)
    return b
