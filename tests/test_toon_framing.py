"""Camera compatibility layer for toon-1 characters (head-size framing hook).

Flow: cast spec -> ToonBody + hair -> characters/toon/framing.framing_bounds -> camera.Subject.bounds
-> the existing CameraSolver. Legacy characters publish no bounds and must frame exactly as before
(tests/fixtures/legacy_camera_lock.json was recorded from the code *before* the hook existed)."""
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.core.camera import LEGACY_CHIN, LEGACY_HEAD_TOP, Subject, project  # noqa: E402
from backend.app.core.characters.registry import definitions  # noqa: E402
from backend.app.core.characters.toon import library as L  # noqa: E402
from backend.app.core.characters.toon.framing import HAIR_SIDE, HAIR_TOP, framing_bounds, hair_top  # noqa: E402
from backend.app.core.compiler import Compiler, compile_plan  # noqa: E402
from backend.app.core.plan_schema import (ActionSpec, CameraSpec, CharacterSpec, EnvironmentSpec,  # noqa: E402
                                          LightingSpec, ScenePlan, ShotSpec)

FIX = ROOT / "tests" / "fixtures"
LEGACY_SHOTS = ("close_up", "medium_close", "medium", "extreme_close_up", "wide", "over_the_shoulder")
LEGACY_IDS = ("chinedu", "david", "ada")


def standing(cid, st="close_up"):
    return ScenePlan(title="t", aspect_ratio="9:16", environment=EnvironmentSpec(preset="studio"),
                     characters=[CharacterSpec(id=cid, name=cid, ref=cid, featured=True)],
                     shots=[ShotSpec(id="s", description="t", duration_s=1.5,
                                     camera=CameraSpec(shot_type=st, subject_id=cid),
                                     actions=[ActionSpec(actor_id=cid, type="idle", start_s=0, duration_s=1.5)])],
                     lighting=LightingSpec(preset="bright"))


def seated(cid, st="close_up"):
    raw = (FIX / "acting_notice.json").read_text(encoding="utf-8")
    if cid != "amaka":
        raw = raw.replace('"amaka"', f'"{cid}"').replace('"Amaka"', f'"{cid.title()}"')
    d = json.loads(raw)
    for s in d["shots"]:
        s["camera"]["shot_type"] = st
    return ScenePlan.model_validate(d)


def camera_hash(g) -> str:
    blob = json.dumps([c.model_dump() for c in g.cameras] +
                      [d for d in g.diagnostics if d.startswith(("camera", "composition"))], sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def legacy_plans():
    plans = {f: ScenePlan.model_validate_json((FIX / f).read_text(encoding="utf-8"))
             for f in ("acting_notice.json", "canonical_library.json")}
    for st in LEGACY_SHOTS:
        for cid in LEGACY_IDS:
            plans[f"{st}_{cid}"] = standing(cid, st)
    return plans


def head_in_frame(plan, cid, is_seated):
    """Where the character's REAL head+hair top and chin land in the 9:16 frame (y in [-1, 1])."""
    C = Compiler(plan, "frame", "preview", "EEVEE", "preview")
    g = C.compile()
    hm = C.humans[cid]
    b = hm.b
    if is_seated:
        c = hm.head_world()
    else:
        c = [hm.p.pos[0], hm.p.pos[1],
             hm.J.pelvis[2] + hm.J.spine[2] + hm.J.neck[2] + hm.J.head[2] + b.head_offset[2] + b.head_h / 2]
    hr = hm.d.toon["hair"]
    top = b.head_h / 2 + hair_top(hr["style"], hr.get("params", {})) * b.head_h
    cam = g.cameras[0]
    k = cam.keys[0]
    pt = project(k.location, k.look_at, [c[0], c[1], c[2] + top], cam.lens_mm, 9 / 16)
    pc = project(k.location, k.look_at, [c[0], c[1], c[2] - b.head_h / 2], cam.lens_mm, 9 / 16)
    import math
    yaw = math.radians(hm.p.yaw)
    half = framing_bounds(hm)[2] - 0.02          # real head+hair half-width (bounds minus margin)
    axes = ((math.cos(yaw), math.sin(yaw)), (-math.sin(yaw), math.cos(yaw)))
    xs = [project(k.location, k.look_at, [c[0] + s * half * v[0], c[1] + s * half * v[1], c[2]],
                  cam.lens_mm, 9 / 16)[0] for v in axes for s in (-1, 1)]
    head_in_frame.side_x = max(abs(x) for x in xs)
    return pt[1], pc[1], g


# ------------------------------------------------------------------ legacy path untouched


def test_legacy_characters_publish_no_bounds():
    class H:  # minimal stand-in: framing_bounds only reads .d (and .b for toon)
        pass
    for cid in ("amaka", "chinedu", "fatima", "ada", "david"):
        h = H()
        h.d = definitions()[cid]
        assert h.d.system == "legacy"
        assert framing_bounds(h) is None


def test_subject_defaults_to_legacy_constants():
    s = Subject("x", lambda f: [0, 0, 0], lambda f: [], lambda f: 0.0, lambda f: [0, 0, 0], set())
    assert s.bounds is None and (LEGACY_HEAD_TOP, LEGACY_CHIN) == (0.14, -0.12)


def test_legacy_camera_output_unchanged():
    """20 legacy scenes (both A-D fixtures + 6 shot types x 3 legacy characters): cameras and camera
    diagnostics are byte-identical to the output recorded before the hook was added."""
    lock = json.loads((FIX / "legacy_camera_lock.json").read_text(encoding="utf-8"))
    plans = legacy_plans()
    assert set(plans) == set(lock)
    for name, plan in plans.items():
        assert camera_hash(compile_plan(plan, "snap", "preview", "EEVEE", "preview")) == lock[name], name


# ------------------------------------------------------------------ toon close-ups no longer crop


@pytest.mark.parametrize("cid", ["tunde", "ngozi", "zainab", "bayo"])
@pytest.mark.parametrize("is_seated", [False, True])
def test_toon_close_up_frames_whole_head(cid, is_seated):
    top, chin, g = head_in_frame((seated if is_seated else standing)(cid), cid, is_seated)
    assert top < 0.9, f"{cid} head/hair top at {top:+.2f} (frame edge = 1.0)"
    assert chin > -0.9, f"{cid} chin at {chin:+.2f}"
    assert top > 0.25, "head should still sit high in a close-up (headroom rule)"
    assert head_in_frame.side_x < 0.95, f"{cid} head/hair side at x={head_in_frame.side_x:.2f}"
    cam = next(d for d in g.diagnostics if d.startswith("camera"))
    assert cam.endswith("-> ok")


def test_tunde_was_cropped_without_the_hook():
    """Guards the test itself: with legacy constants the high-top leaves the frame."""
    from backend.app.core import compiler as comp
    orig = comp.framing_bounds
    comp.framing_bounds = lambda hm: None
    try:
        top, _, _ = head_in_frame(standing("tunde"), "tunde", False)
    finally:
        comp.framing_bounds = orig
    assert top > 1.0


def test_framing_is_deterministic():
    for plan in (standing("tunde"), seated("ngozi")):
        assert camera_hash(compile_plan(plan, "a", "preview", "EEVEE", "preview")) == \
               camera_hash(compile_plan(plan, "a", "preview", "EEVEE", "preview"))


def test_bounds_come_from_the_spec():
    for cid in ("tunde", "ngozi", "zainab", "kunle", "emeka", "bayo"):
        C = Compiler(standing(cid), "b", "preview", "EEVEE", "preview")
        C.compile()
        hm = C.humans[cid]
        top, chin, half = framing_bounds(hm)
        assert top > hm.b.head_h / 2 and chin < -hm.b.head_h / 2 and half > hm.b.head_w / 2
    assert set(HAIR_TOP) == set(L.HAIR_STYLES) == set(HAIR_SIDE)
