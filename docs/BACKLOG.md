# Backlog (tasks logged outside the current phase)

## ASSET-1: Upper-eyelid rest shape covers too much of the iris
- **Logged:** 2026-12-09, at the A–C freeze. Not animation work; do not spend render cycles on it inside an animation phase.
- **Symptom:** in renders the upper lids cover roughly the top half of the iris at rest, so characters look sleepy even
  with neutral or alert expressions. Visible in `baselines/ac/acting_face_C_vs_final.png` (hold frames) and the canonical
  look-up frames 110–120.
- **What it isn't:** the animation value. At the hold the solver keys `lid_up` at 2.5°, close to the documented rest
  (`face.LID_UP_REST = 2.0`, "just touches the top of the iris"), and the surprise beat now opens to about −12°.
- **Likely cause:** the eyelid builder's rest geometry or pivot in `blender_worker/assets/character.py` (the eyelid
  shell's opening angle and its placement against the eyeball/iris), so the rest rotation already sits too low.
- **Fix outline:** adjust the eyelid shell so rest exposes the full iris with a sliver of white above it; re-check the blink
  (`LID_UP_CLOSED`) still fully closes; verify with the character turnaround (`tests/character_turnaround.py`)
  before any scene render. Asset-only change: the A–C and A–D baseline graph hashes should not move (the eyelid shape lives Blender-side); if they do, the change leaked into the animation baseline.

## LOOK-1: Cycles render look differs from the EEVEE preview
- **Logged:** 2026-12-09, during the Kaggle setup. Same scene renders warmer, brighter and flatter in Cycles (more
  bounce light). Needs a lighting/exposure match pass before final renders move to the Kaggle T4 worker.

## toon-1 character system follow-ups (logged 2026-12-10)

- **TOON-1 camera framing hook**: DONE 2026-12-10 (see docs/CHARACTER_SYSTEM.md section 11). Original note: the frozen camera solver assumes a legacy head (head top =
  centre + 0.14 m). Toon heads are about 0.45 m tall, so close-ups crop. This needs an opt-in
  head-size hook. It touches D (camera), so it needs approval.
- **TOON-2 posture in motion**: stance, idle weight shift and walk style per personality preset.
  Needs an opt-in hook in the frozen solver (approval needed).
- **TOON-3 production colour grade**: toon review renders use `AgX - Punchy`. Decide the production
  look for toon episodes. It is global, so it would also change legacy renders unless made per-scene.
- **TOON-4 hijab silhouette**: make the drape read in solid black (wider shoulder cape).
- **TOON-5 backpack straps**: flat band straps instead of tubes.
- **TOON-6 cast emblem**: design the Nelatoon / faculty emblem mark (the current T-bar is a placeholder).
- **TOON-7 baseline cast names**: amaka / chinedu / fatima stay legacy until the A-D baselines are
  migrated; then they can join the toon cast.
- **TOON-8 lecturer and environments**: lecturer (adult preset) and the toon-language environments
  (lecture hall first).
