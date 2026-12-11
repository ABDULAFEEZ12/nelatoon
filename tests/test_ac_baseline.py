"""A–C animation baseline lock (accepted 2026-12-09).

Both test shots must compile to exactly the accepted A–C graphs. Later phases add their
behaviour behind switches; with those switches off, these hashes must not move. If a change is
*meant* to alter A–C output, update tests/fixtures/ac_baseline.json deliberately and say why.
"""
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.app.core import style  # noqa: E402
from backend.app.core.compiler import compile_plan  # noqa: E402
from backend.app.core.plan_schema import ScenePlan  # noqa: E402
from backend.app.core.plan_validation import sanitize_plan  # noqa: E402

BASELINE = json.loads((ROOT / "tests" / "fixtures" / "ac_baseline.json").read_text(encoding="utf-8"))


def compile_fixture(name: str, staging: bool = False):
    """Compile a test shot; Phase D staging is off by default (the A–C baseline has none)."""
    saved = style.STAGING["enabled"]
    style.STAGING["enabled"] = staging
    try:
        return _compile(name)
    finally:
        style.STAGING["enabled"] = saved


def _compile(name: str):
    plan, _ = sanitize_plan(ScenePlan.model_validate_json(
        (ROOT / "tests" / "fixtures" / f"{name}.json").read_text(encoding="utf-8")), None)
    return compile_plan(plan, "baseline", "preview", "EEVEE", "preview")


@pytest.mark.parametrize("name", sorted(BASELINE))
def test_ac_baseline_graph_unchanged(name):
    g = compile_fixture(name)
    assert hashlib.sha256(g.model_dump_json().encode()).hexdigest() == BASELINE[name]["sha256"]
