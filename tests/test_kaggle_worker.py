"""Pure-Python checks for the Kaggle GPU worker (no Blender, no GPU needed)."""
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "kaggle"))

import export_job  # noqa: E402
import render_worker as rw  # noqa: E402


def _png(path: Path, complete=True):
    def chunk(kind, data):
        return len(data).to_bytes(4, "big") + kind + data + zlib.crc32(kind + data).to_bytes(4, "big")
    ihdr = (1).to_bytes(4, "big") * 2 + bytes([8, 2, 0, 0, 0])
    data = rw.PNG_SIG + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"\0\0\0\0")) + chunk(b"IEND", b"")
    path.write_bytes(data if complete else data[:-12])


def test_chunks_split_missing_frames_into_contiguous_runs():
    assert rw.chunks([1, 2, 3, 4, 5], 2) == [(1, 2), (3, 4), (5, 5)]
    assert rw.chunks([1, 2, 5, 6, 7, 10], 24) == [(1, 2), (5, 7), (10, 10)]
    assert rw.chunks([], 24) == []


def test_parse_range():
    assert rw.parse_range(None, (1, 120)) == (1, 120)
    assert rw.parse_range("10-20", (1, 120)) == (10, 20)
    assert rw.parse_range("7", (1, 120)) == (7, 7)


def test_png_ok_rejects_truncated_frames(tmp_path):
    good, cut, junk = tmp_path / "a.png", tmp_path / "b.png", tmp_path / "c.png"
    _png(good)
    _png(cut, complete=False)
    junk.write_bytes(b"not a png" * 20)
    assert rw.png_ok(good)
    assert not rw.png_ok(cut)
    assert not rw.png_ok(junk)
    assert not rw.png_ok(tmp_path / "missing.png")


def test_export_overrides_match_pipeline_numbers():
    graph = {"render": {"resolution": [720, 1280], "asset_quality": "preview"}}
    final = export_job.overrides_for(graph, "final", None)
    assert final["engine"] == "CYCLES"
    assert final["samples"] == final["quality"]["cycles_samples"]
    assert final["resolution"][1] > final["resolution"][0]  # 9:16 stays portrait
    assert export_job.overrides_for(graph, "preview", 32)["samples"] == 32


def test_bundle_code_never_contains_secrets(tmp_path):
    import zipfile
    zp = tmp_path / "b.zip"
    with zipfile.ZipFile(zp, "w") as z:
        names = export_job.add_code(z)
    assert names and all(n.startswith("code/") for n in names)
    assert not [n for n in names if ".env" in n or n.endswith(".db") or "__pycache__" in n]
    with zipfile.ZipFile(zp) as z:
        assert b"\r\n" not in z.read("code/kaggle/setup.sh")


def test_benchmark_projection_counts_per_process_setup():
    import benchmark
    p = benchmark.projections(warm=2.0, load=4.0, cold=50.0, chunk=24)
    assert p["overhead_per_process_s"] == 52.0                 # load + (cold - warm)
    assert p["s_per_frame_effective"] == round(2.0 + 52.0 / 24, 2)
    assert p["min_per_5s_shot"] == round(120 * p["s_per_frame_effective"] / 60, 1)
    assert set(benchmark.MATRICES) == {"gpu", "smoke"}
