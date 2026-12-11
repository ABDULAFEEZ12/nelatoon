"""Furniture builders. Local frame: origin on the floor at the footprint centre,
front (sitter / open side) = -Y, sizes in metres from params."""
from __future__ import annotations

import random

from . import asset
from .mesh import Builder

BOOK_PALETTE = ["#7f1d1d", "#1e3a8a", "#14532d", "#9a3412", "#4c1d95", "#0f766e", "#a16207", "#334155"]


@asset("furniture.library_desk")
def library_desk(p, q):
    w, d, h = p.get("w", 1.2), p.get("d", 0.7), p.get("h", 0.74)
    bv, seg = p.get("bevel", 0.008), q.get("bevel_segments", 1)
    b = Builder("library_desk")
    wood = b.slot("wood", "wood", p.get("color", "#9a6a3e"))
    dark = b.slot("wood_dark", "wood", p.get("frame_color", "#5b3a22"))
    top_t = 0.035
    b.box((w, d, top_t), (0, 0, h - top_t / 2), slot=wood, bevel=bv, segments=seg)
    ah = 0.085
    z_ap = h - top_t - ah / 2
    b.box((w - 0.12, 0.022, ah), (0, d / 2 - 0.06, z_ap), slot=dark, bevel=0.003)          # back apron
    b.box((w - 0.12, 0.022, 0.05), (0, -d / 2 + 0.06, h - top_t - 0.025), slot=dark, bevel=0.003)  # front apron
    for sx in (-1, 1):
        b.box((0.022, d - 0.12, ah), (sx * (w / 2 - 0.06), 0, z_ap), slot=dark, bevel=0.003)
        for sy in (-1, 1):
            b.box((0.05, 0.05, h - top_t), (sx * (w / 2 - 0.06), sy * (d / 2 - 0.06), (h - top_t) / 2),
                  slot=dark, bevel=0.004, segments=seg)
    # modesty panel on the far side, with a foot rail
    b.box((w - 0.16, 0.018, 0.36), (0, d / 2 - 0.07, 0.47), slot=wood, bevel=0.003)
    b.box((w - 0.12, 0.03, 0.03), (0, 0, 0.12), slot=dark, bevel=0.004)
    return b


@asset("furniture.table")
def table(p, q):
    w, d, h = p.get("w", 1.6), p.get("d", 0.9), p.get("h", 0.75)
    seg = q.get("bevel_segments", 1)
    b = Builder("table")
    wood = b.slot("wood", "wood", p.get("color", "#9a6a3e"))
    dark = b.slot("wood_dark", "wood", p.get("frame_color", "#5b3a22"))
    b.box((w, d, 0.045), (0, 0, h - 0.0225), slot=wood, bevel=0.01, segments=seg)
    for sx in (-1, 1):
        b.box((0.025, d - 0.14, 0.09), (sx * (w / 2 - 0.07), 0, h - 0.09), slot=dark, bevel=0.003)
        for sy in (-1, 1):
            b.box((0.06, 0.06, h - 0.045), (sx * (w / 2 - 0.07), sy * (d / 2 - 0.07), (h - 0.045) / 2),
                  slot=dark, bevel=0.005, segments=seg)
    for sy in (-1, 1):
        b.box((w - 0.14, 0.025, 0.09), (0, sy * (d / 2 - 0.07), h - 0.09), slot=dark, bevel=0.003)
    return b


@asset("furniture.library_chair")
def library_chair(p, q):
    seat_h = p.get("seat_h", 0.44)
    seg = q.get("bevel_segments", 1)
    b = Builder("library_chair")
    wood = b.slot("wood", "wood", p.get("color", "#6e4527"))
    w, d = 0.44, 0.42
    b.box((w, d, 0.032), (0, 0, seat_h - 0.016), slot=wood, bevel=0.008, segments=seg)
    leg_h = seat_h - 0.032
    for sx in (-1, 1):
        for sy in (-1, 1):
            b.box((0.034, 0.034, leg_h), (sx * (w / 2 - 0.03), sy * (d / 2 - 0.03), leg_h / 2),
                  rot=(sy * 2.0, -sx * 2.0, 0), slot=wood, bevel=0.004)
        # rear posts continue up as the backrest frame, leaning back slightly
        b.box((0.034, 0.034, 0.46), (sx * (w / 2 - 0.03), d / 2 - 0.02, seat_h + 0.21), rot=(-7, 0, 0),
              slot=wood, bevel=0.005, segments=seg)
        b.box((0.02, d - 0.08, 0.02), (sx * (w / 2 - 0.03), 0, 0.14), slot=wood, bevel=0.003)
    for z, hgt in ((seat_h + 0.2, 0.06), (seat_h + 0.36, 0.08)):
        b.bent_box(w - 0.07, hgt, 0.018, 0.025, (0, d / 2 - 0.02 + (z - seat_h) * 0.12, z), rot=(-7, 0, 0), slot=wood)
    b.box((w - 0.08, 0.02, 0.02), (0, -d / 2 + 0.03, 0.14), slot=wood, bevel=0.003)
    return b


@asset("furniture.bookshelf")
def bookshelf(p, q):
    w, d, h = p.get("w", 1.8), p.get("d", 0.38), p.get("h", 2.2)
    seg = q.get("bevel_segments", 1)
    rng = random.Random(p.get("seed", "shelf"))
    b = Builder("bookshelf")
    wood = b.slot("wood", "wood", p.get("color", "#6b4423"))
    back = b.slot("back", "wood", p.get("back_color", "#4a2f1a"))
    palette = p.get("palette", BOOK_PALETTE)
    books = [b.slot(f"book{i}", "cardboard", c) for i, c in enumerate(palette)]
    pages = b.slot("pages", "paper", "#efe6cf")
    t = 0.028
    b.box((t, d, h - 0.08), (w / 2 - t / 2, 0, (h - 0.08) / 2 + 0.08), slot=wood, bevel=0.004, segments=seg)
    b.box((t, d, h - 0.08), (-w / 2 + t / 2, 0, (h - 0.08) / 2 + 0.08), slot=wood, bevel=0.004, segments=seg)
    b.box((w + 0.04, d + 0.03, 0.045), (0, -0.015, h - 0.0225), slot=wood, bevel=0.006, segments=seg)  # cornice
    b.box((w - 0.01, d - 0.03, 0.08), (0, 0.005, 0.04), slot=wood, bevel=0.004)                       # plinth
    b.box((w - 2 * t, 0.012, h - 0.1), (0, d / 2 - 0.006, h / 2), slot=back)
    levels = [0.1, 0.52, 0.94, 1.36, 1.78]
    for z in levels:
        b.box((w - 2 * t, d - 0.02, 0.022), (0, -0.005, z), slot=wood, bevel=0.003)
    inner = w - 2 * t - 0.02
    for li, z in enumerate(levels):
        x = -inner / 2
        gap_allowed = rng.random() < 0.7
        while x < inner / 2 - 0.02:
            r = rng.random()
            if gap_allowed and r < 0.04:          # a gap
                x += rng.uniform(0.05, 0.12)
                continue
            if r < 0.07 and x < inner / 2 - 0.3:  # a small horizontal stack
                n = rng.randint(2, 4)
                bw = rng.uniform(0.18, 0.24)
                zz = z + 0.011
                for k in range(n):
                    th = rng.uniform(0.025, 0.04)
                    slot = books[rng.randrange(len(books))]
                    b.box((bw, rng.uniform(0.2, 0.25), th), (x + bw / 2, -0.03, zz + th / 2),
                          rot=(0, 0, rng.uniform(-4, 4)), slot=slot, bevel=0.002)
                    zz += th
                x += bw + 0.01
                continue
            bt = rng.uniform(0.022, 0.05)
            bh = rng.uniform(0.22, 0.33)
            bd = rng.uniform(0.17, 0.25)
            if x + bt > inner / 2:
                break
            lean = rng.uniform(4, 14) if rng.random() < 0.06 else 0.0
            slot = books[rng.randrange(len(books))]
            cz = z + 0.011 + bh / 2
            b.box((bt, bd, bh), (x + bt / 2, -d / 2 + 0.02 + bd / 2, cz), rot=(0, lean, 0), slot=slot, bevel=0.0025)
            # cream page edge peeking at the top of some thick books
            if bt > 0.035 and rng.random() < 0.3:
                b.box((bt - 0.008, bd - 0.01, 0.003), (x + bt / 2, -d / 2 + 0.02 + bd / 2, z + 0.011 + bh + 0.0005),
                      slot=pages)
            x += bt + (0.012 if lean else 0.001)
    return b
