# Nelatoon baseline — 2026-12-09 (before the visual upgrade)

Recorded before any Phase B+ change. Re-run these checks after every phase; nothing below may regress.

## Environment
- Blender 4.5.17 LTS (portable, `C:/Users/PC/nelavista-tools/...`), `RENDER_ENGINE=EEVEE`, `AI_PROVIDER=anthropic` (key set in `.env`, git-ignored)
- Machine: i5-6440HQ (4C/4T), Intel HD 530 (no Cycles GPU)
- Code: ~4.4k lines Python/JS; no unit tests exist yet (`tests/` empty)

## Results
| Check | Result |
|---|---|
| Smoke plan compile | 30 objects, 48 frames, 1280×720, no issues |
| Mock stories (3 prompts) compile | 98 / 581 / 230 objects, 192 frames, 720×1280, no overlaps/violations/camera problems |
| Dry library plan compile | 691 objects, 16 lights, 120 frames, all 23 relations ok, camera ok |
| AI job `20261209-072419-9604fd` reproducible | recompiled SceneGraph hash `c933040c2a47cddf` == stored (deterministic) |
| Blender build (smoke, scratch dir) | ok, `scene.blend` + 2 stills; enclosed studio, orbit stays inside |
| EEVEE render (2 frames) | ok |
| Cycles render (2 frames, CPU) | ok |
| 9:16 AI pipeline end-to-end | job above: 120 frames 720×1280, 1545.85 s (12.9 s/frame EEVEE), valid MP4 |
| App boot / health / jobs API | ok |

Timings in the Blender rows were taken while another render was running, so they're not performance numbers.

## Known weaknesses at baseline (from rendered frames and user job `20261209-080229-e548a5`)
- Characters are primitive cylinders/spheres; no hands/fingers, eyelids, expressions, hair styles or clothing.
- Head-into-chest self-intersection when looking down; no body self-collision checks.
- Seated characters silently drop `surprised` / `shake_head` (logged only).
- Desk `against` a wall makes the sitter face the wall; camera solver then reports `outside room` (job `...e548a5`).
- Director sometimes picks tighter shots than requested; foreground props (lamp) can crowd frame; occlusion check covers the head only.
- Flat lighting; no rim/key structure, no DoF, no compositing.
- 12.9 s/frame EEVEE at 720×1280 on this PC.

## A–C animation baseline (accepted 2026-12-09, frozen)

Phases A–C (animation foundations; look, blink and face beats; overlap, springs and settle) plus the
fix pass are accepted and frozen. This is the baseline every later phase must not regress.

| Check | Value |
|---|---|
| Tests | 27 passing; `tests/test_ac_baseline.py` locks both test shots to exact graph hashes (`tests/fixtures/ac_baseline.json`) |
| Canonical library shot | `MOTION amaka: onset spread 9.3 f, linear spacing 6.2%, longest dead hold 0 f, jitter 0, settles 2` |
| Acting (notice) shot | `MOTION amaka: onset spread 10.0 f, linear spacing 3.0%, longest dead hold 0 f, jitter 0, settles 3` |
| Reference renders | `baselines/ac/acting_notice.mp4`, `baselines/ac/canonical_library.mp4` (EEVEE preview, 720×1280) |
| Reference stills | `baselines/ac/acting_face_C_vs_final.png`, `baselines/ac/canonical_lookup_final.png` |

Accepted behaviour: eyes lead (about 4 frames), then head, then chest; surprise widens the lids and lifts the brows;
on very large turns the chest takes the part beyond 75° and the eyes rest within about 12° of centre;
look-ups lift over about 10 frames with a blink in transit; interrupted head moves brake rather than finish.

Known and accepted at freeze (not A–C work):
- the character ends large looks turned away from the camera (Phase D: camera-aware look targets and staging);
- heavy upper lids at rest (asset task, see `docs/BACKLOG.md`);
- eyes ride their limit for about 10 frames while the head travels on 100°+ turns (natural);
- the Cycles look differs from the EEVEE preview (lighting tuning task).

## A–D production baseline (Phase D accepted 2026-12-10, frozen)

A–D (animation foundations, look/blink/face beats, overlap/springs/settle, and camera-aware staging) is now
**locked production infrastructure**. No further animation refinement passes until a new phase is approved.

### Locks (all must pass; 38 tests in total at freeze)
| Test | Proves |
|---|---|
| `tests/test_d_baseline.py` | shipping settings (staging ON, 45° limit) compile both test shots to the accepted Phase D graphs (`tests/fixtures/d_baseline.json`), with the same MOTION and STAGING quality lines |
| `tests/test_ac_baseline.py` | staging OFF still reproduces the A–C graphs exactly (`tests/fixtures/ac_baseline.json`) |
| `tests/test_staging.py` | staging-off compatibility, canonical animation untouched by staging, acting hold ≤ 47° from camera with A–C mechanics intact, soft limit never overshoots, determinism |
| `tests/test_animation.py` | A–C motion behaviour (eye → head → chest order, blinks on gaze shifts, motion quality) |

### Fingerprints (SHA-256 of the compiled SceneGraph, job id `baseline`, preview quality, EEVEE)
| Shot | A–C (staging off) | A–D (shipping) |
|---|---|---|
| `canonical_library` | `a808c718524b7a9b92c6be632fc345692879a93fcbf50fb5d61a8e02f5880dcc` | `c90fc93044e0c02c9034d923e3ba138455214aefcdde63fa5b1a2f06424b775d` |
| `acting_notice` | `d28d9c0e0039058a758abf77f3041a3a3c429fd2a330adfbd2896ebf399f7660` | `19937ce14c903853fef4293ec5201f642d0d8dcafddb6a8ac15c479856b6d445` |

The canonical shot's A–D graph differs from A–C only by its `STAGING` diagnostic line: every object, keyframe and
camera is identical (staging never triggers there).

### Quality lines at freeze
- canonical: `MOTION amaka: onset spread 9.3 f, linear spacing 6.2%, longest dead hold 0 f, jitter 0, settles 2`;
  `STAGING amaka: outward looks max face-away 30 deg -> 30 deg (limit 45), eyeline cheated up to 0 deg on 0 frames`
- acting: `MOTION amaka: onset spread 6.7 f, linear spacing 3.1%, longest dead hold 2 f, jitter 0, settles 3`;
  `STAGING amaka: outward looks max face-away 76 deg -> 45 deg (limit 45), eyeline cheated up to 31 deg on 49 frames`
  (plus the expected `STAGING-WARN`: this test target sits far behind the camera's side on purpose)

### Reference renders (`baselines/d/`, EEVEE preview 720×1280)
- `acting_notice.mp4`: verified to be rendered from exactly the fingerprinted graph (all graph sections equal, apart from job id and storyboard frames)
- `canonical_library.mp4`: same file as `baselines/ac/` (identical animation)
- `acting_AC_vs_D.png`, `acting_stills_AC_vs_D.png`, `acting_D_turn.png`, `acting_D_return.png`: review sheets

### Accepted behaviour
Everything in the A–C section, plus:
- outward looks are pulled toward the lens before any body part reacts, so the face holds at or under a 45° three-quarter
  view (acting hold at about 34° from camera instead of 65°); eyes → head → chest order, springs and settles unchanged;
- elevation and distance of looks are kept; reading, page and desk looks (below about −25° to −35°) and looks at other
  characters are never cheated;
- cameras are solved before animation (pure reorder, proven byte-identical);
- the return to the book now swings back through the camera (full face at frames 85–89) before dropping to the page;
- every character gets a `STAGING` diagnostic line, and a `STAGING-WARN` when the eyeline had to move more than 30°.

### Known limitations at freeze (not part of the animation baseline)
- **ASSET-1:** heavy upper lids at rest. A separate asset task in `docs/BACKLOG.md`; it is fixed Blender-side and is not
  an animation change.
- A big eyeline cheat (more than 30°) is reported, not fixed: the real fix is moving the camera or the blocking (not built).
- Eyes ride their limit for about 10 frames while the head travels on 100°+ turns (natural).
- Laptop occludes the torso, round shoulder shapes, elbow touches the desk (asset/layout).
- The Cycles look differs from the EEVEE preview (LOOK-1 in `docs/BACKLOG.md`).
