"""Offline, deterministic voice: a buzzy syllable 'voice' with real timing.

It is not speech. It exists so the whole performance pipeline (timing, lip sync, mix,
render, QC) runs and is tested without network, keys or cost. Pitch, speed, energy and
pause style come from the profile, so two characters still sound different.
"""
from __future__ import annotations

import math
from pathlib import Path

from ...core.audio import wavio
from .base import TimedUnit, VoiceClip, VoiceProfile, VoiceProvider

PUNCT_PAUSE = {",": 0.14, ".": 0.2, "?": 0.2, "!": 0.18, ";": 0.15, ":": 0.15, "…": 0.34}
PAUSE_SCALE = {"clipped": 0.7, "normal": 1.0, "drawn_out": 1.25}
EMOTION_PITCH = {"excited": 1.12, "shocked": 1.18, "surprised": 1.12, "angry": 1.05, "shouting": 1.15,
                 "sad": 0.92, "tired": 0.9, "bored": 0.9, "smug": 0.96, "worried": 1.04, "annoyed": 1.0}


class MockVoiceProvider(VoiceProvider):
    name = "mock"

    def _synthesize(self, text: str, profile: VoiceProfile, emotion: str, out_wav: Path) -> VoiceClip:
        sr = wavio.SR
        sp = max(0.6, min(profile.speed, 1.4))
        ps = PAUSE_SCALE.get(profile.pause_style, 1.0)
        t = 0.04
        chars = []
        norm = text.replace("...", "…")
        for ch in norm:
            if ch in PUNCT_PAUSE:
                d = PUNCT_PAUSE[ch] * ps
            elif ch == " ":
                d = 0.05 / sp
            else:
                d = (0.07 if ch.lower() in "aeiou" else 0.05) / sp
            chars.append(TimedUnit(ch, round(t, 4), round(t + d, 4)))
            t += d
        dur = t + 0.08
        n = int(dur * sr)
        out = [0.0] * n
        f0 = profile.pitch_hz * EMOTION_PITCH.get(emotion, 1.0)
        amp = 0.25 + 0.25 * profile.energy
        for c in chars:
            if not c.text.strip() or c.text in PUNCT_PAUSE:
                continue
            vowel = c.text.lower() in "aeiou"
            i0, i1 = int(c.start * sr), min(n, int(c.end * sr))
            L = max(1, i1 - i0)
            for i in range(i0, i1):
                u = (i - i0) / L
                env = math.sin(math.pi * u) ** (0.6 if vowel else 1.5) * (1.0 if vowel else 0.45)
                tt = i / sr
                f = f0 * (1 + 0.04 * math.sin(2 * math.pi * 5.5 * tt)) * (1 + 0.08 * (1 - u) * profile.emotional_range)
                ph = 2 * math.pi * f * tt
                s = math.sin(ph) + 0.5 * math.sin(2 * ph) + 0.25 * math.sin(3 * ph) + 0.12 * math.sin(5 * ph)
                out[i] += amp * env * s / 1.87
        wavio.write(out_wav, out, sr)
        return VoiceClip(path=out_wav, sample_rate=sr, duration_s=n / sr, chars=chars, provider=self.name)
