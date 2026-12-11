"""SceneGraph: the geometric, renderer-facing intermediate representation.

Produced by core/compiler.py from a ScenePlan; consumed by
blender_worker/build_scene.py. Everything here is explicit numbers
(positions, frames, colours) so the Blender side stays a dumb builder.

Keep this in sync with blender_worker/build_scene.py, which reads the JSON form.
Coordinates: metres, Z up, floor at z=0. Rotations in degrees (XYZ euler).
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Vec3 = list[float]


class Material(BaseModel):
    id: str
    base_color: list[float]  # RGBA, linear 0..1
    roughness: float = 0.6
    metallic: float = 0.0
    emission_strength: float = 0.0
    # v2: procedural material family (skin, cotton, denim, wood, paper...) + its style params
    preset: Optional[str] = None
    params: dict = Field(default_factory=dict)


class Keyframe(BaseModel):
    frame: int
    location: Optional[Vec3] = None
    rotation: Optional[Vec3] = None
    scale: Optional[Vec3] = None
    quaternion: Optional[list[float]] = None   # v2: [w, x, y, z]; used when the object's rotation_mode is QUATERNION


class ShapeKeyFrame(BaseModel):
    frame: int
    values: dict[str, float]


class SceneObject(BaseModel):
    id: str
    primitive: Literal["empty", "plane", "cube", "sphere", "cylinder", "cone", "text", "asset"]
    location: Vec3 = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    rotation: Vec3 = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    scale: Vec3 = Field(default_factory=lambda: [1.0, 1.0, 1.0])
    material_id: Optional[str] = None
    parent_id: Optional[str] = None
    text: Optional[str] = None
    keyframes: list[Keyframe] = Field(default_factory=list)
    # v2: library asset built by blender_worker/assets ("furniture.library_desk", "char.head"...)
    asset: Optional[str] = None
    params: dict = Field(default_factory=dict)
    material_slots: dict[str, str] = Field(default_factory=dict)   # asset slot name -> material id
    unique: bool = False                                           # own mesh (needed for shape keys)
    shape_keys: list[ShapeKeyFrame] = Field(default_factory=list)
    cast_shadow: bool = True
    rotation_mode: str = "XYZ"                 # "QUATERNION" for character joints (no gimbal flips)


class Light(BaseModel):
    id: str
    type: Literal["SUN", "AREA", "POINT", "SPOT"]
    location: Vec3
    rotation: Vec3 = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    energy: float
    color: list[float] = Field(default_factory=lambda: [1.0, 1.0, 1.0])
    size: float = 1.0
    shadow: bool = True        # v2: fill/bounce lights can skip shadows (cheaper, softer)
    fill: bool = False         # v2: a fill/bounce light (shadow follows quality "fill_shadows")


class CameraKey(BaseModel):
    frame: int
    location: Vec3
    look_at: Vec3
    focus_distance: Optional[float] = None   # v2: depth of field focus (m)


class Camera(BaseModel):
    id: str
    lens_mm: float = 35.0
    keys: list[CameraKey]
    fstop: Optional[float] = None            # v2: None = no depth of field


class CameraCut(BaseModel):
    frame: int
    camera_id: str


class Marker(BaseModel):
    frame: int
    label: str


class RenderSettings(BaseModel):
    engine: str = "CYCLES"
    samples: int = 16
    resolution: list[int] = Field(default_factory=lambda: [960, 540])
    fps: int = 24
    frame_start: int = 1
    frame_end: int = 48
    preview_frames: list[int] = Field(default_factory=lambda: [24])  # one storyboard still per shot
    # v2
    asset_quality: str = "preview"           # preview | standard | cinematic
    quality: dict = Field(default_factory=dict)          # style.QUALITY[asset_quality]
    color: dict = Field(default_factory=dict)            # view_transform, look, exposure
    compositing: dict = Field(default_factory=dict)


class World(BaseModel):
    color: list[float] = Field(default_factory=lambda: [0.05, 0.05, 0.07])
    strength: float = 1.0


class SceneGraph(BaseModel):
    graph_version: str = "1.0"
    job_id: str
    title: str
    render: RenderSettings
    world: World = Field(default_factory=World)
    materials: list[Material] = Field(default_factory=list)
    objects: list[SceneObject] = Field(default_factory=list)
    lights: list[Light] = Field(default_factory=list)
    cameras: list[Camera] = Field(default_factory=list)
    camera_cuts: list[CameraCut] = Field(default_factory=list)
    markers: list[Marker] = Field(default_factory=list)
    diagnostics: list[str] = Field(default_factory=list)  # compiler checks; Blender ignores this
