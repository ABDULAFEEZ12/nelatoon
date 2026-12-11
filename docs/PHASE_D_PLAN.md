# Phase D: camera-aware look targets and staging (implemented 2026-12-09, 45° limit; render review in baselines/d/)

Re-scoped on 2026-12-09: Phase D is now the camera-aware "cheat" (roadmap item 24, previously part of Phase G).
The roadmap's old Phase D (alive layer, weight, hands) moves to E.

## Problem (measured, A–C baseline)
Face-away angle = horizontal angle between where the head faces and the direction to the camera (0° = into the lens,
90° = profile). In the acting shot the notice target is 106° to Amaka's side, beyond the camera: her face swings
*through* the camera (frame ~37, which reads well) and lands **65° past it** for the whole hold (frames 47–79), so we
see cheek and ear. The canonical shot peaks at 56° only while she looks down at the page turn, and sits at 29° on the look-up.

## Approach: cheat the eyeline, not the mechanics
What film actors do: the eyeline mark is moved toward the lens so the face stays readable. The audience reads
direction from the eyes and head, not from the exact target. Nelatoon does the same *before* the look layer runs, so the
A–C eye → head → chest pipeline is untouched: it just receives a slightly moved target.

1. **D0: solve the camera before animation (pure reorder).** Cameras already depend only on the layout, rest-pose
   heads and root tracks, not on the animation. The compiler order changes from
   characters → animate → lights → camera to characters + root actions → camera → animate → lights.
   This must compile byte-identical graphs (the A–C hash lock proves it).
2. **D1: `core/animation/staging.py`, `cheat_attention()`.** Per frame, using the camera active at that frame:
   - measure the attention target's yaw relative to the direction to the camera;
   - if it exceeds `max_face_away_deg` (45° proposed), compress it with a soft knee (no hard stop, no pops);
   - keep the target's elevation and distance, so look-ups and look-downs are unchanged;
   - only cheat *outward* looks: targets below about −25° elevation (book, page, desk work) are never touched, with a
     10° blend band so nothing pops;
   - deterministic, no randomness.
   Eyes, head, chest, blinks and expression beats all consume the cheated attention, so ordering, springs and settles
   behave exactly as in A–C. On the acting shot this moves the eyeline about 20° toward the lens; the chest's
   "excess beyond 75°" rule then also mostly switches off, so the body stays more open.
3. **D2: staging QC (report only).** A `STAGING <char> <camera>: max face-away N° (limit 45°), cheat up to M°` diagnostic,
   plus a warning when a cheat over 30° was needed (the shot itself is badly staged: a camera or blocking problem to fix
   later, not something to hide).
4. **Switch.** `style.STAGING = {"enabled": True, "max_face_away_deg": 45, "knee_deg": 10, "outward_elevation_deg": -25, ...}`.
   With `enabled: False` the output is the exact A–C graph.

Out of scope for D: moving the camera to the target's side, hands/silhouette checks, director/schema changes,
multi-character eyelines (two characters looking at each other must not be cheated apart; D1 skips targets that are
characters until that is designed).

## Smallest validation
Automated (no render), new `tests/test_staging.py` plus the existing lock:
1. Staging **off**: both test shots compile to the A–C baseline hashes (`tests/fixtures/ac_baseline.json`).
2. Staging **on**, canonical: every keyframe of every object identical to the baseline (the cheat never triggers there:
   its big looks are downward or within the limit). Only new diagnostic lines may differ.
3. Staging **on**, acting:
   - max |face-away| during the hold ≤ 47° (baseline 65°);
   - eyes still lead → head → chest (onset spread ≥ 3 frames);
   - jitter 0;
   - eyes rest ≤ 15° at the hold;
   - no new QC-FAIL / MOTION-WARN;
   - deterministic across runs.

Visual (smallest render): build the acting shot with 3 storyboard stills only (f41 turn, f53 settle, f65 hold), about
4 minutes, set side by side with the same baseline frames. The full acting video (about 45 min) only if those 3 stills look right.
