"""Procedural prop library: real-world dimensions + primitive-based geometry.

Every asset is built in its own local frame:
- origin on the floor (or on the surface it rests on) at the footprint centre
- front = local -Y (the side a person uses: a desk's sitter side, a chair's seat
  opening, a bookshelf's open face, a window's room side)
The layout solver only needs `DIMS`; the compiler calls `parts()` for geometry.
When real models arrive, `parts()` is what gets swapped for an asset import.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Dims:
    w: float          # local X extent
    d: float          # local Y extent
    h: float          # height
    top: float = 0.0  # height of the usable top surface (0 = not a surface)
    mount_z: float = 0.0  # base height for wall-mounted things (window sill, clock)


DIMS: dict[str, Dims] = {
    "desk": Dims(1.2, 0.7, 0.74, top=0.74),
    "table": Dims(1.6, 0.9, 0.75, top=0.75),
    "chair": Dims(0.46, 0.46, 0.9, top=0.44),
    "bookshelf": Dims(1.8, 0.38, 2.2, top=2.2),
    "window": Dims(1.6, 0.08, 2.0, mount_z=0.9),
    "door": Dims(1.0, 0.08, 2.1),
    "clock": Dims(0.42, 0.05, 0.42, mount_z=2.55),
    "laptop": Dims(0.33, 0.23, 0.22),
    "book": Dims(0.17, 0.24, 0.04, top=0.04),
    "open_book": Dims(0.34, 0.24, 0.026, top=0.026),
    "notebook": Dims(0.2, 0.27, 0.012, top=0.012),
    "pen": Dims(0.14, 0.012, 0.012),
    "phone": Dims(0.075, 0.155, 0.009, top=0.009),
    "desk_lamp": Dims(0.18, 0.18, 0.45),
    "cube": Dims(1.0, 1.0, 1.0, top=1.0),
    "sphere": Dims(1.0, 1.0, 1.0),
    "cylinder": Dims(0.8, 0.8, 1.0, top=1.0),
    "cone": Dims(1.0, 1.0, 1.0),
    # kit-only (environment dressing)
    "building": Dims(5.0, 5.0, 8.0),
    "tree": Dims(2.0, 2.0, 3.6),
}

SMALL_KINDS = {"laptop", "book", "open_book", "notebook", "pen", "phone", "desk_lamp"}
SURFACE_KINDS = {"desk", "table", "bookshelf", "chair", "notebook", "book", "cube", "cylinder"}
WALL_MOUNTED = {"window", "door", "clock"}
SEATS = {"chair"}

# Page-turn hinge geometry for open books (used by humans.py to sync the hand).
OPEN_BOOK_PAGE_W = 0.165
OPEN_BOOK_PAGE_D = 0.232
OPEN_BOOK_HINGE_Z = 0.017       # must match characters.human.BOOK and blender assets/props.py

BOOK_COLOURS = ["#7f1d1d", "#1e3a8a", "#14532d", "#78350f", "#4c1d95", "#0f766e", "#9a3412", "#334155", "#a16207"]


@dataclass
class Part:
    suffix: str
    primitive: str
    loc: list
    scale: list
    color: str
    rot: Optional[list] = None
    roughness: float = 0.6
    emission: float = 0.0
    parent: Optional[str] = None  # suffix of another part (an "empty" part), else the asset root
    # v2 library assets (blender_worker/assets): slots map slot name -> (material preset, colour)
    asset: Optional[str] = None
    params: Optional[dict] = None
    slots: Optional[dict] = None
    unique: bool = False
    cast_shadow: bool = True


WOOD, WOOD_DARK = "#9a6a3e", "#5b3a22"


def library_parts(kind: str, color: Optional[str], dims: "Dims", seed: str, night: bool) -> Optional[list]:
    """v2: designed library assets for the kinds that have them; None -> legacy primitive parts."""
    A = lambda suffix, asset, params, slots, **kw: Part(suffix, "asset", [0, 0, 0], [1, 1, 1], "", asset=asset,
                                                       params=params, slots=slots, **kw)
    if kind == "desk":
        return [A("body", "furniture.library_desk", {"w": dims.w, "d": dims.d, "h": dims.h},
                  {"wood": ("wood", color or WOOD), "wood_dark": ("wood", WOOD_DARK)})]
    if kind == "table":
        return [A("body", "furniture.table", {"w": dims.w, "d": dims.d, "h": dims.h},
                  {"wood": ("wood", color or WOOD), "wood_dark": ("wood", WOOD_DARK)})]
    if kind == "chair":
        return [A("body", "furniture.library_chair", {"seat_h": dims.top}, {"wood": ("wood", color or "#6e4527")})]
    if kind == "bookshelf":
        pal = ["#7f1d1d", "#1e3a8a", "#14532d", "#9a3412", "#4c1d95", "#0f766e", "#a16207", "#334155"]
        slots = {"wood": ("wood", color or "#6b4423"), "back": ("wood", "#4a2f1a"), "pages": ("paper", "#efe6cf")}
        slots.update({f"book{i}": ("cardboard", c) for i, c in enumerate(pal)})
        return [A("body", "furniture.bookshelf", {"w": dims.w, "d": dims.d, "h": dims.h, "seed": seed, "palette": pal},
                  slots)]
    if kind == "window":
        p = {"w": dims.w, "h": dims.h, "room_y": dims.d / 2 + 0.005, "thickness": 0.18}
        return [A("frame", "arch.window", p, {"frame": ("painted_wood", color or "#f4f1ea"),
                                               "sill": ("painted_wood", "#e9e2d4")}),
                A("glass", "arch.window_glass", p, {"glass": ("glass", "#dfeefc")}, cast_shadow=False)]
    if kind == "open_book":
        bp = {"page_w": OPEN_BOOK_PAGE_W, "page_d": OPEN_BOOK_PAGE_D, "hinge_z": OPEN_BOOK_HINGE_Z}
        return [A("body", "prop.open_book", dict(bp, color=color or "#7f1d1d"),
                  {"cover": ("cardboard", color or "#7f1d1d"), "paper": ("paper", "#efe6cf"),
                   "text": ("paper_text", "#f6f0e0")}),
                Part("hinge", "empty", [0, 0, OPEN_BOOK_HINGE_Z], [1, 1, 1], ""),
                A("page", "prop.book_page", bp, {"text": ("paper_text", "#fbf6ea")}, parent="hinge", unique=True)]
    if kind == "book":
        return [A("body", "prop.book", {}, {"cover": ("cardboard", color or "#1e3a8a"), "paper": ("paper", "#efe6cf")})]
    if kind == "notebook":
        return [A("body", "prop.notebook", {}, {"cover": ("cardboard", color or "#1d4ed8"),
                                                "text": ("paper_text", "#fafafa"), "metal": ("metal", "#b8bcc4")})]
    if kind == "pen":
        return [A("body", "prop.pen", {}, {"body": ("plastic", color or "#1f2937"), "cap": ("plastic", "#2563eb"),
                                           "metal": ("metal", "#c0c4cc")})]
    if kind == "laptop":
        return [A("body", "prop.laptop", {}, {"shell": ("metal", color or "#9ca3af"), "keys": ("plastic", "#1f2937"),
                                              "screen": ("screen", "#9ec5ff"), "bezel": ("plastic", "#111827")})]
    if kind == "desk_lamp":
        return [A("body", "prop.desk_lamp", {}, {"body": ("metal", color or "#1f2937"), "bulb": ("emissive", "#fff1c9"),
                                                 "inner": ("plastic", "#f5efe3")})]
    if kind == "phone":
        return [A("body", "prop.phone", {}, {"shell": ("plastic", color or "#111111"), "screen": ("screen", "#1e293b")})]
    return None


def _legs(w, d, h, inset, thick, color):
    out = []
    for i, (sx, sy) in enumerate([(-1, -1), (1, -1), (-1, 1), (1, 1)]):
        out.append(Part(f"leg{i}", "cube", [sx * (w / 2 - inset), sy * (d / 2 - inset), h / 2], [thick, thick, h], color))
    return out


def _hash(s: str) -> int:
    h = 2166136261
    for ch in s:
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return h


def parts(kind: str, color: Optional[str] = None, seed: str = "", night: bool = False,
          library: bool = True) -> list[Part]:
    """Geometry for one asset in its local frame (see module doc)."""
    if library:
        lib = library_parts(kind, color, DIMS.get(kind, DIMS["cube"]), seed, night)
        if lib is not None:
            return lib
    wood, dark_wood = color or "#8b5a2b", "#5b3a1e"
    if kind == "desk":
        d = DIMS["desk"]
        return [Part("top", "cube", [0, 0, d.h - 0.02], [d.w, d.d, 0.04], color or "#a0703c", roughness=0.45),
                # modesty panel on the far side (away from the sitter)
                Part("panel", "cube", [0, d.d / 2 - 0.05, 0.47], [d.w - 0.1, 0.02, 0.42], dark_wood)] + \
            _legs(d.w, d.d, d.h - 0.04, 0.05, 0.05, dark_wood)
    if kind == "table":
        d = DIMS["table"]
        return [Part("top", "cube", [0, 0, d.h - 0.025], [d.w, d.d, 0.05], color or "#a0703c", roughness=0.45)] + \
            _legs(d.w, d.d, d.h - 0.05, 0.06, 0.06, dark_wood)
    if kind == "chair":
        c = color or "#3f2a1a"
        return [Part("seat", "cube", [0, 0, 0.42], [0.46, 0.44, 0.04], c),
                Part("back", "cube", [0, 0.205, 0.68], [0.44, 0.03, 0.4], c),
                Part("post_l", "cube", [0.2, 0.205, 0.55], [0.035, 0.035, 0.26], c),
                Part("post_r", "cube", [-0.2, 0.205, 0.55], [0.035, 0.035, 0.26], c)] + \
            _legs(0.46, 0.44, 0.40, 0.025, 0.035, c)
    if kind == "bookshelf":
        d = DIMS["bookshelf"]
        c = color or "#6b4423"
        out = [Part("side_l", "cube", [d.w / 2 - 0.02, 0, d.h / 2], [0.04, d.d, d.h], c),
               Part("side_r", "cube", [-d.w / 2 + 0.02, 0, d.h / 2], [0.04, d.d, d.h], c),
               Part("top", "cube", [0, 0, d.h - 0.02], [d.w, d.d, 0.04], c),
               Part("back", "cube", [0, d.d / 2 - 0.01, d.h / 2], [d.w, 0.02, d.h], dark_wood)]
        levels = [0.06, 0.5, 0.94, 1.38, 1.82]
        h = _hash(seed or "shelf")
        for li, z in enumerate(levels):
            out.append(Part(f"board{li}", "cube", [0, 0, z], [d.w - 0.06, d.d - 0.02, 0.03], c))
            # rows of books: a few blocks of different widths/heights/colours
            x = -d.w / 2 + 0.06
            bi = 0
            while x < d.w / 2 - 0.12:
                h = (h * 1103515245 + 12345) & 0x7FFFFFFF
                bw = 0.12 + (h % 23) / 100.0
                bh = 0.26 + ((h >> 5) % 10) / 100.0
                if x + bw > d.w / 2 - 0.06:
                    break
                if (h >> 9) % 7 != 0:  # leave occasional gaps
                    col = BOOK_COLOURS[(h >> 12) % len(BOOK_COLOURS)]
                    out.append(Part(f"books{li}_{bi}", "cube", [x + bw / 2, -0.02, z + 0.015 + bh / 2],
                                    [bw - 0.01, d.d - 0.12, bh], col, roughness=0.7))
                x += bw
                bi += 1
        return out
    if kind == "window":
        d = DIMS["window"]
        frame = color or "#f5f5f4"
        glass = "#0b1530" if night else "#d6ecff"
        t = 0.07
        return [Part("glass", "cube", [0, 0.01, d.h / 2], [d.w - 0.04, 0.02, d.h - 0.04], glass,
                     roughness=0.1, emission=0.4 if night else 3.0),
                Part("frame_t", "cube", [0, -0.02, d.h - t / 2], [d.w, d.d, t], frame),
                Part("frame_b", "cube", [0, -0.04, t / 2], [d.w + 0.08, d.d + 0.06, t], frame),
                Part("frame_l", "cube", [d.w / 2 - t / 2, -0.02, d.h / 2], [t, d.d, d.h], frame),
                Part("frame_r", "cube", [-d.w / 2 + t / 2, -0.02, d.h / 2], [t, d.d, d.h], frame),
                Part("mullion_v", "cube", [0, -0.02, d.h / 2], [0.04, d.d * 0.8, d.h], frame),
                Part("mullion_h", "cube", [0, -0.02, d.h * 0.62], [d.w, d.d * 0.8, 0.04], frame)]
    if kind == "door":
        return [Part("door", "cube", [0, 0, 1.05], [1.0, 0.06, 2.1], color or "#7c4a1e"),
                Part("handle", "sphere", [0.38, -0.05, 1.0], [0.06, 0.06, 0.06], "#d4d4d8", roughness=0.2)]
    if kind == "clock":
        return [Part("face", "cylinder", [0, 0, 0.21], [0.42, 0.42, 0.04], "#fafafa", rot=[90, 0, 0]),
                Part("rim", "cylinder", [0, 0.005, 0.21], [0.46, 0.46, 0.03], "#262626", rot=[90, 0, 0]),
                Part("hand_h", "cube", [0, -0.03, 0.25], [0.02, 0.01, 0.1], "#111111"),
                Part("hand_m", "cube", [0.05, -0.03, 0.21], [0.12, 0.01, 0.015], "#111111")]
    if kind == "laptop":
        return [Part("base", "cube", [0, 0, 0.01], [0.33, 0.23, 0.02], "#404040", roughness=0.3),
                Part("screen", "cube", [0, 0.11, 0.12], [0.33, 0.015, 0.21], "#93c5fd", rot=[-12, 0, 0],
                     roughness=0.2, emission=1.5)]
    if kind == "book":
        return [Part("book", "cube", [0, 0, 0.02], [0.17, 0.24, 0.04], color or "#b91c1c")]
    if kind == "open_book":
        cover = color or "#7f1d1d"
        pw, pd = OPEN_BOOK_PAGE_W, OPEN_BOOK_PAGE_D
        return [Part("cover", "cube", [0, 0, 0.006], [0.345, 0.245, 0.012], cover),
                Part("pages_l", "cube", [pw / 2 + 0.002, 0, 0.019], [pw, pd, 0.014], "#f5eedc", roughness=0.8),
                Part("pages_r", "cube", [-pw / 2 - 0.002, 0, 0.019], [pw, pd, 0.014], "#f5eedc", roughness=0.8),
                Part("text_l", "cube", [pw / 2 + 0.002, 0.0, 0.0263], [pw * 0.75, pd * 0.8, 0.0006], "#c9c0aa"),
                Part("text_r", "cube", [-pw / 2 - 0.002, 0.0, 0.0263], [pw * 0.75, pd * 0.8, 0.0006], "#c9c0aa"),
                # the turnable page: hinge on the spine, page lying on the right-hand side (local -X)
                Part("hinge", "empty", [0, 0, OPEN_BOOK_HINGE_Z], [1, 1, 1], ""),
                Part("page", "cube", [-pw / 2 - 0.002, 0, 0], [pw, pd, 0.0015], "#fbf7ea", roughness=0.8, parent="hinge")]
    if kind == "notebook":
        return [Part("cover", "cube", [0, 0, 0.006], [0.2, 0.27, 0.012], color or "#1d4ed8"),
                Part("paper", "cube", [0.0, 0.0, 0.0125], [0.17, 0.24, 0.001], "#fafafa", roughness=0.9)]
    if kind == "pen":
        return [Part("body", "cylinder", [0, 0, 0.006], [0.011, 0.011, 0.14], color or "#111827", rot=[0, 90, 0], roughness=0.3),
                Part("cap", "cylinder", [0.055, 0, 0.006], [0.013, 0.013, 0.035], "#2563eb", rot=[0, 90, 0])]
    if kind == "phone":
        return [Part("phone", "cube", [0, 0, 0.0045], [0.075, 0.155, 0.009], "#111111", roughness=0.2)]
    if kind == "desk_lamp":
        c = color or "#1f2937"
        return [Part("base", "cylinder", [0, 0, 0.01], [0.16, 0.16, 0.02], c),
                Part("stem", "cylinder", [0, 0, 0.2], [0.02, 0.02, 0.38], c),
                Part("shade", "cone", [0, -0.06, 0.39], [0.16, 0.16, 0.12], c, rot=[-25, 0, 0]),
                Part("bulb", "sphere", [0, -0.07, 0.35], [0.05, 0.05, 0.05], "#fff3c4", emission=6.0)]
    if kind == "building":
        return [Part("block", "cube", [0, 0, 4], [5, 5, 8], color or "#d6d3d1")]
    if kind == "tree":
        return [Part("trunk", "cylinder", [0, 0, 1], [0.3, 0.3, 2], "#78350f"),
                Part("crown", "sphere", [0, 0, 2.6], [2, 2, 2], color or "#166534")]
    if kind == "sphere":
        return [Part("body", "sphere", [0, 0, 0.5], [1, 1, 1], color or "#a3a3a3")]
    if kind == "cylinder":
        return [Part("body", "cylinder", [0, 0, 0.5], [0.8, 0.8, 1], color or "#a3a3a3")]
    if kind == "cone":
        return [Part("body", "cone", [0, 0, 0.5], [1, 1, 1], color or "#a3a3a3")]
    return [Part("body", "cube", [0, 0, 0.5], [1, 1, 1], color or "#a3a3a3")]
