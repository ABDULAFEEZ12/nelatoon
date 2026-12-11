"""Spacing curves: how a move travels from 0 to 1 in time.

Animators control *spacing* (where the in-betweens fall), not just duration:
- asymmetric slow-in / slow-out (`ease_in`, `ease_out`; 1 = linear, 2 = classic smooth, 3+ = strong)
- anticipation: a small move the opposite way before the main move
- overshoot + settle: going slightly past the target and easing back
- arcs: limbs and heads travel on curves, not straight lines
All pure functions; deterministic.
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Ease:
    ease_in: float = 2.0          # >1 = slow start
    ease_out: float = 2.0         # >1 = slow end
    anticipation: float = 0.0     # fraction of the move to dip backwards first (0.05 = 5 %)
    ant_frac: float = 0.22        # share of the duration the anticipation occupies
    overshoot: float = 0.0        # fraction to go past the target before settling
    settle_frac: float = 0.35     # share of the duration used for overshoot + settle


LINEAR = Ease(1.0, 1.0)
SMOOTH = Ease(2.0, 2.0)


def progress(u: float, e: Ease = SMOOTH) -> float:
    """0..1 time -> 0..1 progress (may dip below 0 / exceed 1 for anticipation / overshoot)."""
    u = min(max(u, 0.0), 1.0)
    a, b = max(e.ease_in, 0.2), max(e.ease_out, 0.2)
    if u <= 0.0:
        p = 0.0
    elif u >= 1.0:
        p = 1.0
    else:
        ua, ub = u ** a, (1 - u) ** b
        p = ua / (ua + ub)
    if e.anticipation and u < e.ant_frac:
        p -= e.anticipation * math.sin(math.pi * u / e.ant_frac)
    if e.overshoot and u > 1 - e.settle_frac:
        k = (u - (1 - e.settle_frac)) / e.settle_frac
        p += e.overshoot * math.sin(math.pi * k) * (1 - 0.35 * k)
    return p


def lerp(a, b, t):
    if isinstance(a, (list, tuple)):
        return [x + (y - x) * t for x, y in zip(a, b)]
    return a + (b - a) * t


def arc(a, b, t: float, lift) -> list:
    """Point on a quadratic arc from a to b; `lift` is the offset of the arc's apex (vector)."""
    base = lerp(a, b, t)
    k = 4.0 * t * (1.0 - t)
    return [p + l * k for p, l in zip(base, lift)]
