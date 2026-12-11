"""Deterministic synthesized cues: small on purpose (no sound library yet).

Every sound is pure maths + a seeded generator, so the same name always yields the same
samples. Names are what performance scripts reference (Cue.sound).
"""
from __future__ import annotations

import math

from .wavio import SR


class Noise:
    """Tiny deterministic LCG noise in [-1, 1]."""

    def __init__(self, seed: int):
        self.s = seed & 0xFFFFFFFF

    def __call__(self) -> float:
        self.s = (1664525 * self.s + 1013904223) & 0xFFFFFFFF
        return self.s / 2147483648.0 - 1.0


def _lowpass(x: list[float], cutoff_hz: float) -> list[float]:
    a = 1.0 - math.exp(-2 * math.pi * cutoff_hz / SR)
    y, out = 0.0, []
    for v in x:
        y += a * (v - y)
        out.append(y)
    return out


def phone_notification(duration_s: float = 0.0) -> list[float]:
    """Two short bright blips: a phone buzzing with a group-chat message."""
    out = []
    for f, n in ((1318.5, 0.085), (1760.0, 0.16)):
        L = int(n * SR)
        out += [math.sin(2 * math.pi * f * i / SR) * math.exp(-i / (0.045 * SR)) * 0.9
                + 0.25 * math.sin(4 * math.pi * f * i / SR) * math.exp(-i / (0.02 * SR)) for i in range(L)]
        out += [0.0] * int(0.03 * SR)
    return out


def ceiling_fan(duration_s: float) -> list[float]:
    """Room tone: a ceiling fan's soft whoosh on 50 Hz mains hum (lecture rooms, libraries, hostels)."""
    n = int(duration_s * SR)
    rnd = Noise(5017)
    air = _lowpass([rnd() for _ in range(n)], 420.0)
    out = []
    for i in range(n):
        t = i / SR
        whoosh = 0.55 + 0.45 * math.sin(2 * math.pi * 1.6 * t)       # blade pass
        hum = 0.35 * math.sin(2 * math.pi * 50 * t) + 0.18 * math.sin(2 * math.pi * 100 * t)
        out.append(air[i] * 2.2 * whoosh + hum * 0.25)
    return out


def generator_hum(duration_s: float) -> list[float]:
    """Distant generator outside: low, uneven diesel throb."""
    n = int(duration_s * SR)
    out = []
    for i in range(n):
        t = i / SR
        wob = 1 + 0.15 * math.sin(2 * math.pi * 0.7 * t)
        out.append(0.5 * wob * (math.sin(2 * math.pi * 47 * t) + 0.5 * math.sin(2 * math.pi * 94 * t + 0.4)
                                + 0.3 * math.sin(2 * math.pi * 23.5 * t)))
    return _lowpass(out, 180.0)


def student_chatter(duration_s: float) -> list[float]:
    """Distant murmur of students: many quiet syllable streams, band-limited (no words)."""
    n = int(duration_s * SR)
    out = [0.0] * n
    rnd = Noise(9133)
    for v in range(9):
        f0 = 105 + 140 * (rnd() + 1) / 2
        t = 0.0
        while t < duration_s:
            syl = 0.09 + 0.08 * (rnd() + 1) / 2
            gap = 0.02 + (0.35 if rnd() > 0.7 else 0.03)
            i0, i1 = int(t * SR), min(n, int((t + syl) * SR))
            amp = 0.4 + 0.4 * (rnd() + 1) / 2
            for i in range(i0, i1):
                u = (i - i0) / max(1, i1 - i0)
                ph = 2 * math.pi * f0 * (1 + 0.06 * u) * i / SR
                out[i] += amp * math.sin(math.pi * u) * (math.sin(ph) + 0.4 * math.sin(2 * ph) + 0.2 * math.sin(3 * ph))
            t += syl + gap
    return [v / 5 for v in _lowpass(out, 900.0)]


def sting_fail(duration_s: float = 0.0) -> list[float]:
    """Nelatoon comedy sting: three plucked kalimba-like notes falling (G5 E5 C5), then a low thump."""
    out = []
    for f, d in ((783.99, 0.16), (659.25, 0.16), (523.25, 0.55)):
        L = int(d * SR)
        for i in range(L):
            t = i / SR
            e = math.exp(-t / 0.22)
            out.append(0.8 * e * (math.sin(2 * math.pi * f * t) + 0.35 * math.sin(2 * math.pi * 2.76 * f * t) * math.exp(-t / 0.05)))
    L = int(0.35 * SR)
    out += [0.0] * 0
    tail = [0.9 * math.exp(-i / (0.09 * SR)) * math.sin(2 * math.pi * (70 - 30 * i / L) * i / SR) for i in range(L)]
    start = int(0.62 * SR)
    out += [0.0] * max(0, start + L - len(out))
    for i, v in enumerate(tail):
        out[start + i] += v
    return out


SOUNDS = {"phone_notification": phone_notification, "ceiling_fan": ceiling_fan, "generator_hum": generator_hum,
          "student_chatter": student_chatter, "sting_fail": sting_fail}


def render(name: str, duration_s: float) -> list[float]:
    if name not in SOUNDS:
        raise KeyError(f"unknown sound {name!r}; known: {sorted(SOUNDS)}")
    x = SOUNDS[name](duration_s)
    peak = max((abs(v) for v in x), default=0.0) or 1.0
    return [v / peak for v in x]        # every source normalised to 0 dBFS peak; the mixer sets levels
