"""Audio + voice + performance foundation: provider abstraction, timing, lip pass, mix QC.

All tests use the offline mock voice (no network, no key, no cost) except where the
ElevenLabs request/response handling is exercised against a fake HTTP response."""
import base64
import json
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from backend.app.core.audio import mixer, synth, wavio  # noqa: E402
from backend.app.core.audio.mp4info import tracks  # noqa: E402
from backend.app.core.compiler import compile_plan  # noqa: E402
from backend.app.core.performance import director as D  # noqa: E402
from backend.app.core.performance.script import PerformanceScript  # noqa: E402
from backend.app.providers.voice import (MissingCredentials, VoiceProfile, VoiceProviderError,  # noqa: E402
                                         get_voice_provider)
from backend.app.providers.voice.base import VoiceProvider  # noqa: E402

SCRIPT = ROOT / "backend/app/core/performance/scripts/test_ready.json"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    cache = tmp_path_factory.mktemp("voice")
    script = D.load_script(SCRIPT)
    perf = D.build_timeline(script, get_voice_provider("mock", cache))
    plan = D.staged_plan(script, perf)
    g = compile_plan(plan, "perf_test", "preview", "EEVEE", "preview", performance=perf)
    return script, perf, plan, g, cache


# ------------------------------------------------------------------ provider abstraction


def test_provider_interface_and_factory(tmp_path):
    p = get_voice_provider("mock", tmp_path)
    assert isinstance(p, VoiceProvider)
    clip = p.generate_voice("Okay. Which course?", VoiceProfile("ngozi", pitch_hz=210), "deadpan")
    assert clip.path.exists() and clip.duration_s > 0.5
    assert [w.text for w in clip.words] == ["Okay", "Which", "course"]
    assert abs(wavio.duration(clip.path) - clip.duration_s) < 1e-3
    with pytest.raises(VoiceProviderError):
        get_voice_provider("nope", tmp_path)


def test_provider_cache_is_deterministic(tmp_path):
    p = get_voice_provider("mock", tmp_path)
    prof = VoiceProfile("tunde", pitch_hz=108, speed=0.9)
    a = p.generate_voice("Relax.", prof, "smug")
    b = get_voice_provider("mock", tmp_path).generate_voice("Relax.", prof, "smug")
    assert a.cache_key == b.cache_key and a.path.read_bytes() == b.path.read_bytes()
    c = p.generate_voice("Relax.", prof, "shocked")
    assert c.cache_key != a.cache_key


def test_missing_credentials_fail_clearly(tmp_path):
    p = get_voice_provider("elevenlabs", tmp_path, None)
    with pytest.raises(MissingCredentials, match="ELEVENLABS_API_KEY"):
        p.generate_voice("Hello", VoiceProfile("tunde", voice_id="abc"))


def test_elevenlabs_response_parsing(tmp_path, monkeypatch):
    """Request shape + timestamp parsing against a fake response; the key never leaks into errors."""
    import httpx
    from backend.app.providers.voice import elevenlabs as EL
    pcm = struct.pack("<" + "h" * 4410, *([1000, -1000] * 2205))
    seen = {}

    def fake_post(url, params=None, headers=None, json=None, timeout=None):
        seen.update(url=url, params=params, headers=headers, body=json)
        body = {"audio_base64": base64.b64encode(pcm).decode(),
                "alignment": {"characters": list("Hi."), "character_start_times_seconds": [0.0, 0.03, 0.06],
                              "character_end_times_seconds": [0.03, 0.06, 0.1]}}
        return httpx.Response(200, json=body)
    monkeypatch.setattr(EL.httpx, "post", fake_post)
    p = EL.ElevenLabsVoiceProvider(tmp_path, "test-key-not-real")
    clip = p.generate_voice("Hi.", VoiceProfile("tunde", voice_id="VOICE123", speed=0.9, style=0.4), "smug")
    assert seen["url"].endswith("/text-to-speech/VOICE123/with-timestamps")
    assert seen["params"]["output_format"] == "pcm_44100"
    assert seen["body"]["voice_settings"]["speed"] == 0.9
    assert abs(clip.duration_s - 0.1) < 1e-6 and [c.text for c in clip.chars] == ["H", "i", "."]

    def fail_post(*a, **k):
        return httpx.Response(401, json={"detail": "bad"})
    monkeypatch.setattr(EL.httpx, "post", fail_post)
    with pytest.raises(MissingCredentials) as e:
        p.generate_voice("Another line.", VoiceProfile("tunde", voice_id="VOICE123"))
    assert "test-key-not-real" not in str(e.value)


def test_voice_profiles_come_from_the_cast():
    t, n = D.voice_profile("tunde", "mock"), D.voice_profile("ngozi", "mock")
    assert t.pause_style == "drawn_out" and n.pause_style == "clipped"
    assert t.speed < n.speed and t.pitch_hz < n.pitch_hz and t.energy > n.energy


# ------------------------------------------------------------------ script + timing


def test_script_validation():
    d = json.loads(SCRIPT.read_text(encoding="utf-8"))
    PerformanceScript.model_validate(d)
    for mutate in (lambda d: d["beats"][0].update(character="kunle"),
                   lambda d: d["beats"][0].update(emphasis=["notaword"]),
                   lambda d: d["beats"][2].pop("duration_s"),
                   lambda d: d["cues"].append({"kind": "sfx", "sound": "x", "at": "nobeat.end"})):
        bad = json.loads(json.dumps(d))
        mutate(bad)
        with pytest.raises(Exception):
            PerformanceScript.model_validate(bad)


def test_timeline_is_ordered_quantised_and_deterministic(built, tmp_path):
    script, perf, *_ = built
    fps = perf.fps
    prev_end = 0.0
    for b in perf.beats:
        assert b.start >= prev_end - 1e-9 and b.end > b.start
        assert abs(b.start * fps - round(b.start * fps)) < 1e-6 and abs(b.end * fps - round(b.end * fps)) < 1e-6
        prev_end = b.end
    for cid in script.characters:            # a character never talks over itself
        spans = sorted((b.start, b.end) for b in perf.beats if b.character == cid and b.kind != "pause")
        assert all(a[1] <= b[0] for a, b in zip(spans, spans[1:]))
    assert 5.0 <= perf.total_s <= 13.0
    again = D.build_timeline(script, get_voice_provider("mock", tmp_path))
    assert again.timing_hash() == perf.timing_hash()


def test_timing_has_the_comedy_structure(built):
    _, perf, *_ = built
    kinds = [b.kind for b in perf.beats]
    assert kinds == ["line", "line", "pause", "line", "reaction"]
    assert perf.silence and perf.silence[0][1] - perf.silence[0][0] >= 1.0      # the beat before the answer
    assert any(e["word"] == "everything" for e in perf.beats[0].emphasis)
    verdict = perf.beats[-1]
    sfx = next(c for c in perf.cues if c["kind"] == "sfx")
    music = next(c for c in perf.cues if c["kind"] == "music")
    assert verdict.end <= sfx["start"] <= music["start"] < perf.total_s


# ------------------------------------------------------------------ animation sync


def test_plan_uses_only_existing_actions_at_voice_times(built):
    _, perf, plan, g, _ = built
    from typing import get_args
    from backend.app.core.plan_schema import ActionType
    known = set(get_args(ActionType))
    acts = [a for s in plan.shots for a in s.actions]
    assert acts and all(a.type in known for a in acts)
    assert g.render.frame_end == perf.frames
    assert any(d.startswith("QC-OK") for d in g.diagnostics)
    assert not [d for d in g.diagnostics if "joint snaps" in d]


def test_lip_pass_moves_mouth_only_in_speech(built):
    _, perf, _, g, _ = built
    fps = perf.fps
    lip = [d for d in g.diagnostics if d.startswith("LIPSYNC ")]
    assert len(lip) == 4
    for cid in ("tunde", "ngozi"):
        mouth = next(o for o in g.objects if o.id == f"char_{cid}_mouth")
        own = [b for b in perf.beats if b.character == cid and b.kind != "pause"]
        inside = [k for k in mouth.shape_keys if any(b.start * fps <= k.frame - 1 <= b.end * fps for b in own)]
        assert max(k.values.get("open", 0) for k in inside) > 0.4       # the mouth really moves when talking
        opens = [k.values.get("open", 0) for k in inside]
        assert sum(1 for a, b in zip(opens, opens[1:]) if abs(a - b) > 0.05) > 5   # and articulates
    # the listener's mouth is untouched by the pass while the other speaks (blank silence beat)
    blank = next(b for b in perf.beats if b.id == "blank")
    tm = next(o for o in g.objects if o.id == "char_tunde_mouth")
    assert all(k.values.get("open", 0) < 0.3 for k in tm.shape_keys if blank.start * fps + 3 <= k.frame - 1 <= blank.end * fps - 3)


def test_no_performance_means_no_lip_pass(built):
    _, perf, plan, _, _ = built
    g = compile_plan(plan, "perf_test_plain", "preview", "EEVEE", "preview")
    assert not [d for d in g.diagnostics if d.startswith("LIPSYNC")]


# ------------------------------------------------------------------ mix


def test_mix_layers_levels_and_silence(built):
    _, perf, _, g, _ = built
    video_s = g.render.frame_end / g.render.fps
    res = D.mix(perf, video_s)
    lv = res.layer_rms_dbfs
    assert abs(res.duration_s - video_s) < 1.0 / perf.fps
    for layer in ("dialogue", "reaction", "sfx", "ambience", "music", "environment"):
        assert lv[layer] > -90, f"{layer} missing"
    assert res.clipped_samples == 0 and res.peak_dbfs <= -0.5
    assert lv["sfx"] < lv["dialogue"] and lv["music"] < lv["dialogue"] - 3 and lv["ambience"] < lv["dialogue"] - 15
    assert all(v < -50 for v in res.windows["silence_rms_dbfs"])
    assert all(v > -40 for v in res.windows["speech_rms_dbfs"])
    again = D.mix(perf, video_s)
    assert again.samples == res.samples


def test_synth_sounds_are_deterministic():
    for name in synth.SOUNDS:
        a, b = synth.render(name, 0.5), synth.render(name, 0.5)
        assert a == b and max(abs(v) for v in a) == pytest.approx(1.0)


def test_mixer_rejects_unknown_layer():
    with pytest.raises(ValueError):
        mixer.mix([mixer.Clip("vocals", "x", [0.1], 0.0)], 0.1, [], [])


def test_rendered_prototype_if_present():
    """Checks the last full render (tests/performance_prototype.py) when it exists."""
    for out in (ROOT / "dist/performance/elevenlabs", ROOT / "dist/performance/mock"):
        mp4 = out / "video.mp4"
        if mp4.exists():
            tr = tracks(mp4)
            v = next(t for t in tr if t.get("type") == "vide")
            a = next(t for t in tr if t.get("type") == "soun")
            assert abs(v["duration_s"] - a["duration_s"]) < 0.1
            assert (out / "mix.wav").exists() and (out / "timing.json").exists()
            return
    pytest.skip("no rendered prototype yet")
