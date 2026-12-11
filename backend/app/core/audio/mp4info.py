"""Read track durations from an MP4 (standard library box walker; no ffprobe needed)."""
from __future__ import annotations

import struct
from pathlib import Path

CONTAINERS = {b"moov", b"trak", b"mdia", b"minf", b"stbl", b"edts"}


def _boxes(data: bytes, start: int, end: int):
    i = start
    while i + 8 <= end:
        size, kind = struct.unpack(">I4s", data[i:i + 8])
        hdr = 8
        if size == 1:
            size = struct.unpack(">Q", data[i + 8:i + 16])[0]
            hdr = 16
        elif size == 0:
            size = end - i
        if size < hdr:
            break
        yield kind, i + hdr, i + size
        i += size


def tracks(path: Path) -> list[dict]:
    data = Path(path).read_bytes()
    out = []
    for kind, a, b in _boxes(data, 0, len(data)):
        if kind != b"moov":
            continue
        for k2, a2, b2 in _boxes(data, a, b):
            if k2 != b"trak":
                continue
            info = {}
            for k3, a3, b3 in _boxes(data, a2, b2):
                if k3 != b"mdia":
                    continue
                for k4, a4, b4 in _boxes(data, a3, b3):
                    if k4 == b"mdhd":
                        ver = data[a4]
                        if ver == 1:
                            ts, dur = struct.unpack(">IQ", data[a4 + 20:a4 + 32])
                        else:
                            ts, dur = struct.unpack(">II", data[a4 + 12:a4 + 20])
                        info["duration_s"] = dur / ts if ts else 0.0
                    elif k4 == b"hdlr":
                        info["type"] = data[a4 + 8:a4 + 12].decode("latin-1")
            out.append(info)
    return out
