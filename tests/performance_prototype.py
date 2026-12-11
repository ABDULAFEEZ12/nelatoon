"""Nelatoon performance prototype: script -> voices -> timing -> animation -> mix -> final video.

    python tests/performance_prototype.py <out_dir> [--provider mock|elevenlabs] [--no-render]

Uses the production path: director -> compile_plan(performance=...) -> runner.build_scene ->
runner.render_video(overrides={"audio": mix.wav}). Writes into out_dir:
  timing.json (performance metadata), plan.json, scene_graph.json, mix.wav, qc.json, video.mp4
The voice provider defaults to VOICE_PROVIDER from .env (mock if unset).
"""
import os
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.config import get_settings  # noqa: E402
from backend.app.core.audio import mp4info, wavio  # noqa: E402
from backend.app.core.compiler import compile_plan  # noqa: E402
from backend.app.core.performance import director as D  # noqa: E402
from backend.app.providers.voice import get_voice_provider  # noqa: E402
from blender_worker import runner  # noqa: E402

BLENDER = os.environ.get("BLENDER_PATH", "C:/Users/PC/nelavista-tools/blender-4.5.17-windows-x64/blender.exe")
SCRIPT = ROOT / "backend/app/core/performance/scripts/test_ready.json"
VOICE_CACHE = ROOT / "dist" / "voice_cache"


def mix_qc(perf, res, video_s) -> dict:
    lv = res.layer_rms_dbfs
    qc = {"duration_audio_s": round(res.duration_s, 4), "duration_video_s": round(video_s, 4),
          "durations_match": abs(res.duration_s - video_s) < 0.5 / perf.fps,
          "peak_dbfs": res.peak_dbfs, "clipped_samples": res.clipped_samples, "layer_rms_dbfs": lv,
          "silence_rms_dbfs": res.windows["silence_rms_dbfs"], "speech_rms_dbfs": res.windows["speech_rms_dbfs"]}
    qc["checks"] = {
        "dialogue_present": lv["dialogue"] > -40,
        "reaction_present": lv["reaction"] > -45,
        "no_clipping": res.clipped_samples == 0 and res.peak_dbfs <= -0.5,
        "sfx_below_dialogue": lv["sfx"] < lv["dialogue"],
        "music_below_dialogue": lv["music"] < lv["dialogue"] - 3,
        "ambience_subtle": lv["ambience"] < lv["dialogue"] - 15,
        "silence_is_silent": all(v < -50 for v in res.windows["silence_rms_dbfs"]),
        "durations_match": qc["durations_match"],
    }
    qc["ok"] = all(qc["checks"].values())
    return qc


def main():
    out = Path(sys.argv[1]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    s = get_settings()
    name = sys.argv[sys.argv.index("--provider") + 1] if "--provider" in sys.argv else s.voice_provider
    provider = get_voice_provider(name, VOICE_CACHE, s)
    script = D.load_script(SCRIPT)
    perf = D.build_timeline(script, provider)
    plan = D.staged_plan(script, perf)
    g = compile_plan(plan, f"perf_{script.id}", "preview", "EEVEE", "preview", performance=perf)
    video_s = (g.render.frame_end - g.render.frame_start + 1) / g.render.fps
    res = D.mix(perf, video_s)
    wav = wavio.write(out / "mix.wav", res.samples, res.sr)
    qc = mix_qc(perf, res, video_s)
    qc["scene_diagnostics"] = [d for d in g.diagnostics if d.startswith(("LIPSYNC", "MOTION", "STAGING", "QC", "camera"))]
    (out / "timing.json").write_text(json.dumps({**perf.to_json(), "timing_hash": perf.timing_hash()}, indent=1),
                                     encoding="utf-8")
    (out / "plan.json").write_text(plan.model_dump_json(indent=1), encoding="utf-8")
    (out / "scene_graph.json").write_text(g.model_dump_json(), encoding="utf-8")
    print(f"provider {provider.name}: {perf.total_s:.2f} s, {g.render.frame_end} frames, mix ok={qc['ok']}")
    for k, v in qc["checks"].items():
        print(f"  {'PASS' if v else 'FAIL'} {k}")
    if "--no-render" not in sys.argv:
        r = runner.build_scene(BLENDER, out / "scene_graph.json", out, log_path=out / "blender_build.log")
        print("build", r.get("ok"))
        r = runner.render_video(BLENDER, out, {"audio": str(wav)}, log_path=out / "blender_render.log")
        print("render", r.get("ok"), r.get("files"))
        tr = mp4info.tracks(out / "video.mp4")
        qc["mp4_tracks"] = tr
        vt = next((t for t in tr if t.get("type") == "vide"), {})
        at = next((t for t in tr if t.get("type") == "soun"), {})
        qc["checks"]["mp4_has_audio"] = bool(at)
        qc["checks"]["mp4_av_durations_agree"] = bool(at and vt and abs(at["duration_s"] - vt["duration_s"]) < 0.1)
        qc["ok"] = all(qc["checks"].values())
        print("mp4 tracks", tr)
    (out / "qc.json").write_text(json.dumps(qc, indent=1), encoding="utf-8")
    print("QC", "OK" if qc["ok"] else "FAILED")


if __name__ == "__main__":
    main()
