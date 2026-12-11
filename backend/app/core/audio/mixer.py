"""Deterministic scene mixer (standard library only).

Layers (bottom to top): ambience/room tone, environment, music, foreground SFX, reactions,
dialogue. Ambience and music duck under speech; `silence` windows pull everything except a
faint room tone out, so an intentional pause is heard as silence. The master is padded or
trimmed to exactly the video duration.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import wavio

LAYERS = ("dialogue", "reaction", "sfx", "environment", "ambience", "music")
LEVELS_DB = {"dialogue": -16.0, "reaction": -17.0, "sfx": -21.0, "environment": -36.0, "ambience": -32.0,
             "music": -24.0}
DUCK_DB = {"ambience": -6.0, "environment": -4.0, "music": -9.0}
SILENCE_ROOM_TONE_DB = -52.0
FADE_S = 0.04


def db(x: float) -> float:
    return 10 ** (x / 20.0)


@dataclass
class Clip:
    layer: str
    name: str
    samples: list
    start_s: float
    gain_db: float = 0.0
    rms_normalise: bool = False       # speech: match loudness, not peaks


@dataclass
class MixResult:
    samples: list
    sr: int
    duration_s: float
    peak_dbfs: float
    clipped_samples: int
    layer_rms_dbfs: dict = field(default_factory=dict)
    windows: dict = field(default_factory=dict)


def _rms(x) -> float:
    return math.sqrt(sum(v * v for v in x) / len(x)) if x else 0.0


def to_dbfs(v: float) -> float:
    return 20 * math.log10(v) if v > 1e-9 else -120.0


def mix(clips: list[Clip], duration_s: float, speech: list[tuple[float, float]], silence: list[tuple[float, float]],
        sr: int = wavio.SR) -> MixResult:
    n = int(round(duration_s * sr))
    bus = {k: [0.0] * n for k in LAYERS}

    def gain_curve(layer: str):
        g = [1.0] * n
        if layer in DUCK_DB:
            for a, b in speech:
                for i in range(max(0, int((a - 0.08) * sr)), min(n, int((b + 0.15) * sr))):
                    g[i] = min(g[i], db(DUCK_DB[layer]))
        if layer != "dialogue":
            floor = db(SILENCE_ROOM_TONE_DB - LEVELS_DB.get(layer, -30)) if layer == "ambience" else 0.0
            for a, b in silence:
                ia, ib = int(a * sr), int(b * sr)
                for i in range(max(0, ia), min(n, ib)):
                    ramp = min(1.0, (i - ia) / (FADE_S * sr), (ib - i) / (FADE_S * sr))
                    g[i] = g[i] * (1 - ramp) + floor * ramp
        return g

    for c in clips:
        if c.layer not in bus:
            raise ValueError(f"unknown layer {c.layer}")
        x = c.samples
        if c.rms_normalise:
            r = _rms([v for v in x if abs(v) > 1e-4]) or 1.0
            x = [v * db(-20.0) / r for v in x]       # speech at -20 dBFS RMS before the layer level
            level = db(LEVELS_DB[c.layer] + 20.0 + c.gain_db)
        else:
            level = db(LEVELS_DB[c.layer] + c.gain_db)
        i0 = int(round(c.start_s * sr))
        L = len(x)
        fade = int(FADE_S * sr)
        b = bus[c.layer]
        for j, v in enumerate(x):
            i = i0 + j
            if i < 0 or i >= n:
                continue
            f = min(1.0, (j + 1) / fade, (L - j) / fade) if c.layer in ("ambience", "environment", "music") else 1.0
            b[i] += v * level * f
    master = [0.0] * n
    rms = {}
    for layer in LAYERS:
        g = gain_curve(layer)
        x = [v * gv for v, gv in zip(bus[layer], g)]
        bus[layer] = x
        nz = [v for v in x if abs(v) > 1e-6]
        rms[layer] = round(to_dbfs(_rms(nz)), 1) if nz else -120.0
        for i in range(n):
            master[i] += x[i]
    peak = max((abs(v) for v in master), default=0.0)
    if peak > db(-1.0):                                  # safety trim (deterministic), reported by QC
        k = db(-1.0) / peak
        master = [v * k for v in master]
    clipped = sum(1 for v in master if abs(v) >= 0.999)
    win = {"silence_rms_dbfs": [round(to_dbfs(_rms(master[int(a * sr) + int(FADE_S * sr):int(b * sr) - int(FADE_S * sr)])), 1)
                                for a, b in silence],
           "speech_rms_dbfs": [round(to_dbfs(_rms(master[int(a * sr):int(b * sr)])), 1) for a, b in speech]}
    return MixResult(master, sr, n / sr, round(to_dbfs(max((abs(v) for v in master), default=0.0)), 2), clipped,
                     rms, win)
