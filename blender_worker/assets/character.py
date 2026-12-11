"""Character parts (Blender side). Every size arrives in params from the Python rig
(backend/app/core/characters), so geometry and the pose/IK maths agree exactly.

Conventions: each part is built in its joint's frame. Limbs hang along -Z from the
joint. The character faces -Y; its left is +X. Organic parts get a subdivision
surface (render level from the quality setting).
"""
from __future__ import annotations

import math

from mathutils import Matrix, Vector

from . import asset
from .mesh import Builder, lerp, smoothstep

# ---------------------------------------------------------------- head & face


def head_shape(v: Vector, p: dict) -> Vector:
    """Unit-sphere point -> stylized head shape (still roughly unit scale)."""
    x, y, z = v.x, v.y, v.z
    jaw = p.get("jaw", 0.78)
    chin = p.get("chin", 0.12)
    cheek = p.get("cheek", 0.06)
    back = p.get("cranium_back", 0.08)
    # narrow toward the jaw below the eye line
    k = smoothstep((-z - 0.05) / 0.95)
    x *= lerp(1.0, jaw, k)
    # slightly flatter face, rounder skull at the back
    if y < 0:
        y *= 0.9 + 0.06 * max(z, 0.0)
        y -= chin * smoothstep((-z - 0.55) / 0.45) * smoothstep((-y - 0.2) / 0.8)   # chin forward
    else:
        y *= 1.0 + back * max(z + 0.2, 0.0)
    # cheeks: soft bulge to the sides/front under the eyes
    cb = cheek * math.exp(-((z + 0.22) ** 2) / 0.04) * smoothstep((-y + 0.1) / 0.8)
    x += math.copysign(cb, x) if abs(x) > 1e-4 else 0.0
    return Vector((x, y, z))


@asset("char.head", organic=True)
def head(p, q):
    b = Builder("head")
    skin = b.slot("skin", "skin", p.get("skin", "#7a4b2e"))
    rx, ry, rz = p["w"] / 2, p["d"] / 2, p["h"] / 2
    segs = 28 if q.get("ring", 12) > 12 else 22
    b.sphere(1.0, loc=(0, 0, rz), scale=(rx, ry, rz), slot=skin, segs=segs, rings=segs - 6,
             deform=lambda v: head_shape(v, p))
    return b


@asset("char.nose", organic=True)
def nose(p, q):
    b = Builder("nose")
    skin = b.slot("skin", "skin", p.get("skin", "#7a4b2e"))
    w, l = p.get("w", 0.034), p.get("l", 0.03)
    # soft bridge (an ellipsoid sunk into the face) -> broad rounded tip -> wide nostril wings
    b.sphere(w * 0.5, loc=(0, 0.004, -l * 0.42), scale=(0.34, 0.32, 1.0), slot=skin, segs=12, rings=10)
    b.sphere(w * 0.3, loc=(0, -0.007, -l * 0.9), scale=(1.05, 0.75, 0.8), slot=skin, segs=12, rings=8)
    for sx in (-1, 1):
        b.sphere(w * 0.24, loc=(sx * w * 0.36, -0.001, -l * 0.98), scale=(1.0, 0.8, 0.7), slot=skin, segs=10, rings=7)
    return b


@asset("char.ear", organic=True)
def ear(p, q):
    b = Builder("ear")
    skin = b.slot("skin", "skin", p.get("skin", "#7a4b2e"))
    s = p.get("size", 0.055)
    b.sphere(s / 2, scale=(0.32, 0.7, 1.0), slot=skin, segs=12, rings=8)
    b.tube([Vector((0, -s * 0.25, s * 0.35)), Vector((0, 0.0, s * 0.48)), Vector((0, s * 0.3, s * 0.15)),
            Vector((0, s * 0.22, -s * 0.25))], s * 0.08, slot=skin, n=6)
    return b


@asset("char.eye")
def eye(p, q):
    """Eyeball centred on the origin, looking down -Y. Separate slots for sclera/iris/pupil."""
    r = p["r"]
    ir, pr = r * p.get("iris_ratio", 0.58), r * p.get("iris_ratio", 0.58) * p.get("pupil_ratio", 0.42)
    b = Builder("eye")
    sclera = b.slot("sclera", "eye_sclera", p.get("sclera", "#f2ece2"))
    iris = b.slot("iris", "eye_iris", p.get("iris_color", "#4a2a14"))
    pupil = b.slot("pupil", "eye_pupil", "#050505")
    b.sphere(r, slot=sclera, segs=20, rings=14)
    yc = -math.sqrt(max(r * r - ir * ir, 0.0)) + 0.0002
    b.sphere(ir, loc=(0, yc, 0), scale=(1.0, 0.32, 1.0), slot=iris, segs=18, rings=10)
    b.sphere(pr, loc=(0, yc - ir * 0.22, 0), scale=(1.0, 0.3, 1.0), slot=pupil, segs=14, rings=8)
    return b


@asset("char.eyelid", organic=True)
def eyelid(p, q):
    """Spherical cap just outside the eyeball. upper: cap around +Z; lower: around -Z.
    Rotating the lid about X moves its edge over the eye (blink / squint / wide)."""
    r = p["r"] * 1.05
    upper = p.get("upper", True)
    edge = math.radians(p.get("edge_deg", 70 if upper else 52))
    b = Builder("eyelid")
    skin = b.slot("skin", "skin", p.get("skin", "#7a4b2e"))
    lash = b.slot("lash", "hair", "#0b0806")
    n = 16
    rings = []
    for i in range(7):
        phi = edge * i / 6
        z = r * math.cos(phi) * (1 if upper else -1)
        rr = r * math.sin(phi)
        rings.append((z, max(rr, 1e-4), max(rr, 1e-4), 0, 0))
    if not upper:
        rings = list(reversed(rings))
    b.loft(rings, slot=skin, n=n, cap_start=upper, cap_end=not upper)
    # lid edge / lash line: a thin dark tube around the front half of the edge
    zc = r * math.cos(edge) * (1 if upper else -1)
    rr = r * math.sin(edge)
    pts = [Vector((rr * math.cos(a), rr * math.sin(a), zc)) for a in
           [math.pi + math.pi * k / 10 for k in range(11)]]
    b.tube(pts, r * (0.07 if upper else 0.04), slot=lash if upper else skin, n=6)
    return b


@asset("char.brow", organic=True)
def brow(p, q):
    L, t = p.get("length", 0.034), p.get("thickness", 0.0045)
    arch = p.get("arch", 0.004)
    b = Builder("brow")
    hair = b.slot("hair", "hair", p.get("color", "#120c08"))
    side = p.get("side", 1)
    pts, radii = [], []
    for i in range(7):
        u = i / 6
        x = side * (u - 0.15) * L
        z = arch * math.sin(math.pi * min(u * 1.1, 1.0)) - 0.002 * u
        y = 0.004 * u * u
        pts.append(Vector((x, y, z)))
        radii.append(t * (1.15 - 0.55 * u))
    b.tube(pts, radii, slot=hair, n=6)
    return b


@asset("char.mouth", organic=True, unique=True)
def mouth(p, q):
    """Lips (two tubes along a curve that follows the face) + dark mouth interior + teeth.
    Shape keys: smile, frown, open, wide, O, tight."""
    W = p.get("w", 0.05)
    full = p.get("full", 1.0)
    curve = p.get("curve", 0.012)       # how much the lips wrap around the face
    b = Builder("mouth")
    lips = b.slot("lips", "lips", p.get("lip_color", "#5e3326"))
    dark = b.slot("inside", "rubber", "#2a0f0c")
    teeth = b.slot("teeth", "ceramic", "#f3efe6")
    b.sphere(W * 0.42, loc=(0, 0.008, 0), scale=(1.0, 0.45, 0.55), slot=dark, segs=14, rings=8)
    b.box((W * 0.56, 0.004, W * 0.09), (0, 0.0075, W * 0.05), slot=teeth, bevel=0.001)   # set back behind the lips
    n = 13
    keys = {k: {} for k in ("smile", "frown", "open", "wide", "O", "tight")}
    for upper in (True, False):
        pts, radii = [], []
        for i in range(n):
            s = i / (n - 1) * 2 - 1                    # -1 .. 1 corner to corner
            x = s * W / 2
            y = curve * s * s
            z = (0.0035 if upper else -0.0035) * (1 - s * s) * full
            pts.append(Vector((x, y, z)))
            radii.append((0.0034 if upper else 0.0042) * full * (0.35 + 0.65 * (1 - s * s)))
        b.bm.verts.ensure_lookup_table()
        v0 = len(b.bm.verts)
        b.tube(pts, radii, slot=lips, n=8, caps=True)
        b.bm.verts.ensure_lookup_table()
        new = b.bm.verts[v0:]
        for v in new:
            s = max(-1.0, min(1.0, v.co.x / (W / 2)))
            corner = s * s
            keys["smile"][v] = Vector((s * 0.006, 0.004 * corner, 0.011 * corner - 0.0015 * (1 - corner)))
            keys["frown"][v] = Vector((-s * 0.001, 0.0, -0.009 * corner))
            keys["wide"][v] = Vector((s * 0.008, 0.002 * corner, 0.0))
            keys["O"][v] = Vector((-s * 0.012 * (0.5 + 0.5 * corner), -0.004 * (1 - corner), 0.0))
            keys["tight"][v] = Vector((0.0, 0.0, (-0.0018 if upper else 0.0018) * (1 - corner)))
            keys["open"][v] = Vector((0.0, 0.0, (0.002 if upper else -0.014) * (1 - corner * 0.7)))
    for k, offs in keys.items():
        b.add_shape_key(k, offs)
    return b


# ---------------------------------------------------------------- body


def _limb_rings(length, r0, r1, rmid=None, ellip=1.0, round_ends=True, start=0.0):
    rmid = rmid if rmid is not None else (r0 + r1) / 2 * 1.05
    rings = []
    if round_ends:  # rounded cap above the joint so overlapping segments blend
        rings = [(start + r0 * 0.45, r0 * 0.5, r0 * 0.5 * ellip, 0, 0), (start + r0 * 0.25, r0 * 0.85, r0 * 0.85 * ellip, 0, 0)]
    for i in range(7):
        u = i / 6
        r = lerp(r0, r1, u) + (rmid - (r0 + r1) / 2) * math.sin(math.pi * u)
        rings.append((start - u * length, r, r * ellip, 0, 0))
    if round_ends:
        rings += [(start - length - r1 * 0.25, r1 * 0.85, r1 * 0.85 * ellip, 0, 0),
                  (start - length - r1 * 0.45, r1 * 0.5, r1 * 0.5 * ellip, 0, 0)]
    return rings


@asset("char.limb", organic=True)
def limb(p, q):
    """Generic tapered limb hanging along -Z: arms, legs, sleeves, trouser legs."""
    b = Builder("limb")
    s = b.slot("main", p.get("preset", "skin"), p.get("color", "#7a4b2e"))
    rings = _limb_rings(p["length"], p["r0"], p["r1"], p.get("rmid"), p.get("ellip", 1.0), p.get("round", True),
                        p.get("start", 0.0))
    b.loft(rings, slot=s, n=q.get("ring", 12))
    if p.get("cuff"):  # a hem/cuff ridge at the end (sleeves, trouser hems)
        z = p.get("start", 0.0) - p["length"]
        r = p["r1"] * 1.04
        b.loft([(z + 0.012, r, r * p.get("ellip", 1.0), 0, 0), (z, r * 1.03, r * 1.03 * p.get("ellip", 1.0), 0, 0)],
               slot=s, n=q.get("ring", 12))
    return b


@asset("char.neck", organic=True)
def neck(p, q):
    b = Builder("neck")
    s = b.slot("skin", "skin", p.get("skin", "#7a4b2e"))
    r, L = p["r"], p["length"]
    b.loft([(-0.02, r * 1.25, r * 1.1, 0, 0.004), (0.0, r * 1.05, r * 0.98, 0, 0.002), (L * 0.6, r, r * 0.95, 0, 0),
            (L + 0.02, r * 0.96, r * 0.92, 0, 0.004)], slot=s, n=q.get("ring", 12))
    return b


@asset("char.torso", organic=True)
def torso(p, q):
    """Shirt/top over the torso, built along +Z from the spine joint.
    p: L (spine length), shoulder (half width), chest_d, waist_w, hip_w, bust, top type, colours."""
    L, sh, cd = p["L"], p["shoulder"], p["chest_d"]
    ww, hw = p["waist_w"] / 2, p["hip_w"] / 2
    bust = p.get("bust", 0.0)
    top = p.get("top", "tshirt")
    b = Builder("torso")
    cloth = b.slot("cloth", p.get("preset", "cotton"), p.get("color", "#d4a017"))
    trim = b.slot("trim", p.get("preset", "cotton"), p.get("trim_color", p.get("color", "#d4a017")))
    btn = b.slot("buttons", "plastic", "#efe9dc")
    prof = [  # z, half width, half depth, y offset (forward is -Y)
        (-0.1, hw * 1.02, cd * 0.42, 0.0),
        (0.0, ww * 1.02, cd * 0.4, 0.0),
        (L * 0.25, ww, cd * 0.4, 0.002),
        (L * 0.55, sh * 0.82, cd * (0.47 + 0.08 * bust), -0.006 - 0.012 * bust),
        (L * 0.78, sh * 0.95, cd * (0.5 + 0.06 * bust), -0.006 - 0.008 * bust),
        (L * 0.93, sh * 0.9, cd * 0.42, 0.0),
        (L * 1.02, sh * 0.62, cd * 0.32, 0.004),
        (L * 1.07, sh * 0.3, cd * 0.24, 0.006),
    ]
    rings = [(z, w, d, 0, yo) for z, w, d, yo in prof]
    b.loft(rings, slot=cloth, n=max(16, q.get("ring", 12) + 4), cap_start=True, cap_end=True)
    # hem ridge
    b.loft([(-0.09, hw * 1.06, cd * 0.45, 0, 0), (-0.1, hw * 1.07, cd * 0.46, 0, 0)], slot=trim,
           n=max(16, q.get("ring", 12) + 4), cap_start=False, cap_end=False)
    # neckline / collar
    nz = L * 1.03
    if top in ("shirt", "blouse"):
        for sx in (-1, 1):
            b.bent_box(0.07, 0.045, 0.006, 0.01, (sx * 0.035, -cd * 0.22, nz - 0.01),
                       rot=(-55, 0, sx * 35), slot=trim)
        for i in range(5):
            z = L * (0.98 - i * 0.2)
            yb = -cd * (0.5 if 0.5 < z / L < 0.85 else 0.43) - 0.004
            b.sphere(0.0045, loc=(0, yb, z), scale=(1, 0.5, 1), slot=btn, segs=8, rings=6)
        b.box((0.022, 0.004, L * 1.0), (0, -cd * 0.44 - 0.002, L * 0.5), slot=trim)
    elif top == "hoodie":
        b.sphere(1.0, loc=(0, cd * 0.32, nz - 0.01), scale=(sh * 0.62, cd * 0.42, 0.08), slot=cloth, segs=16, rings=10)
        b.box((ww * 1.1, 0.02, L * 0.28), (0, -cd * 0.41, L * 0.2), slot=trim, bevel=0.008, segments=2)
    else:  # t-shirt crew neck
        b.loft([(nz - 0.004, sh * 0.36, cd * 0.28, 0, 0.004), (nz + 0.006, sh * 0.34, cd * 0.27, 0, 0.004)],
               slot=trim, n=16, cap_start=False, cap_end=False)
    return b


@asset("char.hips", organic=True)
def hips(p, q):
    """Pelvis + top of the trousers/skirt, along -Z from the pelvis joint."""
    w, d = p["w"] / 2, p["d"] / 2
    b = Builder("hips")
    cloth = b.slot("cloth", p.get("preset", "denim"), p.get("color", "#1e3a5f"))
    belt = b.slot("belt", "leather", p.get("belt_color", "#2a1a10"))
    bottom = p.get("bottom", "trousers")
    rings = [(0.1, w * 0.88, d * 0.9, 0, 0), (0.04, w * 0.98, d, 0, 0), (-0.03, w * 1.02, d * 1.02, 0, 0.004),
             (-0.08, w * 0.9, d * 0.95, 0, 0.006), (-0.11, w * 0.6, d * 0.7, 0, 0.004)]
    b.loft(rings, slot=cloth, n=max(16, q.get("ring", 12) + 4))
    if bottom in ("trousers", "jeans"):
        b.loft([(0.075, w * 0.93, d * 0.95, 0, 0), (0.045, w * 0.99, d * 1.01, 0, 0)], slot=belt, n=16,
               cap_start=False, cap_end=False)
    return b


@asset("char.skirt", organic=True)
def skirt(p, q):
    """A-line skirt hanging from the waist; `seated` flares it forward over the thighs."""
    w, d, L = p["w"] / 2, p["d"] / 2, p.get("length", 0.48)
    b = Builder("skirt")
    cloth = b.slot("cloth", p.get("preset", "fabric"), p.get("color", "#7c2d12"))
    seated = p.get("seated", False)
    rings = []
    for i in range(6):
        u = i / 5
        z = 0.06 - u * (L * (0.55 if seated else 1.0))
        rw = w * (1.0 + 0.45 * u)
        rd = d * (1.0 + (1.6 if seated else 0.4) * u)
        yo = -d * 1.3 * u if seated else 0.0
        rings.append((z, rw, rd, 0, yo))
    b.loft(rings, slot=cloth, n=max(16, q.get("ring", 12) + 4), cap_end=False)
    return b


@asset("char.hand", organic=True)
def hand(p, q):
    """Hand from the wrist (origin) along -Z. Palm faces -Y. Thumb on the +X side for the left
    hand (side=1) and -X for the right (side=-1). pose: relaxed | flat | grip | point."""
    L, W = p["length"], p["width"]
    side = p.get("side", 1)
    pose = p.get("pose", "relaxed")
    b = Builder("hand")
    skin = b.slot("skin", "skin", p.get("skin", "#7a4b2e"))
    palm_l = L * 0.47
    T = W * 0.24
    b.loft([(0.012, W * 0.3, T * 0.8, 0, 0), (0.0, W * 0.38, T, 0, 0), (-palm_l * 0.5, W * 0.5, T * 1.05, 0, 0),
            (-palm_l, W * 0.5, T * 0.95, 0, 0.001), (-palm_l - 0.006, W * 0.42, T * 0.8, 0, 0.001)],
           slot=skin, n=12)
    curl = {"relaxed": 22.0, "flat": 6.0, "grip": 62.0, "point": 55.0}.get(pose, 22.0)
    lengths = [0.36, 0.41, 0.39, 0.31]
    for i, lf in enumerate(lengths):
        fx = side * (-W * 0.36 + i * W * 0.24) * -1   # index finger next to the thumb
        fl = L * lf
        c = 8.0 if (pose == "point" and i == 0) else curl
        pts = [Vector((fx, 0.0, -palm_l + 0.004))]
        ang = 0.0
        seg = [0.45, 0.3, 0.25]
        d = Vector((0, 0, -1))
        for k, sl in enumerate(seg):
            ang += math.radians(c * (0.7 + 0.3 * k))
            d = Vector((0, -math.sin(ang), -math.cos(ang)))
            pts.append(pts[-1] + d * fl * sl)
        r0 = W * 0.095 * (0.85 if i == 3 else 1.0)
        b.tube(pts, [r0, r0 * 0.95, r0 * 0.88, r0 * 0.78], slot=skin, n=8)
        b.sphere(r0 * 0.78, loc=pts[-1], slot=skin, segs=8, rings=6)
    # thumb: from the side of the palm, angled forward and toward the fingers
    tx = side * W * 0.45 * -1 * -1
    base = Vector((tx, -T * 0.4, -palm_l * 0.15))
    tc = math.radians({"grip": 50, "point": 40, "flat": 10}.get(pose, 25))
    d1 = Vector((side * 0.45, -0.55, -0.7)).normalized()
    d2 = (d1 + Vector((-side * 0.35 * math.sin(tc), -0.3, -0.2))).normalized()
    pts = [base, base + d1 * L * 0.18, base + d1 * L * 0.18 + d2 * L * 0.17]
    rt = W * 0.115
    b.tube(pts, [rt * 1.1, rt, rt * 0.85], slot=skin, n=8)
    b.sphere(rt * 0.85, loc=pts[-1], slot=skin, segs=8, rings=6)
    return b


@asset("char.shoe", organic=True)
def shoe(p, q):
    """Shoe under the ankle joint. Toe toward -Y, sole at z = -ankle_h."""
    L, ah = p["length"], p["ankle_h"]
    kind = p.get("kind", "sneaker")
    b = Builder("shoe")
    upper = b.slot("upper", "fabric" if kind == "sneaker" else "leather", p.get("color", "#f5f5f4"))
    sole = b.slot("sole", "rubber", p.get("sole_color", "#e7e5e4" if kind == "sneaker" else "#2b211b"))
    lace = b.slot("lace", "cotton", p.get("lace_color", "#fafaf9"))
    w = L * 0.36
    heel_y, toe_y = L * 0.27, -L * 0.73
    zb = -ah
    sole_t = 0.022 if kind == "sneaker" else 0.012
    b.loft([(heel_y, w * 0.42, sole_t / 2, 0, zb + sole_t / 2), (heel_y - L * 0.3, w * 0.46, sole_t / 2, 0, zb + sole_t / 2),
            (toe_y + L * 0.18, w * 0.52, sole_t / 2, 0, zb + sole_t / 2), (toe_y, w * 0.3, sole_t / 2, 0, zb + sole_t / 2)],
           slot=sole, n=12, axis="Y")
    top = zb + sole_t
    if kind == "sandal":
        for y in (toe_y + L * 0.25, heel_y - L * 0.35):
            b.box((w * 0.9, 0.02, 0.012), (0, y, top + 0.01), slot=upper, bevel=0.004)
        return b
    b.loft([(heel_y - 0.005, w * 0.4, 0.04, 0, top + 0.035), (heel_y - L * 0.25, w * 0.45, ah * 0.75, 0, top + ah * 0.55),
            (toe_y + L * 0.35, w * 0.48, 0.035, 0, top + 0.03), (toe_y + L * 0.06, w * 0.38, 0.022, 0, top + 0.018),
            (toe_y + 0.004, w * 0.2, 0.012, 0, top + 0.012)], slot=upper, n=12, axis="Y")
    if kind == "sneaker":
        for i in range(4):
            y = toe_y + L * (0.38 + i * 0.09)
            zz = top + 0.04 + i * 0.012
            b.tube([Vector((-w * 0.25, y, zz)), Vector((0, y - 0.004, zz + 0.006)), Vector((w * 0.25, y, zz))],
                   0.0025, slot=lace, n=5)
    return b
