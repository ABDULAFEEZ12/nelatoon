# Nelatoon animation intelligence — study, audit and plan

Status: proposal for approval. No code has been changed.

## Sources and what they actually gave us

| Source | What was accessible | What it contributes |
|---|---|---|
| Blender Studio, *Animation Fundamentals* | Public outline only (lessons are behind a membership) | The learning order professionals use: bouncing ball → drag and follow-through (single swing) → personality (single jump) → walking biped → basic body mechanics (jump) → advanced body mechanics (**weight shift**) → pantomime → acting. Each step is a fully animated shot broken down into its key steps. |
| Blender Studio, *Character Animation* | Public outline only | Its parts: animation feedback (critique), Blender animation workflow, rigging for animators, pose library and selection-set tools. Animation is treated as a workflow plus critique loop, not as formulas. |
| Blender Studio, *Stylized Character Workflow* (Julien Kaspar) | Public outline only | A chapter dedicated to **Expression Testing** *before* clean topology. The face is designed so it can act. |
| Joey Carlino, *Character Animation for Impatient People* | Description and chapter list (transcript not accessible) | Workflow: get a good rig → mocap as reference → **posing and keyframing** → dope sheet / **graph editor** → actions → auto-keying ("record natural motion") → pose library → **wiggle bones** (automatic secondary motion) → workflow. Points to Mark Masters' and Wade Neistadt's pose-to-pose workflow videos. |

The detailed principles below are standard professional animation craft: the classic twelve principles, body mechanics, and acting and eye conventions used across the industry. They are expressed in our own terms. Where a principle is not from the sources above, it comes from that general craft knowledge, not from any one artist.

**The common thread across all four sources:** professionals work **pose-to-pose**. They block a few strong key poses (stepped), add breakdowns that define arcs and spacing, then spline and polish curves, layering overlap and secondary motion last. The motion is *designed in poses and timing*, not computed as continuous functions. That is exactly what our system currently does not do.

---

## 1. Principle-by-principle audit

Columns: **Pro practice** = what animators do · **Nelatoon now** = what our code does (`core/characters/human.py`, `face.py`, `camera.py`) · **Missing** · **Primitive?** · **Procedural route** (within the current architecture).

| # | Principle | Pro practice | Nelatoon now | Missing | Primitive? | Procedural route |
|---|---|---|---|---|---|---|
| 1 | **Timing** | Number of frames per action is a character choice (fast = surprise, slow = tired). | Fixed durations from the plan; same timing for everyone. | Per-character tempo, per-emotion timing. | Yes: `Tempo` modifier | Character definition gets `acting.tempo`; behaviours scale their beat lengths by tempo × emotion factor. |
| 2 | **Spacing** | Where in-betweens fall: clustered near keys = slow in/out; even = mechanical. | `smoothstep` everywhere, or linear sines. | Varied spacing profiles (fast-out/slow-in, accelerate, hit). | Yes: `Curve` profiles | `curves.py`: library of spacing functions (ease_in, ease_out, fast_in_slow_settle, hit, drift). |
| 3 | **Anticipation** | A small opposite move before the main move (look down before looking up, inhale before speaking). | None. | Pre-moves. | Yes: part of every `Move` | Every move can declare `anticipate=(amount, frames)`; the curve dips opposite before travelling. |
| 4 | **Follow-through** | Parts keep going after the main body stops, then come back. | None: all joints stop together. | Overshoot + return. | Yes: `Spring` layer | A second-order (spring-damper) filter on each channel's target produces overshoot and settle automatically. |
| 5 | **Overlapping action** | Parts start and stop at different times (successive breaking of joints: hips → chest → neck → head). | Every joint is keyed from the same formula at the same frame, so motion is simultaneous. This is the #1 cause of the "procedural" look. | Lag down the hierarchy. | Yes: `Overlap` offsets | Per-channel delay + spring stiffness from `style.ANIMATION` (head lags chest by 2–4 frames, hands lag forearms, braids lag head). |
| 6 | **Weight shifts** | Weight moves over the support before a body part can move freely; seated people shift hips and lean on elbows. | Seated: static hips; standing: root bob only. | Centre-of-mass logic. | Yes: `WeightShift` | Seated: pelvis/spine micro-shifts toward the working hand during reaches; standing: hips over the planted foot, opposite shoulder drop. |
| 7 | **Arcs** | Natural motion travels on arcs, never straight lines. | Hand paths are straight lerps with a small sine lift; head moves straight in angle space. | Arc-shaped paths. | Yes: built into `Move` | Hand and head targets interpolate along a quadratic arc (control point lifted/offset), not a lerp. |
| 8 | **Ease in / ease out** | Slow into and out of key poses, with *different* amounts on each side. | Symmetric smoothstep. | Asymmetric eases. | Part of `Curve` | Curve functions take separate in/out weights. |
| 9 | **Posing** | Strong, readable key poses; clear line of action; avoid symmetrical "twinned" poses. | Poses are computed from IK targets only; nothing designs the pose. | A pose library and a line of action. | Yes: `PoseLibrary` | Named poses (reading_lean, thinking_chin, slumped, alert) as joint-offset sets layered over IK. |
| 10 | **Silhouette** | Pose reads in black only; limbs away from the body. | Not checked. | Silhouette check. | QC check | QC renders nothing; it projects joints into camera space and flags arms overlapping the torso outline or hands hidden behind the head. |
| 11 | **Eye leads** | Eyes move first (a fast saccade, 2–4 frames), the head follows 3–8 frames later, the body later still. | Eyes and head aim at the same target on the same frame. | Lead and lag. | Yes: `Look` behaviour | `Look(target)` produces: blink-on-turn (for big moves) → saccade → head turn delayed and eased → torso settle. |
| 12 | **Head/eye coordination** | Eyes do the small moves; the head only follows for large ones. Eyes *counter-rotate* to stay on target while the head moves (VOR). | Head takes a fixed share of every move. | Threshold + counter-rotation. | Part of `Look` | Head follows only beyond ~10–15°; eyes are re-solved every frame against the moving head, so they stay locked on target. |
| 13 | **Hand and arm coordination** | The hand leads with the wrist on reaches, drags on returns; fingers change shape on contact. | Wrist is solved to lie flat; finger pose is fixed per scene. | Wrist lead/drag, finger states. | Yes: `Reach`/`Grip` | Wrist rotation gets a lead on the way out and a drag on the way back; hand mesh gets 3–4 finger-pose variants (rest, reach, pinch, grip) swapped at contact. |
| 14 | **Secondary motion** | Hair, clothing and small parts react to the main motion (Joey Carlino's "wiggle bones"). | Braids and clothes are rigid. | Hair sway, sleeve and skirt lag. | Yes: `Jiggle` | Hair and accessory joints driven by the spring filter from the head's motion (procedural wiggle bones). |
| 15 | **Body mechanics** | Physically plausible support, push-off, balance and momentum (the fundamentals course builds up to jump and weight shift). | Walks are a root lerp with a bob; feet slide. | Foot planting, contact/passing poses. | Yes: `Locomotion` | Step planner with planted feet (foot lock during contact), hip rise and fall, arm counter-swing; IK keeps feet on the floor. |
| 16 | **Contact with objects** | Contacts are locked; the body moves around the contact. | IK hits targets per frame (good), but there are no contact windows. | Contact windows. | Yes: `Contact` | Contact windows (start, end, world anchor) feed the IK; QC measures slip during windows. |
| 17 | **Balance** | Centre of mass over the support base. | Not modelled. | Centre-of-mass check. | QC + `WeightShift` | Approximate CoM from segment masses; flag when it leaves the support polygon (standing). |
| 18 | **Settling** | After a move the body overshoots slightly and settles over 4–10 frames; nothing stops dead. | Moves stop exactly. | Settle. | From `Spring` | Comes free with the spring layer: tuned damping gives one small overshoot. |
| 19 | **Facial acting** | Expression changes are *beats*: eyes and brows change first, the mouth follows; asymmetry; blinks at thought changes. | Expressions blend over a fixed 6-frame ramp, all controls together. | Beat structure, offsets. | Yes: `ExpressionChange` | Brows lead by 2 frames, the mouth lags by 2–3, plus an optional blink on the change; a slight asymmetry per character. |
| 20 | **Micro-movements** | "Moving holds": a character is never perfectly still (breath, tiny head drift, eye micro-saccades). | Breathing sine on the spine, a reading scan. | Eye micro-saccades, head drift, shoulder breath. | Yes: `Alive` layer | Deterministic low-frequency noise per character on head, chest and shoulders; micro-saccades every 0.5–2 s while reading or thinking. |
| 21 | **Intentional asymmetry** | Break twins: one hand higher, one shoulder lower, head tilt, one brow. | Perfectly mirrored rest poses, symmetric expressions (only two use "asym"). | Asymmetry. | Yes, in `PoseLibrary` and `ExpressionChange` | Per-character asymmetry signature (which brow is more mobile, head tilt bias, dominant hand) in the character definition. |
| 22 | **Gesture** | Hand and arm shapes that support intent (point, shrug, palm-up explain). | Only `point`/`wave` as root wiggles. | A gesture library. | Yes: `Gesture` | Gestures = arm IK target paths + finger pose + timing, relative to the chest. |
| 23 | **Acting choices** | Think *why*: what the character wants, the beat change, specific behaviour (Amaka hides her panic, Tunde exaggerates). | Actions are generic verbs. | Intent and beats. | Yes: `Behaviour` / `Beat` | Behaviours (notice, realise, hesitate, react, recover) compose primitives; character `acting` traits pick variants. |
| 24 | **Camera-aware posing** | Poses are cheated to camera: open the face, separate silhouettes, favour three-quarter. | Posing ignores the camera. | Cheating. | Yes: `Cheat` pass | After the camera solve, a refinement pass yaws head/torso a few degrees toward the lens and nudges hands off the face silhouette. |
| 25 | **Graph editor polish** | Clean curves: no jitter, purposeful eases, removing extra keys; look at velocity. | Dense keys every 2 frames from formulas (Bezier between them). | Curve analysis. | QC + key reduction | Motion QC computes per-channel velocity and acceleration: flags constant-velocity stretches (robotic), simultaneous starts (twinning in time), dead holds, jitter. Optionally reduce keys to extremes and breakdowns with tuned handles. |
| 26 | **Avoiding robotic motion** | Combination of all of the above plus reference (mocap or video) and critique. | — | — | — | The architecture below makes these the default, not an afterthought. |

---

## 2. Current gaps (summary)

1. **Simultaneity.** Every joint moves on the same frame with the same curve shape. This is the biggest procedural tell.
2. **No lead and lag between eyes, head and torso.** Eyes and head aim together.
3. **No anticipation, overshoot or settle.** Motions start and stop dead.
4. **No pose design.** Poses fall out of IK; there's no key-pose or line-of-action layer and no asymmetry.
5. **No behaviour layer.** The director sends verbs (`look_up`), not intentions (`notices → realises`).
6. **Dead holds.** Outside breathing, characters are mathematically still.
7. **No secondary motion.** Braids, skirts and sleeves are rigid.
8. **No camera awareness in posing.**
9. **No contact windows or foot locks.** Walking would slide.
10. **No motion QC.** We check geometry and contact, but not the *quality* of the motion curves.

---

## 3. Nelatoon animation system — recommended primitives

Three layers of vocabulary. The director only ever sees the top layer.

**Behaviours** (acting level; composed from moves; what the AI asks for)
`notice(target)`, `realise(intensity)`, `react(emotion)`, `hesitate`, `think`, `recover`, `focus_on(target)`, `glance_at(target)`, `idle(mood)`, `settle`, `give_up`, plus task behaviours `read`, `turn_page`, `write`, `type`, `pick_up`, `put_down`, `open_book`, `close_book`, `drink`, `point`, `shrug`, `facepalm`, `head_on_desk`, `walk_to`, `sit_down`, `stand_up`.

**Moves** (animation level; the reusable primitives)
`Look` (eyes → head → torso with lead/lag and counter-rotation) · `Blink` (spontaneous, on-turn, on-thought) · `Saccade` / micro-saccades · `ExpressionChange` (brows → eyes → mouth) · `Reach` / `Contact` / `Release` (hand IK with arcs, wrist lead/drag, finger states) · `Gesture` · `WeightShift` · `Breath` · `Step` / `Locomotion` (planted feet) · `PoseHold` (moving hold) · `Settle`.

**Layers** (applied to every move automatically)
`Curve` (spacing profiles with anticipation) · `Overlap` (per-channel delays) · `Spring` (follow-through and settle) · `Alive` (micro-motion noise) · `Asymmetry` (character signature) · `Cheat` (camera-aware refinement) · `Jiggle` (hair and cloth secondary motion).

Example: the brief's "Amaka notices something" becomes `notice(target=phone, intensity=0.6)` and expands to:

| t (frames) | Channel | Event |
|---|---|---|
| 0 | eyes | saccade to the target (3 frames, fast-out) |
| 0 | lids | blink starts (an on-turn blink, because the turn is > 20°) |
| 3 | brows | small raise (lead of the expression change) |
| 4 | head | turn starts: eased, 60% of the angle, arc path, overshoot 4% then settle |
| 7 | chest | yaw follow: 25% of the head turn, more lag, softer spring |
| 9 | shoulders | tiny counter-adjustment (spring settle) |
| 12 | mouth | expression change reaches "curious" |
| 14+ | all | moving hold: micro-saccades on the target, breath, head drift |

Every number comes from `style.ANIMATION` (house timing) × character `acting` traits (Amaka: quick eyes, contained body; Tunde: big, slow head, overshoots) × emotion.

---

## 4. Human motion architecture

The existing pipeline stays untouched; only the inside of `Human.animate()` is replaced:

```
ScenePlan actions  ──►  Behaviour expander   (core/animation/behaviours.py)
                              │  intents → timed Moves on channels, with character traits
                              ▼
                        Channel timeline     (core/animation/channels.py)
                              │  per channel: key poses + Curve profiles (+ anticipation)
                              ▼
                        Layers               (overlap delays → spring filter → alive noise → asymmetry)
                              │
                              ▼
                        Solvers (existing)   IK + contacts + chin/elbow constraints + eye re-solve
                              │
                              ▼
                        Camera-aware cheat   (after CameraSolver; small head/torso yaw toward lens)
                              │
                              ▼
                        Keyframes (existing) quaternions + shape keys → SceneGraph (unchanged format)
                              │
                              ▼
                        Motion QC            (core/animation/motion_qc.py → diagnostics)
```

Design rules:
- **Channels, not formulas.** Each body region (eyes, lids, brows, mouth, head, neck, chest, pelvis, each arm's IK target, each hand's finger state, hair) has its own timeline of key poses. Behaviours write to channels; layers post-process channels; solvers turn channels into joint rotations.
- **Targets are intentions, springs make them physical.** Behaviours say *where attention, hands and weight go*. A critically-to-slightly-underdamped spring per channel (stiffness from style and character) turns those intentions into motion with natural lag, overshoot and settle. This is the procedural equivalent of overlap plus graph-editor polish, and it is what removes the robotic look.
- **Deterministic.** All noise is seeded from character id and frame, so the same plan gives the same animation (keeps our reproducibility guarantee).
- **Contacts win.** Springs act on targets *before* IK; contact windows pin hands and feet in world space, so secondary motion never breaks a contact.
- **Camera after blocking.** The camera solves on blocked poses, then a small cheat pass refines them, then QC runs. The camera never chases the cheats; they're limited to a few degrees.
- **Character acting traits** live in the persistent definitions (`acting: {tempo, energy, eye_speed, overshoot, idle_habits, dominant_hand, asymmetry}`), so Amaka *moves* like Amaka in every episode.
- **The SceneGraph format and Blender worker do not change.** Everything happens in Python and leaves as the same keyframes, quaternions and shape keys.

---

## 5. Priority (by visual impact per effort)

1. **Eye leads + saccades + head lag + eye counter-rotation + blink-on-turn** (`Look`, `Blink`). Biggest gain in believability; cheap; affects every shot.
2. **Overlap + spring layer** (follow-through, settle, successive breaking). Removes simultaneity everywhere at once.
3. **Curve profiles with anticipation and asymmetric eases** for every move (page turn, look up, reach).
4. **Moving holds**: micro-saccades, head drift, shoulder breathing, seated weight shifts.
5. **Expression beats + asymmetry** (brows lead, mouth lags, character asymmetry signature).
6. **Hands**: arcs, wrist lead/drag, finger states at contact (page pinch, pen grip).
7. **Behaviour layer + director vocabulary** (`notice`, `realise`, `react`… with intensity), keeping the wire schema compact.
8. **Camera-aware cheat pass + silhouette QC.**
9. **Secondary motion** (braids, skirts, sleeves via `Jiggle`).
10. **Locomotion with planted feet, weight and balance** (needed before walking stories; seated stories don't need it yet).
11. **Motion QC** (constant velocity, simultaneity, dead holds, jitter, contact slip). Built alongside 1–3 so each phase is measured, then expanded.

---

## 6. Implementation plan (phased; architecture preserved)

Each phase ends with: unit tests, the canonical library test re-rendered (5 frames + full video), the turnaround, a new **acting test** fixture, motion-QC numbers compared to the previous phase, and frame inspection before moving on. The SceneGraph, Blender worker, character system, QC and AI director interfaces stay as they are, except for the noted additions to the compact wire schema in Phase F.

**Phase A — Animation foundations (no visible change yet)**
- `core/animation/curves.py` (spacing profiles, anticipation, arcs), `channels.py` (channel timelines), `springs.py` (deterministic second-order filter), `motion_qc.py` (velocity, simultaneity, holds, jitter, slip).
- `style.ANIMATION` (house timing: eye lead, head lag, spring stiffness/damping per body region, saccade rates).
- Refactor `Human.animate()` to run on channels while producing the *same* output. Prove it: the canonical scene compiles to an identical graph or within tolerance. Motion QC baseline recorded.

**Phase B — Look, blink and face beats** (priority 1 + 5)
- `Look` with eye lead, head threshold, VOR counter-rotation, blink-on-turn; spontaneous and thought blinks; micro-saccades; `ExpressionChange` with brow lead and mouth lag, plus character asymmetry.
- New fixture `tests/fixtures/acting_notice.json`: Amaka reading → hears something → looks toward the door → thinks → returns to the book.

**Phase C — Overlap, springs and settle** (priority 2 + 3)
- Per-channel delays and springs; anticipation and asymmetric eases on all moves; arcs for hand and head paths.
- Motion QC must show reduced simultaneity and fewer constant-velocity segments versus Phase A.

**Phase D — Alive layer, weight and hands** (priority 4 + 6)
- Moving holds (head drift, shoulder breath, seated weight shifts toward the working hand); wrist lead/drag; finger-state variants of `char.hand` (rest, reach, pinch, grip; this is the one Blender-side addition, which is new parameters for an existing builder); contact windows with slip QC.

**Phase E — Character acting traits** (priority 5)
- `acting` block in each persistent character definition; behaviours read it (tempo, energy, eye speed, overshoot, idle habits, dominant hand). Turnaround and acting tests per character to check they *move* differently.

**Phase F — Behaviour layer and director** (priority 7)
- `behaviours.py`: notice, realise, react, hesitate, think, recover, glance_at, focus_on, settle, plus task behaviours as compositions.
- Director: add behaviour verbs to the `ActionType` enum and a free-text `intensity`/`intent` string (no new nested objects), then re-run the cheap schema-acceptance probe. Old plans keep working: verbs map to behaviours.

**Phase G — Camera-aware cheat + silhouette QC** (priority 8)
- Post-camera refinement pass and silhouette and twinning checks in diagnostics.

**Phase H — Secondary motion** (priority 9)
- `Jiggle`: spring-driven joints for braids, locs, ponytails, skirt hem and sleeves (requires splitting hair into a few jointed sections on the Blender side; same asset API).

**Phase I — Locomotion and balance** (priority 10)
- Step planner, foot locks, hip mechanics, arm swing, CoM and balance QC; `walk_to`, `sit_down` and `stand_up` behaviours (needed for the "walks in, sits down, opens her book…" story).

Rough sizing: A–C are the core (largest visual gain); D–F make it Nelatoon-specific; G–I are needed before multi-character and walking stories.
