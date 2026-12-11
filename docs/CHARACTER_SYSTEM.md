# Nelatoon character system (toon-1)

Nelatoon is the animated universe of African university life. Every character is built
from **one block body + modules**, never as a one-off mesh. If you see a character for one
second, you should know it is Nelatoon; if you see five together, you should know who is who.

## 1. Design principles (from studying viral blocky short-form animation)

What makes that format work, and how Nelatoon uses it **without copying any character, mesh,
emblem or face**:

| Principle observed | Nelatoon rule |
|---|---|
| Body = stack of soft blocks, constant-width silhouette | Same: torso box, two leg blocks that fill its width, arm blocks hanging *outside* the torso |
| Every figure shares one body; identity = costume + hair + hat + prop | Same body system; identity = **hairstyle silhouette + faculty shirt + signature accessory + posture + height** |
| Faces are graphic and painted-looking, on a flat front | Shallow eye domes with big dark pupils, thin brow bars, a lid line that carries attitude, a drawn mouth; no ears; nose optional |
| Small heads (about 5 heads tall), readable only in close-ups | **Bigger heads (about 4 heads tall)**: faces read even in medium shots on a phone. This is a deliberate Nelatoon difference |
| Hands absent (arm ends) | **Mitten-block hands** (finger block + pointing index + thumb): Nelatoon characters hold phones, cups and books |
| Rigid limbs | Limbs *read* as rigid blocks (equal-thickness segments) but hide elbows and knees, so the A–D solver can still reach, sit and turn pages |
| Saturated colour fields, hard separation, plastic-toy materials | Same: flat `toon_*` materials (no noise, no micro-bump), 3–4 strong colour fields per character |
| Hero has 3–4 recurring signature items | Each cast member has a signature accessory plus a fixed outfit and hairstyle |
| Close, wide-angle, often low camera; word-by-word captions; cuts every 1–2 s | Review renders use 24–50 mm lenses at 9:16; the camera framing hook for toon heads is a listed follow-up |

Humour comes from **university situations and acting**, never from mocking appearance.
Skin tone is never the main differentiator.

## 2. Canonical proportions (`toon/library.py: PROPORTIONS`)

All fractions of total height (crown of the skull, hair excluded). The crown always lands
exactly on `height_m` (tested).

| preset | head | legs (hip height) | torso width | depth | arm block | use |
|---|---|---|---|---|---|---|
| student | 0.255 | 0.40 | 0.29 | 0.15 | 0.092 | default student |
| lanky | 0.245 | 0.43 | 0.25 | 0.13 | 0.082 | tall and thin |
| stocky | 0.265 | 0.37 | 0.33 | 0.18 | 0.104 | short and solid |
| small | 0.275 | 0.385 | 0.275 | 0.145 | 0.090 | freshers, younger |
| broad | 0.25 | 0.40 | 0.34 | 0.17 | 0.108 | big frame |
| adult | 0.245 | 0.40 | 0.31 | 0.19 | 0.098 | lecturers, staff (belly depth) |

Derived (`toon/body.py`): leg blocks = torso width / 2 each (`hip_x = torso_w / 4`); the
shoulder joint sits at `torso_w / 2 + 0.42 * arm_w` (arms outside); the neck hides in a collar
ring; the head pivot sits 6% of head height above the chin.

## 3. Head system

Superellipsoid "soft block" heads (`HEAD_SHAPES`): `block`, `tall_block`, `wide_block`,
`round_block`, `strong_jaw`, `soft_oval`. Each is a width, depth, roundness exponent `n`, and a
jaw / crown taper. The exact surface (`head_surface_y`) is shared by the rig (backend) and the
Blender builder (`blender_worker/assets/toon_math.py`), and a test keeps them identical, so eyes,
brows, mouth, glasses and hair always sit on the real head.

## 4. Facial system

Driven by the **existing frozen face controls**: eye joint rotation, upper/lower lid rotation,
brow raise/tilt, and six mouth shape keys `smile, frown, open, wide, O, tight`.

- **Eyes** (`toon.eye`): a matte white ball 8.2% of head height, only 32% proud of the face, with a
  matte dark pupil disc and a painted catchlight dot. It reads as a painted eye but still *moves*
  (side-eye, glance, look up/down, camera look). Glossy eyes were rejected in review: they mirrored the room.
- **Lids**: the rest edge just touches the pupil; expressions move it (smug and bored are
  heavy-lidded, shock is wide). The upper lid is 12% darker than the skin and carries a dark lash line; the lower lid matches the skin (a darker one read as eye bags).
- **Brows**: thin dark bars. They hang under a per-side `browrig` empty scaled by `brow_gain`,
  so the shared expression table (tuned in metres on the old small head) reads on the big head
  without touching the solver.
- **Mouth** (`toon.mouth`): a graphic mouth drawn on the face surface (dark cavity, upper-teeth
  strip, tongue). The six keys are built so that blends make the comedy shapes: smile+open is a
  laugh, open+wide+frown is a shout, frown+open is crying, O is shock.
- Expressions added for comedy: `smug, shouting, crying, disappointed, disbelief, bored` (they
  use only existing controls; the existing entries are unchanged).

## 5. Hair system (`toon.hair`)

Hair is a shell grown off the head surface, with a hairline mask and a per-style thickness
field, plus block details. Styles: `low_cut, fade, high_top, afro, twists, puffs, braids,
headwrap, hijab, bald`. Hair is the strongest silhouette tool: no two main cast members share
the same head silhouette (tested).

## 6. Clothing system

Modules, not meshes: `TOPS` (tshirt, polo, shirt, hoodie, jersey, lab_coat) × `FITS` (regular,
oversized, fitted) × `GRAPHICS` (none, band, emblem, pocket, stripes) × `BOTTOMS` (jeans,
trousers, shorts, skirt) × `SHOES` (sneaker, slides, sandal, loafer, optional socks).
**Faculty colours** (`FACULTY_COLOURS`) are the universe's visual code for departmental shirts.

## 7. Accessories

`backpack` (both straps, or one strap left or right: attitude), `glasses` (square or round),
`lanyard` (student ID), `headphones` (around the neck). Each character declares one
`signature_accessory`.

## 8. Personality presets

`overconfident, observant, shortcut, calm_until, connector, organised, anxious, authority`.
Each one sets:
- the default expression;
- a **posture baked into the torso shape** (chest out, slouch, lean back);
- walk, idle and reaction notes for the director.

Posture *in motion* (stance, idle weight shift, walk style) needs an opt-in hook in the frozen
solver. It is listed as a follow-up and not done.

## 9. Canonical spec and naming

- One JSON file per character: `backend/app/core/characters/cast/<id>.json`, validated by
  `toon/spec.py: CastMember`. The id is snake_case and equals the file name.
- Scene graph objects keep the standard names: `char_<id>_<joint>` for joints and
  `char_<id>_<part>` for parts; toon parts use `toon.*` assets.
- Do not reuse ids used by frozen baselines (`amaka`, `chinedu`, `fatima`) until those baselines
  are migrated (tested).

## 10. Consistency rules (enforced by `tests/test_toon_cast.py`)

1. The spec validates against the library: unknown presets, colours or heights are rejected.
2. Crown height equals `height_m`, the figure is 3.4–4.6 heads tall, and the legs fill the torso width.
3. A toon character exposes the exact joint interface the A–D solver animates.
4. **Identity lock**: a hash of every part, parameter and material per cast member is stored in
   `tests/fixtures/toon_cast_lock.json`. Any drift fails the test. Re-approve with
   `python tests/test_toon_cast.py --relock` only after reviewing renders.
5. Any two cast members differ on at least 3 identity axes, and on hair or head shape.

## 11. Rendering considerations

- Review at 9:16 (720×1280) with `python tests/toon_review.py <out> <ids...> --expressions --silhouette`.
  It produces a turnaround, a face close-up, a low wide-angle shot, an expression sheet and a solid-black silhouette.
- Materials are flat `toon_*` presets. They look the same in EEVEE (preview) and Cycles (final).
- **Camera framing hook** (added 2026-12-10, a compatibility layer, not an A–D change). The flow is:
  `cast spec -> ToonBody + hair -> characters/toon/framing.framing_bounds() -> camera.Subject.bounds -> existing CameraSolver`.
  - `framing_bounds(hm)` returns `(top, chin)` offsets from the head centre: head plus hair height
    (`HAIR_TOP` table) plus a 2 cm margin, and the chin minus 1.5 cm. It returns `None` for legacy characters.
  - `camera.Subject` has an optional `bounds` field, default `None`. `head_top_offset()` and
    `chin_offset()` fall back to the original constants `+0.14` / `-0.12`.
  - `compiler.subject_for` calls `_bounded_subject()` only when bounds exist. That subject runs the
    same shot logic, but takes head top and chin from the character and the standing head height
    from the body.
  - Effect: the solver's existing search (distance x1.12, lens x0.72 and so on) keeps the whole
    head and hair in frame. The headroom rule (`head_top_y`) and 9:16 composition are unchanged.
  - Legacy proof: `tests/fixtures/legacy_camera_lock.json` holds 20 legacy scenes recorded with the
    original code; they are byte-identical with the hook (`tests/test_toon_framing.py`).

## 12. Accepted baseline (2026-12-10)

Reference renders: `baselines/toon/`. Files:
- `tunde_turnaround.png`, `tunde_expressions.png` (20 expressions), `tunde_silhouette.png`;
- `cast_lineup.png`, `cast_lineup_low.png`, `cast_silhouette.png`.

The identity lock is `tests/fixtures/toon_cast_lock.json`.

| id | role | body | head | hair | signature |
|---|---|---|---|---|---|
| tunde (canonical) | the confident unprepared one | lanky 1.84 m | tall_block | high_top | one-strap backpack, slides + socks, faculty band tee |
| kunle | shortcut schemer | stocky 1.62 m | round_block | fade | oversized hoodie, neck headphones |
| zainab | observant straight woman | student 1.64 m | soft_oval | hijab | round glasses, shirt + skirt |
| emeka | the fixer / connector | broad 1.80 m | strong_jaw | low_cut | striped red jersey |
| ngozi | course rep | student 1.70 m | block | puffs | faculty polo + emblem, ID lanyard |
| bayo | fresher | small 1.56 m | round_block | twists | giant backpack (both straps) |

Known limitations (see `docs/BACKLOG.md` TOON-*):
- Zainab's hijab is the weakest silhouette.
- The one-strap backpack strap reads as a tube.
- The cast emblem is a placeholder mark.
- Review renders use `AgX - Punchy`; the production grade is unchanged.
- Personality posture is static (baked into the torso shape).
