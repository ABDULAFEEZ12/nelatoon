"""Phase B/C behaviour layers: turn one intent ("attention goes there") into
per-body-part motion with professional timing.

    eyes   saccade first (fast, tiny overshoot), micro-saccades during holds,
           reading = fixations + jumps along the text, line returns
    head   ignores small eye moves (dead-zone), follows big ones a few frames later,
           eased by a spring (slight overshoot, settle) and dips on the arc of a turn
    neck   leads the head by a frame (successive breaking)
    chest  yaws a fraction of the head turn, later and softer
    blinks spontaneous + on large gaze shifts + on thought changes
    face   expression beats: brows lead, lids follow, mouth last
All deterministic: seeded by character id.
"""
from __future__ import annotations

import math
import random

from .. import style
from ..geom import add, mul, norm, sub
from .channels import Track
from .curves import Ease, progress


def _rng(cid: str, salt: str) -> random.Random:
    h = 2166136261
    for ch in f"{cid}:{salt}":
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return random.Random(h)


def angle_between(origin, a, b) -> float:
    va, vb = norm(sub(a, origin)), norm(sub(b, origin))
    d = max(-1.0, min(1.0, sum(x * y for x, y in zip(va, vb))))
    return math.degrees(math.acos(d))


def reading_fixations(cid: str, f0: int, f1: int, fps: int, point_fn) -> dict:
    """Saccadic reading: fixation points along lines of text. point_fn(x, y) -> world point on the page."""
    A = style.ANIMATION["reading"]
    rng = _rng(cid, f"read{f0}")
    out = {}
    f = f0
    line = 0
    x = -A["line_len"] / 2
    while f <= f1:
        dur = max(3, int(rng.uniform(*A["fixation_s"]) * fps))
        p = point_fn(x, 0.06 - line * 0.012)
        for k in range(f, min(f + dur, f1 + 1)):
            out[k] = p
        f += dur
        x += A["line_step"] * rng.uniform(0.8, 1.25)
        if x > A["line_len"] / 2:                       # return sweep to the next line
            x = -A["line_len"] / 2 + rng.uniform(0.0, 0.015)
            line = (line + 1) % 6
    return out


def saccadic(attention: Track, origin: Track, cid: str, fps: int, events: list) -> tuple[Track, list]:
    """Eye target: holds a fixation, jumps (saccade) when attention moves away, follows smooth
    slow motion (pursuit), adds micro-saccades during long holds. Returns (track, big_shift_frames)."""
    S, M = style.ANIMATION["saccade"], style.ANIMATION["micro_saccade"]
    rng = _rng(cid, "micro")
    out = Track(attention.f0, attention.f1, attention.at(attention.f0))
    fix = attention.at(attention.f0)
    move = None                 # (start, end, from, to)
    big = []
    next_micro = attention.f0 + int(rng.uniform(*M["interval_s"]) * fps)
    micro_off = [0.0, 0.0, 0.0]
    prev_att = fix
    for f in range(attention.f0, attention.f1 + 1):
        att = attention.at(f)
        o = origin.at(f)
        speed = angle_between(o, prev_att, att)
        prev_att = att
        if move is None:
            gap = angle_between(o, fix, att)
            if speed < 1.2 and gap < 2.5:          # smooth pursuit of slow motion
                fix = att
            elif gap >= 0.8:
                frames = S["frames"] + int(gap / 25.0)
                move = (f, f + frames, fix, att)
                if gap > style.ANIMATION["blink"]["on_turn_deg"]:
                    big.append(f)
                micro_off = [0.0, 0.0, 0.0]
        if move is not None:
            s0, s1, a, b = move
            b = att if angle_between(o, b, att) < 2.5 else b
            p = progress((f - s0) / max(1, s1 - s0), Ease(S["ease_in"], S["ease_out"], overshoot=S["overshoot"]))
            fix_now = angular_lerp(o, a, b, p)
            if f >= s1:
                fix, move = b, None
                fix_now = b
                next_micro = f + int(rng.uniform(*M["interval_s"]) * fps)
        else:
            fix_now = fix
            if f >= next_micro:                    # micro-saccade: tiny jump, then hold
                d = length3(sub(fix, o))
                r = math.radians(M["deg"]) * d
                micro_off = [rng.uniform(-r, r), rng.uniform(-r, r) * 0.5, rng.uniform(-r, r) * 0.6]
                next_micro = f + int(rng.uniform(*M["interval_s"]) * fps)
            fix_now = add(fix, micro_off)
        out.set(f, fix_now)
    return out, big


def to_angles(origin, point) -> list:
    """World point -> [yaw_deg (about Z, 0 = -Y), elevation_deg, distance] seen from origin."""
    v = sub(point, origin)
    d = length3(v) or 1e-6
    return [math.degrees(math.atan2(v[0], -v[1])), math.degrees(math.asin(max(-1.0, min(1.0, v[2] / d)))), d]


def from_angles(origin, a) -> list:
    yaw, el, d = math.radians(a[0]), math.radians(a[1]), a[2]
    return [origin[0] + d * math.cos(el) * math.sin(yaw), origin[1] - d * math.cos(el) * math.cos(yaw),
            origin[2] + d * math.sin(el)]


def angular_lerp(origin, a, b, p) -> list:
    """Interpolate between two look points by direction (rotation), not along the straight line."""
    A, B = to_angles(origin, a), to_angles(origin, b)
    dy = (B[0] - A[0] + 180.0) % 360.0 - 180.0
    return from_angles(origin, [A[0] + dy * p, A[1] + (B[1] - A[1]) * p, A[2] + (B[2] - A[2]) * p])


def length3(v) -> float:
    return math.sqrt(sum(x * x for x in v))


def _retarget(tr: Track, cur: tuple, f: int, old_goal: list, new_goal: list, ease: Ease) -> None:
    """Redirect a move in flight from frame f on. Frames before f are never touched (no rewriting
    history), and the correction grows from 0 at f to 1 at the move's end, so there is no jump."""
    c0, c1 = cur
    span = max(1, c1 - c0)
    pf = progress((f - c0) / span, ease)
    delta = [n - o for n, o in zip(new_goal, old_goal)]
    for t in range(f, tr.f1 + 1):
        pt = progress((t - c0) / span, ease) if t <= c1 else 1.0
        w = (pt - pf) / (1.0 - pf) if 1.0 - pf > 1e-6 else 1.0
        tr.set(t, [v + d * w for v, d in zip(tr.at(t), delta)])


def _brake(tr: Track, f: int, tau: float = 2.0) -> None:
    """Abort a move in flight at frame f: keep the current velocity but let it die out within
    ~2*tau frames, then hold. Frames before f are untouched."""
    here, prev = tr.at(f), tr.at(f - 1)
    vel = [h - p for h, p in zip(here, prev)]
    for t in range(f + 1, tr.f1 + 1):
        k = tau * (1.0 - math.exp(-(t - f) / tau))
        tr.set(t, [h + v * k for h, v in zip(here, vel)])


def _layer_move(tr: Track, start: int, end: int, target: list, ease: Ease) -> None:
    """Add a move on top of whatever is already scheduled from `start` on: a move still in flight
    finishes on its own while the new one eases in, so speed never drops to zero between them.
    With nothing in flight this is exactly a plain move from the current value."""
    base_end = tr.at(tr.f1)
    delta = [t - b for t, b in zip(target, base_end)]
    span = max(1, end - start)
    for t in range(start, tr.f1 + 1):
        p = progress((t - start) / span, ease) if t <= end else 1.0
        tr.set(t, [v + d * p for v, d in zip(tr.at(t), delta)])


def head_follow(attention: Track, origin: Track, fps: int, drift_seed: str) -> Track:
    """Head target, animated in *angle space* (yaw / elevation / distance seen from the head):
    ignores small attention shifts (the eyes cover them); for big shifts it starts `lag_frames`
    after the eyes and travels with a designed eased move whose length scales with the angle
    (slow-in, slow-out, small overshoot); a light spring adds settle; plus a living drift."""
    H = style.ANIMATION["head"]
    sp = style.ANIMATION["springs"]["head"]
    ang = Track(attention.f0, attention.f1, to_angles(origin.at(attention.f0), attention.at(attention.f0)))
    goal = ang.at(attention.f0)
    pending = None
    cur = None                             # the designed move in progress: (start, end, ease)
    ease = Ease(H["ease_in"], H["ease_out"], overshoot=H["overshoot"])
    for f in range(attention.f0, attention.f1 + 1):
        a = to_angles(origin.at(f), attention.at(f))
        busy = cur is not None and f <= cur[1]
        a[0] = goal[0] + ((a[0] - goal[0] + 180.0) % 360.0 - 180.0)
        gap = math.hypot(a[0] - goal[0], a[1] - goal[1])
        if busy:
            if gap > H["threshold_deg"]:   # a genuinely new look: the eyes lead again, then a fresh move;
                # start it before the old move fully stops (no stop-start), keeping >= 2 frames of eye lead
                pending = max(f + 2, min(f + H["lag_frames"], cur[1] - 2))
                _brake(ang, f)             # the old move is abandoned: brake it, don't finish it
                cur = None
            elif gap > 0.5:                # small drift of the target: bend the rest of the move, keep the past
                _retarget(ang, cur, f, goal, a, ease)
                goal = a
            continue
        if pending is None and gap > H["threshold_deg"]:
            pending = f + H["lag_frames"]
        elif pending is None and gap > H["threshold_deg"] * 0.35:
            goal = [g + (x - g) * 0.04 for g, x in zip(goal, a)]      # drift slowly toward small offsets
            ang.move(f, f, goal)
        if pending is not None and f >= pending:
            now = ang.at(f)
            dy, dp = abs(a[0] - now[0]), abs(a[1] - now[1])
            dur = max(H["min_turn_frames"], int(round(max(H["turn_frames_per_10deg"] * dy,
                                                          H["pitch_frames_per_10deg"] * dp) / 10.0)))
            # overshoot is a fraction of the move, capped in degrees: a big turn settles, it doesn't swing back
            os_ = min(H["overshoot"], H.get("overshoot_max_deg", 2.5) / max(math.hypot(dy, dp), 1e-6))
            _layer_move(ang, f, f + dur, a, Ease(H["ease_in"], H["ease_out"], overshoot=os_))
            goal, pending, cur = a, None, (f, f + dur)
    ang = ang.followed(fps, sp["freq"], sp["zeta"], sp.get("response", 0.0))
    A = style.ANIMATION["alive"]
    rng = _rng(drift_seed, "drift")
    p1, p2 = rng.uniform(0, 6.28), rng.uniform(0, 6.28)
    tr = Track(attention.f0, attention.f1, attention.at(attention.f0))
    for f in range(attention.f0, attention.f1 + 1):
        t = f / fps
        y, el, d = ang.at(f)
        y += A["head_drift_deg"] * math.sin(2 * math.pi * A["drift_hz"] * t + p1)          # moving hold
        el += A["head_drift_deg"] * 0.7 * math.sin(2 * math.pi * A["drift_hz"] * 0.73 * t + p2)
        tr.set(f, from_angles(origin.at(f), [y, el, d]))
    return tr


def triggered_blinks(cid: str, f0: int, f1: int, fps: int, triggers: list) -> Track:
    """Spontaneous blinks + blinks on big gaze shifts / thought changes (no double blinks)."""
    from ..characters import face as F
    B = style.ANIMATION["blink"]
    close_f, open_f = style.CHARACTER["blink_frames"]
    tr = Track(f0, f1, 0.0)
    trig = sorted(set(triggers))
    for f in range(f0, f1 + 1):
        v = 0.0
        near = any(abs(f - t) < B["min_gap_frames"] for t in trig)
        if not near:
            v = F.blink_amount(cid, f, fps, f0, f1)
        for t in trig:
            if t - 1 <= f <= t + close_f + open_f + 1:
                if f <= t + close_f:
                    v = max(v, min(1.0, (f - (t - 1)) / (close_f + 1)) ** 0.8)
                else:
                    v = max(v, 1.0 - (f - t - close_f) / (open_f + 1.5))
        tr.set(f, max(0.0, min(1.0, v)))
    return tr
