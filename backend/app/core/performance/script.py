"""Machine-readable performance script: simple enough for a future AI director to write.

scene -> characters -> beats (line | reaction | pause) -> sound cues (sfx / ambience / music)
Each beat can say how every character performs during it, using the EXISTING action
vocabulary (glance, notice, nod, shake_head, think, surprised, confused, laugh, ...) and
expressions; the director only schedules them against the voice timing.
"""
from __future__ import annotations

import re
from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

from ..plan_schema import ActionType, Emotion, EnvironmentPreset, ShotType

ReactionKind = Literal["gasp", "sigh", "laugh", "confused", "shocked", "groan", "nervous_laugh", "mutter",
                       "kiss_teeth"]

# reaction -> default vocalisation, expression, body beat (existing actions)
REACTIONS: dict[str, dict] = {
    "gasp": {"text": "Ah!", "emotion": "shocked", "action": "surprised"},
    "sigh": {"text": "Haaah.", "emotion": "tired", "action": "pause"},
    "laugh": {"text": "Hahaha!", "emotion": "laughing", "action": "laugh"},
    "confused": {"text": "Ehn?", "emotion": "confused", "action": "confused"},
    "shocked": {"text": "Ehhh?!", "emotion": "shocked", "action": "surprised"},
    "groan": {"text": "Ugh.", "emotion": "disappointed", "action": "shake_head"},
    "nervous_laugh": {"text": "Heh... heh.", "emotion": "embarrassed", "action": "pause"},
    "mutter": {"text": "Hmm.", "emotion": "annoyed", "action": "glance"},
    "kiss_teeth": {"text": "Mtchew.", "emotion": "annoyed", "action": "shake_head"},
}


class Perform(BaseModel):
    """What one character does during a beat (existing animation vocabulary)."""
    character: str
    action: ActionType = "idle"
    emotion: Emotion = "neutral"
    look_at: Optional[str] = Field(default=None, description="character id to look at (eyeline to the face)")
    start_offset_s: float = 0.0
    duration_s: Optional[float] = None       # default: the whole beat


class Camera(BaseModel):
    shot_type: ShotType = "two_shot"
    subject: Optional[str] = None
    secondary: Optional[str] = None


class Beat(BaseModel):
    id: str
    kind: Literal["line", "reaction", "pause"]
    character: Optional[str] = None          # speaker (line / reaction)
    text: str = ""
    reaction: Optional[ReactionKind] = None
    emotion: Emotion = "neutral"
    energy: float = Field(default=0.5, ge=0.0, le=1.0)
    emphasis: list[str] = Field(default_factory=list, description="words to hit (bigger mouth, a nod)")
    gap_before_s: float = Field(default=0.15, ge=0.0, le=3.0)
    duration_s: Optional[float] = Field(default=None, description="pause length")
    silence: bool = Field(default=False, description="pause: intentional silence (everything but room tone drops out)")
    perform: list[Perform] = Field(default_factory=list)
    camera: Optional[Camera] = None

    @model_validator(mode="after")
    def _v(self):
        if self.kind in ("line", "reaction") and not self.character:
            raise ValueError(f"beat {self.id}: {self.kind} needs a character")
        if self.kind == "line" and not self.text.strip():
            raise ValueError(f"beat {self.id}: line needs text")
        if self.kind == "reaction" and not self.reaction:
            raise ValueError(f"beat {self.id}: reaction needs a reaction kind")
        if self.kind == "pause" and not self.duration_s:
            raise ValueError(f"beat {self.id}: pause needs duration_s")
        words = {w.lower() for w in re.findall(r"[\w']+", self.text)}
        for e in self.emphasis:
            if e.lower() not in words:
                raise ValueError(f"beat {self.id}: emphasis word {e!r} not in the line")
        return self


class Cue(BaseModel):
    kind: Literal["sfx", "ambience", "music"]
    sound: str = Field(description="sound name from core/audio/synth.SOUNDS")
    at: str = Field(default="start", description="'start', 'end', '<beat_id>.start' or '<beat_id>.end'")
    offset_s: float = 0.0
    gain_db: float = 0.0
    duration_s: Optional[float] = None       # ambience/music: default = to the end


class PerformanceScript(BaseModel):
    id: str
    title: str
    environment: EnvironmentPreset = "library"
    aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16"
    characters: list[str]
    staging: Literal["side_by_side", "facing"] = "side_by_side"
    lead_in_s: float = 0.4
    tail_s: float = 0.8
    beats: list[Beat]
    cues: list[Cue] = Field(default_factory=list)

    @model_validator(mode="after")
    def _v(self):
        ids = [b.id for b in self.beats]
        if len(set(ids)) != len(ids):
            raise ValueError("beat ids must be unique")
        chars = set(self.characters)
        for b in self.beats:
            if b.character and b.character not in chars:
                raise ValueError(f"beat {b.id}: unknown character {b.character}")
            for p in b.perform:
                if p.character not in chars or (p.look_at and p.look_at not in chars):
                    raise ValueError(f"beat {b.id}: unknown character in perform")
        for c in self.cues:
            ref = c.at.split(".")[0]
            if c.at not in ("start", "end") and ref not in ids:
                raise ValueError(f"cue {c.sound}: unknown beat {ref}")
        return self
