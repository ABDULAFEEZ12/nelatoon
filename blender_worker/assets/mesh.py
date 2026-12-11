"""Procedural modelling toolkit (runs inside Blender).

`Builder` accumulates geometry in one bmesh with named material slots, so an asset
like a bookshelf becomes ONE mesh object (fast to render, cheap to instance).
Primitives: beveled boxes, bent boxes, lofts (profile rings along an axis),
tubes along a path, deformed spheres, grids. All sizes in metres.
"""
from __future__ import annotations

import math

import bmesh
from mathutils import Matrix, Vector


class Builder:
    def __init__(self, name: str):
        self.name = name
        self.bm = bmesh.new()
        self.slots: list[str] = []
        self.slot_defaults: dict[str, tuple] = {}
        self.shape_keys: dict[str, dict[int, Vector]] = {}   # name -> {vert index: offset}

    # -------------------------------------------------------- slots
    def slot(self, name: str, preset: str = "plastic", color: str = "#a3a3a3") -> int:
        if name not in self.slots:
            self.slots.append(name)
            self.slot_defaults[name] = (preset, color)
        return self.slots.index(name)

    def _tag_new(self, n0: int, slot: int, smooth: bool):
        self.bm.faces.ensure_lookup_table()
        for f in self.bm.faces[n0:]:
            f.material_index = slot
            f.smooth = smooth

    # -------------------------------------------------------- primitives
    def box(self, size, loc=(0, 0, 0), rot=(0, 0, 0), slot: int = 0, bevel: float = 0.0, segments: int = 1,
            smooth: bool = False):
        bm = self.bm
        bm.faces.ensure_lookup_table()
        n0 = len(bm.faces)
        m = Matrix.LocRotScale(Vector(loc), _euler(rot), Vector(size))
        res = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
        if bevel > 0:
            verts = res["verts"]
            edges = list({e for v in verts for e in v.link_edges})
            bmesh.ops.bevel(bm, geom=edges, offset=bevel, offset_type="OFFSET", segments=max(1, segments),
                            profile=0.5, affect="EDGES", clamp_overlap=True)
        self._tag_new(n0, slot, smooth or (bevel > 0 and segments > 1))

    def bent_box(self, w, h, t, bend, loc=(0, 0, 0), rot=(0, 0, 0), slot: int = 0, segs: int = 8):
        """A slab w x t x h whose middle bows by `bend` along +Y (curved chair slats, covers)."""
        bm = self.bm
        bm.faces.ensure_lookup_table()
        n0 = len(bm.faces)
        m = Matrix.LocRotScale(Vector(loc), _euler(rot), Vector((1, 1, 1)))
        rows = []
        for i in range(segs + 1):
            u = i / segs - 0.5
            x = u * w
            dy = bend * (1 - (2 * u) ** 2)
            ring = [Vector((x, dy - t / 2, -h / 2)), Vector((x, dy + t / 2, -h / 2)),
                    Vector((x, dy + t / 2, h / 2)), Vector((x, dy - t / 2, h / 2))]
            rows.append([bm.verts.new(m @ p) for p in ring])
        for a, b in zip(rows, rows[1:]):
            for k in range(4):
                bm.faces.new((a[k], a[(k + 1) % 4], b[(k + 1) % 4], b[k]))
        bm.faces.new(list(reversed(rows[0])))
        bm.faces.new(rows[-1])
        self._tag_new(n0, slot, False)

    def loft(self, rings, slot: int = 0, n: int = 16, cap_start=True, cap_end=True, smooth=True,
             matrix: Matrix | None = None, axis: str = "Z"):
        """rings: [(t, rx, ry, cx, cy)] where t is the position along `axis` and (cx, cy) the ring
        centre offset in the other two axes. Returns the list of vertex rings (for shape keys)."""
        bm = self.bm
        bm.faces.ensure_lookup_table()
        n0 = len(bm.faces)
        m = matrix or Matrix.Identity(4)
        vrings = []
        for (t, rx, ry, cx, cy) in rings:
            ring = []
            for i in range(n):
                a = 2 * math.pi * i / n
                p = _axis_point(axis, t, cx + rx * math.cos(a), cy + ry * math.sin(a))
                ring.append(bm.verts.new(m @ p))
            vrings.append(ring)
        for a, b in zip(vrings, vrings[1:]):
            for i in range(n):
                bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
        if cap_start:
            c = bm.verts.new(m @ _axis_point(axis, rings[0][0], rings[0][3], rings[0][4]))
            for i in range(n):
                bm.faces.new((vrings[0][(i + 1) % n], vrings[0][i], c))
        if cap_end:
            c = bm.verts.new(m @ _axis_point(axis, rings[-1][0], rings[-1][3], rings[-1][4]))
            for i in range(n):
                bm.faces.new((vrings[-1][i], vrings[-1][(i + 1) % n], c))
        self._tag_new(n0, slot, smooth)
        return vrings

    def tube(self, path, radii, slot: int = 0, n: int = 10, caps=True, smooth=True):
        """Circular tube along a polyline of Vectors; radii per point (or one float)."""
        bm = self.bm
        bm.faces.ensure_lookup_table()
        n0 = len(bm.faces)
        pts = [Vector(p) for p in path]
        if not isinstance(radii, (list, tuple)):
            radii = [radii] * len(pts)
        rings = []
        prev_nrm = None
        for i, p in enumerate(pts):
            t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
            ref = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
            nrm = (prev_nrm if prev_nrm is not None else ref).cross(t)
            if nrm.length < 1e-6:
                nrm = ref.cross(t)
            nrm = t.cross(nrm).normalized() if prev_nrm is not None else nrm.normalized()
            if prev_nrm is not None:  # parallel transport: keep the frame from twisting
                nrm = (prev_nrm - t * prev_nrm.dot(t)).normalized()
            prev_nrm = nrm
            bin_ = t.cross(nrm)
            r = radii[i]
            rings.append([bm.verts.new(p + (nrm * math.cos(2 * math.pi * k / n) + bin_ * math.sin(2 * math.pi * k / n)) * r)
                          for k in range(n)])
        for a, b in zip(rings, rings[1:]):
            for k in range(n):
                bm.faces.new((a[k], a[(k + 1) % n], b[(k + 1) % n], b[k]))
        if caps:
            bm.faces.new(list(reversed(rings[0])))
            bm.faces.new(rings[-1])
        self._tag_new(n0, slot, smooth)

    def sphere(self, radius, loc=(0, 0, 0), scale=(1, 1, 1), slot: int = 0, segs=24, rings=14, deform=None,
               smooth=True, matrix: Matrix | None = None):
        """UV sphere; `deform(v: Vector) -> Vector` reshapes unit-sphere points before scaling."""
        bm = self.bm
        bm.faces.ensure_lookup_table()
        n0 = len(bm.faces)
        res = bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0)
        m = matrix or Matrix.Identity(4)
        for v in res["verts"]:
            p = Vector(v.co)
            if deform:
                p = deform(p)
            p = Vector((p.x * scale[0] * radius, p.y * scale[1] * radius, p.z * scale[2] * radius)) + Vector(loc)
            v.co = m @ p
        self._tag_new(n0, slot, smooth)
        return res["verts"]

    def grid(self, w, d, nx, ny, height_fn=None, loc=(0, 0, 0), slot: int = 0, smooth=True, thickness=0.0):
        """A (optionally thick) sheet in XY; height_fn(u, v) with u, v in [-0.5, 0.5]."""
        bm = self.bm
        bm.faces.ensure_lookup_table()
        n0 = len(bm.faces)
        top, bot = [], []
        for j in range(ny + 1):
            rt, rb = [], []
            for i in range(nx + 1):
                u, v = i / nx - 0.5, j / ny - 0.5
                z = height_fn(u, v) if height_fn else 0.0
                rt.append(bm.verts.new(Vector((u * w + loc[0], v * d + loc[1], z + loc[2]))))
                if thickness:
                    rb.append(bm.verts.new(Vector((u * w + loc[0], v * d + loc[1], z + loc[2] - thickness))))
            top.append(rt)
            bot.append(rb)
        verts_top = top
        for j in range(ny):
            for i in range(nx):
                bm.faces.new((top[j][i], top[j][i + 1], top[j + 1][i + 1], top[j + 1][i]))
                if thickness:
                    bm.faces.new((bot[j][i], bot[j + 1][i], bot[j + 1][i + 1], bot[j][i + 1]))
        if thickness:
            edges = [(top[0][i], top[0][i + 1], bot[0][i + 1], bot[0][i]) for i in range(nx)]
            edges += [(top[ny][i + 1], top[ny][i], bot[ny][i], bot[ny][i + 1]) for i in range(nx)]
            edges += [(top[j + 1][0], top[j][0], bot[j][0], bot[j + 1][0]) for j in range(ny)]
            edges += [(top[j][nx], top[j + 1][nx], bot[j + 1][nx], bot[j][nx]) for j in range(ny)]
            for q in edges:
                bm.faces.new(q)
        self._tag_new(n0, slot, smooth)
        return verts_top

    # -------------------------------------------------------- shape keys
    def add_shape_key(self, name: str, offsets: dict):
        """offsets: {BMVert: Vector offset}; resolved to indices at finish()."""
        self.shape_keys[name] = offsets

    # -------------------------------------------------------- finish
    def finish(self, smooth_angle_deg: float | None = None):
        import bpy
        bm = self.bm
        bm.verts.index_update()
        keyed = {name: {v.index: off for v, off in offs.items()} for name, offs in self.shape_keys.items()}
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        me = bpy.data.meshes.new(self.name)
        bm.to_mesh(me)
        bm.free()
        if smooth_angle_deg is not None and hasattr(me, "set_sharp_from_angle"):
            me.set_sharp_from_angle(angle=math.radians(smooth_angle_deg))
        for _ in self.slots:
            me.materials.append(None)
        if keyed:
            ob = bpy.data.objects.new("_tmp_shape", me)
            ob.shape_key_add(name="Basis", from_mix=False)
            for name, offs in keyed.items():
                kb = ob.shape_key_add(name=name, from_mix=False)
                for idx, off in offs.items():
                    kb.data[idx].co = me.vertices[idx].co + off
            bpy.data.objects.remove(ob)
        return me


def _euler(rot):
    from mathutils import Euler
    return Euler([math.radians(a) for a in rot], "XYZ")


def _axis_point(axis, t, a, b):
    if axis == "Z":
        return Vector((a, b, t))
    if axis == "Y":
        return Vector((a, t, b))
    return Vector((t, a, b))


def smoothstep(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t
