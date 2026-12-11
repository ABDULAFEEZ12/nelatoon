"""Phase D: camera-aware staging ("cheating the eyeline").

Film actors look at a mark placed nearer the lens than the real target, so the face stays readable;
the audience reads direction from the eyes and head, not from the exact target. We do the same to the
attention track *before* the look layer runs, so the A–C eye -> head -> chest mechanics are untouched:
they simply receive a target that has been pulled toward the camera.

Rules (style.STAGING):
- only the horizontal angle between the target and the camera direction (seen from the head) is limited,
  to `max_face_away_deg`, through a soft knee (no hard stop, so nothing sticks or pops);
- elevation and distance are kept: look-ups and look-downs are unchanged;
- only *outward* looks are cheated: targets well below eye level (book, page, desk work) are left alone,
  with a blend band so nothing pops when a look crosses it;
- targets on another character are never cheated (two characters must keep looking at each other);
- fully deterministic.
"""
from __future__ import annotations

import math
from typing import Callable, Optional

from .. import style
from ..geom import smoothstep
from .behaviour import from_angles, to_angles
from .channels import Track


def soft_limit(x: float, limit: float, knee: float) -> float:
    """Identity up to limit - knee, then a tanh knee that approaches +/-limit and never passes it."""
    a = abs(x)
    if knee <= 0:
        return math.copysign(min(a, limit), x)
    start = limit - knee
    if a <= start:
        return x
    return math.copysign(start + knee * math.tanh((a - start) / knee), x)


def _wrap(d: float) -> float:
    return (d + 180.0) % 360.0 - 180.0


def face_away(origin: list, target: list, camera: list) -> float:
    """Signed horizontal angle (deg) between looking at `target` and looking into the lens, seen from `origin`."""
    return _wrap(to_angles(origin, target)[0] - to_angles(origin, camera)[0])


def cheat_attention(attention: Track, origin: Track, camera_at: Callable[[int], tuple],
                    protected: Optional[Callable[[list], bool]] = None) -> tuple[Track, dict]:
    """Return (cheated attention, stats). stats: max |face-away| before/after for outward looks, max cheat, frames cheated."""
    S = style.STAGING
    lim, knee = S["max_face_away_deg"], S["knee_deg"]
    el_hi = S["outward_elevation_deg"]
    el_lo = el_hi - S["elevation_band_deg"]
    out = Track(attention.f0, attention.f1, attention.at(attention.f0))
    stats = {"max_before": 0.0, "max_after": 0.0, "max_cheat": 0.0, "frames": 0, "worst_frame": None}
    for f in range(attention.f0, attention.f1 + 1):
        o, t = origin.at(f), attention.at(f)
        yaw, el, dist = to_angles(o, t)
        w = smoothstep((el - el_lo) / max(el_hi - el_lo, 1e-6))
        if w <= 0.0 or (protected and protected(t)):
            out.set(f, t)
            continue
        cam = camera_at(f)[1]
        rel = face_away(o, t, cam)
        new = rel + (soft_limit(rel, lim, knee) - rel) * w
        cheat = abs(new - rel)
        if abs(rel) > stats["max_before"]:
            stats["max_before"], stats["worst_frame"] = abs(rel), f
        stats["max_after"] = max(stats["max_after"], abs(new))
        stats["max_cheat"] = max(stats["max_cheat"], cheat)
        if cheat < 1e-9:
            out.set(f, t)
            continue
        stats["frames"] += 1
        out.set(f, from_angles(o, [yaw + (new - rel), el, dist]))
    return out, stats


def report(cid: str, stats: dict) -> list[str]:
    S = style.STAGING
    if stats["max_before"] == 0.0 and stats["frames"] == 0:
        return []                      # no outward looks: nothing to report
    lines = [f"STAGING {cid}: outward looks max face-away {stats['max_before']:.0f} deg -> {stats['max_after']:.0f} deg "
             f"(limit {S['max_face_away_deg']:.0f}), eyeline cheated up to {stats['max_cheat']:.0f} deg "
             f"on {stats['frames']} frames"]
    if stats["max_cheat"] > S["warn_cheat_deg"]:
        lines.append(f"STAGING-WARN {cid}: eyeline cheated {stats['max_cheat']:.0f} deg (frame {stats['worst_frame']}); "
                     f"the target is far behind the camera's side: restage the camera or the blocking")
    return lines
