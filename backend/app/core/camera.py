"""Camera solver: shot intent -> camera keys that pass physical and framing checks.

For each shot we try a small set of candidate set-ups (azimuth around the subject's
facing direction x distance scale) and keep the first one where, at every key:
  1. the camera is inside the room (margin from walls, floor and ceiling)
  2. the camera is not inside any furniture/character box
  3. the line of sight to the subject's head is not blocked
  4. the subject's key points project inside the frame (portrait-aware FOV)
If nothing passes, the candidate with the fewest problems is used and every
problem is reported in the job log. Movement is eased (smoothstep) and the whole
shot uses one set-up, so there are no jumps inside a shot.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Optional

from . import style
from .environments import Room
from .geom import add, cross, dot, front, lerp, mul, norm, segment_hits_box, smoothstep, sub
from .plan_schema import ShotSpec
from .scene_graph import Camera, CameraKey

FRAMING = style.CAMERA["framing"]          # shot type -> (distance, height|None, lens, f-stop)
WALL_MARGIN = style.CAMERA["wall_margin"]
SENSOR = style.CAMERA["sensor_mm"]
MOVE_ALIASES = {"push_in": "dolly_in", "pull_out": "dolly_out"}


@dataclass
class Subject:
    """What the camera frames, as a function of frame number."""
    id: Optional[str]
    focus: Callable[[int], list]        # look-at point
    points: Callable[[int], list]       # points that must be in frame
    facing: Callable[[int], float]      # yaw the subject faces (camera sits in front)
    head: Callable[[int], list]         # line-of-sight point
    own: set                            # obstruction boxes that belong to the subject
    # Optional framing bounds (top, chin): offsets in metres from head() to the top of head+hair and
    # the chin. None = the original constants (LEGACY_HEAD_TOP / LEGACY_CHIN), so subjects that do
    # not opt in frame exactly as before. Filled by characters/toon/framing.py for toon-1 characters.
    bounds: Optional[tuple] = None


LEGACY_HEAD_TOP, LEGACY_CHIN = 0.14, -0.12


def head_top_offset(subj: Subject) -> float:
    return subj.bounds[0] if subj.bounds else LEGACY_HEAD_TOP


def chin_offset(subj: Subject) -> float:
    return subj.bounds[1] if subj.bounds else LEGACY_CHIN


def project(cam: list, look: list, p: list, lens: float, aspect: float) -> Optional[tuple[float, float]]:
    """Normalised image coords in [-1, 1] (Blender sensor fit AUTO, 36 mm on the long side)."""
    f = norm(sub(look, cam))
    r = norm(cross(f, [0.0, 0.0, 1.0]))
    u = cross(r, f)
    v = sub(p, cam)
    z = dot(v, f)
    if z <= 0.05:
        return None
    x, y = dot(v, r) / z, dot(v, u) / z
    half = SENSOR / 2 / lens
    if aspect >= 1:
        hx, hy = half, half / aspect
    else:
        hx, hy = half * aspect, half
    return x / hx, y / hy


class CameraSolver:
    def __init__(self, room: Room, boxes: list, aspect: float):
        self.room, self.boxes, self.aspect = room, boxes, aspect
        self.report: list[str] = []

    def _problems(self, loc, look, subj: Subject, f: int, lens: float) -> list[str]:
        out = []
        r = self.room
        if r.indoor:
            if not (r.xmin + WALL_MARGIN <= loc[0] <= r.xmax - WALL_MARGIN and
                    r.ymin + WALL_MARGIN <= loc[1] <= r.ymax - WALL_MARGIN):
                out.append("outside room")
            if not (0.3 <= loc[2] <= r.height - 0.3):
                out.append("above ceiling/below floor")
        for bid, lo, hi in self.boxes:
            if all(lo[i] - 0.12 <= loc[i] <= hi[i] + 0.12 for i in range(3)):
                out.append(f"inside {bid}")
                break
        hp = subj.head(f)
        for bid, lo, hi in self.boxes:
            if bid in subj.own:
                continue
            if segment_hits_box(loc, hp, lo, hi):
                out.append(f"view blocked by {bid}")
                break
        for p in subj.points(f):
            q = project(loc, look, p, lens, self.aspect)
            if q is None or abs(q[0]) > 0.9 or abs(q[1]) > 0.9:
                out.append("subject out of frame")
                break
        return out

    def _keys(self, shot: ShotSpec, subj: Subject, f0: int, f1: int, az0: float, dscale: float, lens: float) -> list:
        cam = shot.camera
        move = MOVE_ALIASES.get(cam.movement, cam.movement)
        dist, cam_h, _, _ = FRAMING.get(cam.shot_type, FRAMING["medium"])
        push = style.CAMERA["push_amount"]
        dist *= dscale
        frames = list(range(f0, f1, 6)) + [f1]
        keys = []
        for f in frames:
            k = smoothstep((f - f0) / max(1, f1 - f0))
            target = subj.focus(f)
            d, az = dist, az0
            if move == "dolly_in":
                d = dist * (1.0 - push * k)
            elif move == "dolly_out":
                d = dist * (1.0 - push + push * k)
            elif move == "orbit":
                az = az0 + 40.0 * k
            look = list(target)
            if move in ("pan_left", "pan_right"):
                side = front(subj.facing(f) + 90.0)
                look = add(look, mul(side, (-1.2 if move == "pan_left" else 1.2) * (k - 0.5)))
            elif move in ("tilt_up", "tilt_down"):
                look[2] += (0.5 if move == "tilt_up" else -0.5) * (k - 0.5)
            yaw = subj.facing(f) + az
            fv = front(yaw)
            h = cam_h if cam_h is not None else target[2] + 0.05
            if move == "crane_up":
                h += 0.7 * k
            if cam.shot_type == "establishing":
                h = min(h, self.room.height - 0.6) if self.room.indoor else h
            loc = [target[0] + fv[0] * d, target[1] + fv[1] * d, h]
            if subj.id and cam.shot_type not in ("establishing",):
                look = self._headroom(loc, look, add(subj.head(f), [0, 0, head_top_offset(subj)]), lens)
            if move == "static" and keys:
                loc = keys[0][1]
            if move == "handheld":  # deterministic, gentle drift
                loc = [loc[0] + 0.012 * math.sin(f * 0.21), loc[1] + 0.01 * math.sin(f * 0.17 + 1.0),
                       loc[2] + 0.008 * math.sin(f * 0.27 + 2.0)]
            keys.append((f, loc, look))
        return keys

    def solve(self, shot: ShotSpec, idx: int, f0: int, f1: int, subj: Subject) -> Camera:
        cam = shot.camera
        _, _, lens, fstop = FRAMING.get(cam.shot_type, FRAMING["medium"])
        az0 = style.CAMERA.get("character_azimuth", 18.0) if subj.id else 18.0
        base = az0 if idx % 2 == 0 else -az0
        if cam.shot_type == "establishing":
            base = 28.0 if idx % 2 == 0 else -28.0
        best = None
        for dscale in (1.0, 0.88, 1.12, 0.76, 1.25, 0.64):
            for daz in (0, 8, -8, 16, -16, 26, -26, 36, -36):
                for lens_k in (1.0, 0.85, 0.72):
                    L = lens * lens_k
                    keys = self._keys(shot, subj, f0, f1, base + daz, dscale, L)
                    probs = []
                    for f, loc, look in keys:
                        probs += self._problems(loc, look, subj, f, L)
                    score = len(probs) * 10 + abs(daz) / 10 + abs(1 - dscale) * 3 + (1 - lens_k) * 4
                    if best is None or score < best[0]:
                        best = (score, keys, probs, L, daz, dscale)
                    if not probs:
                        break
                if best and not best[2]:
                    break
            if best and not best[2]:
                break
        score, keys, probs, L, daz, dscale = best
        cid = f"cam_{idx + 1:02d}_{shot.id}"[:60]
        status = "ok" if not probs else "PROBLEMS: " + "; ".join(sorted(set(probs)))
        self.report.append(f"camera {cid}: {cam.shot_type}/{cam.movement} on {subj.id or 'scene'}, "
                           f"azimuth {base + daz:+.0f} deg, distance x{dscale:.2f}, lens {L:.0f}mm f/{fstop} -> {status}")
        self.report += self.composition(cid, keys, subj, L)
        ck = []
        for f, loc, look in keys:
            focus = math.dist(loc, subj.head(f)) if subj.id else math.dist(loc, look)
            ck.append(CameraKey(frame=f, location=[round(v, 4) for v in loc], look_at=[round(v, 4) for v in look],
                                focus_distance=round(focus, 3)))
        return Camera(id=cid, lens_mm=round(L, 2), keys=ck, fstop=fstop if style.CAMERA["dof_preview"] else None)

    def _headroom(self, loc, look, head_top, lens) -> list:
        """Re-aim vertically so the head top sits at style.CAMERA['head_top_y'] in frame."""
        ht = style.CAMERA["head_top_y"]["portrait" if self.aspect < 1 else "landscape"]
        half = SENSOR / 2 / lens if self.aspect < 1 else SENSOR / 2 / lens / self.aspect
        hd_head = math.hypot(head_top[0] - loc[0], head_top[1] - loc[1])
        hd_look = math.hypot(look[0] - loc[0], look[1] - loc[1]) or hd_head
        a_top = math.atan2(head_top[2] - loc[2], hd_head)
        theta = a_top - math.atan(ht * half)
        return [look[0], look[1], loc[2] + math.tan(theta) * hd_look]

    def composition(self, cid: str, keys: list, subj: Subject, lens: float) -> list[str]:
        """Soft composition diagnostics: headroom, subject scale, balance, foreground clutter."""
        if not subj.id:
            return []
        notes = set()
        hr = style.CAMERA["headroom"]
        for f, loc, look in (keys[0], keys[len(keys) // 2], keys[-1]):
            top = project(loc, look, add(subj.head(f), [0, 0, head_top_offset(subj)]), lens, self.aspect)
            chin = project(loc, look, add(subj.head(f), [0, 0, chin_offset(subj)]), lens, self.aspect)
            if top and top[1] > 1 - 2 * hr:
                notes.add("tight headroom")
            if top and top[1] < 0.2:
                notes.add("subject sits low in frame (too much headroom)")
            if top and chin:
                face = (top[1] - chin[1]) / 2
                if face < 0.06:
                    notes.add(f"subject small in frame (face {face * 100:.0f}% of height)")
                if abs(top[0]) > 0.6:
                    notes.add("subject pushed to the frame edge")
            # foreground clutter: furniture boxes between camera and face that are not the subject's own
            hp = subj.head(f)
            mid = [(loc[i] + hp[i]) / 2 for i in range(3)]
            for bid, lo, hi in self.boxes:
                if bid in subj.own:
                    continue
                c = [(lo[i] + hi[i]) / 2 for i in range(3)]
                q = project(loc, look, c, lens, self.aspect)
                if q and abs(q[0]) < 1 and abs(q[1]) < 1 and math.dist(loc, c) < math.dist(loc, hp) * 0.45:
                    notes.add(f"foreground object {bid} close to the lens")
        return [f"composition {cid}: {n}" for n in sorted(notes)]
