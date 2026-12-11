"""Environment kits: the room shell, default set dressing and the light rig per preset.

Interior presets are *closed boxes* (floor, four walls, ceiling). The camera solver
keeps the camera inside the box, so a shot can never see past a wall edge.
Default dressing is expressed as ordinary entities + relations and goes through the
same layout solver as the AI's props, so it obeys the same spatial rules.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class Room:
    xmin: float
    xmax: float
    ymin: float
    ymax: float
    height: float
    indoor: bool = True

    @property
    def width(self) -> float:
        return self.xmax - self.xmin

    @property
    def depth(self) -> float:
        return self.ymax - self.ymin


@dataclass
class KitItem:
    id: str
    kind: str
    relation: str            # same vocabulary as the plan's relations
    target: str
    hint: Optional[list] = None
    color: Optional[str] = None


@dataclass
class Kit:
    room: Room
    floor: str
    wall: str
    ceiling: str
    sky: str
    stage: list                         # [x, y] where the featured action happens
    items: list[KitItem] = field(default_factory=list)
    fill_walls: list[tuple[str, str]] = field(default_factory=list)  # (kind, wall) auto-filled after layout
    ceiling_panels: bool = True


def _room(w, d_front, d_back, h, indoor=True):
    return Room(-w / 2, w / 2, -d_front, d_back, h, indoor)


def kit_for(preset: str) -> Kit:
    """Room + dressing for a preset. `stage` is the spot the featured furniture goes."""
    if preset == "library":
        return Kit(_room(12, 4.6, 6.4, 3.6), floor="#7a5536", wall="#efe4cc", ceiling="#f7f3ea", sky="#dbe8f5",
                   stage=[0.0, 0.0],
                   items=[KitItem(f"kit_window_{i}", "window", "attached_to", "wall_left") for i in range(3)]
                   + [KitItem(f"kit_window_r{i}", "window", "attached_to", "wall_right") for i in range(1)]
                   + [KitItem("kit_clock", "clock", "attached_to", "wall_back")],
                   fill_walls=[("bookshelf", "wall_back"), ("bookshelf", "wall_right"), ("bookshelf", "wall_left")])
    if preset == "classroom":
        return Kit(_room(10, 4.5, 5.5, 3.3), "#9c7b5b", "#e8dcc4", "#f5f5f4", "#cbd5e1", [0.0, 0.0],
                   items=[KitItem(f"kit_window_{i}", "window", "attached_to", "wall_left") for i in range(3)]
                   + [KitItem("kit_clock", "clock", "attached_to", "wall_back"), KitItem("kit_door", "door", "attached_to", "wall_right")]
                   + [KitItem(f"kit_desk_{i}", "desk", "on_floor", "floor", hint=[x, y]) for i, (x, y) in
                      enumerate([(-2.6, 0), (2.6, 0), (-1.3, 2.4), (1.3, 2.4), (-3.9, 2.4), (3.9, 2.4)])])
    if preset in ("lecture_hall", "exam_hall"):
        return Kit(_room(14, 5, 7, 4.2), "#7c5a3a" if preset == "lecture_hall" else "#a8a29e", "#d6cfc2", "#f5f5f4",
                   "#cbd5e1", [0.0, 0.0],
                   items=[KitItem(f"kit_window_{i}", "window", "attached_to", "wall_left") for i in range(4)]
                   + [KitItem("kit_clock", "clock", "attached_to", "wall_back")]
                   + [KitItem(f"kit_desk_{i}", "desk", "on_floor", "floor", hint=[x, y]) for i, (x, y) in
                      enumerate([(x, y) for x in (-4.2, -2.1, 2.1, 4.2) for y in (0, 2.4, 4.8)])])
    if preset == "hostel_room":
        return Kit(_room(5, 3.2, 2.8, 2.9), "#8b6d4f", "#93c5fd", "#f1f5f9", "#1e293b", [0.0, 0.0],
                   items=[KitItem("kit_window_0", "window", "attached_to", "wall_back"),
                          KitItem("kit_door", "door", "attached_to", "wall_right")])
    if preset == "office":
        return Kit(_room(9, 4, 4.5, 3.0), "#57534e", "#e2e8f0", "#f8fafc", "#cbd5e1", [0.0, 0.0],
                   items=[KitItem(f"kit_window_{i}", "window", "attached_to", "wall_back") for i in range(2)]
                   + [KitItem("kit_door", "door", "attached_to", "wall_right")])
    if preset == "cafeteria":
        return Kit(_room(12, 4.5, 6, 3.4), "#e7e5e4", "#fde68a", "#fafaf9", "#cbd5e1", [0.0, 0.0],
                   items=[KitItem(f"kit_window_{i}", "window", "attached_to", "wall_left") for i in range(3)]
                   + [KitItem(f"kit_table_{i}", "table", "on_floor", "floor", hint=[x, y]) for i, (x, y) in
                      enumerate([(-3, 2.5), (0, 2.5), (3, 2.5)])])
    if preset == "campus":
        return Kit(Room(-30, 30, -30, 30, 50, indoor=False), "#4d7c0f", "", "", "#7dd3fc", [0.0, 0.0],
                   items=[KitItem("kit_building_0", "building", "on_floor", "floor", hint=[-6, 12]),
                          KitItem("kit_building_1", "building", "on_floor", "floor", hint=[6, 14]),
                          KitItem("kit_tree_0", "tree", "on_floor", "floor", hint=[-3.5, 5]),
                          KitItem("kit_tree_1", "tree", "on_floor", "floor", hint=[4, 6])], ceiling_panels=False)
    if preset == "street":
        return Kit(Room(-30, 30, -30, 30, 50, indoor=False), "#3f3f46", "", "", "#7dd3fc", [0.0, 0.0],
                   items=[KitItem(f"kit_building_{i}", "building", "on_floor", "floor", hint=[x, 10])
                          for i, x in enumerate((-8, -2.5, 3, 8.5))], ceiling_panels=False)
    # studio: a neutral closed stage (also used by the smoke test)
    return Kit(_room(16, 7, 7, 6.0), "#d4d4d8", "#e4e4e7", "#f4f4f5", "#1f2937", [0.0, 0.0])

# Light rigs live in core/style.py (LIGHTING['rigs']); see core/stage.py.
