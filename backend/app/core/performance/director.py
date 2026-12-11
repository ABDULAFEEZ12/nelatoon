"""Performance director: script -> voices -> measured timeline -> ScenePlan + audio plan.

    PerformanceScript
      -> VoiceProvider.generate_voice() per line / reaction (cached, deterministic)
      -> Timeline: beat start/end, word + emphasis times, pauses, reactions (frame-quantised)
      -> ScenePlan using only the EXISTING action vocabulary at those times (frozen A-D solver)
      -> AudioPlan: dialogue / reaction / sfx / ambience / music clips + speech + silence windows

Nothing here animates: it schedules. The lip pass (lipsync.py) runs after the solver.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

from ...providers.voice import VoiceClip, VoiceProfile, VoiceProvider
from ..audio import mixer, synth, wavio
from ..characters.registry import definitions
from ..characters.rig import Body
from ..plan_schema import (ActionSpec, CameraSpec, CharacterSpec, DialogueLine, EnvironmentSpec, LightingSpec,
                           ScenePlan, ShotSpec, SoundCue, SpatialRelation)
from .script import REACTIONS, Beat, PerformanceScript

FPS = 24


def q(t: float) -> float:
    """Quantise a time to the frame grid so audio and animation agree exactly."""
    return round(t * FPS) / FPS


@dataclass
class TimedBeat:
    id: str
    kind: str
    character: Optional[str]
    start: float
    end: float
    text: str = ""
    emotion: str = "neutral"
    energy: float = 0.5
    clip: Optional[str] = None                 # wav path
    clip_key: str = ""
    words: list = field(default_factory=list)   # [{text, start, end}] absolute seconds
    chars: list = field(default_factory=list)
    emphasis: list = field(default_factory=list)  # [{word, time}]
    silence: bool = False


@dataclass
class Performance:
    script_id: str
    provider: str
    fps: int
    total_s: float
    frames: int
    beats: list
    cues: list
    speech: list            # [(start, end)] of all voiced beats
    silence: list           # [(start, end)] intentional silences

    def to_json(self) -> dict:
        return asdict(self)

    def timing_hash(self) -> str:
        import hashlib
        d = self.to_json()
        for b in d["beats"]:
            b.pop("clip", None)           # paths differ per machine; timing must not
        return hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()


def voice_profile(cid: str, provider: str) -> VoiceProfile:
    d = definitions()[cid]
    v = (d.toon or {}).get("voice") or {}
    return VoiceProfile(character=cid, provider=provider, voice_id=(v.get("provider_voices") or {}).get(provider),
                        model=v.get("model"), speed=v.get("speed", 1.0), pitch_hz=v.get("pitch_hz", 120.0),
                        energy=v.get("energy", 0.5), emotional_range=v.get("emotional_range", 0.5),
                        pause_style=v.get("pause_style", "normal"), delivery=v.get("delivery", ""),
                        stability=v.get("stability", 0.5), similarity=v.get("similarity", 0.75),
                        style=v.get("style", 0.3))


def _beat_text(b: Beat) -> str:
    if b.kind == "reaction":
        return b.text or REACTIONS[b.reaction]["text"]
    return b.text


def _beat_emotion(b: Beat) -> str:
    if b.kind == "reaction" and b.emotion == "neutral":
        return REACTIONS[b.reaction]["emotion"]
    return b.emotion


def build_timeline(script: PerformanceScript, provider: VoiceProvider) -> Performance:
    t = q(script.lead_in_s)
    beats, speech, silence = [], [], []
    for b in script.beats:
        start = q(t + b.gap_before_s)
        tb = TimedBeat(id=b.id, kind=b.kind, character=b.character, start=start, end=start, text=_beat_text(b),
                       emotion=_beat_emotion(b), energy=b.energy, silence=b.silence)
        if b.kind == "pause":
            tb.end = q(start + b.duration_s)
            if b.silence:
                silence.append((tb.start, tb.end))
        else:
            clip: VoiceClip = provider.generate_voice(tb.text, voice_profile(b.character, provider.name), tb.emotion)
            tb.end = q(start + clip.duration_s)
            tb.clip, tb.clip_key = str(clip.path), clip.cache_key
            tb.chars = [{"text": c.text, "start": round(start + c.start, 4), "end": round(start + c.end, 4)} for c in clip.chars]
            tb.words = [{"text": w.text, "start": round(start + w.start, 4), "end": round(start + w.end, 4)} for w in clip.words]
            for e in b.emphasis:
                w = next((w for w in tb.words if re.sub(r"[^\w']", "", w["text"]).lower() == e.lower()), None)
                if w:
                    tb.emphasis.append({"word": e, "time": w["start"]})
            voiced = [w for w in tb.words] or [{"start": start, "end": tb.end}]
            speech.append((voiced[0]["start"], voiced[-1]["end"]))
        beats.append(tb)
        t = tb.end
    total = q(t + script.tail_s)
    by_id = {b.id: b for b in beats}
    cues = []
    for c in script.cues:
        if c.at == "start":
            at = 0.0
        elif c.at == "end":
            at = total
        else:
            bid, edge = (c.at.split(".") + ["start"])[:2]
            at = by_id[bid].start if edge == "start" else by_id[bid].end
        at = max(0.0, q(at + c.offset_s))
        dur = c.duration_s if c.duration_s else max(0.1, total - at)
        cues.append({"kind": c.kind, "sound": c.sound, "start": at, "duration": round(dur, 4), "gain_db": c.gain_db})
    return Performance(script_id=script.id, provider=provider.name, fps=FPS, total_s=total,
                       frames=int(round(total * FPS)), beats=beats, cues=cues, speech=speech, silence=silence)


# ------------------------------------------------------------------ ScenePlan


def _head_point(cid: str, pos) -> list:
    b = Body.from_def(definitions()[cid])
    crown = b.crown_z() if hasattr(b, "crown_z") else definitions()[cid].height_m
    return [round(pos[0], 3), round(pos[1], 3), round(crown - b.head_h * 0.45, 3)]


def _relations(script: PerformanceScript) -> list:
    a, b = script.characters[0], script.characters[1]
    rel = "next_to" if script.staging == "side_by_side" else "in_front_of"
    return [SpatialRelation(subject_id=b, relation="on_floor", target_id="floor"),
            SpatialRelation(subject_id=a, relation=rel, target_id=b)]


def _shots(script: PerformanceScript, perf: Performance) -> list[tuple[float, float, CameraSpec]]:
    cams, cur = [], None
    for b, tb in zip(script.beats, perf.beats):
        if b.camera is not None:
            cs = CameraSpec(shot_type=b.camera.shot_type, subject_id=b.camera.subject or script.characters[0],
                            secondary_subject_id=b.camera.secondary)
            if cur is None or cs != cur[2]:
                cams.append([0.0 if cur is None else tb.start, None, cs])
                cur = cams[-1]
    if not cams:
        cams = [[0.0, None, CameraSpec(shot_type="two_shot", subject_id=script.characters[0],
                                       secondary_subject_id=script.characters[1])]]
    for i, c in enumerate(cams):
        c[1] = cams[i + 1][0] if i + 1 < len(cams) else perf.total_s
    return [(s, e, c) for s, e, c in cams]


def _performs(script: PerformanceScript, perf: Performance, heads: dict) -> list[tuple[str, str, float, float, str, Optional[list]]]:
    """(character, action, start, end, emotion, look point) in absolute seconds."""
    out = []
    others = {c: [o for o in script.characters if o != c] for c in script.characters}
    for b, tb in zip(script.beats, perf.beats):
        given = {p.character for p in b.perform}
        for p in b.perform:
            s = tb.start + p.start_offset_s
            e = s + p.duration_s if p.duration_s else tb.end
            to = heads.get(p.look_at) if p.look_at else None
            act = p.action
            if to is not None and act == "idle":
                act = "glance"
            out.append((p.character, act, s, max(e, s + 0.25), p.emotion, to))
            if to is not None and act not in ("glance", "notice"):    # keep the eyeline during any body beat
                out.append((p.character, "glance", s, max(e, s + 0.25), p.emotion, to))
        if b.kind in ("line", "reaction"):
            sp = b.character
            if sp not in given:
                act = REACTIONS[b.reaction]["action"] if b.kind == "reaction" else "glance"
                to = heads.get(others[sp][0]) if act in ("glance",) else None
                out.append((sp, act, tb.start, max(tb.end, tb.start + 0.3), tb.emotion, to))
            if tb.energy >= 0.5:                         # animated delivery: a nod lands on each emphasised word
                for em in tb.emphasis:
                    out.append((sp, "nod", em["time"] - 0.05, em["time"] + 0.45, tb.emotion, None))
            for o in others[sp]:
                if o not in given:
                    out.append((o, "glance", tb.start, tb.end, "neutral", heads.get(sp)))
    return _hold_through_gaps(out, perf.total_s)


HOLD_GAP_S = 1.0


def _hold_through_gaps(out: list, total: float) -> list:
    """A character never drops to rest between beats: each look/expression holds until that
    character's next look starts (short gaps) or to the end of the scene, so the frozen
    solver sees continuous intent instead of snapping back to the rest gaze."""
    res = []
    by_char: dict = {}
    for item in out:
        by_char.setdefault(item[0], []).append(item)
    for cid, items in by_char.items():
        looks = sorted([i for i in items if i[1] in ("glance", "notice", "think")], key=lambda x: x[2])
        for k, (c, act, s, e, emo, to) in enumerate(looks):
            nxt = looks[k + 1][2] if k + 1 < len(looks) else total
            if 0 < nxt - e <= HOLD_GAP_S or k + 1 == len(looks):
                e = nxt
            res.append((c, act, s, e, emo, to))
        res += [i for i in items if i[1] not in ("glance", "notice", "think")]
    return res


def scene_plan(script: PerformanceScript, perf: Performance, heads: Optional[dict] = None) -> ScenePlan:
    heads = heads or {}
    shots = []
    performs = _performs(script, perf, heads)
    for i, (s0, s1, cam) in enumerate(_shots(script, perf)):
        acts = []
        for cid, act, a0, a1, emo, to in sorted(performs, key=lambda x: (x[2], x[0], x[1])):
            lo, hi = max(a0, s0), min(a1, s1)
            if hi - lo < 1.0 / FPS:
                continue
            acts.append(ActionSpec(actor_id=cid, type=act, start_s=round(lo - s0, 4), duration_s=round(hi - lo, 4),
                                   emotion=emo, to=to))
        dlg = [DialogueLine(speaker_id=tb.character, text=tb.text, start_s=round(tb.start - s0, 4), emotion=tb.emotion)
               for tb in perf.beats if tb.kind != "pause" and s0 <= tb.start < s1]
        sfx = [SoundCue(description=c["sound"], start_s=round(c["start"] - s0, 4)) for c in perf.cues
               if c["kind"] == "sfx" and s0 <= c["start"] < s1]
        shots.append(ShotSpec(id=f"p{i + 1}", description=f"{script.title} {i + 1}", duration_s=round(s1 - s0, 4),
                              camera=cam, actions=acts, dialogue=dlg, sfx=sfx))
    return ScenePlan(title=script.title, aspect_ratio=script.aspect_ratio,
                     environment=EnvironmentSpec(preset=script.environment),
                     characters=[CharacterSpec(id=c, name=definitions()[c].name, ref=c, featured=True)
                                 for c in script.characters],
                     relations=_relations(script), shots=shots, lighting=LightingSpec(preset="soft_day"))


def staged_plan(script: PerformanceScript, perf: Performance) -> ScenePlan:
    """Two passes: lay the scene out once to learn where everyone stands, then aim eyelines
    at real face heights (the frozen notice/glance accepts an explicit [x, y, z] target)."""
    from ..compiler import Compiler
    probe = scene_plan(script, perf)
    C = Compiler(probe, "probe", "preview", "EEVEE", "preview")
    layout = C.layout_only() if hasattr(C, "layout_only") else None
    if layout is None:
        g = C.compile()
        pos = {c: next(o.location for o in g.objects if o.id == f"char_{c}") for c in script.characters}
    else:
        pos = {c: layout.placed[c].pos for c in script.characters}
    heads = {c: _head_point(c, pos[c]) for c in script.characters}
    return scene_plan(script, perf, heads)


# ------------------------------------------------------------------ audio


def audio_clips(perf: Performance) -> list:
    clips = []
    for tb in perf.beats:
        if tb.clip:
            x, _ = wavio.read(Path(tb.clip))
            clips.append(mixer.Clip("dialogue" if tb.kind == "line" else "reaction", tb.id, x, tb.start,
                                    rms_normalise=True))
    for c in perf.cues:
        layer = {"sfx": "sfx", "music": "music", "ambience": "ambience"}[c["kind"]]
        if c["sound"] in ("generator_hum",):
            layer = "environment"
        clips.append(mixer.Clip(layer, c["sound"], synth.render(c["sound"], c["duration"]), c["start"], c["gain_db"]))
    return clips


def mix(perf: Performance, duration_s: Optional[float] = None) -> mixer.MixResult:
    return mixer.mix(audio_clips(perf), duration_s or perf.total_s, perf.speech, perf.silence)


def load_script(path: Path) -> PerformanceScript:
    return PerformanceScript.model_validate(json.loads(Path(path).read_text(encoding="utf-8")))


def frames_of(t: float) -> int:
    return 1 + int(math.floor(t * FPS + 1e-6))
