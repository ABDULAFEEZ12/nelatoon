"""Motion-quality diagnostics: measure *how* a character moves, not just where.

Works on the keyed joint quaternions (frame -> [w, x, y, z]). Reports:
- simultaneity: do eyes, head, neck and chest all start moving on the same frame after an
  action begins? (the classic procedural tell). Lower spread = more robotic.
- linear spacing: share of moving frames with near-constant speed (no ease in/out).
- dead holds: longest stretch where the whole upper body is perfectly still.
- jitter: rapid speed oscillations (2-4 frame period) above a threshold.
- settle: how many moves end with a small reversal (overshoot + settle) — expected > 0
  once follow-through exists.
"""
from __future__ import annotations

import math

GROUPS = {"eyes": ("eye_l", "eye_r"), "head": ("head",), "neck": ("neck",), "chest": ("spine",)}
MOVING = 0.25          # deg/frame: above this a part is "moving"
STILL = 0.04           # deg/frame: below this a part is "still"


def _angle(q1, q2) -> float:
    d = min(1.0, abs(sum(a * b for a, b in zip(q1, q2))))
    return math.degrees(2 * math.acos(d))


def speeds(series: dict) -> dict:
    """{frame: quaternion} -> {frame: deg per frame} (between consecutive keys)."""
    fs = sorted(series)
    out = {}
    for a, b in zip(fs, fs[1:]):
        out[b] = _angle(series[a], series[b]) / max(1, b - a)
    return out


def _qmul(a, b):
    w1, x1, y1, z1 = a
    w2, x2, y2, z2 = b
    return [w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2, w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
            w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2]


def _world_head(joint_quats: dict) -> dict:
    chain = [joint_quats.get(j) for j in ("spine", "neck", "head")]
    if not all(chain):
        return {}
    fs = sorted(set(chain[0]) & set(chain[1]) & set(chain[2]))
    return {f: _qmul(_qmul(chain[0][f], chain[1][f]), chain[2][f]) for f in fs}


def analyse(joint_quats: dict, events: list[int], fps: int = 24) -> dict:
    sp = {j: speeds(q) for j, q in joint_quats.items() if q}
    m: dict = {}
    # simultaneity: first frame each group crosses MOVING within 18 frames after each event
    spreads = []
    for e in events:
        onsets = {}
        for g, joints in GROUPS.items():
            for j in joints:
                s = sp.get(j, {})
                before = sorted(v for f, v in s.items() if e - 12 <= f < e) or [0.0]
                base = before[len(before) // 2]                 # this part's own idle motion level
                thr = max(0.6, 2.5 * base)                      # an onset is a clear rise above idle
                for f in sorted(s):
                    if e <= f <= e + 24 and s[f] > thr:
                        onsets[g] = min(onsets.get(g, f), f)
                        break
        if len(onsets) >= 2:
            spreads.append(max(onsets.values()) - min(onsets.values()))
    m["onset_spread_frames"] = round(sum(spreads) / len(spreads), 1) if spreads else None
    # linear spacing on head + chest
    lin = tot = 0
    for j in ("head", "spine", "neck"):
        s = sp.get(j, {})
        fs = sorted(s)
        for a, b in zip(fs, fs[1:]):
            if s[b] > MOVING:
                tot += 1
                if abs(s[b] - s[a]) < 0.04 * s[b]:
                    lin += 1
    m["linear_spacing_pct"] = round(100 * lin / tot, 1) if tot else 0.0
    # dead holds
    frames = sorted(set().union(*[set(v) for v in sp.values()])) if sp else []
    run = best = 0
    for f in frames:
        still = all(sp[j].get(f, 0.0) < STILL for j in ("head", "neck", "spine", "eye_l") if j in sp)
        run = run + 1 if still else 0
        best = max(best, run)
    step = (frames[1] - frames[0]) if len(frames) > 1 else 1
    m["longest_dead_hold_frames"] = best * step
    # jitter: speed sign flips of acceleration in quick succession with real amplitude.
    # The head is judged in world space (spine * neck * head): what the viewer sees. In local space
    # a head that holds still while the chest unwinds under it would read as a false jitter.
    jit = 0
    world = _world_head(joint_quats)
    for j, s in (("head", speeds(world) if world else sp.get("head", {})),
                 ("neck", sp.get("neck", {})), ("spine", sp.get("spine", {}))):
        fs = sorted(s)
        acc = [s[b] - s[a] for a, b in zip(fs, fs[1:])]
        for x, y, z in zip(acc, acc[1:], acc[2:]):
            if x * y < 0 and y * z < 0 and min(abs(x), abs(y), abs(z)) > 0.6:
                jit += 1
    m["jitter_events"] = jit
    # settles: head yaw/pitch speed dips to ~0 then a small reverse move within 10 frames of stopping
    hs = sp.get("head", {})
    fs = sorted(hs)
    settles = 0
    for i in range(2, len(fs) - 3):
        if hs[fs[i - 1]] > 1.0 and hs[fs[i]] < 0.3 * hs[fs[i - 1]] and any(hs[f] > 0.2 for f in fs[i + 1:i + 4]):
            settles += 1
    m["settle_events"] = settles
    return m


def report(cid: str, m: dict) -> list[str]:
    out = [f"MOTION {cid}: onset spread {m['onset_spread_frames']} f, linear spacing {m['linear_spacing_pct']}%, "
           f"longest dead hold {m['longest_dead_hold_frames']} f, jitter {m['jitter_events']}, settles {m['settle_events']}"]
    if m["onset_spread_frames"] is not None and m["onset_spread_frames"] < 1.5:
        out.append(f"MOTION-WARN {cid}: eyes/head/neck/chest start moving together (robotic); add leads/lags")
    if m["longest_dead_hold_frames"] > 36:
        out.append(f"MOTION-WARN {cid}: dead hold of {m['longest_dead_hold_frames']} frames (character looks frozen)")
    if m["jitter_events"] > 3:
        out.append(f"MOTION-WARN {cid}: jittery motion ({m['jitter_events']} events)")
    return out
