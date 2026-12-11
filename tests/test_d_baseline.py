"""A–D production baseline lock (Phase D accepted 2026-12-10).

With the shipping settings (Phase D staging ON), both test shots must compile to exactly the
accepted Phase D graphs. The A–C lock (tests/test_ac_baseline.py) separately proves that staging OFF
still reproduces A–C. A–D is frozen production infrastructure: if a change is *meant* to alter this
output, update tests/fixtures/d_baseline.json deliberately, re-render the references in baselines/d/,
and record why in docs/BASELINE.md.
"""
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from backend.app.core import style  # noqa: E402
from test_ac_baseline import compile_fixture  # noqa: E402

BASELINE = json.loads((ROOT / "tests" / "fixtures" / "d_baseline.json").read_text(encoding="utf-8"))


def test_shipping_default_is_staging_on_with_45_degree_limit():
    assert style.STAGING["enabled"] is True
    assert style.STAGING["max_face_away_deg"] == 45.0


@pytest.mark.parametrize("name", sorted(BASELINE))
def test_d_baseline_graph_unchanged(name):
    g = compile_fixture(name, staging=True)
    assert hashlib.sha256(g.model_dump_json().encode()).hexdigest() == BASELINE[name]["sha256"]


@pytest.mark.parametrize("name", sorted(BASELINE))
def test_d_baseline_quality_lines_unchanged(name):
    g = compile_fixture(name, staging=True)
    assert BASELINE[name]["motion"] in g.diagnostics
    assert BASELINE[name]["staging"] in g.diagnostics
