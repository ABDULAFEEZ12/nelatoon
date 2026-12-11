"""Tiny vector / rotation helpers (pure Python, no numpy) shared by layout, humans and camera.

Conventions (same as Blender and the SceneGraph):
- metres, Z up, floor at z = 0
- an object's *front* is its local -Y axis
- yaw is rotation about Z in degrees; front(yaw) = (sin yaw, -cos yaw)
- euler rotations are XYZ (X applied first), degrees in the graph, radians here
"""
from __future__ import annotations

import math

Vec = list[float]
Mat = list[list[float]]


def add(a: Vec, b: Vec) -> Vec:
    return [x + y for x, y in zip(a, b)]


def sub(a: Vec, b: Vec) -> Vec:
    return [x - y for x, y in zip(a, b)]


def mul(a: Vec, s: float) -> Vec:
    return [x * s for x in a]


def dot(a: Vec, b: Vec) -> float:
    return sum(x * y for x, y in zip(a, b))


def cross(a: Vec, b: Vec) -> Vec:
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def length(a: Vec) -> float:
    return math.sqrt(dot(a, a))


def norm(a: Vec) -> Vec:
    n = length(a) or 1.0
    return [x / n for x in a]


def lerp(a, b, t):
    if isinstance(a, list):
        return [x + (y - x) * t for x, y in zip(a, b)]
    return a + (b - a) * t


def smoothstep(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


# ---- yaw helpers (floor plane) -------------------------------------------

def front(yaw_deg: float) -> Vec:
    r = math.radians(yaw_deg)
    return [math.sin(r), -math.cos(r), 0.0]


def right_of(yaw_deg: float) -> Vec:
    """The object's own right-hand side (for a character: their right hand). Local -X."""
    r = math.radians(yaw_deg)
    return [-math.cos(r), -math.sin(r), 0.0]


def local_to_world(origin: Vec, yaw_deg: float, p: Vec) -> Vec:
    r = math.radians(yaw_deg)
    c, s = math.cos(r), math.sin(r)
    return [origin[0] + p[0] * c - p[1] * s, origin[1] + p[0] * s + p[1] * c, origin[2] + (p[2] if len(p) > 2 else 0.0)]


def yaw_facing(direction: Vec) -> float:
    """Yaw whose front points along `direction` (xy)."""
    return math.degrees(math.atan2(direction[0], -direction[1]))


def snap_yaw(yaw: float) -> float:
    return (round(yaw / 90.0) * 90.0) % 360.0


# ---- 3x3 rotation matrices -------------------------------------------------

def rot_x(a: float) -> Mat:
    c, s = math.cos(a), math.sin(a)
    return [[1, 0, 0], [0, c, -s], [0, s, c]]


def rot_y(a: float) -> Mat:
    c, s = math.cos(a), math.sin(a)
    return [[c, 0, s], [0, 1, 0], [-s, 0, c]]


def rot_z(a: float) -> Mat:
    c, s = math.cos(a), math.sin(a)
    return [[c, -s, 0], [s, c, 0], [0, 0, 1]]


def mat_mul(a: Mat, b: Mat) -> Mat:
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def mat_vec(m: Mat, v: Vec) -> Vec:
    return [sum(m[i][k] * v[k] for k in range(3)) for i in range(3)]


def transpose(m: Mat) -> Mat:
    return [[m[j][i] for j in range(3)] for i in range(3)]


def euler_xyz(deg: Vec) -> Mat:
    """Blender XYZ euler: R = Rz @ Ry @ Rx."""
    x, y, z = (math.radians(v) for v in deg)
    return mat_mul(rot_z(z), mat_mul(rot_y(y), rot_x(x)))


def hanging_euler(d: Vec) -> Vec:
    """Euler (deg, XYZ, z=0) that rotates a bone hanging along -Z to point along unit vector d."""
    d = norm(d)
    a = math.asin(max(-1.0, min(1.0, d[1])))
    b = math.atan2(-d[0], -d[2])
    return [math.degrees(a), math.degrees(b), 0.0]


class Frame:
    """Rigid transform: world = origin + R @ local."""

    def __init__(self, origin: Vec, R: Mat):
        self.origin, self.R = list(origin), R

    def child(self, loc: Vec, rot_deg) -> "Frame":
        """rot_deg: XYZ euler in degrees, or a 3x3 rotation matrix."""
        Rl = rot_deg if (isinstance(rot_deg, list) and len(rot_deg) == 3 and isinstance(rot_deg[0], list))             else euler_xyz(rot_deg)
        return Frame(add(self.origin, mat_vec(self.R, loc)), mat_mul(self.R, Rl))

    def to_world(self, p: Vec) -> Vec:
        return add(self.origin, mat_vec(self.R, p))

    def dir_to_local(self, d: Vec) -> Vec:
        return mat_vec(transpose(self.R), d)

    def to_local(self, p: Vec) -> Vec:
        return mat_vec(transpose(self.R), sub(p, self.origin))


# ---- boxes ------------------------------------------------------------------

def rect_overlap(a: tuple, b: tuple, gap: float = 0.0) -> bool:
    """Axis-aligned rectangles (xmin, ymin, xmax, ymax)."""
    return not (a[2] + gap <= b[0] or b[2] + gap <= a[0] or a[3] + gap <= b[1] or b[3] + gap <= a[1])


def segment_hits_box(p0: Vec, p1: Vec, lo: Vec, hi: Vec) -> bool:
    """Slab test: does segment p0->p1 pass through the AABB [lo, hi]?"""
    t0, t1 = 0.0, 1.0
    for i in range(3):
        d = p1[i] - p0[i]
        if abs(d) < 1e-9:
            if p0[i] < lo[i] or p0[i] > hi[i]:
                return False
            continue
        ta, tb = (lo[i] - p0[i]) / d, (hi[i] - p0[i]) / d
        if ta > tb:
            ta, tb = tb, ta
        t0, t1 = max(t0, ta), min(t1, tb)
        if t0 > t1:
            return False
    return True


def mat_to_euler_xyz(R: Mat) -> Vec:
    """Inverse of euler_xyz (degrees)."""
    y = math.asin(max(-1.0, min(1.0, -R[2][0])))
    x = math.atan2(R[2][1], R[2][2])
    z = math.atan2(R[1][0], R[0][0])
    return [math.degrees(x), math.degrees(y), math.degrees(z)]


def axis_angle_matrix(axis: Vec, angle: float) -> Mat:
    x, y, z = norm(axis)
    c, s = math.cos(angle), math.sin(angle)
    C = 1 - c
    return [[c + x * x * C, x * y * C - z * s, x * z * C + y * s],
            [y * x * C + z * s, c + y * y * C, y * z * C - x * s],
            [z * x * C - y * s, z * y * C + x * s, c + z * z * C]]


def min_arc(a: Vec, b: Vec) -> Mat:
    """Smallest rotation taking direction a to direction b (no twist about the axis)."""
    a, b = norm(a), norm(b)
    d = max(-1.0, min(1.0, dot(a, b)))
    ax = cross(a, b)
    if length(ax) < 1e-9:
        if d > 0:
            return [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
        ax = cross(a, [1.0, 0.0, 0.0]) if abs(a[0]) < 0.9 else cross(a, [0.0, 1.0, 0.0])
    return axis_angle_matrix(ax, math.acos(d))


def mat_to_quat(R: Mat) -> Vec:
    """Rotation matrix -> unit quaternion [w, x, y, z]."""
    tr = R[0][0] + R[1][1] + R[2][2]
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2
        q = [0.25 * s, (R[2][1] - R[1][2]) / s, (R[0][2] - R[2][0]) / s, (R[1][0] - R[0][1]) / s]
    elif R[0][0] > R[1][1] and R[0][0] > R[2][2]:
        s = math.sqrt(1.0 + R[0][0] - R[1][1] - R[2][2]) * 2
        q = [(R[2][1] - R[1][2]) / s, 0.25 * s, (R[0][1] + R[1][0]) / s, (R[0][2] + R[2][0]) / s]
    elif R[1][1] > R[2][2]:
        s = math.sqrt(1.0 + R[1][1] - R[0][0] - R[2][2]) * 2
        q = [(R[0][2] - R[2][0]) / s, (R[0][1] + R[1][0]) / s, 0.25 * s, (R[1][2] + R[2][1]) / s]
    else:
        s = math.sqrt(1.0 + R[2][2] - R[0][0] - R[1][1]) * 2
        q = [(R[1][0] - R[0][1]) / s, (R[0][2] + R[2][0]) / s, (R[1][2] + R[2][1]) / s, 0.25 * s]
    n = math.sqrt(sum(v * v for v in q))
    return [v / n for v in q]


def is_matrix(v) -> bool:
    return isinstance(v, list) and len(v) == 3 and isinstance(v[0], list)
