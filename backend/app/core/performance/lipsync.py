"""Voice-driven mouth performance: a post-pass on the solver's mouth shape keys.

Runs only for scenes that carry voice timing (a Performance). Inside each voiced beat the
speaker's mouth keys `open / wide / O / tight` follow the voice's character timing through
the shared viseme table (characters/face.VISEMES); expression keys (smile, frown) and
everything outside speech stay exactly as the frozen solver produced them. Stylised, not
phonetic: readable mouth shapes on a phone, one frame ahead of the audio.
"""
from __future__ import annotations

from ..characters import face as F
from ..scene_graph import ShapeKeyFrame

SPEECH_KEYS = ("open", "wide", "O", "tight")
LEAD_S = 0.04           # mouth shapes land slightly before the sound (reads as in sync)


def viseme_for(ch: str) -> dict:
    c = ch.lower()
    if c in "a":
        return F.VISEMES["A"]
    if c in "e":
        return F.VISEMES["E"]
    if c in "iy":
        return F.VISEMES["I"]
    if c in "o":
        return F.VISEMES["O"]
    if c in "uw":
        return F.VISEMES["U"]
    if c in "mbp":
        return F.VISEMES["MBP"]
    if c in "fv":
        return F.VISEMES["FV"]
    if c.isalpha():
        return {"open": 0.3, "wide": 0.15}
    return {}


def weights_at(t: float, chars: list, energy: float, emphasis: list) -> dict:
    hit = next((c for c in chars if c["start"] <= t < c["end"]), None)
    if hit is None:
        return {}
    v = dict(viseme_for(hit["text"]))
    amp = 0.65 + 0.55 * energy
    if any(abs(t - e["time"]) < 0.25 for e in emphasis):
        amp *= 1.3
    return {k: min(1.0, val * (amp if k != "tight" else 1.0)) for k, val in v.items()}


def apply(objects: dict, perf, fps: int) -> list[str]:
    report = []
    for tb in perf.beats:
        if tb.kind == "pause" or not tb.chars:
            continue
        mouth = objects.get(f"char_{tb.character}_mouth")
        if mouth is None:
            report.append(f"LIPSYNC-WARN {tb.character}: no mouth part")
            continue
        keyed = {k.frame: dict(k.values) for k in mouth.shape_keys}
        f0 = 1 + int(tb.start * fps) - 1
        f1 = 1 + int(tb.end * fps) + 2
        raw = {}
        for f in range(max(1, f0), f1 + 1):
            t = (f - 1) / fps + LEAD_S
            a = weights_at(t, tb.chars, tb.energy, tb.emphasis)
            b = weights_at(t + 0.5 / fps, tb.chars, tb.energy, tb.emphasis)
            raw[f] = {k: 0.5 * (a.get(k, 0.0) + b.get(k, 0.0)) for k in SPEECH_KEYS}
        frames = sorted(raw)
        for i, f in enumerate(frames):         # 3-tap smoothing: no single-frame pops
            nb = [raw[frames[j]] for j in (i - 1, i, i + 1) if 0 <= j < len(frames)]
            w = {k: sum(n[k] for n in nb) / len(nb) for k in SPEECH_KEYS}
            base = keyed.get(f) or _nearest(keyed, f)
            out = dict(base)
            for k in ("open", "wide", "O"):
                out[k] = round(min(1.0, max(base.get(k, 0.0) * 0.4, w[k])), 3)
            out["tight"] = round(min(1.0, max(w["tight"], base.get("tight", 0.0) * (1 - w["open"]))), 3)
            keyed[f] = out
        mouth.shape_keys = [ShapeKeyFrame(frame=f, values=keyed[f]) for f in sorted(keyed)]
        report.append(f"LIPSYNC {tb.character} {tb.id}: frames {max(1, f0)}-{f1}, {len(tb.words)} words, "
                      f"{len(tb.emphasis)} emphasis")
    return report


def _nearest(keyed: dict, f: int) -> dict:
    if not keyed:
        return {}
    prev = [k for k in keyed if k <= f]
    return dict(keyed[max(prev)] if prev else keyed[min(keyed)])
