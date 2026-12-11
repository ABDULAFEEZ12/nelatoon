"""Face system: expressions, blinks, eye targeting, mouth shapes.

The face is a set of independent, reusable controls (no geometry is rebuilt):
  eyes      eye_l/r joint rotation (look direction)
  lids      lid_up_l/r, lid_lo_l/r rotation about X (blink, squint, wide)
  brows     brow_l/r location (raise) + rotation (tilt)
  mouth     shape keys on the mouth mesh: smile, frown, open, wide, O, tight
Expressions are weight sets over these controls, blended over time.
Phoneme-ready: visemes map onto the same mouth keys (see VISEMES).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .. import style

# brow_raise (m), brow_tilt (deg, + = inner ends up / worried), lid_up (deg, + = more closed),
# lid_lo (deg, - = lower lid raised), mouth weights, head (extra pitch, roll) in degrees
EXPRESSIONS: dict[str, dict] = {
    "neutral": {"brow_raise": 0.0, "brow_tilt": 0.0, "lid_up": 0.0, "lid_lo": 0.0, "mouth": {}},
    "focused": {"brow_raise": -0.0015, "brow_tilt": -4.0, "lid_up": 4.0, "lid_lo": -3.0, "mouth": {"tight": 0.3}},
    "happy": {"brow_raise": 0.002, "brow_tilt": 2.0, "lid_up": -2.0, "lid_lo": -4.0, "mouth": {"smile": 0.9}},
    "sad": {"brow_raise": 0.0, "brow_tilt": 14.0, "lid_up": 10.0, "lid_lo": 0.0, "mouth": {"frown": 0.7}},
    "confused": {"brow_raise": 0.003, "brow_tilt": 6.0, "lid_up": 0.0, "lid_lo": -4.0, "mouth": {"tight": 0.4, "frown": 0.2},
                 "asym": 0.004},
    "annoyed": {"brow_raise": -0.002, "brow_tilt": -10.0, "lid_up": 12.0, "lid_lo": -6.0, "mouth": {"tight": 0.7, "frown": 0.3}},
    "angry": {"brow_raise": -0.004, "brow_tilt": -18.0, "lid_up": 6.0, "lid_lo": -10.0, "mouth": {"frown": 0.6, "wide": 0.4}},
    "shocked": {"brow_raise": 0.007, "brow_tilt": 4.0, "lid_up": -14.0, "lid_lo": 6.0, "mouth": {"open": 0.9, "O": 0.5}},
    "surprised": {"brow_raise": 0.0085, "brow_tilt": 3.0, "lid_up": -15.0, "lid_lo": 5.0, "mouth": {"open": 0.5, "O": 0.4}},
    "embarrassed": {"brow_raise": 0.001, "brow_tilt": 10.0, "lid_up": 12.0, "lid_lo": -6.0, "mouth": {"smile": 0.35, "tight": 0.4},
                    "head": (8.0, 6.0)},
    "excited": {"brow_raise": 0.005, "brow_tilt": 3.0, "lid_up": -6.0, "lid_lo": -4.0, "mouth": {"smile": 0.9, "open": 0.4}},
    "tired": {"brow_raise": -0.001, "brow_tilt": 6.0, "lid_up": 24.0, "lid_lo": 0.0, "mouth": {"open": 0.1}, "head": (6.0, 0.0)},
    "suspicious": {"brow_raise": -0.002, "brow_tilt": -8.0, "lid_up": 16.0, "lid_lo": -10.0, "mouth": {"tight": 0.5},
                   "asym": 0.004},
    "worried": {"brow_raise": 0.003, "brow_tilt": 14.0, "lid_up": 0.0, "lid_lo": -3.0, "mouth": {"frown": 0.4, "tight": 0.3}},
    "laughing": {"brow_raise": 0.003, "brow_tilt": 6.0, "lid_up": 22.0, "lid_lo": -14.0, "mouth": {"smile": 1.0, "open": 0.7},
                 "head": (-6.0, 0.0)},
    "deadpan": {"brow_raise": -0.001, "brow_tilt": 0.0, "lid_up": 14.0, "lid_lo": -2.0, "mouth": {"tight": 0.5}},
    "thoughtful": {"brow_raise": 0.0015, "brow_tilt": 5.0, "lid_up": 0.5, "lid_lo": -2.0, "mouth": {"tight": 0.25}},
    # added with the toon-1 character system (comedy reactions); existing entries unchanged
    "smug": {"brow_raise": 0.0, "brow_tilt": -4.0, "lid_up": 16.0, "lid_lo": -6.0, "mouth": {"smile": 0.55, "tight": 0.45},
             "asym": 0.005, "head": (-4.0, 5.0)},
    "shouting": {"brow_raise": -0.003, "brow_tilt": -16.0, "lid_up": -4.0, "lid_lo": -8.0,
                 "mouth": {"open": 1.0, "wide": 0.7, "frown": 0.3}, "head": (-5.0, 0.0)},
    "crying": {"brow_raise": 0.002, "brow_tilt": 18.0, "lid_up": 18.0, "lid_lo": -10.0,
               "mouth": {"frown": 0.9, "open": 0.45, "wide": 0.4}, "head": (6.0, 0.0)},
    "disappointed": {"brow_raise": -0.001, "brow_tilt": 9.0, "lid_up": 16.0, "lid_lo": -3.0,
                     "mouth": {"frown": 0.6, "tight": 0.35}, "head": (5.0, 0.0)},
    "disbelief": {"brow_raise": 0.006, "brow_tilt": 2.0, "lid_up": -10.0, "lid_lo": 4.0, "mouth": {"open": 0.3, "O": 0.3},
                  "asym": 0.004, "head": (-3.0, -6.0)},
    "bored": {"brow_raise": -0.001, "brow_tilt": 2.0, "lid_up": 26.0, "lid_lo": -2.0, "mouth": {"tight": 0.3, "frown": 0.25},
              "head": (4.0, -7.0)},
}
ALIASES = {"panicked": "shocked", "scared": "worried", "thinking": "thoughtful"}

VISEMES = {  # phoneme group -> mouth weights (lip-sync ready)
    "rest": {}, "A": {"open": 0.7, "wide": 0.2}, "E": {"open": 0.35, "wide": 0.6}, "I": {"open": 0.2, "wide": 0.7},
    "O": {"open": 0.5, "O": 0.8}, "U": {"O": 1.0, "open": 0.15}, "MBP": {"tight": 0.8}, "FV": {"open": 0.15, "tight": 0.4},
}

MOUTH_KEYS = ("smile", "frown", "open", "wide", "O", "tight")
LID_UP_REST = 2.0       # degrees: rest upper-lid rotation (just touches the top of the iris)
LID_UP_CLOSED = 52.0
LID_LO_REST = 0.0


def expression(name: str) -> dict:
    name = ALIASES.get(name, name)
    return EXPRESSIONS.get(name, EXPRESSIONS["neutral"])


def blend(a: dict, b: dict, t: float) -> dict:
    out = {}
    for k in ("brow_raise", "brow_tilt", "lid_up", "lid_lo", "asym"):
        out[k] = a.get(k, 0.0) + (b.get(k, 0.0) - a.get(k, 0.0)) * t
    out["mouth"] = {k: a["mouth"].get(k, 0.0) + (b["mouth"].get(k, 0.0) - a["mouth"].get(k, 0.0)) * t for k in MOUTH_KEYS}
    ha, hb = a.get("head", (0.0, 0.0)), b.get("head", (0.0, 0.0))
    out["head"] = (ha[0] + (hb[0] - ha[0]) * t, ha[1] + (hb[1] - ha[1]) * t)
    return out


@dataclass
class ExpressionTrack:
    """Piecewise expression timeline: [(frame, name)] with smooth transitions."""
    default: str = "neutral"
    events: list = field(default_factory=list)   # (start, end, name)
    ramp: int = 6

    def at(self, f: int) -> dict:
        cur = blend(expression("neutral"), expression(self.default), 1.0)   # full key set
        for f0, f1, name in sorted(self.events):
            if f0 - self.ramp <= f <= f1 + self.ramp:
                t_in = min(1.0, max(0.0, (f - (f0 - self.ramp)) / self.ramp))
                t_out = min(1.0, max(0.0, ((f1 + self.ramp) - f) / self.ramp))
                cur = blend(cur, expression(name), _smooth(min(t_in, t_out)))
        return cur


def _smooth(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def _hash(s: str) -> int:
    h = 2166136261
    for ch in s:
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return h


def blink_amount(cid: str, f: int, fps: int, start: int, end: int) -> float:
    """Deterministic natural blinks: 0 = open, 1 = closed."""
    lo, hi = style.CHARACTER["blink_interval"]
    close_f, open_f = style.CHARACTER["blink_frames"]
    h = _hash(cid)
    t = start + int((h % 100) / 100 * lo * fps)
    k = 0
    while t <= end:
        if t - 1 <= f <= t + close_f + open_f:
            if f <= t + close_f:
                return _smooth((f - (t - 1)) / (close_f + 1))
            return 1.0 - _smooth((f - t - close_f) / open_f)
        k += 1
        span = lo + (hi - lo) * (((h >> (k % 24)) % 97) / 96.0)
        t += max(int(span * fps), close_f + open_f + 4)
    return 0.0


def eye_angles(eye_world, target_world, head_R) -> tuple[float, float]:
    """Eye rotation (pitch_down_deg, yaw_left_deg) in the head frame to look at target."""
    from ..geom import mat_vec, norm, sub, transpose
    d = norm(mat_vec(transpose(head_R), sub(target_world, eye_world)))
    # R = Rz(yaw) Rx(pitch): pitch from the vertical component, yaw from the sideways one.
    # (atan2 against the full forward-down distance: no blow-up when looking steeply down)
    pitch = math.degrees(math.asin(max(-1.0, min(1.0, -d[2]))))
    yaw = math.degrees(math.atan2(d[0], math.hypot(d[1], d[2])))
    C = style.CHARACTER
    return (max(-C["eye_pitch_max"], min(C["eye_pitch_max"], pitch)),
            max(-C["eye_yaw_max"], min(C["eye_yaw_max"], yaw)))


def validate_eyes(l: tuple, r: tuple, target_dist: float, eye_dx: float = 0.044) -> list[str]:
    """Catch crossed / wall-eyed / clamped gaze. Natural convergence on a near target is expected."""
    out = []
    C = style.CHARACTER
    conv = r[1] - l[1]          # positive = converging (eyes turned toward each other)
    expected = 2 * math.degrees(math.atan2(eye_dx, max(target_dist, 0.05)))
    if conv - expected > 6.0:
        out.append(f"eyes cross ({conv:.1f} deg vs natural {expected:.1f})")
    elif conv < -3.0:
        out.append(f"eyes diverge by {-conv:.1f} deg")
    if abs(l[0] - r[0]) > 6.0:   # near, off-axis targets legitimately differ a few degrees
        out.append(f"eyes disagree vertically by {abs(l[0] - r[0]):.1f} deg")
    for a in (l, r):
        if abs(a[1]) >= C["eye_yaw_max"] - 1e-6 or abs(a[0]) >= C["eye_pitch_max"] - 1e-6:
            out.append("gaze clamped at the eye limit (target too far to the side: turn the head)")
            break
    return out
