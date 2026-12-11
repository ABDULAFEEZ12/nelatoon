"""Animation foundations (Phase A) and behaviour layers (Phases B–C)."""
import hashlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.core import style  # noqa: E402
from backend.app.core.animation import Ease, Track, follow, motion_qc, progress  # noqa: E402
from backend.app.core.animation.motion_qc import speeds  # noqa: E402
from backend.app.core.compiler import Compiler, compile_plan  # noqa: E402
from backend.app.core.plan_schema import ScenePlan  # noqa: E402

FIX = ROOT / "tests" / "fixtures"


def _plan(name):
    return ScenePlan.model_validate_json((FIX / f"{name}.json").read_text("utf-8"))


# ---------------------------------------------------------------- foundations
def test_spacing_curves():
    assert progress(0.0) == 0.0 and progress(1.0) == 1.0
    e = Ease(2, 2, anticipation=0.1, overshoot=0.05)
    assert min(progress(u / 100, e) for u in range(101)) < -0.02          # anticipation dips backwards
    assert max(progress(u / 100, e) for u in range(101)) > 1.01           # overshoot goes past
    slow_end = Ease(1.0, 3.0)
    assert progress(0.9, slow_end) - progress(0.8, slow_end) < progress(0.3, slow_end) - progress(0.2, slow_end)


def test_spring_is_subtle_and_deterministic():
    step = [0.0] * 5 + [1.0] * 60
    a = follow(step, 24, 4.5, 0.7)
    b = follow(step, 24, 4.5, 0.7)
    assert a == b
    assert 1.0 < max(a) < 1.06                                            # overshoot, but not rubber
    assert abs(a[-1] - 1.0) < 1e-3                                         # settles


def test_track_move_hold_and_delay():
    t = Track(1, 30, 0.0).move(5, 15, 1.0)
    assert t.at(5) == 0.0 and t.at(15) == 1.0 and t.at(30) == 1.0
    d = t.delayed(4)
    assert d.at(19) == pytest.approx(1.0) and d.at(9) == 0.0


# ---------------------------------------------------------------- behaviour
def _peak(series: dict, lo: int, hi: int) -> int:
    s = speeds(series)
    window = {f: v for f, v in s.items() if lo <= f <= hi}
    return max(window, key=window.get)


@pytest.fixture(scope="module")
def acting():
    c = Compiler(_plan("acting_notice"), "t", "preview", "EEVEE")
    g = c.compile()
    return c, g


def test_eyes_lead_head_leads_chest(acting):
    c, _ = acting
    q = c.humans["amaka"].joint_quats
    notice = 27                                     # 1.1 s
    eye, neck, head, chest = (_peak(q[j], notice, notice + 30) for j in ("eye_l", "neck", "head", "spine"))
    assert eye < neck <= head <= chest, (eye, neck, head, chest)
    assert head - eye >= 6                          # the head clearly follows the eyes


def test_acting_motion_quality(acting):
    c, g = acting
    m = c.humans["amaka"].motion_metrics
    assert m["onset_spread_frames"] >= 3
    assert m["jitter_events"] == 0
    assert m["longest_dead_hold_frames"] <= 12      # alive during the hold
    assert not [d for d in g.diagnostics if "QC-FAIL" in d or "MOTION-WARN amaka" in d]


def test_blink_on_big_gaze_shift(acting):
    c, _ = acting
    lid = speeds(c.humans["amaka"].joint_quats["lid_up_l"])
    assert max(v for f, v in lid.items() if 27 <= f <= 40) > 8.0


def test_animation_is_deterministic():
    h = [hashlib.sha256(compile_plan(_plan("acting_notice"), "d", "preview", "EEVEE").model_dump_json().encode()).hexdigest()
         for _ in range(2)]
    assert h[0] == h[1]


def test_layers_off_is_the_old_simultaneous_motion():
    """Backward-compatible switch: with the new layers off, eyes/head/chest start together again."""
    flags = dict(style.ANIMATION["layers_enabled"])
    try:
        style.ANIMATION["layers_enabled"].update(look=False, expression_beats=False, overlap=False)
        c = Compiler(_plan("acting_notice"), "t", "preview", "EEVEE")
        c.compile()
        m = motion_qc.analyse(c.humans["amaka"].joint_quats, c.humans["amaka"].motion_events)
        assert (m["onset_spread_frames"] or 0) < 1.0
    finally:
        style.ANIMATION["layers_enabled"].update(flags)
