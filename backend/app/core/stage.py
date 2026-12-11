"""Stage: room architecture and cinematic light rigs (pure Python -> SceneGraph).

Room: floor, ceiling with beams and light fixtures, four walls with real openings cut
for every window placed by the layout solver, plus greenery outside the windows so a
Nigerian campus is visible through the glass.
Lights (style.LIGHTING rigs): sun through the windows, window bounce, ceiling practicals,
desk-lamp practicals, and a motivated key / fill / rim on the featured character.
"""
from __future__ import annotations

import math
from typing import TYPE_CHECKING

from . import style
from .environments import Kit
from .geom import add, front, hanging_euler, mul, norm, sub
from .scene_graph import Light, World

if TYPE_CHECKING:
    from .compiler import Compiler
    from .layout import Layout

WALL_T = 0.18


def rig_name(plan, kit_preset: str) -> str:
    preset = plan.lighting.preset
    if plan.environment.time_of_day == "night" and preset in ("soft_day", "bright"):
        preset = "night_lamp"
    tmpl = style.LIGHTING["preset_map"].get(preset, "cinematic_neutral")
    env = {"library": "library", "lecture_hall": "lecture", "exam_hall": "lecture", "classroom": "lecture",
           "hostel_room": "hostel"}.get(kit_preset, "cinematic")
    name = tmpl.format(env=env)
    return name if name in style.LIGHTING["rigs"] else ("cinematic_neutral" if "{env}" in tmpl else tmpl)


def build_room(c: "Compiler", kit: Kit, layout: "Layout") -> None:
    r = kit.room
    env = c.plan.environment
    cx, cy = (r.xmin + r.xmax) / 2, (r.ymin + r.ymax) / 2
    floor = env.floor_color or kit.floor
    if not r.indoor:
        c.add(id="env_floor", primitive="plane", location=[0, 0, 0], scale=[80, 80, 1],
              material_id=c.pmat("concrete" if env.preset == "street" else "fabric", floor))
        return
    wall_hex = env.wall_color or kit.wall
    c.asset_obj("env_floor", "arch.floor", {"w": r.width, "d": r.depth, "color": floor},
                {"floor": c.pmat("floor_wood", floor)}, [cx, cy, 0.0])
    c.asset_obj("env_ceiling", "arch.ceiling", {"w": r.width + 2 * WALL_T, "d": r.depth + 2 * WALL_T},
                {"ceiling": c.pmat("plaster", kit.ceiling)}, [cx, cy, r.height])
    # walls: (name, location, yaw, length, function world->u)
    walls = {
        "wall_back": ([cx, r.ymax, 0.0], 0.0, r.width + 2 * WALL_T, lambda p: p[0] - cx),
        "wall_front": ([cx, r.ymin, 0.0], 180.0, r.width + 2 * WALL_T, lambda p: -(p[0] - cx)),
        "wall_left": ([r.xmin, cy, 0.0], 90.0, r.depth, lambda p: p[1] - cy),
        "wall_right": ([r.xmax, cy, 0.0], 270.0, r.depth, lambda p: -(p[1] - cy)),
    }
    for name, (loc, yaw, L, to_u) in walls.items():
        openings = []
        for p in layout.placed.values():
            if p.wall == name and p.kind in ("window", "door"):
                u = to_u(p.pos)
                openings.append([round(u - p.dims.w / 2, 4), round(u + p.dims.w / 2, 4), round(p.pos[2], 4),
                                 round(p.pos[2] + p.dims.h, 4)])
        c.asset_obj(f"env_{name}", "arch.wall", {"length": L, "height": r.height, "thickness": WALL_T,
                                                 "openings": openings},
                    {"plaster": c.pmat("plaster", wall_hex), "trim": c.pmat("painted_wood", "#5b4636")},
                    loc, [0.0, 0.0, yaw])
    # light fixtures on the ceiling grid
    nx, ny = max(1, round(r.width / 4.0)), max(1, round(r.depth / 4.0))
    c.fixtures = []
    for i in range(nx):
        for j in range(ny):
            x = r.xmin + (i + 0.5) * r.width / nx
            y = r.ymin + (j + 0.5) * r.depth / ny
            c.asset_obj(f"env_light_{i}_{j}", "arch.ceiling_light", {"w": 1.2, "d": 0.3},
                        {"frame": c.pmat("metal", "#d9d9d9"), "diffuser": c.pmat("emissive", "#fff6ea")},
                        [x, y, r.height])
            c.fixtures.append([x, y, r.height - 0.1])
    # outside: ground and trees visible through the windows
    if any(p.kind == "window" for p in layout.placed.values()):
        c.add(id="env_outside_ground", primitive="plane", location=[cx, cy, -0.03], scale=[90, 90, 1],
              material_id=c.pmat("fabric", "#5b7d2a"))
        k = 0
        for p in layout.placed.values():
            if p.kind != "window":
                continue
            f = front(p.yaw)          # into the room; outside is -f
            for dx, dist, hgt in ((-2.5, 6.0, 1.0), (1.8, 9.0, 1.25), (5.0, 7.0, 0.9)):
                side = [-f[1], f[0], 0.0]
                base = add(add(p.pos[:2] + [0.0], mul(f, -dist)), mul(side, dx))
                tid = f"env_tree_{k}"
                c.add(id=tid, primitive="empty", location=[base[0], base[1], 0.0], scale=[hgt, hgt, hgt])
                c.add(id=f"{tid}_trunk", primitive="cylinder", location=[0, 0, 1.4], scale=[0.35, 0.35, 2.8],
                      material_id=c.pmat("wood", "#5b3a1e"), parent_id=tid)
                for m, (ox, oy, oz, s) in enumerate(((0, 0, 3.6, 3.2), (0.9, 0.3, 3.0, 2.2), (-0.8, -0.2, 3.2, 2.4))):
                    c.add(id=f"{tid}_crown{m}", primitive="sphere", location=[ox, oy, oz], scale=[s, s, s * 0.85],
                          material_id=c.pmat("fabric", "#2f6b2a" if m else "#3a7d32"), parent_id=tid)
                k += 1
            if k >= 9:
                break


def build_lights(c: "Compiler", kit: Kit, layout: "Layout", world: World) -> str:
    name = rig_name(c.plan, c.plan.environment.preset)
    R = style.LIGHTING["rigs"][name]
    L = style.LIGHTING
    r = kit.room
    lin = c.linear
    world.color = lin(R["sky"])[:3]
    world.strength = R["world"]
    windows = [p for p in layout.placed.values() if p.kind == "window"]
    if not r.indoor:
        c.lights.append(Light(id="sun", type="SUN", location=[0, 0, 10], rotation=[90 - R["sun_elev"], 0, 30],
                              energy=max(R["sun"], 0.05), color=lin(R["sun_color"])[:3]))
        return name
    if R["sun"] > 0 and windows:
        # sun shines in through the wall that has the most windows, slightly raking
        from collections import Counter
        wall = Counter(w.wall for w in windows).most_common(1)[0][0]
        wyaw = next(w.yaw for w in windows if w.wall == wall)
        f = front(wyaw)
        az = math.radians(25.0)
        dx = f[0] * math.cos(az) - f[1] * math.sin(az)
        dy = f[0] * math.sin(az) + f[1] * math.cos(az)
        e = math.radians(R["sun_elev"])
        d = norm([dx * math.cos(e), dy * math.cos(e), -math.sin(e)])
        c.lights.append(Light(id="sun", type="SUN", location=[0, 0, 8], rotation=[round(v, 3) for v in hanging_euler(d)],
                              energy=R["sun"], color=lin(R["sun_color"])[:3], size=math.radians(L["sun_angle_deg"])))
    for i, (x, y, z) in enumerate(getattr(c, "fixtures", [])):
        if R["panel"]:
            c.lights.append(Light(id=f"ceiling_{i}", type="AREA", location=[x, y, z - 0.02], energy=R["panel"],
                                  color=lin(R["panel_color"])[:3], size=1.2, fill=True))
    for p in windows:
        if R["window_fill"]:
            f = front(p.yaw)
            loc = [p.pos[0] + f[0] * 0.35, p.pos[1] + f[1] * 0.35, p.pos[2] + p.dims.h * 0.55]
            c.lights.append(Light(id=f"window_{p.id}", type="AREA", location=[round(v, 3) for v in loc],
                                  rotation=[-75.0, 0.0, p.yaw], energy=R["window_fill"],
                                  color=lin(R["window_color"])[:3], size=p.dims.w, fill=True))
    for p in layout.placed.values():
        if p.kind == "desk_lamp" and R["practical"]:
            from .geom import local_to_world
            loc = local_to_world(p.pos, p.yaw, [0, -0.12, 0.35])
            c.lights.append(Light(id=f"lamp_{p.id}", type="POINT", location=[round(v, 3) for v in loc],
                                  energy=R["practical"], color=lin("#ffd59a")[:3], size=0.03))
    # motivated three-point lighting on the featured character
    hero = layout.hero_id
    if hero and hero in c.humans:
        hm = c.humans[hero]
        head = hm.head_world()
        face_dir = front(layout.placed[hero].yaw)
        if windows:
            wp = min(windows, key=lambda w: (w.pos[0] - head[0]) ** 2 + (w.pos[1] - head[1]) ** 2)
            to_win = norm([wp.pos[0] - head[0], wp.pos[1] - head[1], 0.0])
        else:
            to_win = norm(add(face_dir, [-face_dir[1], face_dir[0], 0.0]))
        key_dir = norm(add(mul(to_win, 0.7), mul(face_dir, 0.6)))
        fill_dir = norm(add(mul(key_dir, -0.6), mul(face_dir, 0.9)))
        rim_dir = norm(add(mul(face_dir, -1.0), mul(to_win, -0.3)))

        def clamp(p):
            return [min(max(p[0], r.xmin + 0.3), r.xmax - 0.3), min(max(p[1], r.ymin + 0.3), r.ymax - 0.3),
                    min(p[2], r.height - 0.25)]
        for lid, dvec, dist, up, energy, col, size in (
                ("key", key_dir, 1.8, 0.85, R["key"], R["key_color"], L["key_size"]),
                ("fill", fill_dir, 2.2, 0.3, R["key"] / L["key_fill_ratio"], R["key_color"], L["fill_size"]),
                ("rim", rim_dir, 1.6, 1.0, R["key"] * L["rim_ratio"], R["rim_color"], L["rim_size"])):
            loc = clamp(add(head, [dvec[0] * dist, dvec[1] * dist, up]))
            c.lights.append(Light(id=f"{lid}_{hero}", type="AREA", location=[round(v, 3) for v in loc],
                                  rotation=[round(v, 3) for v in hanging_euler(norm(sub(head, loc)))],
                                  energy=round(energy, 2), color=lin(col)[:3], size=size, fill=lid == "fill"))
    return name
