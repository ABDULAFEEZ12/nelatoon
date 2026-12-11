"""ScenePlan: the AI director's output.

This is the *semantic* layer: it describes a story in film terms (shots, characters,
actions, camera intent). It knows nothing about Blender. The compiler
(core/compiler.py) turns it into a geometric SceneGraph that a render backend builds.

Design notes:
- Every entity has a stable string `id` so shots/actions can reference it.
- Fields not yet used by the MVP renderer (dialogue, voice, sfx, music, emotion,
  transitions) are already in the schema so plans written today stay valid later.
- Enums are deliberately small; `description` fields carry free text the
  renderer can ignore until it learns to use it.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

SCHEMA_VERSION = "1.1"

AspectRatio = Literal["16:9", "9:16", "1:1"]

EnvironmentPreset = Literal[
    "studio",        # neutral stage, the default
    "classroom",
    "lecture_hall",
    "hostel_room",
    "campus",
    "library",
    "exam_hall",
    "cafeteria",
    "street",
    "office",
]

TimeOfDay = Literal["day", "evening", "night"]

ActionType = Literal[
    "idle", "walk", "run", "move_to", "jump", "turn", "sit", "stand",
    "point", "wave", "talk", "laugh", "cry", "surprised", "confused",
    "fall", "pick_up", "nod", "shake_head",
    "read", "turn_page", "write", "look_up", "pause", "think", "notice", "glance",
]

Emotion = Literal["neutral", "happy", "sad", "angry", "surprised", "confused", "scared", "panicked",
                  "annoyed", "shocked", "embarrassed", "excited", "tired", "suspicious", "worried", "laughing",
                  "deadpan", "focused", "thoughtful", "smug", "shouting", "crying", "disappointed",
                  "disbelief", "bored"]

ShotType = Literal["establishing", "wide", "medium_wide", "medium", "medium_close", "close_up", "extreme_close_up",
                   "over_the_shoulder", "two_shot"]

CameraMovement = Literal["static", "dolly_in", "dolly_out", "push_in", "pull_out", "pan_left", "pan_right", "orbit",
                         "track", "tilt_up", "tilt_down", "crane_up", "handheld"]

PropKind = Literal[
    "cube", "sphere", "cylinder", "cone",
    "table", "chair", "desk", "bookshelf", "window", "door", "clock",
    "laptop", "book", "open_book", "notebook", "pen", "phone", "desk_lamp",
]

# Spatial relations: "subject <relation> target". The compiler's layout solver turns these
# into coordinates. Targets may be any character/prop id, or one of the room anchors below.
RelationType = Literal[
    "sitting_on",   # character -> chair
    "on_top_of",    # small prop -> desk/table/bookshelf/notebook
    "behind",       # chair -> desk (the side the sitter uses); otherwise the target's back side
    "in_front_of",  # subject stands/sits in front of the target, facing it
    "next_to",      # beside the target, same orientation
    "against",      # furniture -> wall_back / wall_left / wall_right / wall_front
    "attached_to",  # window/clock/door -> a wall
    "on_floor",     # free-standing on the floor (target "floor")
    "facing",       # orientation hint only
]
ROOM_ANCHORS = ("floor", "wall_back", "wall_left", "wall_right", "wall_front")

LightingPreset = Literal["soft_day", "bright", "warm_evening", "night_lamp", "dramatic"]

Transition = Literal["cut", "fade"]


class VoiceSpec(BaseModel):
    """Reserved for the TTS stage. Not used by the renderer yet."""
    style: str = Field(default="", description="e.g. 'young Nigerian male, energetic, Lagos accent'")
    provider_voice_id: Optional[str] = None


class CharacterSpec(BaseModel):
    id: str = Field(description="short snake_case id, e.g. 'tunde'")
    name: str
    description: str = ""
    role: str = Field(default="", description="e.g. 'student', 'lecturer'")
    color: str = Field(default="#3b82f6", description="hex colour for clothing / placeholder body")
    height_m: float = 1.75
    voice: Optional[VoiceSpec] = None
    library_asset: Optional[str] = Field(default=None, description="future: id of a rigged character in the asset library")
    pose: Literal["standing", "sitting"] = Field(default="standing", description="starting pose; sitting characters need a sitting_on relation to a chair")
    ref: Optional[str] = Field(default=None, description="persistent Nelatoon character id (amaka, tunde, ada, chinedu, fatima, david)")
    featured: bool = Field(default=False, description="true for the main character(s) the camera is about; false for background extras")


class PropSpec(BaseModel):
    id: str
    kind: PropKind
    description: str = ""
    color: Optional[str] = Field(default=None, description="hex colour; omit to use the asset's natural material (wood, paper...)")
    position: Optional[list[float]] = Field(default=None, description="optional [x, y] floor hint in metres; prefer relations, the layout solver decides")
    scale: float = 1.0


class SpatialRelation(BaseModel):
    subject_id: str
    relation: RelationType
    target_id: str = Field(description="a character/prop id, or floor / wall_back / wall_left / wall_right / wall_front")


class EnvironmentSpec(BaseModel):
    preset: EnvironmentPreset = "studio"
    description: str = ""
    time_of_day: TimeOfDay = "day"
    floor_color: Optional[str] = None
    wall_color: Optional[str] = None


class CameraSpec(BaseModel):
    shot_type: ShotType = "medium"
    subject_id: Optional[str] = Field(default=None, description="character or prop id the camera frames; null = whole scene")
    secondary_subject_id: Optional[str] = Field(default=None, description="for over_the_shoulder / two_shot")
    movement: CameraMovement = "static"


class ActionSpec(BaseModel):
    actor_id: str
    type: ActionType
    start_s: float = Field(default=0.0, description="seconds from the start of the shot")
    duration_s: float = 1.0
    target_id: Optional[str] = Field(default=None, description="who/what the action is aimed at")
    to: Optional[list[float]] = Field(default=None, description="[x, y] destination for walk/run/move_to")
    emotion: Emotion = "neutral"


class DialogueLine(BaseModel):
    speaker_id: str
    text: str
    start_s: float = 0.0
    emotion: Emotion = "neutral"


class SoundCue(BaseModel):
    description: str
    start_s: float = 0.0


class LightingSpec(BaseModel):
    preset: LightingPreset = "soft_day"
    mood: str = ""


class ShotSpec(BaseModel):
    id: str
    description: str
    duration_s: float = 3.0
    camera: CameraSpec = Field(default_factory=CameraSpec)
    actions: list[ActionSpec] = Field(default_factory=list)
    dialogue: list[DialogueLine] = Field(default_factory=list)
    sfx: list[SoundCue] = Field(default_factory=list)
    lighting: Optional[LightingSpec] = None
    transition_in: Transition = "cut"


class MusicCue(BaseModel):
    description: str = ""
    mood: str = ""


class ScenePlan(BaseModel):
    schema_version: str = SCHEMA_VERSION
    title: str
    logline: str = ""
    aspect_ratio: AspectRatio = "16:9"
    style: str = Field(default="stylised 3D cartoon")
    environment: EnvironmentSpec = Field(default_factory=EnvironmentSpec)
    characters: list[CharacterSpec] = Field(default_factory=list)
    props: list[PropSpec] = Field(default_factory=list)
    relations: list[SpatialRelation] = Field(default_factory=list)
    shots: list[ShotSpec]
    lighting: LightingSpec = Field(default_factory=LightingSpec)
    music: Optional[MusicCue] = None

    @property
    def duration_s(self) -> float:
        return sum(s.duration_s for s in self.shots)
