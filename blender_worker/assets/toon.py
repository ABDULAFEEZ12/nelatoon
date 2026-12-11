"""toon-1 character parts (Blender side): the Nelatoon block-character visual language.

Every part is a rounded block (superellipsoid / superellipse loft): one shape family
for heads, hands, shoes, hair masses and bags, so any cast member reads as "Nelatoon"
at a glance. All sizes arrive in params from backend/app/core/characters/toon; the head
surface maths is shared through toon_math.py.

Frames follow char.* conventions: parts are built in their joint frame, limbs hang along
-Z, the character faces -Y and its left is +X.
"""
from __future__ import annotations

import math

from mathutils import Euler, Matrix, Vector

from . import asset
from . import toon_math as TM
from .mesh import Builder

# ---------------------------------------------------------------- helpers


def _mat(loc=(0, 0, 0), rot=(0, 0, 0)) -> Matrix:
    return Matrix.LocRotScale(Vector(loc), Euler([math.radians(a) for a in rot]), None)


def rbox(b: Builder, half, loc=(0, 0, 0), rot=(0, 0, 0), n=3.2, slot=0, segs=16, rings=10, deform=None,
         matrix: Matrix | None = None):
    """Rounded block (superellipsoid) with half extents `half`, optional deform of the unit shape."""
    def d(v):
        x, y, z = TM.se_unit(v.x, v.y, v.z, n)
        p = Vector((x, y, z))
        return deform(p) if deform else p
    m = (matrix or Matrix.Identity(4)) @ _mat(loc, rot)
    return b.sphere(1.0, scale=half, slot=slot, segs=segs, rings=rings, deform=d, matrix=m)


def sloft(b: Builder, rings, n=3.0, count=20, slot=0, cap_start=True, cap_end=True, matrix: Matrix | None = None):
    """Loft of superellipse sections. rings: [(z, hx, hy, cx, cy)]."""
    bm = b.bm
    bm.faces.ensure_lookup_table()
    f0 = len(bm.faces)
    m = matrix or Matrix.Identity(4)
    vr = []
    for (z, hx, hy, cx, cy) in rings:
        vr.append([bm.verts.new(m @ Vector((x, y, z))) for x, y in TM.se_ring(hx, hy, n, count, cx, cy)])
    for a, c in zip(vr, vr[1:]):
        for i in range(count):
            bm.faces.new((a[i], a[(i + 1) % count], c[(i + 1) % count], c[i]))
    if cap_start:
        z, _, _, cx, cy = rings[0]
        cv = bm.verts.new(m @ Vector((cx, cy, z)))
        for i in range(count):
            bm.faces.new((vr[0][(i + 1) % count], vr[0][i], cv))
    if cap_end:
        z, _, _, cx, cy = rings[-1]
        cv = bm.verts.new(m @ Vector((cx, cy, z)))
        for i in range(count):
            bm.faces.new((vr[-1][i], vr[-1][(i + 1) % count], cv))
    b._tag_new(f0, slot, True)
    return vr


def _face_y(hp, x, z):
    return TM.head_surface_y(hp, x, z)


# ---------------------------------------------------------------- head & face


@asset("toon.head", organic=True)
def head(p, q):
    """Superellipsoid skull, chin at z = 0 (head-mesh frame)."""
    b = Builder("toon_head")
    skin = b.slot("skin", "toon_skin", "#7a4b2e")
    hp = p

    def d(v):
        return Vector(TM.head_point(hp, v.x, v.y, v.z))
    segs = 36 if q.get("ring", 12) > 12 else 28
    b.sphere(1.0, slot=skin, segs=segs, rings=segs - 10, deform=d)
    return b


@asset("toon.ear", organic=True)
def ear(p, q):
    s, side = p["size"], p.get("side", 1)
    b = Builder("toon_ear")
    skin = b.slot("skin", "toon_skin", "#7a4b2e")
    rbox(b, (s * 0.28, s * 0.36, s * 0.5), loc=(side * s * 0.12, s * 0.06, 0), n=2.6, slot=skin, segs=12, rings=8)
    return b


@asset("toon.nose", organic=True)
def nose(p, q):
    w, h, d = p["w"], p["h"], p["d"]
    b = Builder("toon_nose")
    skin = b.slot("skin", "toon_skin", "#7a4b2e")
    rbox(b, (w / 2, d / 2, h / 2), loc=(0, -d * 0.18, 0), n=2.4, slot=skin, segs=14, rings=10)
    return b


@asset("toon.eye", organic=True)
def eye(p, q):
    """Painted-look eye: matte white ball, matte dark pupil disc, a fixed catchlight dot.
    Centred on the eye joint, looking down -Y (rotates with the shared eye controls)."""
    r = p["r"]
    pr = r * p.get("pupil_ratio", 0.56)
    b = Builder("toon_eye")
    white = b.slot("sclera", "toon_teeth", "#f7f5f0")
    pupil = b.slot("pupil", "toon_rubber", "#0a0706")
    shine = b.slot("shine", "toon_teeth", "#ffffff")
    b.sphere(r, slot=white, segs=24, rings=16)
    yc = -math.sqrt(max(r * r - pr * pr, 0.0))
    b.sphere(pr, loc=(0, yc + 0.0004, 0), scale=(1.0, 0.3, 1.0), slot=pupil, segs=20, rings=10)
    b.sphere(pr * 0.26, loc=(pr * 0.38, yc - pr * 0.22, pr * 0.38), scale=(1.0, 0.4, 1.0), slot=shine, segs=10, rings=6)
    return b


@asset("toon.brow", organic=True)
def brow(p, q):
    """Chunky brow bar centred on its joint; thicker at the inner end."""
    L, t, arch, side = p["length"], p["thickness"], p.get("arch", 0.0), p.get("side", 1)
    b = Builder("toon_brow")
    hair = b.slot("hair", "toon_hair", "#120c08")

    def d(v):
        xu = v.x
        inner = (1 - side * xu) * 0.5          # 1 at the inner end, 0 at the outer end
        return Vector((v.x, v.y, v.z * (0.8 + 0.45 * inner) + arch / max(t, 1e-6) * 2 * (1 - xu * xu)))
    rbox(b, (L / 2, t * 0.45, t / 2), n=3.0, slot=hair, segs=16, rings=8, deform=d)
    return b


@asset("toon.mouth", organic=False, unique=True, smooth_angle=None)
def mouth(p, q):
    """Graphic mouth drawn on the face: dark cavity + upper teeth + tongue.
    Shape keys (same names as the shared face system): smile, frown, open, wide, O, tight.
    Built in the head-mesh frame so it conforms to the head surface."""
    hp, zc, W, S = p["head"], p["zc"], p["w"], p.get("scale", 1.0)
    a0 = W / 2
    shapes = {
        "neutral": (a0, 0.0, 0.0035 * S, 0.0035 * S),
        "smile": (a0 * 1.12, 0.028 * S, 0.0015 * S, 0.009 * S),
        "frown": (a0 * 0.92, -0.024 * S, 0.003 * S, 0.003 * S),
        "open": (a0, 0.0, 0.014 * S, 0.066 * S),
        "wide": (a0 * 1.38, 0.0, 0.004 * S, 0.006 * S),
        "O": (a0 * 0.48, 0.0, 0.024 * S, 0.034 * S),
        "tight": (a0 * 0.72, 0.0, 0.0012 * S, 0.0012 * S),
    }
    N, M = 22, 12

    def layout(prm):
        a, c, hu, hl = prm
        up, lo = TM.mouth_curves(a, c, hu, hl, zc, N)
        loop = up + lo[-2:0:-1]
        cx = sum(x for x, _ in loop) / len(loop)
        cz = sum(z for _, z in loop) / len(loop)
        pts = [(x, z, 0.0015) for x, z in loop] + [(cx, cz, 0.0015)]
        tt = min(max(0.35 * (hu + hl) - 0.008 * S, 0.0), 0.012 * S)
        tg = min(max(0.45 * hl - 0.008 * S, 0.0), 0.024 * S)
        for i in range(M):                       # teeth strip under the upper curve
            s = -0.75 + 1.5 * i / (M - 1)
            x = a * s
            k = (i / (M - 1)) * (N - 1) * 0.75 + (N - 1) * 0.125
            j = int(k)
            fz = up[j][1] + (up[min(j + 1, N - 1)][1] - up[j][1]) * (k - j)
            bf = max(1 - s * s, 0.0) ** 0.25
            pts.append((x, fz - 0.0008 * S, 0.0026))
            pts.append((x, fz - 0.0008 * S - tt * bf, 0.0026))
        for i in range(M):                       # tongue on the lower curve
            s = -0.6 + 1.2 * i / (M - 1)
            x = a * s
            k = (i / (M - 1)) * (N - 1) * 0.6 + (N - 1) * 0.2
            j = int(k)
            fz = lo[j][1] + (lo[min(j + 1, N - 1)][1] - lo[j][1]) * (k - j)
            bf = max(1 - s * s, 0.0) ** 0.5
            pts.append((x, fz + 0.0008 * S, 0.0022))
            pts.append((x, fz + 0.0008 * S + tg * bf, 0.0022))
        return [Vector((x, _face_y(hp, x, z) - off, z)) for x, z, off in pts]

    b = Builder("toon_mouth")
    dark = b.slot("inside", "toon_mouth", "#2a0d0a")
    teeth = b.slot("teeth", "toon_teeth", "#f5f1e8")
    tongue = b.slot("tongue", "toon_mouth", "#b8434a")
    base = layout(shapes["neutral"])
    bm = b.bm
    vs = [bm.verts.new(v) for v in base]
    nl = 2 * N - 2
    bm.faces.ensure_lookup_table()
    f0 = len(bm.faces)
    centre = vs[nl]
    for i in range(nl):
        bm.faces.new((vs[(i + 1) % nl], vs[i], centre))
    b._tag_new(f0, dark, False)
    for start, slot in ((nl + 1, teeth), (nl + 1 + 2 * M, tongue)):
        bm.faces.ensure_lookup_table()
        f0 = len(bm.faces)
        for i in range(M - 1):
            t0, b0, t1, b1 = (vs[start + 2 * i], vs[start + 2 * i + 1], vs[start + 2 * i + 2], vs[start + 2 * i + 3])
            bm.faces.new((t0, t1, b1, b0))
        b._tag_new(f0, slot, False)
    for name, prm in shapes.items():
        if name == "neutral":
            continue
        tgt = layout(prm)
        b.add_shape_key(name, {v: tgt[i] - base[i] for i, v in enumerate(vs)})
    return b


# ---------------------------------------------------------------- hair


def _scalp_dir(hp, v):
    """Unit-sphere direction -> (surface point, outward unit direction, unit superellipsoid coords)."""
    u = TM.se_unit(v.x, v.y, v.z, hp["n"])
    s = Vector(TM.head_point(hp, v.x, v.y, v.z))
    c = Vector((0, 0, hp["rz"]))
    d = (s - c)
    return s, (d.normalized() if d.length > 1e-9 else Vector((0, 0, 1))), Vector(u)


def _line(u, front, back, power=0.7):
    t = min(max((-u.y + 1) / 2, 0.0), 1.0)
    return back + (front - back) * t ** power


def _hairline(u, front=0.45, back=-0.5, soft=0.06, power=0.7):
    return TM.smooth((u.z - _line(u, front, back, power)) / soft + 0.5)


def _snap_to_line(hp, v, front, back):
    """Move a direction below the hairline up the meridian until it sits exactly on the line,
    so the hidden rows collapse onto a crisp hairline instead of a mesh staircase."""
    lo, hi = v.z, 1.0
    rxy = math.hypot(v.x, v.y)
    if rxy < 1e-9:
        return v
    for _ in range(16):
        z = (lo + hi) / 2
        k = math.sqrt(max(1 - z * z, 0.0)) / rxy
        u = Vector(TM.se_unit(v.x * k, v.y * k, z, hp["n"]))
        if u.z < _line(u, front, back) - 0.004:
            lo = z
        else:
            hi = z
    k = math.sqrt(max(1 - lo * lo, 0.0)) / rxy
    return Vector((v.x * k, v.y * k, lo))


def _shell(b, hp, h, slot, thick, front=0.45, back=-0.5, extra=None, segs=72, rings=48, soft=0.12):
    def d(v):
        s, out, u = _scalp_dir(hp, v)
        if u.z < _line(u, front, back):
            s, out, u = _scalp_dir(hp, _snap_to_line(hp, v, front, back))
            t, m = -0.02, 0.0
        else:
            t, m = thick(u), 1.0
        p = s + out * t * h
        if extra:
            p = extra(p, u, m)
        return p
    b.sphere(1.0, slot=slot, segs=segs, rings=rings, deform=d)


def _orient(direction: Vector) -> Matrix:
    return Vector((0, 0, 1)).rotation_difference(direction.normalized()).to_matrix().to_4x4()


@asset("toon.hair", organic=True)
def hair(p, q):
    """Block hair on the toon head (head-mesh frame). style: see toon/library.HAIR_STYLES."""
    hp, style = p["head"], p["style"]
    h = 2 * hp["rz"]
    b = Builder("toon_hair")
    hs = b.slot("hair", "toon_hair", "#14100d")
    acc = b.slot("accent", "toon_cloth", "#b91c1c")
    sm = TM.smooth

    if style == "low_cut":
        _shell(b, hp, h, hs, lambda u: 0.016)
    elif style == "fade":
        _shell(b, hp, h, hs, lambda u: 0.008 + 0.035 * sm((u.z - 0.3) / 0.5))
    elif style == "high_top":
        E = p.get("height", 0.28) * h

        def extra(pt, u, m):
            k = sm((u.z - 0.2) / 0.5) * m
            return Vector((pt.x * (1 + 0.07 * k), pt.y * (1 + 0.05 * k), pt.z + E * k))
        _shell(b, hp, h, hs, lambda u: 0.012 + 0.03 * sm((u.z - 0.3) / 0.4), front=0.42, soft=0.04, extra=extra)
    elif style == "afro":
        size = p.get("size", 0.30)
        _shell(b, hp, h, hs, lambda u: 0.05 + size * sm((u.z + 0.35) / 1.1) * (1 - 0.6 * sm((-u.y - 0.25) / 0.7)),
               front=0.40, back=-0.6, soft=0.08)
    elif style == "twists":
        _shell(b, hp, h, hs, lambda u: 0.02)
        L, r = p.get("length", 0.11) * h, 0.028 * h
        for el in (20, 42, 64, 84):
            step = {20: 26, 42: 30, 64: 40, 84: 120}[el]
            for az in range(0, 360, step):
                a, e = math.radians(az + (el % 3) * 7), math.radians(el)
                v = Vector((math.cos(e) * math.sin(a), -math.cos(e) * math.cos(a), math.sin(e)))
                s, out, u = _scalp_dir(hp, v)
                if _hairline(u) < 0.6:
                    continue
                m = Matrix.Translation(s + out * (0.012 * h)) @ _orient(out + Vector((0, 0, 0.6)))
                rbox(b, (r, r, L / 2), loc=(0, 0, L * 0.4), n=2.4, slot=hs, segs=8, rings=6, matrix=m)
    elif style == "puffs":
        _shell(b, hp, h, hs, lambda u: 0.014, front=0.42)
        R = p.get("size", 0.17) * h
        for sx in (-1, 1):
            c = Vector((sx * hp["rx"] * 0.72, hp["ry"] * 0.15, h * 0.98))
            rbox(b, (R, R * 0.95, R * 0.9), loc=c, n=2.6, slot=hs, segs=16, rings=12)
            rbox(b, (R * 0.55, R * 0.55, R * 0.12), loc=c + Vector((-sx * R * 0.25, 0, -R * 0.78)), rot=(0, sx * 25, 0),
                 n=2.2, slot=acc, segs=12, rings=6)
    elif style == "braids":
        _shell(b, hp, h, hs, lambda u: 0.022 + 0.012 * max(0.0, math.sin(u.x * math.pi * 3.5)), front=0.44)
        r = 0.026 * h
        end_z = p.get("length", -0.12) * h
        for i, az in enumerate(range(70, 300, 18)):
            a = math.radians(az)
            v = Vector((math.sin(a), -math.cos(a), 0.05))
            s, out, u = _scalp_dir(hp, v)
            horiz = Vector((out.x, out.y, 0)).normalized()
            p0 = s + out * 0.01 * h
            p1 = p0 + horiz * 0.03 * h + Vector((0, 0, -0.12 * h))
            p2 = Vector((p1.x, p1.y, end_z)) + horiz * 0.02 * h
            b.tube([p0, p1, p2], [r * 0.9, r, r * 0.85], slot=hs, n=6)
            b.sphere(r * 1.15, loc=p2, scale=(1, 1, 0.8), slot=acc if i % 3 == 0 else hs, segs=8, rings=6)
    elif style == "headwrap":
        _shell(b, hp, h, acc, lambda u: 0.05 + 0.11 * sm((u.z - 0.1) / 0.8) + 0.05 * sm((u.y - 0.2) / 0.6),
               front=0.52, back=-0.35)
        top = Vector((0, -hp["ry"] * 0.35, h * 1.12))
        for sx in (-1, 1):
            rbox(b, (0.09 * h, 0.06 * h, 0.07 * h), loc=top + Vector((sx * 0.07 * h, 0, 0)), rot=(0, sx * 30, 0),
                 n=2.6, slot=acc, segs=12, rings=8)
        rbox(b, (0.04 * h, 0.05 * h, 0.04 * h), loc=top, n=2.4, slot=acc, segs=10, rings=6)
    elif style == "hijab":
        def thick(u):
            face = (1 - sm((abs(u.x) - 0.62) / 0.12)) * (1 - sm((u.z - 0.48) / 0.1)) * \
                   (1 - sm((-u.z - 0.72) / 0.1)) * sm((-u.y - 0.25) / 0.2)
            return 0.06 - 0.1 * face
        _shell(b, hp, h, acc, thick, front=-2.0, back=-2.0)
        sloft(b, [(0.06 * h, hp["rx"] * 0.98, hp["ry"] * 0.98, 0, 0.01 * h),
                  (-0.08 * h, hp["rx"] * 1.2, hp["ry"] * 1.08, 0, 0.02 * h),
                  (-0.2 * h, hp["rx"] * 1.75, hp["ry"] * 1.4, 0, 0.03 * h),
                  (-0.34 * h, hp["rx"] * 1.95, hp["ry"] * 1.5, 0, 0.03 * h)],
              n=2.6, count=24, slot=acc, cap_start=False, cap_end=True)
    else:  # bald: a tiny hidden stub keeps the asset valid
        b.sphere(0.001, loc=(0, 0, hp["rz"]), slot=hs, segs=6, rings=4)
    return b


# ---------------------------------------------------------------- body


@asset("toon.limb", organic=True)
def limb(p, q):
    """Rounded-block limb hanging along -Z: arms, legs, sleeves, trouser legs, shorts."""
    L, r0, r1 = p["length"], p["r0"], p["r1"]
    st, n, el = p.get("start", 0.0), p.get("n", 2.8), p.get("ellip", 0.95)
    b = Builder("toon_limb")
    s = b.slot("main", p.get("preset", "toon_skin"), p.get("color", "#7a4b2e"))
    rings = []
    if p.get("round", True):
        for k in (0.45, 0.25):
            f = math.sqrt(1 - (k / 0.5) ** 2) if k < 0.5 else 0.2
            rings.append((st + r0 * k, r0 * max(f, 0.35), r0 * max(f, 0.35) * el, 0, 0))
    for i in range(6):
        u = i / 5
        r = r0 + (r1 - r0) * u
        rings.append((st - u * L, r, r * el, 0, 0))
    if p.get("round", True):
        for k in (0.25, 0.45):
            f = math.sqrt(1 - (k / 0.5) ** 2)
            rings.append((st - L - r1 * k, r1 * max(f, 0.35), r1 * max(f, 0.35) * el, 0, 0))
    sloft(b, rings, n=n, count=16, slot=s)
    if p.get("cuff"):
        z = st - L
        r = r1 * 1.06
        sloft(b, [(z + 0.016, r, r * el, 0, 0), (z, r * 1.02, r * 1.02 * el, 0, 0)], n=n, count=16, slot=s)
    return b


def _torso_rings(p):
    """Near-square soft box; posture bends it (chest out, slouch, lean back)."""
    L, hw, cd = p["L"], p["w"], p["chest_d"]
    hd, f = cd / 2, p.get("fit", 1.0)
    bust = p.get("bust", 0.0)
    po = p.get("posture", {})
    co, sl, lb = po.get("chest_out", 0.0), po.get("slouch", 0.0), po.get("lean_back", 0.0)
    hem = -0.09 - 0.05 * (f - 1.0) * 10 if p.get("top") != "lab_coat" else -0.55 * L

    def cy(z):
        u = max(z / L, 0.0)
        return (-sl * 0.035 + lb * 0.03) * u * u - co * 0.016 * math.exp(-((u - 0.7) ** 2) / 0.05)
    prof = [(hem, hw * f * 0.97, hd * f * 0.96), (hem + 0.012, hw * f, hd * f), (L * 0.45, hw * f, hd * f * (1 + 0.05 * bust)),
            (L * 0.78, hw * f, hd * f * (1 + 0.12 * bust)), (L * 0.95, hw * f * 0.99, hd * f * 0.98),
            (L * 1.01, hw * f * 0.93, hd * f * 0.9), (L * 1.035, hw * 0.7, hd * 0.68)]
    return [(z, w, d, 0.0, cy(z)) for z, w, d in prof], cy


@asset("toon.torso", organic=True)
def torso(p, q):
    """Soft-box torso + top along +Z from the spine joint.
    top: tshirt | polo | shirt | hoodie | jersey | lab_coat. graphic: none | band | emblem | pocket | stripes."""
    L, hw, cd, f = p["L"], p["w"], p["chest_d"], p.get("fit", 1.0)
    hd = cd / 2
    n = p.get("n", 4.4)
    top, graphic = p.get("top", "tshirt"), p.get("graphic", "none")
    b = Builder("toon_torso")
    cloth = b.slot("cloth", "toon_cloth", "#f97316")
    trim = b.slot("trim", "toon_cloth", "#f97316")
    gfx = b.slot("graphic", "toon_cloth", "#f5f5f4")
    btn = b.slot("buttons", "toon_plastic", "#efe9dc")
    rings, cy = _torso_rings(p)
    sloft(b, rings, n=n, count=28, slot=cloth)

    def front(z):
        return -hd * f * (1 + 0.1 * p.get("bust", 0.0) * (0.45 < z / L < 0.9)) + cy(z)
    nz = L * 1.035
    # collar ring that hides the neck where the head block sits on the torso
    sloft(b, [(nz - 0.02, hw * 0.4, hd * 0.62, 0, cy(nz)), (nz + 0.018, hw * 0.36, hd * 0.56, 0, cy(nz))],
          n=3.0, count=24, slot=trim, cap_start=False, cap_end=True)
    if top in ("polo", "shirt", "lab_coat"):
        for sx in (-1, 1):
            rbox(b, (hw * 0.2, 0.014, 0.035), loc=(sx * hw * 0.2, -hd * 0.62 + cy(nz), nz), rot=(-30, 0, sx * 22),
                 n=3.0, slot=trim, segs=12, rings=6)
        n_btn = 2 if top == "polo" else 4
        plz = L * (0.7 if top == "polo" else 0.0)
        zt = L * 0.98
        rbox(b, (0.024, 0.006, (zt - plz) / 2), loc=(0, front((zt + plz) / 2) - 0.003, (zt + plz) / 2), n=4,
             slot=trim, segs=10, rings=6)
        for i in range(n_btn):
            z = zt - 0.05 - i * (zt - plz - 0.08) / max(n_btn - 1, 1)
            b.sphere(0.009, loc=(0, front(z) - 0.009, z), scale=(1, 0.5, 1), slot=btn, segs=8, rings=6)
    elif top == "hoodie":
        rbox(b, (hw * 0.82, hd * 0.55, 0.11), loc=(0, hd * 0.85 + cy(nz), nz - 0.04), rot=(-15, 0, 0), n=3.0, slot=cloth,
             segs=16, rings=10)
        rbox(b, (hw * 0.62 * f, 0.012, L * 0.14), loc=(0, front(L * 0.2) - 0.006, L * 0.2), n=4, slot=trim,
             segs=12, rings=8)
        for sx in (-1, 1):
            b.tube([Vector((sx * 0.045, front(nz - 0.03) - 0.008, nz - 0.03)),
                    Vector((sx * 0.05, front(L * 0.7) - 0.01, L * 0.7))], 0.007, slot=btn, n=6)
    elif top == "jersey":
        for sx in (-1, 1):
            b.tube([Vector((sx * hw * 0.32, front(nz - 0.01) - 0.004, nz - 0.01)), Vector((0, front(L * 0.82) - 0.005, L * 0.82))],
                   0.014, slot=trim, n=6)
    # graphics: the faculty / department language (front decals standing 3-4 mm proud)
    if graphic == "band":
        za, zb = L * 0.52, L * 0.68
        sloft(b, [(za, hw * f + 0.004, hd * f * 1.04 + 0.004, 0, cy(za)),
                  (zb, hw * f + 0.004, hd * f * 1.1 + 0.004, 0, cy(zb))], n=n, count=28, slot=gfx,
              cap_start=False, cap_end=False)
    elif graphic == "emblem":
        z = L * 0.62
        rbox(b, (hw * 0.42, 0.008, hw * 0.42), loc=(0, front(z) - 0.002, z), n=2.0, slot=gfx, segs=20, rings=10)
        rbox(b, (hw * 0.22, 0.006, hw * 0.07), loc=(0, front(z) - 0.008, z + hw * 0.08), n=4, slot=trim, segs=10, rings=6)
        rbox(b, (hw * 0.07, 0.006, hw * 0.2), loc=(0, front(z) - 0.008, z - hw * 0.06), n=4, slot=trim, segs=10, rings=6)
    elif graphic == "pocket":
        z = L * 0.68
        rbox(b, (hw * 0.24, 0.007, hw * 0.26), loc=(hw * 0.45, front(z) - 0.001, z), n=4, slot=gfx, segs=12, rings=8)
    elif graphic == "stripes":
        for z in (L * 0.48, L * 0.62):
            sloft(b, [(z - 0.02, hw * f + 0.004, hd * f + 0.004, 0, cy(z)),
                      (z + 0.02, hw * f + 0.004, hd * f + 0.004, 0, cy(z))], n=n, count=28,
                  slot=gfx, cap_start=False, cap_end=False)
    return b


@asset("toon.hips", organic=True)
def hips(p, q):
    """Pelvis block + waistband, along -Z from the pelvis joint (same width as the torso)."""
    w, d, n = p["w"] / 2, p["d"] / 2, p.get("n", 4.4)
    b = Builder("toon_hips")
    cloth = b.slot("cloth", "toon_denim", "#1e3a5f")
    belt = b.slot("belt", "toon_cloth", "#1c1917")
    sloft(b, [(0.1, w * 0.97, d * 0.97, 0, 0), (0.0, w, d, 0, 0), (-0.1, w, d, 0, 0), (-0.16, w * 0.9, d * 0.92, 0, 0)],
          n=n, count=24, slot=cloth)
    if p.get("bottom") in ("jeans", "trousers", "shorts"):
        sloft(b, [(0.085, w + 0.005, d + 0.005, 0, 0), (0.045, w + 0.006, d + 0.006, 0, 0)],
              n=n, count=24, slot=belt, cap_start=False, cap_end=False)
    return b


@asset("toon.skirt", organic=True)
def skirt(p, q):
    w, d, L = p["w"] / 2, p["d"] / 2, p["length"]
    seated = p.get("seated", False)
    b = Builder("toon_skirt")
    cloth = b.slot("cloth", "toon_cloth", "#7c2d12")
    rings = []
    for i in range(5):
        u = i / 4
        rings.append((0.06 - u * L * (0.55 if seated else 1.0), w * (1.02 + 0.35 * u), d * (1.02 + (1.4 if seated else 0.35) * u),
                      0, -d * 1.2 * u if seated else 0.0))
    sloft(b, rings, n=3.0, count=20, slot=cloth, cap_end=False)
    return b


@asset("toon.hand", organic=True)
def hand(p, q):
    """Mitten-block hand from the wrist along -Z, as wide as the arm; palm faces -Y; thumb toward
    +X*side. A finger block + a separate index finger (pointing) + thumb.
    pose: relaxed | flat | grip | point."""
    L, W, side = p["length"], p["width"], p.get("side", 1)
    n = p.get("n", 3.6)
    pose = p.get("pose", "relaxed")
    T = W * 0.78
    b = Builder("toon_hand")
    skin = b.slot("skin", "toon_skin", "#7a4b2e")
    P, F = L * 0.55, L * 0.5
    rbox(b, (W * 0.5, T / 2, P / 2), loc=(0, 0, -P / 2 + 0.01), n=n, slot=skin, segs=14, rings=8)
    curl = {"relaxed": 22.0, "flat": 3.0, "grip": 80.0, "point": 80.0}.get(pose, 22.0)
    icurl = 4.0 if pose == "point" else curl
    zb = -P + 0.012
    m = Matrix.Translation(Vector((-side * W * 0.13, 0, zb))) @ Matrix.Rotation(math.radians(curl), 4, "X")
    rbox(b, (W * 0.36, T * 0.46, F / 2), loc=(0, 0, -F / 2 + 0.01), n=n, slot=skin, segs=12, rings=8, matrix=m)
    m = Matrix.Translation(Vector((side * W * 0.36, 0, zb))) @ Matrix.Rotation(math.radians(icurl), 4, "X")
    rbox(b, (W * 0.13, T * 0.44, F * 0.52), loc=(0, 0, -F * 0.5 + 0.01), n=n, slot=skin, segs=10, rings=8, matrix=m)
    m = Matrix.Translation(Vector((side * W * 0.47, -T * 0.2, -P * 0.3))) @ \
        Matrix.Rotation(math.radians(-side * 28), 4, "Y") @ Matrix.Rotation(math.radians(22), 4, "X")
    rbox(b, (W * 0.14, T * 0.38, L * 0.2), loc=(0, 0, -L * 0.15), n=n, slot=skin, segs=10, rings=8, matrix=m)
    return b


@asset("toon.shoe", organic=True)
def shoe(p, q):
    """Chunky footwear under the ankle joint; toe toward -Y, sole bottom at z = -ankle_h.
    kind: sneaker | slides | sandal | loafer. `sock` shows a sock (slides + socks)."""
    L, ah, kind = p["length"], p["ankle_h"], p.get("kind", "sneaker")
    w = p.get("width", L * 0.44)
    b = Builder("toon_shoe")
    upper = b.slot("upper", "toon_cloth", "#f5f5f4")
    sole = b.slot("sole", "toon_rubber", "#e7e5e4")
    acc = b.slot("accent", "toon_cloth", "#1d4ed8")
    foot = b.slot("foot", "toon_skin", "#7a4b2e")
    yc = -L * 0.24
    zb = -ah
    if kind in ("sneaker", "loafer"):
        st = 0.026 if kind == "sneaker" else 0.014
        rbox(b, (w / 2, L / 2, st / 2), loc=(0, yc, zb + st / 2), n=3.6, slot=sole, segs=16, rings=8)
        hu = ah + 0.035 if kind == "sneaker" else ah + 0.02

        def taper_toe(v):   # lower and narrower toward the toe
            t = TM.smooth((-v.y + 0.2) / 1.2)
            return Vector((v.x * (1 - 0.12 * t), v.y, v.z - 0.45 * t * max(v.z, 0.0)))
        rbox(b, (w / 2 * 0.95, L / 2 * 0.97, hu / 2), loc=(0, yc + 0.004, zb + st + hu / 2 - 0.004), n=3.2,
             slot=upper, segs=16, rings=10, deform=taper_toe)
        if kind == "sneaker":
            rbox(b, (w * 0.2, L * 0.17, 0.006), loc=(0, yc - L * 0.05, zb + st + hu * 0.8), rot=(-12, 0, 0), n=3,
                 slot=acc, segs=10, rings=6)
            for sx in (-1, 1):
                rbox(b, (0.004, L * 0.18, 0.012), loc=(sx * w * 0.48, yc + L * 0.05, zb + st + hu * 0.35), n=3,
                     slot=acc, segs=8, rings=6)
        return b
    # open footwear: sole + foot (or sock) + straps
    st = 0.016
    rbox(b, (w / 2, L / 2, st / 2), loc=(0, yc, zb + st / 2), n=3.6, slot=sole, segs=16, rings=8)
    fs = acc if p.get("sock") else foot
    rbox(b, (w / 2 * 0.86, L / 2 * 0.9, 0.032), loc=(0, yc + 0.006, zb + st + 0.028), n=3.0, slot=fs, segs=14, rings=8)
    if p.get("sock"):
        sloft(b, [(zb + st + 0.04, w * 0.3, w * 0.32, 0, 0.0), (0.03, w * 0.3, w * 0.32, 0, 0.0)], n=2.6, count=14,
              slot=acc, cap_start=False, cap_end=True)
    if kind == "slides":
        rbox(b, (w / 2 * 1.03, L * 0.17, 0.036), loc=(0, yc - L * 0.06, zb + st + 0.034), n=3.4, slot=upper,
             segs=14, rings=8)
    else:  # sandal
        for y, hh in ((yc - L * 0.2, 0.03), (yc + L * 0.12, 0.034)):
            rbox(b, (w / 2 * 1.03, 0.016, hh), loc=(0, y, zb + st + hh * 0.9), n=3.4, slot=upper, segs=12, rings=6)
    return b


# ---------------------------------------------------------------- accessories


@asset("toon.backpack", organic=True)
def backpack(p, q):
    """Backpack on the spine frame. wear: both | left | right (one strap = attitude)."""
    L, sh, cd = p["L"], p["shoulder"], p["chest_d"]
    w, h, d = p["w"], p["h"], p["d"]
    wear, front = p.get("wear", "both"), p.get("front", cd * 0.56)
    back = p.get("back", cd * 0.52)
    b = Builder("toon_backpack")
    main = b.slot("main", "toon_cloth", "#0ea5e9")
    acc = b.slot("accent", "toon_cloth", "#f59e0b")
    strap = b.slot("strap", "toon_cloth", "#1f2937")
    one = wear in ("left", "right")
    sx = 1 if wear == "left" else -1
    cx = sx * sh * 0.3 if one else 0.0
    zc = L * (0.56 if not one else 0.5)
    yc = back + d / 2 - 0.01
    tilt = (0, -sx * 9, sx * 10) if one else (0, 0, 0)
    M = _mat((cx, yc, zc), tilt)
    rbox(b, (w / 2, d / 2, h / 2), n=3.2, slot=main, segs=18, rings=12, matrix=M)
    rbox(b, (w * 0.36, d * 0.22, h * 0.22), loc=(0, d / 2, -h * 0.18), n=3.0, slot=acc, segs=14, rings=8, matrix=M)
    rbox(b, (w * 0.44, d * 0.5, 0.012), loc=(0, 0.004, h * 0.08), n=3.0, slot=strap, segs=12, rings=6, matrix=M)
    b.tube([M @ Vector((-0.04, 0, h / 2)), M @ Vector((0, 0, h / 2 + 0.035)), M @ Vector((0.04, 0, h / 2))], 0.008,
           slot=strap, n=6)
    sides = [sx] if one else [-1, 1]
    for s in sides:
        top = M @ Vector((s * w * 0.3, -d * 0.45, h * 0.42))
        bot = M @ Vector((s * w * 0.42, -d * 0.45, -h * 0.42))
        path = [top, Vector((s * sh * 0.55, back * 0.2, L * 1.05)), Vector((s * sh * 0.58, -front - 0.03, L * 0.86)),
                Vector((s * sh * 0.62, -front - 0.03, L * 0.55)), Vector((s * sh * 0.86, -front * 0.4, L * 0.36)),
                Vector((s * sh * 0.95, back * 0.5, L * 0.3)), bot]
        path = [path[0]] + [pt + Vector((0, -0.012 if pt.y < 0 else 0.0, 0)) for pt in path[1:-1]] + [path[-1]]
        b.tube(path, 0.026, slot=strap, n=6)
    return b


@asset("toon.glasses", organic=False)
def glasses(p, q):
    """Chunky frames in the head-mesh frame, in front of the eyes."""
    hp, er = p["head"], p["eye_r"]
    b = Builder("toon_glasses")
    fr = b.slot("frame", "toon_plastic", "#111827")
    t = max(0.006, er * 0.16)
    hw_, hh = er * 1.35, er * 1.12
    round_ = p.get("frame", "square") == "round"
    for e in p["eyes"]:
        ex, ey, ez = e
        y = ey - er - 0.012
        ring = TM.se_ring(hw_, hh, 2.0 if round_ else 4.0, 24)
        pts = [Vector((ex + x, y, ez + z)) for x, z in ring] + [Vector((ex + ring[0][0], y, ez + ring[0][1]))]
        b.tube(pts, t, slot=fr, n=6, caps=False)
        side = 1 if ex > 0 else -1
        x0 = ex + side * hw_
        xs = side * hp["rx"] * 1.02
        b.tube([Vector((x0, y, ez)), Vector((xs, y + 0.03, ez)), Vector((xs, 0.0, ez - 0.01))], t * 0.8, slot=fr, n=6)
    (lx, ly, lz), (rx_, _, _) = p["eyes"][0], p["eyes"][1]
    y = ly - er - 0.012
    b.tube([Vector((lx - hw_ * (1 if lx > 0 else -1), y, lz + hh * 0.2)),
            Vector((0, y - 0.006, lz + hh * 0.3)),
            Vector((rx_ + hw_ * (1 if lx > 0 else -1), y, lz + hh * 0.2))], t * 0.9, slot=fr, n=6)
    return b


@asset("toon.lanyard", organic=True)
def lanyard(p, q):
    """Student ID lanyard on the spine frame (cord around the neck + card on the chest)."""
    L, cd, front = p["L"], p["chest_d"], p.get("front", p["chest_d"] * 0.56)
    b = Builder("toon_lanyard")
    cord = b.slot("cord", "toon_cloth", "#1d4ed8")
    card = b.slot("card", "toon_plastic", "#f8fafc")
    acc = b.slot("accent", "toon_cloth", "#1d4ed8")
    for s in (-1, 1):
        b.tube([Vector((s * 0.07, cd * 0.15, L * 1.05)), Vector((s * 0.08, -cd * 0.3, L * 1.02)),
                Vector((s * 0.05, -front - 0.01, L * 0.8)), Vector((0, -front - 0.012, L * 0.66))], 0.007, slot=cord, n=6)
    rbox(b, (0.045, 0.005, 0.06), loc=(0, -front - 0.016, L * 0.6), n=3.6, slot=card, segs=12, rings=6)
    rbox(b, (0.045, 0.004, 0.014), loc=(0, -front - 0.02, L * 0.645), n=3.6, slot=acc, segs=10, rings=6)
    return b


@asset("toon.headphones", organic=True)
def headphones(p, q):
    """Headphones resting around the neck (spine frame)."""
    L, cd = p["L"], p["chest_d"]
    b = Builder("toon_headphones")
    m = b.slot("main", "toon_plastic", "#111827")
    acc = b.slot("accent", "toon_plastic", "#ef4444")
    z = L * 1.02
    pts = [Vector((0.11 * math.cos(a), cd * 0.05 + 0.09 * math.sin(a), z + 0.01 * math.sin(a)))
           for a in [math.radians(d) for d in range(-10, 191, 20)]]
    b.tube(pts, 0.01, slot=m, n=6)
    for s in (-1, 1):
        rbox(b, (0.025, 0.04, 0.045), loc=(s * 0.115, -cd * 0.12, z - 0.02), rot=(0, 0, s * 20), n=2.6, slot=acc,
             segs=12, rings=8)
    return b
