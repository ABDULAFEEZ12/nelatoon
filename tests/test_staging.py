"""Phase D: camera-aware staging (eyeline cheat). Validated against the frozen A–C baseline."""
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from test_ac_baseline import compile_fixture  # noqa: E402
from backend.app.core.animation import motion_qc as M  # noqa: E402
from backend.app.core.animation import staging  # noqa: E402
from backend.app.core.compiler import Compiler  # noqa: E402
from backend.app.core import style  # noqa: E402
from backend.app.core.plan_schema import ScenePlan  # noqa: E402
from backend.app.core.plan_validation import sanitize_plan  # noqa: E402


def _compiler(name, staging_on=True):
    saved = style.STAGING["enabled"]
    style.STAGING["enabled"] = staging_on
    try:
        plan, _ = sanitize_plan(ScenePlan.model_validate_json(
            (ROOT / "tests" / "fixtures" / f"{name}.json").read_text(encoding="utf-8")), None)
        c = Compiler(plan, "baseline", "preview", "EEVEE", "preview")
        return c, c.compile()
    finally:
        style.STAGING["enabled"] = saved


def _rot(q, v):
    w, x, y, z = q
    u = [x, y, z]
    cr = lambda a, b: [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
    t = [2 * c for c in cr(u, v)]
    c2 = cr(u, t)
    return [v[i] + w * t[i] + c2[i] for i in range(3)]


def face_away_series(c, g, cid="amaka"):
    """Horizontal angle between where the head actually faces and the camera, per keyed frame."""
    hm = c.humans[cid]
    world = M._world_head(hm.joint_quats)
    head = hm.head_world()
    r = math.radians(hm.p.yaw)
    keys = sorted(g.cameras[0].keys, key=lambda k: k.frame)
    out = {}
    for f, q in world.items():
        fw = _rot(q, [0.0, -1.0, 0.0])
        fw = [fw[0] * math.cos(r) - fw[1] * math.sin(r), fw[0] * math.sin(r) + fw[1] * math.cos(r)]
        cam = max((k for k in keys if k.frame <= f), key=lambda k: k.frame, default=keys[0]).location
        tc = [cam[0] - head[0], cam[1] - head[1]]
        out[f] = math.degrees(math.atan2(fw[0] * tc[1] - fw[1] * tc[0], fw[0] * tc[0] + fw[1] * tc[1]))
    return out


def test_soft_limit_is_identity_then_never_passes_the_limit():
    assert staging.soft_limit(20.0, 45.0, 10.0) == 20.0
    assert staging.soft_limit(-35.0, 45.0, 10.0) == -35.0
    vals = [staging.soft_limit(x, 45.0, 10.0) for x in range(0, 181, 5)]
    assert all(b >= a for a, b in zip(vals, vals[1:]))          # monotonic: no reversal
    assert max(vals) < 45.0 and staging.soft_limit(-170.0, 45.0, 10.0) > -45.0


@pytest.mark.parametrize("name", ["canonical_library", "acting_notice"])
def test_staging_off_is_exactly_the_ac_baseline(name):
    import hashlib
    import json
    base = json.loads((ROOT / "tests" / "fixtures" / "ac_baseline.json").read_text(encoding="utf-8"))
    g = compile_fixture(name, staging=False)
    assert hashlib.sha256(g.model_dump_json().encode()).hexdigest() == base[name]["sha256"]


def test_staging_does_not_touch_the_canonical_animation():
    on, off = compile_fixture("canonical_library", True), compile_fixture("canonical_library", False)
    assert [o.model_dump() for o in on.objects] == [o.model_dump() for o in off.objects]
    assert on.cameras == off.cameras


def test_acting_hold_faces_the_camera_and_keeps_ac_mechanics():
    c_off, g_off = _compiler("acting_notice", staging_on=False)
    c, g = _compiler("acting_notice", staging_on=True)
    hold = range(47, 77)                                     # attention returns to the book at f77
    before = max(abs(a) for f, a in face_away_series(c_off, g_off).items() if f in hold)
    after = max(abs(a) for f, a in face_away_series(c, g).items() if f in hold)
    assert before > 60 and after <= 47                         # 65 deg past the lens -> three-quarter view
    m = c.humans["amaka"].motion_metrics
    assert m["onset_spread_frames"] >= 3                       # eyes -> head -> chest still staggered
    assert m["jitter_events"] == 0
    assert m["longest_dead_hold_frames"] <= 12
    eyes = {k.frame: k.rotation for k in c.humans["amaka"].j["eye_l"].keyframes}
    assert max(abs(eyes[f][2]) for f in hold if f in eyes) <= 15  # eyes rest near centre in the hold
    assert not [d for d in g.diagnostics if "QC-FAIL" in d or "MOTION-WARN amaka" in d]
    assert any(d.startswith("STAGING amaka") for d in g.diagnostics)


def test_staging_is_deterministic():
    a, b = compile_fixture("acting_notice", True), compile_fixture("acting_notice", True)
    assert a.model_dump_json() == b.model_dump_json()
