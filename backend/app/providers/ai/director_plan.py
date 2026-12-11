"""The compact plan format the AI director writes (the "wire" format).

The API enforces structured output by compiling the JSON schema into a grammar,
and the full ScenePlan (voices, sfx, per-shot lighting, transitions...) is too
large for that. So the model fills this smaller, flat model with only the
decisions it must make, and `to_scene_plan()` expands it into a ScenePlan.
Fields the AI doesn't decide yet keep ScenePlan defaults.
"""
from __future__ import annotations

from pydantic import BaseModel

from ...core.plan_schema import (
    ActionSpec, ActionType, CameraMovement, CameraSpec, CharacterSpec, DialogueLine, EnvironmentPreset,
    EnvironmentSpec, LightingPreset, LightingSpec, MusicCue, PropKind, PropSpec, RelationType, ScenePlan,
    ShotSpec, ShotType, SpatialRelation, TimeOfDay,
)
from typing import Literal


class DCharacter(BaseModel):
    id: str
    ref: str                 # persistent Nelatoon character id (amaka, tunde...) or "" for an extra
    name: str
    role: str
    clothing_color: str
    pose: Literal["standing", "sitting"]
    featured: bool


class DProp(BaseModel):
    id: str
    kind: PropKind
    color: str


class DRelation(BaseModel):
    subject_id: str
    relation: RelationType
    target_id: str


class DAction(BaseModel):
    actor_id: str
    type: ActionType
    start_s: float
    duration_s: float
    target_id: str
    expression: str          # free text, mapped to the face system (unknown -> neutral)


class DLine(BaseModel):
    speaker_id: str
    text: str
    start_s: float


class DShot(BaseModel):
    id: str
    description: str
    duration_s: float
    shot_type: ShotType
    subject_id: str
    movement: CameraMovement
    actions: list[DAction]
    dialogue: list[DLine]


class DirectorPlan(BaseModel):
    title: str
    logline: str
    environment: EnvironmentPreset
    environment_description: str
    time_of_day: TimeOfDay
    lighting: LightingPreset
    mood: str
    music: str
    characters: list[DCharacter]
    props: list[DProp]
    relations: list[DRelation]
    shots: list[DShot]


def _expression(s: str) -> str:
    from typing import get_args
    from ...core.plan_schema import Emotion
    s = (s or "").strip().lower()
    known = set(get_args(Emotion))
    if s in known:
        return s
    import re
    for word in re.findall(r"[a-z]+", s):
        if word in known:
            return word
    return "neutral"


def _opt(s: str):
    s = (s or "").strip()
    return s or None


def to_scene_plan(d: DirectorPlan, aspect_ratio: str) -> ScenePlan:
    return ScenePlan(
        title=d.title, logline=d.logline, aspect_ratio=aspect_ratio,  # type: ignore[arg-type]
        environment=EnvironmentSpec(preset=d.environment, description=d.environment_description,
                                    time_of_day=d.time_of_day),
        characters=[CharacterSpec(id=c.id, ref=_opt(c.ref), name=c.name, role=c.role,
                                  color=_opt(c.clothing_color) or "#3b82f6", pose=c.pose, featured=c.featured)
                    for c in d.characters],
        props=[PropSpec(id=p.id, kind=p.kind, color=_opt(p.color)) for p in d.props],
        relations=[SpatialRelation(subject_id=r.subject_id, relation=r.relation, target_id=r.target_id)
                   for r in d.relations],
        shots=[ShotSpec(id=s.id, description=s.description, duration_s=s.duration_s,
                        camera=CameraSpec(shot_type=s.shot_type, subject_id=_opt(s.subject_id), movement=s.movement),
                        actions=[ActionSpec(actor_id=a.actor_id, type=a.type, start_s=a.start_s,
                                            duration_s=a.duration_s, target_id=_opt(a.target_id),
                                            emotion=_expression(a.expression)) for a in s.actions],  # type: ignore[arg-type]
                        dialogue=[DialogueLine(speaker_id=l.speaker_id, text=l.text, start_s=l.start_s)
                                  for l in s.dialogue])
               for s in d.shots],
        lighting=LightingSpec(preset=d.lighting, mood=d.mood),
        music=MusicCue(description=d.music) if _opt(d.music) else None,
    )
