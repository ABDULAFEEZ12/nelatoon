"""Channel timelines: one independent timeline per body part.

A character no longer has a single movement timeline. A high-level action writes
*intentions* into channels (attention point, eye target, head target, chest lean/yaw,
hand targets, brow/lid/mouth expression, blink, ...). Each channel is then processed on its
own (delay, spring, noise) so eyes, head, chest, shoulders and hands start, travel and
stop at different times while serving the same action. Solvers read the processed channels.

A Track is a dense per-frame series (floats or float vectors) from f0 to f1 inclusive.
"""
from __future__ import annotations

from typing import Callable

from . import springs
from .curves import SMOOTH, Ease, arc, lerp, progress


class Track:
    def __init__(self, f0: int, f1: int, init):
        self.f0, self.f1 = f0, f1
        self.v = [_copy(init) for _ in range(f1 - f0 + 1)]

    # -- access ---------------------------------------------------------------
    def __len__(self):
        return len(self.v)

    def at(self, f: int):
        i = min(max(f - self.f0, 0), len(self.v) - 1)
        return _copy(self.v[i])

    def set(self, f: int, value):
        i = f - self.f0
        if 0 <= i < len(self.v):
            self.v[i] = _copy(value)

    def fill(self, fn: Callable[[int], object]) -> "Track":
        for i in range(len(self.v)):
            self.v[i] = _copy(fn(self.f0 + i))
        return self

    # -- authoring --------------------------------------------------------------
    def move(self, start: int, end: int, target, ease: Ease = SMOOTH, lift=None, hold: bool = True) -> "Track":
        """Animate from the value at `start` to `target` over [start, end] with spacing `ease`
        (and an arc apex offset `lift` for vectors); hold the target afterwards if `hold`."""
        a = self.at(start)
        span = max(1, end - start)
        last = self.f1 if hold else end
        for f in range(max(start, self.f0), min(last, self.f1) + 1):
            if f <= end:
                p = progress((f - start) / span, ease)
                val = arc(a, target, p, lift) if (lift is not None and isinstance(a, list)) else lerp(a, target, p)
            else:
                val = target
            self.set(f, val)
        return self

    # -- layers -------------------------------------------------------------------
    def delayed(self, frames: int) -> "Track":
        t = Track(self.f0, self.f1, self.v[0])
        t.v = [_copy(x) for x in springs.delay(self.v, frames)]
        return t

    def followed(self, fps: int, freq: float, zeta: float, response: float = 0.0) -> "Track":
        t = Track(self.f0, self.f1, self.v[0])
        t.v = springs.follow(self.v, fps, freq, zeta, response)
        return t

    def plus(self, other: "Track") -> "Track":
        t = Track(self.f0, self.f1, self.v[0])
        t.v = [_add(a, other.at(self.f0 + i)) for i, a in enumerate(self.v)]
        return t


def _copy(x):
    return list(x) if isinstance(x, (list, tuple)) else x


def _add(a, b):
    if isinstance(a, list):
        return [x + y for x, y in zip(a, b)]
    return a + b
