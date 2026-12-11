"""Layout solver: spatial relations -> coordinates.

Input: the plan's characters/props/relations plus the environment kit.
Output: one `Placement` per entity (position, yaw, what it rests on) and a report.

Rules that make the result spatially consistent by construction:
- Each entity gets exactly ONE primary relation (by priority) that decides where it
  goes; every other relation is verified afterwards and reported.
- Entities are placed in dependency order (a chair after its desk, a book after
  the desk it lies on, a sitter after the chair).
- Floor furniture never overlaps (axis-aligned footprints, yaw snapped to 90 deg),
  except declared pairs (a chair tucked under its desk, a sitter on a chair).
- Wall items occupy 1-D spans along their wall (no window behind a bookshelf).
- Small items occupy slots on a surface and are clamped inside its top.
- Everything stands on the floor, rests on a surface top, or is mounted on a wall:
  there is no other way to get a z coordinate, so nothing floats.
- A corridor in front of the featured character is kept clear for the camera.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

from . import assets
from .assets import DIMS, SMALL_KINDS, Dims
from .environments import Kit, Room
from .geom import dot, front, local_to_world, norm, rect_overlap, right_of, sub
from .plan_schema import ROOM_ANCHORS, ScenePlan

PRIORITY = {"sitting_on": 0, "on_top_of": 1, "attached_to": 2, "against": 3,
            "behind": 4, "in_front_of": 5, "next_to": 6, "on_floor": 7}
PHASE = {"attached_to": 0, "against": 0, "on_floor": 1, "behind": 2, "in_front_of": 2,
         "next_to": 2, "sitting_on": 3, "on_top_of": 4}
WALLS = ("wall_back", "wall_left", "wall_right", "wall_front")
FLOOR_GAP = 0.3          # clearance between floor furniture (walking space)
WALL_CORNER = 0.45       # keep wall items out of corners
CHAIR_TUCK = 0.14        # how far a chair slides under its desk
SEATED_HEAD = 1.35       # rough head-top height of a seated adult (camera obstruction box)


@dataclass
class Entity:
    id: str
    kind: str                  # prop kind, or "character"
    dims: Dims
    color: Optional[str] = None
    featured: bool = False
    pose: str = "standing"
    hint: Optional[list] = None
    height: float = 1.7        # characters
    source: str = "plan"       # plan | kit | fill | auto


@dataclass
class Placement:
    id: str
    kind: str
    pos: list                  # [x, y, z]  (z = base height)
    yaw: float
    dims: Dims
    relation: str = "on_floor"
    target: Optional[str] = None
    wall: Optional[str] = None
    surface_of: Optional[str] = None   # what a small item rests on
    seat: Optional[str] = None         # chair a character sits on
    desk: Optional[str] = None         # desk a chair/sitter belongs to
    pose: str = "standing"

    @property
    def top_z(self) -> float:
        return self.pos[2] + self.dims.top


def _rect(pos, w, d, yaw) -> tuple:
    if int(round(yaw / 90.0)) % 2:
        w, d = d, w
    return (pos[0] - w / 2, pos[1] - d / 2, pos[0] + w / 2, pos[1] + d / 2)


def _snap(y: float) -> float:
    return (round(y / 90.0) * 90.0) % 360.0


_OFFSETS: list = []


def _spiral():
    if not _OFFSETS:
        step, n = 0.25, 28
        pts = [(i * step, j * step) for i in range(-n, n + 1) for j in range(-n, n + 1)]
        pts.sort(key=lambda p: (p[0] ** 2 + p[1] ** 2, abs(p[1]), p[0]))
        _OFFSETS.extend(pts)
    return _OFFSETS


class Layout:
    def __init__(self, plan: ScenePlan, kit: Kit):
        self.plan, self.kit, self.room = plan, kit, kit.room
        self.ents: dict[str, Entity] = {}
        self.order: list[str] = []
        self.rels: list[tuple[str, str, str]] = []
        self.placed: dict[str, Placement] = {}
        self.floor_rects: dict[str, tuple] = {}
        self.wall_spans: dict[str, list] = {w: [] for w in WALLS}
        self.surface_slots: dict[str, list] = {}
        self.allowed: set[frozenset] = set()
        self.zone: Optional[tuple] = None
        self.report: list[str] = []
        self.warnings: list[str] = []
        self.hero_id: Optional[str] = None
        self._collect()

    # ------------------------------------------------------------ input
    def _add(self, e: Entity):
        if e.id in self.ents:
            self.warnings.append(f"duplicate id '{e.id}' ignored")
            return
        self.ents[e.id] = e
        self.order.append(e.id)

    def _collect(self):
        for k in self.kit.items:
            self._add(Entity(k.id, k.kind, DIMS[k.kind], k.color, hint=k.hint, source="kit"))
            self.rels.append((k.id, k.relation, k.target))
        for p in self.plan.props:
            self._add(Entity(p.id, p.kind, self._scaled(DIMS.get(p.kind, DIMS["cube"]), p.scale), p.color,
                             hint=p.position))
        for c in self.plan.characters:
            h = max(1.2, min(c.height_m, 2.1))
            self._add(Entity(c.id, "character", Dims(0.5, 0.36, h), c.color, featured=c.featured, pose=c.pose, height=h))
        for r in self.plan.relations:
            self.rels.append((r.subject_id, r.relation, r.target_id))
        chars = [self.ents[c.id] for c in self.plan.characters if c.id in self.ents]
        hero = next((e for e in chars if e.featured), None) or next((e for e in chars if e.pose == "sitting"), None) \
            or (chars[0] if chars else None)
        if hero:
            hero.featured = True
            self.hero_id = hero.id

    @staticmethod
    def _scaled(d: Dims, s: float) -> Dims:
        if abs(s - 1.0) < 1e-6:
            return d
        s = max(0.25, min(s, 4.0))
        return Dims(d.w * s, d.d * s, d.h * s, d.top * s, d.mount_z)

    # ------------------------------------------------------------ primary relation
    def _valid(self, sid: str, rel: str, tid: str) -> Optional[str]:
        """Return a reason string if (sid rel tid) can't be a primary placement."""
        e = self.ents[sid]
        if tid not in self.ents and tid not in ROOM_ANCHORS:
            return f"unknown target '{tid}'"
        if tid == sid:
            return "self reference"
        t = self.ents.get(tid)
        if rel == "sitting_on":
            if e.kind != "character" or not t or t.kind != "chair":
                return "sitting_on needs character -> chair"
        elif rel == "on_top_of":
            if e.kind not in SMALL_KINDS or not t or t.kind not in assets.SURFACE_KINDS:
                return "on_top_of needs a small prop on a desk/table/shelf/book"
        elif rel in ("attached_to", "against"):
            if tid not in WALLS:
                return f"{rel} needs a wall"
        elif rel in ("behind", "in_front_of", "next_to"):
            if not t:
                return f"{rel} needs an object target"
            if e.kind in SMALL_KINDS:
                return f"{rel} not supported for small props"
        elif rel == "facing":
            return "facing is orientation only"
        return None

    def _primary(self, sid: str) -> tuple[str, str]:
        e = self.ents[sid]
        cands = []
        for s, rel, t in self.rels:
            if s != sid:
                continue
            if rel == "against" and t in self.ents:   # "against the desk" == next to it
                rel = "next_to"
            why = self._valid(sid, rel, t)
            if why is None:
                cands.append((PRIORITY.get(rel, 99), rel, t))
            elif rel != "facing" and e.source == "plan":
                self.warnings.append(f"relation {sid} {rel} {t} not used for placement: {why}")
        if cands:
            cands.sort(key=lambda c: c[0])
            return cands[0][1], cands[0][2]
        return self._default(e)

    def _default(self, e: Entity) -> tuple[str, str]:
        if e.kind == "character" and e.pose == "sitting":
            taken = {t for s, r, t in self.rels if r == "sitting_on"}
            chair = next((i for i in self.order if self.ents[i].kind == "chair" and i not in taken), None)
            if chair:
                self.rels.append((e.id, "sitting_on", chair))
                self.warnings.append(f"{e.id}: sitting but no chair given; using {chair}")
                return "sitting_on", chair
            cid = f"auto_chair_{e.id}"
            self._add(Entity(cid, "chair", DIMS["chair"], source="auto"))
            self.rels.append((e.id, "sitting_on", cid))
            self.warnings.append(f"{e.id}: sitting but no chair exists; added {cid}")
            return "sitting_on", cid
        if e.kind == "chair":
            used = {t for s, r, t in self.rels if r == "behind" and self.ents.get(s) and self.ents[s].kind == "chair"}
            desk = next((i for i in self.order if self.ents[i].kind in ("desk", "table") and i not in used), None)
            if desk:
                self.rels.append((e.id, "behind", desk))
                return "behind", desk
            return "on_floor", "floor"
        if e.kind in SMALL_KINDS:
            return "on_top_of", "__auto_surface__"
        if e.kind == "window":
            return "attached_to", "wall_left"
        if e.kind == "clock":
            return "attached_to", "wall_back"
        if e.kind == "door":
            return "attached_to", "wall_right"
        if e.kind == "bookshelf":
            return "against", "wall_back"
        return "on_floor", "floor"

    # ------------------------------------------------------------ solve
    def solve(self) -> dict[str, Placement]:
        prim = {i: self._primary(i) for i in list(self.order)}
        for i in self.order:              # auto-added entities (chairs) need a primary too
            if i not in prim:
                prim[i] = self._primary(i)
        pending = list(self.order)
        while pending:
            ready = []
            for i in pending:
                rel, t = prim[i]
                if t in ROOM_ANCHORS or t == "__auto_surface__" or t in self.placed:
                    if t == "__auto_surface__" and any(prim[j][0] != "on_top_of" and j not in self.placed for j in pending):
                        continue  # wait until all furniture exists
                    ready.append(i)
            if not ready:
                i = pending[0]
                t = prim[i][1]
                why = "its target could not be placed" if t in self.ents and t not in pending else "circular relation"
                self.warnings.append(f"{i}: {why} {prim[i]}; placed on the floor instead")
                prim[i] = ("on_floor", "floor")
                continue
            ready.sort(key=lambda i: (PHASE.get(prim[i][0], 9),
                                      0 if (self.ents[i].featured or self._in_hero_group(i)) else 1, self.order.index(i)))
            i = ready[0]
            self._place(self.ents[i], *prim[i])
            pending.remove(i)
        for kind, wall in self.kit.fill_walls:
            self._fill_wall(kind, wall)
        self._validate()
        return self.placed

    def _place(self, e: Entity, rel: str, tid: str):
        if rel == "sitting_on":
            self._place_sitter(e, tid)
        elif rel == "on_top_of":
            self._place_on_surface(e, tid)
        elif rel in ("attached_to", "against"):
            self._place_on_wall(e, tid, rel)
        elif rel in ("behind", "in_front_of", "next_to"):
            self._place_relative(e, rel, tid)
        else:
            self._place_free(e)

    # ---- floor -------------------------------------------------------------
    def _rect_ok(self, eid: str, rect: tuple, gap: float, use_zone: bool, ignore: set = frozenset(),
                 margin: float = 0.03) -> bool:
        r = self.room
        if rect[0] < r.xmin + margin or rect[2] > r.xmax - margin or rect[1] < r.ymin + margin or rect[3] > r.ymax - margin:
            return False
        for oid, o in self.floor_rects.items():
            if oid in ignore or frozenset((eid, oid)) in self.allowed:
                continue
            if rect_overlap(rect, o, gap):
                return False
        if use_zone and self.zone and rect_overlap(rect, self.zone):
            return False
        return True

    def _footprint(self, e: Entity) -> tuple[float, float]:
        return (0.5, 0.4) if e.kind == "character" else (e.dims.w, e.dims.d)

    def _commit_floor(self, e: Entity, pos, yaw, rel, tid, **kw) -> Placement:
        w, d = self._footprint(e)
        p = Placement(e.id, e.kind, [pos[0], pos[1], 0.0], yaw, e.dims, rel, tid, pose=e.pose, **kw)
        self.placed[e.id] = p
        self.floor_rects[e.id] = _rect(pos, w, d, yaw)
        return p

    def _search(self, e: Entity, preferred, yaw, gap=FLOOR_GAP, ignore: set = frozenset()) -> Optional[list]:
        w, d = self._footprint(e)
        in_hero_group = self._in_hero_group(e.id)
        for attempt, (use_zone, g) in enumerate(((not in_hero_group, gap), (not in_hero_group, 0.05), (False, 0.05))):
            for dx, dy in _spiral():
                pos = [preferred[0] + dx, preferred[1] + dy]
                if self._rect_ok(e.id, _rect(pos, w, d, yaw), g, use_zone, ignore):
                    if attempt and e.source == "plan":
                        self.warnings.append(f"{e.id}: crowded, placed with reduced clearance")
                    return pos
        return None

    def _in_hero_group(self, eid: str) -> bool:
        if not self.hero_id:
            return False
        hp = self.placed.get(self.hero_id)
        group = {self.hero_id}
        for s, r, t in self.rels:
            if s == self.hero_id and r == "sitting_on":
                group.add(t)
        for s, r, t in self.rels:
            if s in group and r == "behind":
                group.add(t)
        return eid in group or (hp is not None and eid in (hp.seat, hp.desk))

    def _stage_slots(self) -> list:
        sx, sy = self.kit.stage
        return [[sx + dx, sy + dy] for dx, dy in
                [(0, 0), (-1.5, 2.6), (1.5, 2.6), (-2.9, 0.3), (2.9, 0.3), (-4.1, 2.6), (4.1, 2.6),
                 (0, 4.4), (-2.9, 4.4), (2.9, 4.4), (-4.3, 0.3), (4.3, 0.3)]]

    def _place_free(self, e: Entity):
        hero_desk = self._hero_desk_id()
        if e.kind in ("desk", "table"):
            yaw = 180.0  # sitters face the room front (-Y), where cameras usually are
            if e.id == hero_desk:
                pref = e.hint if (e.hint and e.source == "kit") else list(self.kit.stage)
            elif e.hint:
                pref = e.hint
            else:
                used = sum(1 for p in self.placed.values() if p.kind in ("desk", "table"))
                slots = self._stage_slots()
                pref = slots[min(used + (0 if hero_desk in self.placed or hero_desk is None else 1), len(slots) - 1)]
        elif e.kind == "character":
            yaw = 0.0
            pref = e.hint or ([self.kit.stage[0], self.kit.stage[1] + 0.5] if e.featured
                              else [self.kit.stage[0] + 2.0, self.kit.stage[1] + 2.0])
        else:
            yaw = 0.0
            pref = e.hint or [self.kit.stage[0], self.kit.stage[1] + 1.5]
        pos = self._search(e, pref, yaw)
        if pos is None:
            self.warnings.append(f"{e.id}: no free floor space; skipped")
            return
        self._commit_floor(e, pos, yaw, "on_floor", "floor")
        if e.id == hero_desk:
            self._set_zone(pos, yaw)

    def _hero_desk_id(self) -> Optional[str]:
        if not self.hero_id:
            return None
        chair = next((t for s, r, t in self.rels if s == self.hero_id and r == "sitting_on"), None)
        if chair:
            return next((t for s, r, t in self.rels if s == chair and r == "behind"
                         and self.ents.get(t) and self.ents[t].kind in ("desk", "table")), None)
        return None

    def _set_zone(self, desk_pos, desk_yaw):
        """Keep a corridor clear on the desk's far side, where the camera looks at the sitter."""
        f = front(desk_yaw + 180.0)   # direction the sitter faces
        cx, cy = desk_pos[0] + f[0] * 2.6, desk_pos[1] + f[1] * 2.6
        hw, hd = (1.3, 2.1) if abs(f[1]) > 0.5 else (2.1, 1.3)
        self.zone = (cx - hw, cy - hd, cx + hw, cy + hd)

    # ---- walls -------------------------------------------------------------
    def _wall_geom(self, wall: str):
        r = self.room
        if wall == "wall_back":
            return 0.0, (r.xmin, r.xmax), lambda u, off: [u, r.ymax - off]
        if wall == "wall_front":
            return 180.0, (r.xmin, r.xmax), lambda u, off: [u, r.ymin + off]
        if wall == "wall_left":
            return 90.0, (r.ymin, r.ymax), lambda u, off: [r.xmin + off, u]
        return 270.0, (r.ymin, r.ymax), lambda u, off: [r.xmax - off, u]

    def _place_on_wall(self, e: Entity, wall: str, rel: str, quiet: bool = False) -> bool:
        if not self.room.indoor:
            if not quiet:
                self.warnings.append(f"{e.id}: no walls outdoors; placed on the floor")
            self._place_free(e)
            return True
        yaw, (lo, hi), at = self._wall_geom(wall)
        lo, hi = lo + WALL_CORNER, hi - WALL_CORNER
        mounted = e.kind in assets.WALL_MOUNTED
        z0 = e.dims.mount_z if mounted else 0.0
        z1 = z0 + e.dims.h
        w = e.dims.w
        off = e.dims.d / 2 + 0.005
        # preferred positions along the wall
        if e.kind == "window":
            n = sum(1 for s, r, t in self.rels if t == wall and self.ents.get(s) and self.ents[s].kind == "window")
            k = sum(1 for p in self.placed.values() if p.wall == wall and p.kind == "window")
            seg = (hi - lo) / max(n, 1)
            prefs = [lo + seg * (k + 0.5)]
        elif e.kind == "door":
            prefs = [hi - w / 2 - 0.3]
        else:
            prefs = [(lo + hi) / 2]
        cands = []
        for p in prefs:
            step = 0.05
            for i in range(int((hi - lo) / step) + 2):
                for s in ((1, -1) if i else (1,)):
                    cands.append(p + s * i * step)
        for u in cands:
            u0, u1 = u - w / 2, u + w / 2
            if u0 < lo or u1 > hi:
                continue
            gap = 0.02 if e.kind == "bookshelf" else 0.25
            if any(not (u1 + gap <= a or b + gap <= u0) and not (z1 <= za or zb <= z0)
                   for a, b, za, zb, _ in self.wall_spans[wall]):
                continue
            pos = at(u, off)
            if not mounted:
                rect = _rect(pos, e.dims.w, e.dims.d, yaw)
                if not self._rect_ok(e.id, rect, 0.15, True, margin=0.0):
                    continue
            self.wall_spans[wall].append((u0, u1, z0, z1, e.id))
            p = Placement(e.id, e.kind, [pos[0], pos[1], z0], yaw, e.dims, rel, wall, wall=wall)
            self.placed[e.id] = p
            if not mounted:
                self.floor_rects[e.id] = _rect(pos, e.dims.w, e.dims.d, yaw)
            return True
        if not quiet:
            self.warnings.append(f"{e.id}: no room left on {wall}; skipped")
        return False

    def _fill_wall(self, kind: str, wall: str):
        for i in range(10):
            e = Entity(f"fill_{kind}_{wall}_{i}", kind, DIMS[kind], source="fill")
            if not self._place_on_wall(e, wall, "against", quiet=True):
                break
            self.ents[e.id] = e
            self.order.append(e.id)

    # ---- relative ------------------------------------------------------------
    def _place_relative(self, e: Entity, rel: str, tid: str):
        t = self.placed.get(tid)
        if t is None:
            self.warnings.append(f"{e.id}: target {tid} was not placed; placed freely")
            return self._place_free(e)
        ft = front(t.yaw)
        tw, td = (0.5, 0.4) if t.kind == "character" else (t.dims.w, t.dims.d)
        ew, ed = self._footprint(e)
        tries: list[tuple[list, float]] = []
        kw = {}
        if rel == "behind":
            if e.kind in ("chair", "character") and t.kind in ("desk", "table"):
                # the sitter side of a desk: the chair faces the desk, partly tucked under it
                n_chairs = sum(1 for p in self.placed.values() if p.kind == "chair" and p.desk == tid)
                lat = right_of(t.yaw)
                shift = 0.0 if n_chairs == 0 else (0.45 if n_chairs % 2 else -0.45) * ((n_chairs + 1) // 2)
                base = [t.pos[0] + ft[0] * (td / 2 + ed / 2 - CHAIR_TUCK) + lat[0] * shift,
                        t.pos[1] + ft[1] * (td / 2 + ed / 2 - CHAIR_TUCK) + lat[1] * shift]
                tries.append((base, _snap(t.yaw + 180.0)))
                self.allowed.add(frozenset((e.id, tid)))
                kw["desk"] = tid
            else:
                tries.append(([t.pos[0] - ft[0] * (td / 2 + ed / 2 + 0.3), t.pos[1] - ft[1] * (td / 2 + ed / 2 + 0.3)], t.yaw))
        elif rel == "in_front_of":
            for extra in (0.6, 0.9, 1.3):
                tries.append(([t.pos[0] + ft[0] * (td / 2 + ed / 2 + extra), t.pos[1] + ft[1] * (td / 2 + ed / 2 + extra)],
                              _snap(t.yaw + 180.0)))
        else:  # next_to
            rt = right_of(t.yaw)
            for extra in (0.4, 0.8):
                for side in (1, -1):
                    tries.append(([t.pos[0] + rt[0] * side * (tw / 2 + ew / 2 + extra),
                                   t.pos[1] + rt[1] * side * (tw / 2 + ew / 2 + extra)], t.yaw))
        for pos, yaw in tries:
            gap = 0.0 if kw.get("desk") else FLOOR_GAP * 0.5
            if self._rect_ok(e.id, _rect(pos, ew, ed, yaw), gap, not self._in_hero_group(e.id)):
                self._commit_floor(e, pos, yaw, rel, tid, **kw)
                return
        pos = self._search(e, tries[0][0], tries[0][1], gap=0.1)
        if pos is None:
            self.warnings.append(f"{e.id}: could not place {rel} {tid}; skipped")
            return
        self.warnings.append(f"{e.id}: {rel} {tid} was blocked; moved to the nearest free spot")
        self._commit_floor(e, pos, tries[0][1], rel, tid, **kw)

    # ---- sitting ---------------------------------------------------------------
    def _place_sitter(self, e: Entity, chair_id: str):
        ch = self.placed.get(chair_id)
        if ch is None:
            self.warnings.append(f"{e.id}: chair {chair_id} missing; standing instead")
            e.pose = "standing"
            return self._place_free(e)
        if any(p.seat == chair_id for p in self.placed.values()):
            self.warnings.append(f"{e.id}: {chair_id} already taken; standing instead")
            e.pose = "standing"
            return self._place_free(e)
        e.pose = "sitting"
        p = Placement(e.id, "character", [ch.pos[0], ch.pos[1], 0.0], ch.yaw, e.dims, "sitting_on", chair_id,
                      seat=chair_id, desk=ch.desk, pose="sitting")
        self.placed[e.id] = p   # sitter shares the chair's footprint: no extra floor rect

    # ---- surfaces --------------------------------------------------------------
    SLOT_PREF = {
        "open_book": ["center_near", "center_far", "left_near", "right_near"],
        "book": ["left_far", "center_near", "right_far", "left_near"],
        # tall items go to the reader's right-far corner: the default 3/4 camera sits on the reader's left
        "laptop": ["center_near", "right_far", "left_far", "center_far"],
        "notebook": ["right_near", "left_near", "right_far", "center_far"],
        "pen": ["right_near", "right_far", "left_near", "center_far"],
        "phone": ["left_near", "left_far", "right_far"],
        "desk_lamp": ["left_far", "right_far", "center_far"],
    }

    def _auto_surface(self, e: Entity) -> Optional[str]:
        hero = self.placed.get(self.hero_id) if self.hero_id else None
        desks = [p for p in self.placed.values() if p.kind in ("desk", "table")]
        if not desks:
            return None
        desks.sort(key=lambda p: (0 if hero and p.id == hero.desk else 1, len(self.surface_slots.get(p.id, []))))
        return desks[0].id

    def _place_on_surface(self, e: Entity, tid: str):
        if tid == "__auto_surface__":
            tid = self._auto_surface(e) or ""
            if not tid:
                self.warnings.append(f"{e.id}: no desk/table to put it on; placed on the floor")
                return self._place_free(e)
            self.rels.append((e.id, "on_top_of", tid))
        t = self.placed.get(tid)
        if t is None:
            self.warnings.append(f"{e.id}: surface {tid} missing; placed on the floor")
            return self._place_free(e)
        slots = self.surface_slots.setdefault(tid, [])
        if t.kind in ("desk", "table"):
            W, D = t.dims.w, t.dims.d
            w, d = e.dims.w, e.dims.d
            near = -D / 2 + (0.16 if e.kind == "open_book" else 0.07) + d / 2   # reading distance
            far = D / 2 - 0.07 - d / 2
            named = {"center_near": (0.0, near), "center_far": (0.0, far),
                     "right_near": (0.37, near), "left_near": (-0.37, near),
                     "right_far": (W / 2 - 0.1 - w / 2, far), "left_far": (-W / 2 + 0.1 + w / 2, far)}
            order = self.SLOT_PREF.get(e.kind, []) + [k for k in named if k not in self.SLOT_PREF.get(e.kind, [])]
            for name in order:
                x, y = named[name]
                x = max(-W / 2 + w / 2 + 0.02, min(W / 2 - w / 2 - 0.02, x))
                y = max(-D / 2 + d / 2 + 0.02, min(D / 2 - d / 2 - 0.02, y))
                r = (x - w / 2, y - d / 2, x + w / 2, y + d / 2)
                if any(rect_overlap(r, o, 0.02) for o, _ in slots):
                    continue
                slots.append((r, e.id))
                # items face the sitter (desk front side): yaw = desk yaw + 180
                yaw = (t.yaw + 180.0 + (15.0 if e.kind == "pen" else 0.0)) % 360.0
                wp = local_to_world([t.pos[0], t.pos[1], 0.0], t.yaw, [x, y, 0.0])
                self.placed[e.id] = Placement(e.id, e.kind, [wp[0], wp[1], t.top_z], yaw, e.dims, "on_top_of", tid,
                                              surface_of=tid)
                return
            self.warnings.append(f"{e.id}: no space left on {tid}; placed on the floor")
            return self._place_free(e)
        # stacking on a small item or a shelf top / seat
        k = len(slots)
        off = [0.02 * k, -0.03 * k, 0.0]
        wp = local_to_world([t.pos[0], t.pos[1], 0.0], t.yaw, off)
        slots.append(((0, 0, 0, 0), e.id))
        yaw = (t.yaw + (20.0 if e.kind == "pen" else 0.0)) % 360.0
        self.placed[e.id] = Placement(e.id, e.kind, [wp[0], wp[1], t.top_z], yaw, e.dims, "on_top_of", tid, surface_of=tid)

    # ------------------------------------------------------------ validation
    def _check(self, s: str, rel: str, t: str) -> Optional[bool]:
        a = self.placed.get(s)
        if a is None:
            return False
        if rel == "sitting_on":
            return a.seat == t
        if rel == "on_top_of":
            return a.surface_of == t
        if rel in ("against", "attached_to"):
            return a.wall == t
        if rel == "on_floor":
            return a.pos[2] == 0.0 and a.surface_of is None and a.seat is None
        b = self.placed.get(t)
        if b is None:
            return False
        v = sub(a.pos, b.pos)[:2] + [0.0]
        dist = math.hypot(v[0], v[1])
        if rel == "behind":
            if a.desk == t or (b.kind in ("desk", "table") and a.kind in ("chair", "character")):
                return dot(v, front(b.yaw)) > 0.05
            return dot(v, front(b.yaw)) < -0.05
        if rel == "in_front_of":
            return dot(v, front(b.yaw)) > 0.05
        if rel == "next_to":
            return dist < max(b.dims.w, b.dims.d) / 2 + 1.6
        if rel == "facing":
            return dot(front(a.yaw), norm([-v[0], -v[1], 0.0])) > 0.5
        return None

    def _validate(self):
        ids = list(self.floor_rects)
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                if frozenset((a, b)) in self.allowed:
                    continue
                if rect_overlap(self.floor_rects[a], self.floor_rects[b], -0.001):
                    self.warnings.append(f"OVERLAP {a} / {b}")
        r = self.room
        for a, rect in self.floor_rects.items():
            if rect[0] < r.xmin - 1e-6 or rect[2] > r.xmax + 1e-6 or rect[1] < r.ymin - 1e-6 or rect[3] > r.ymax + 1e-6:
                self.warnings.append(f"OUTSIDE ROOM {a}")
        for s, rel, t in self.rels:
            if s not in self.ents or self.ents[s].source != "plan":
                continue
            ok = self._check(s, rel, t)
            mark = "ok" if ok else ("??" if ok is None else "VIOLATED")
            self.report.append(f"{s} {rel} {t}: {mark}")
            if ok is False:
                self.warnings.append(f"relation not satisfied: {s} {rel} {t}")

    # ------------------------------------------------------------ queries
    def boxes(self) -> list[tuple[str, list, list]]:
        """3-D obstruction boxes (camera solver)."""
        out = []
        for i, rect in self.floor_rects.items():
            p = self.placed[i]
            h = self.ents[i].height if p.kind == "character" else p.dims.h
            out.append((i, [rect[0], rect[1], 0.0], [rect[2], rect[3], h]))
        for p in self.placed.values():
            if p.kind == "character" and p.pose == "sitting":
                out.append((p.id, [p.pos[0] - 0.25, p.pos[1] - 0.25, 0.45], [p.pos[0] + 0.25, p.pos[1] + 0.25, SEATED_HEAD]))
        return out

    def items_on(self, surface_id: str) -> list[Placement]:
        return [p for p in self.placed.values() if p.surface_of == surface_id]
