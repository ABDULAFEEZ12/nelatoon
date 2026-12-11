"""Deterministic second-order follow-through (a damped spring that chases a target).

Given an intent signal x(t) (where a body part *wants* to be), produce y(t) that lags,
overshoots slightly and settles — the procedural equivalent of overlap + follow-through.

    k2*y'' + k1*y' + y = x + k3*x'
    k1 = zeta / (pi f),  k2 = 1 / (2 pi f)^2,  k3 = r * zeta / (2 pi f)

f = natural frequency (Hz; higher = snappier), zeta = damping (1 = no overshoot,
0.7-0.9 = subtle believable overshoot), r = initial response (0 = eases in, >1 = jumps
ahead / anticipates the target's motion, <0 = starts backwards = anticipation).
Fixed sub-stepped semi-implicit Euler: no randomness, same input -> same output.
"""
from __future__ import annotations

import math


def follow(values: list, fps: int, freq: float, zeta: float, response: float = 0.0, substeps: int = 4) -> list:
    """values: per-frame floats or equal-length float lists. Returns the followed series."""
    if not values:
        return []
    vec = isinstance(values[0], (list, tuple))
    xs = [list(v) if vec else [float(v)] for v in values]
    n = len(xs[0])
    k1 = zeta / (math.pi * freq)
    k2 = 1.0 / ((2 * math.pi * freq) ** 2)
    k3 = response * zeta / (2 * math.pi * freq)
    dt = 1.0 / fps / substeps
    k2s = max(k2, dt * dt / 2 + dt * k1 / 2, dt * k1)          # unconditional stability
    y = list(xs[0])
    yd = [0.0] * n
    xp = list(xs[0])
    out = []
    for x in xs:
        xd = [(a - b) * fps for a, b in zip(x, xp)]
        for _ in range(substeps):
            for i in range(n):
                y[i] += dt * yd[i]
                yd[i] += dt * (x[i] + k3 * xd[i] - y[i] - k1 * yd[i]) / k2s
        xp = x
        out.append(list(y) if vec else y[0])
    return out


def delay(values: list, frames: int) -> list:
    """Shift a series later in time (holding the first value)."""
    if frames <= 0 or not values:
        return list(values)
    return [values[0]] * frames + values[:-frames]
