"""toon-1 character system: spec validity, consistency (no drift), and compatibility with
the frozen A-D animation system."""
import hashlib
import importlib.util
import json
import math
import sys
from itertools import combinations
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.core.characters import face as F  # noqa: E402
from backend.app.core.characters.registry import definitions  # noqa: E402
from backend.app.core.characters.rig import Body  # noqa: E402
from backend.app.core.characters.toon import library as L  # noqa: E402
from backend.app.core.characters.toon.body import head_surface_y  # noqa: E402
from backend.app.core.characters.toon.spec import CastMember, cast  # noqa: E402
from backend.app.core.compiler import compile_plan  # noqa: E402
from backend.app.core.plan_schema import (ActionSpec, CameraSpec, CharacterSpec, EnvironmentSpec,  # noqa: E402
                                          LightingSpec, ScenePlan, ShotSpec)

FIXTURES = ROOT / "tests" / "fixtures"
BASELINE_IDS = {c["id"] for f in ("acting_notice.json", "canonical_library.json")
                for c in json.loads((FIXTURES / f).read_text(encoding="utf-8"))["characters"]}
LOCK = FIXTURES / "toon_cast_lock.json"


def _toon_math():
    spec = importlib.util.spec_from_file_location("toon_math", ROOT / "blender_worker" / "assets" / "toon_math.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _plan(ids, emotion="neutral", sitting=False):
    acts = [ActionSpec(actor_id=c, type="idle", start_s=0.0, duration_s=1.5, emotion=emotion) for c in ids]  # type: ignore[arg-type]
    return ScenePlan(title="toon test", aspect_ratio="9:16", environment=EnvironmentSpec(preset="studio"),
                     characters=[CharacterSpec(id=c, name=c, ref=c, featured=True) for c in ids],
                     shots=[ShotSpec(id="s", description="t", duration_s=1.5,
                                     camera=CameraSpec(shot_type="medium", subject_id=ids[0]), actions=acts)],
                     lighting=LightingSpec(preset="bright"))


def _identity_parts(g, cid):
    """Everything that defines how the character LOOKS (geometry params, materials), not motion."""
    mats = {m.id: m for m in g.materials}
    out = []
    for o in sorted(g.objects, key=lambda o: o.id):
        if not o.id.startswith(f"char_{cid}_") or o.primitive != "asset":
            continue
        slots = {k: (mats[v].preset, [round(c, 4) for c in mats[v].base_color]) for k, v in sorted(o.material_slots.items())}
        out.append([o.id, o.asset, o.parent_id, o.params, slots, [round(v, 4) for v in o.location]])
    return out


def identity_hash(cid) -> str:
    g = compile_plan(_plan([cid]), "toon_lock", "preview", "EEVEE", "preview")
    return hashlib.sha256(json.dumps(_identity_parts(g, cid), sort_keys=True).encode()).hexdigest()


# ------------------------------------------------------------------ spec


def test_cast_loads_and_ids_match_files():
    c = cast()
    assert "tunde" in c
    for cid, m in c.items():
        assert m.id == cid and m.system == "toon-1"


def test_cast_does_not_touch_frozen_baseline_characters():
    """The A-D baselines compile legacy amaka/chinedu/fatima; a cast member with those ids
    would silently change the frozen fingerprints."""
    assert not (set(cast()) & BASELINE_IDS)


def test_invalid_specs_are_rejected():
    good = json.loads((ROOT / "backend/app/core/characters/cast/tunde.json").read_text(encoding="utf-8"))
    for path, bad in ((("hair", "style"), "mohawk_xl"), (("body", "preset"), "giant"), (("height_m",), 2.4),
                      (("outfit", "top", "color"), "orange"), (("head", "shape"), "sphere")):
        d = json.loads(json.dumps(good))
        tgt = d
        for k in path[:-1]:
            tgt = tgt[k]
        tgt[path[-1]] = bad
        with pytest.raises(Exception):
            CastMember.model_validate(d)


# ------------------------------------------------------------------ geometry contracts


@pytest.mark.parametrize("cid", sorted(cast()))
def test_body_contract(cid):
    d = definitions()[cid]
    b = Body.from_def(d)
    assert type(b).__name__ == "ToonBody"
    assert abs(b.crown_z() - d.height_m) < 1e-6                      # crown exactly at the spec height
    assert 3.4 < d.height_m / b.head_h < 4.6                            # ~4 heads tall (readable faces)
    assert abs(b.hip_x * 4 - b.waist_w) < 1e-9                          # leg blocks fill the torso width
    assert b.sh_x > b.waist_w / 2                                       # arms hang outside the torso
    eye = b.eye_mesh(1.0)
    assert eye[1] > head_surface_y(b.head_params, eye[0], eye[2])     # eye centre sits behind the face
    assert b.feature("brow") == [0.0, 0.0, 0.0]                        # brow keys live in the scaled browrig


def test_head_surface_matches_blender_builder():
    tm = _toon_math()
    b = Body.from_def(definitions()["tunde"])
    hp = b.head_params
    for x in (0.0, 0.03, 0.08, 0.12):
        for z in (0.05, 0.12, 0.22, 0.3):
            assert abs(tm.head_surface_y(hp, x, z) - head_surface_y(hp, x, z)) < 1e-12
    # points produced by the Blender head builder satisfy the backend surface equation
    for v in ((0.2, -0.9, 0.1), (-0.4, -0.8, -0.3), (0.1, -0.95, 0.25)):
        n = math.sqrt(sum(c * c for c in v))
        px, py, pz = tm.head_point(hp, *(c / n for c in v))
        assert abs(py - head_surface_y(hp, px, pz)) < 1e-6


# ------------------------------------------------------------------ A-D compatibility


def test_toon_character_has_the_animation_joint_interface():
    """The frozen solver keys these joints; a toon character must expose exactly the same set."""
    g = compile_plan(_plan(["tunde"]), "toon_joints", "preview", "EEVEE", "preview")
    toon = {o.id[len("char_tunde_"):] for o in g.objects if o.id.startswith("char_tunde_") and o.primitive == "empty"}
    legacy = compile_plan(_plan(["chinedu"]), "legacy_joints", "preview", "EEVEE", "preview")
    leg = {o.id[len("char_chinedu_"):] for o in legacy.objects if o.id.startswith("char_chinedu_") and o.primitive == "empty"}
    assert leg <= toon
    assert toon - leg == {"browrig_l", "browrig_r"}
    mouth = next(o for o in g.objects if o.id == "char_tunde_mouth")
    assert mouth.shape_keys and set(mouth.shape_keys[0].values) <= set(F.MOUTH_KEYS)
    keyed = {o.id for o in g.objects if o.id.startswith("char_tunde_") and o.keyframes}
    for j in ("head", "neck", "spine", "eye_l", "eye_r", "lid_up_l", "brow_l"):
        assert f"char_tunde_{j}" in keyed


def test_toon_character_compiles_in_every_expression():
    for e in ("smug", "shouting", "crying", "disappointed", "disbelief", "bored", "shocked", "laughing"):
        g = compile_plan(_plan(["tunde"], emotion=e), f"toon_{e}", "preview", "EEVEE", "preview")
        assert not [d for d in g.diagnostics if "QC-FAIL" in d]


def test_new_expressions_use_existing_controls_only():
    for name in ("smug", "shouting", "crying", "disappointed", "disbelief", "bored"):
        ex = F.EXPRESSIONS[name]
        assert set(ex["mouth"]) <= set(F.MOUTH_KEYS)
        assert {"brow_raise", "brow_tilt", "lid_up", "lid_lo"} <= set(ex)


# ------------------------------------------------------------------ consistency (no drift)


def test_identity_is_deterministic():
    assert identity_hash("tunde") == identity_hash("tunde")


@pytest.mark.parametrize("cid", sorted(cast()))
def test_identity_locked(cid):
    """The look of every cast member is locked. A change here means the character drifted:
    if the change is intended, re-approve it (python tests/test_toon_cast.py --relock)."""
    lock = json.loads(LOCK.read_text(encoding="utf-8")) if LOCK.exists() else {}
    assert cid in lock, f"{cid} has no approved look yet (run --relock after reviewing renders)"
    assert identity_hash(cid) == lock[cid]


def test_cast_members_are_visually_distinct():
    """Any two cast members must differ on at least 3 of the identity axes that read in
    silhouette or at a glance (not skin tone)."""
    c = cast()

    def axes(m):
        return {"height": round(m.height_m, 1), "body": m.body.preset, "head": m.head.shape, "hair": m.hair.style,
                "top": (m.outfit.top.type, m.outfit.top.color), "bottom": m.outfit.bottom.type,
                "shoes": m.outfit.shoes.type, "signature": m.signature_accessory or None}
    for a, b in combinations(sorted(c), 2):
        A, B = axes(c[a]), axes(c[b])
        diff = sum(A[k] != B[k] for k in A)
        assert diff >= 3, f"{a} and {b} differ on only {diff} identity axes"
        assert A["hair"] != B["hair"] or A["head"] != B["head"], f"{a}/{b}: same head silhouette"


def test_library_tables_are_complete():
    for p in L.PROPORTIONS.values():
        assert set(p) == set(L.PROPORTIONS["student"])
    for h in L.HEAD_SHAPES.values():
        assert set(h) == {"w", "d", "n", "jaw", "crown"}
    for pr in L.PERSONALITIES.values():
        assert F.ALIASES.get(pr["default_expression"], pr["default_expression"]) in F.EXPRESSIONS


if __name__ == "__main__" and "--relock" in sys.argv:
    LOCK.write_text(json.dumps({cid: identity_hash(cid) for cid in sorted(cast())}, indent=2) + "\n", encoding="utf-8")
    print("relocked", LOCK)


def test_toon_character_acts_in_the_frozen_acting_scene():
    """Swap the canonical toon student into the A-D acting fixture (seated reading + notice):
    the frozen solver must produce clean contacts, zero jitter and working staging."""
    from backend.app.core.plan_schema import ScenePlan
    raw = (FIXTURES / "acting_notice.json").read_text(encoding="utf-8")
    plan = ScenePlan.model_validate_json(raw.replace('"amaka"', '"tunde"').replace('"Amaka"', '"Tunde"'))
    g = compile_plan(plan, "toon_acting", "preview", "EEVEE", "preview")
    diags = [d for d in g.diagnostics if "tunde" in d.lower()]
    assert not [d for d in diags if any(k in d for k in ("palm sinks", "elbow touches", "chin meets", "wrist rotation"))]
    motion = next(d for d in diags if d.startswith("MOTION tunde"))
    assert "jitter 0" in motion
    assert any(d.startswith("STAGING tunde") for d in diags)
    assert any(d.startswith("QC-OK") for d in g.diagnostics)
