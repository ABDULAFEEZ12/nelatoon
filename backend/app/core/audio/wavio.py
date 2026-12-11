"""Mono 16-bit PCM WAV helpers (standard library only). Samples are floats in [-1, 1]."""
from __future__ import annotations

import array
import wave
from pathlib import Path

SR = 44100


def write(path: Path, samples, sr: int = SR) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = array.array("h", (max(-32767, min(32767, int(round(s * 32767)))) for s in samples))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(data.tobytes())
    return path


def read(path: Path) -> tuple[list[float], int]:
    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError(f"{path}: only 16-bit PCM is supported")
        n, ch, sr = w.getnframes(), w.getnchannels(), w.getframerate()
        data = array.array("h")
        data.frombytes(w.readframes(n))
    if ch > 1:
        data = array.array("h", (int(sum(data[i:i + ch]) / ch) for i in range(0, len(data), ch)))
    return [v / 32767.0 for v in data], sr


def pcm16_to_float(raw: bytes) -> list[float]:
    data = array.array("h")
    data.frombytes(raw[: len(raw) - len(raw) % 2])
    return [v / 32767.0 for v in data]


def duration(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate())
