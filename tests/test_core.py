"""Core tests: run with `python -m pytest -q tests` (no Blender, no API key, no server)."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.core.characters import resolve  # noqa: E402
from backend.app.core.characters import face as F  # noqa: E402
from backend.app.core.compiler import compile_plan  # noqa: E402
from backend.app.core.plan_schema import CharacterSpec, ScenePlan  # noqa: E402
from backend.app.core.plan_validation import sanitize_plan  # noqa: E402
from backend.app.providers.ai.director_plan import DirectorPlan, to_scene_plan  # noqa: E402
from backend.app.providers.ai.mock_provider import MockAIProvider, smoke_test_plan  # noqa: E402

FIX = ROOT / "tests" / "fixtures"
BAD = ("VIOLATED", "OVERLAP", "OUTSIDE", "PROBLEMS", "QC-FAIL", "not satisfied", "teleport", "joint snaps")


@pytest.fixture(scope="module")
def canonical():
    plan, _ = sanitize_plan(ScenePlan.model_validate_json((FIX / "canonical_library.json").read_text("utf-8")), 5.0)
    return compile_plan(plan, "test", "preview", "EEVEE", "preview")


def test_canonical_is_clean(canonical):
    bad = [d for d in canonical.diagnostics if any(k in d for k in BAD)]
    assert not bad, bad
    assert canonical.render.frame_end == 120 and canonical.render.resolution == [720, 1280]
    assert all(": ok" in d for d in canonical.diagnostics if d.startswith("relation "))


def test_canonical_contents(canonical):
    assets = {o.asset for o in canonical.objects if o.primitive == "asset"}
    for need in ("furniture.library_desk", "furniture.library_chair", "prop.open_book", "prop.book_page",
                 "prop.notebook", "prop.pen", "prop.laptop", "furniture.bookshelf", "arch.window", "arch.wall",
                 "arch.ceiling_light", "char.head", "char.eye", "char.mouth", "char.hand", "hair.style"):
        assert need in assets, need
    assert sum(1 for o in canonical.objects if o.id.startswith("char_") and o.id.count("_") == 1) == 3


def test_joint_quaternions_continuous(canonical):
    for o in canonical.objects:
        qs = [k.quaternion for k in o.keyframes if k.quaternion]
        for a, b in zip(qs, qs[1:]):
            assert sum(x * y for x, y in zip(a, b)) >= -1e-6, o.id


def test_page_turn_keys(canonical):
    hinge = next(o for o in canonical.objects if o.id == "prop_hero_book_hinge")
    ys = [k.rotation[1] for k in hinge.keyframes]
    assert ys[0] == 0 and abs(ys[-1] - 180) < 1e-6
    assert all(b >= a - 1e-6 for a, b in zip(ys, ys[1:]))           # the page only moves forward
    page = next(o for o in canonical.objects if o.id == "prop_hero_book_page")
    assert page.shape_keys and page.shape_keys[-1].values["land"] == 1.0


def test_persistent_characters_are_stable():
    a = resolve(CharacterSpec(id="hero", name="Whoever", ref="amaka", color="#ff0000"))
    b = resolve(CharacterSpec(id="amaka", name="Amaka"))
    assert a == b and a.persistent and a.clothing["top"]["color"] == "#d4a017"   # plan colours can't change her
    x1 = resolve(CharacterSpec(id="extra_7", name="Student"))
    x2 = resolve(CharacterSpec(id="extra_7", name="Student"))
    assert x1 == x2 and not x1.persistent


def test_eye_validation():
    near = 0.45
    nat = 2 * __import__("math").degrees(__import__("math").atan2(0.044, near))
    assert F.validate_eyes((10, -nat / 2), (10, nat / 2), near, 0.044) == []
    assert any("cross" in m for m in F.validate_eyes((10, -15), (10, 15), 2.0, 0.044))
    assert any("diverge" in m for m in F.validate_eyes((10, 8), (10, -8), 2.0, 0.044))


@pytest.mark.parametrize("prompt", ["A student remembers an assignment at 11:58 PM", "Two students argue in the library"])
def test_mock_plans_compile(prompt):
    plan, _ = sanitize_plan(MockAIProvider().generate_plan(prompt, aspect_ratio="9:16"))
    g = compile_plan(plan, "m", "preview", "EEVEE")
    assert not [d for d in g.diagnostics if "QC-FAIL" in d]


def test_smoke_plan_compiles_16_9():
    g = compile_plan(smoke_test_plan(), "s", "preview", "EEVEE")
    assert g.render.resolution == [1280, 720] and g.render.frame_end == 48
    assert not [d for d in g.diagnostics if "QC-FAIL" in d]


def test_old_ai_plan_still_compiles():
    """Backward compatibility: the first AI job's plan (schema 1.1, no refs/expressions) still builds."""
    p = ROOT / "data" / "jobs" / "20261209-072419-9604fd" / "plan.json"
    if not p.exists():
        pytest.skip("job data not present")
    g = compile_plan(ScenePlan.model_validate_json(p.read_text("utf-8")), "old", "preview", "EEVEE")
    assert not [d for d in g.diagnostics if "QC-FAIL" in d]


def test_director_wire_schema_is_compact():
    from backend.app.providers.ai.anthropic_provider import wire_schema
    s = json.dumps(wire_schema())
    assert '"anyOf"' not in s and len(s) < 6000


def test_director_expansion_maps_refs_and_expressions():
    d = DirectorPlan.model_validate({
        "title": "t", "logline": "", "environment": "library", "environment_description": "", "time_of_day": "day",
        "lighting": "soft_day", "mood": "", "music": "",
        "characters": [{"id": "amaka", "ref": "amaka", "name": "Amaka", "role": "s", "clothing_color": "",
                        "pose": "sitting", "featured": True}],
        "props": [{"id": "c", "kind": "chair", "color": ""}, {"id": "d", "kind": "desk", "color": ""}],
        "relations": [{"subject_id": "amaka", "relation": "sitting_on", "target_id": "c"},
                      {"subject_id": "c", "relation": "behind", "target_id": "d"}],
        "shots": [{"id": "s", "description": "", "duration_s": 5, "shot_type": "medium", "subject_id": "amaka",
                   "movement": "push_in", "dialogue": [],
                   "actions": [{"actor_id": "amaka", "type": "look_up", "start_s": 1, "duration_s": 1, "target_id": "",
                                "expression": "very Shocked!"}]}]})
    p = to_scene_plan(d, "9:16")
    assert p.characters[0].ref == "amaka"
    assert p.shots[0].actions[0].emotion == "shocked"
    assert compile_plan(p, "d", "preview", "EEVEE").render.frame_end == 120
