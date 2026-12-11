# Nelatoon: guide for working in Colab

This zip is the Nelatoon animation pipeline: a scene description goes in, and Blender (4.5) builds and renders an MP4.
It contains source code, cast definitions, docs, tests and ready-made `.blend` exports.
It does not contain API keys or the job database.

## Fastest path: use the ready-made .blend files

`exports/` holds files built by the real pipeline. They have no external dependencies.

| File | Contents |
|---|---|
| `exports/nelatoon_cast.blend` | All 6 cast members in rest pose. Each one's root object is `char_<id>`, with body and face parts as children. |
| `exports/street.blend` | The `street` environment preset (placeholder blocks) |
| `exports/campus.blend` | The `campus` environment preset (placeholder blocks) |

The cast:

| Id | Name | Who they are |
|---|---|---|
| `tunde` | Tunde | 200L Mech. Eng., overconfident and unprepared (lead) |
| `ngozi` | Ngozi | Course rep, deadpan bearer of bad news |
| `kunle` | Kunle | Schemer; every shortcut costs double |
| `zainab` | Zainab | Law student, the straight woman; her side-eye is the punchline |
| `emeka` | Emeka | Fixer: "I know a guy" |
| `bayo` | Bayo | Fresher who believes every campus myth |

This Tunde is **not** the Tunde in `in_this_town.blend`. Those are different designs.
For Nelatoon work, use the one in `exports/nelatoon_cast.blend`.

## Where the characters are defined

| Path | What it holds |
|---|---|
| `backend/app/core/characters/cast/<id>.json` | One spec per character: body, face, hair, wardrobe, personality, voice |
| `backend/app/core/characters/toon/` | Turns a spec into body measurements (`library.py`, `body.py`, `build.py`) |
| `blender_worker/assets/toon.py` | Builds the meshes inside Blender |
| `backend/app/core/environments.py` | Environment presets: studio, classroom, lecture_hall, hostel_room, campus, library, exam_hall, cafeteria, street, office |
| `docs/CHARACTER_SYSTEM.md` | Full design rules for the characters |
| `docs/PERFORMANCE_AUDIO.md` | Dialogue, voice, lip sync and the audio mix |

## Running the code in Colab (Linux)

```bash
pip install -r requirements.txt
# download Blender 4.5 LTS for Linux, then:
export BLENDER_PATH=/content/blender-4.5.x-linux-x64/blender
python tests/export_blend_assets.py out/                 # rebuild the .blend exports
python tests/performance_prototype.py out/perf --no-render  # dialogue scene: plan, timing, audio mix
python -m pytest tests -q                                # 91 tests; no Blender or network needed for most
```

- Settings come from a `.env` file; see `.env.example`.
- The voice provider defaults to `mock`, which runs offline.
- ElevenLabs needs `ELEVENLABS_API_KEY` set in the environment. Never commit that key.

## Rules from the owner

- The A–D animation system (`backend/app/core/animation/`, motion QC in `qc.py`) is frozen. Do not change it.
- Do not change the camera system (`backend/app/core/camera.py`).
- Use the existing cast only. No new character designs.
- Everything is deterministic: the same input gives the same output.
