"""Deterministic providers that need no API key.

- MockAIProvider: keyword-based plan so the whole pipeline can be exercised offline.
- smoke_test_plan(): the fixed "floor + cube + second object + camera + light" test.
"""
from __future__ import annotations

from typing import Optional

from ...core.plan_schema import (
    ActionSpec, CameraSpec, CharacterSpec, DialogueLine, EnvironmentSpec, LightingSpec,
    PropSpec, ScenePlan, ShotSpec,
)
from .base import AIProvider

_ENV_KEYWORDS = [
    ("exam", "exam_hall"), ("lecture", "lecture_hall"), ("class", "classroom"), ("hostel", "hostel_room"),
    ("library", "library"), ("cafeteria", "cafeteria"), ("canteen", "cafeteria"), ("office", "office"),
    ("street", "street"), ("campus", "campus"), ("university", "campus"),
]


def smoke_test_plan() -> ScenePlan:
    """Deterministic pipeline test: floor, cube, sphere, camera, light, materials."""
    return ScenePlan(
        title="Pipeline smoke test",
        logline="A cube and a sphere on a studio floor.",
        environment=EnvironmentSpec(preset="studio"),
        props=[
            PropSpec(id="red_cube", kind="cube", color="#dc2626", position=[-0.9, 0.0]),
            PropSpec(id="blue_sphere", kind="sphere", color="#2563eb", position=[0.9, 0.3]),
        ],
        shots=[
            ShotSpec(id="wide", description="Wide view of both objects", duration_s=1.0,
                     camera=CameraSpec(shot_type="wide", movement="static")),
            ShotSpec(id="orbit", description="Orbit around the scene", duration_s=1.0,
                     camera=CameraSpec(shot_type="wide", movement="orbit")),
        ],
        lighting=LightingSpec(preset="soft_day"),
    )


class MockAIProvider(AIProvider):
    name = "mock"

    def generate_plan(self, prompt: str, *, aspect_ratio: str = "16:9", target_duration_s: Optional[float] = None) -> ScenePlan:
        p = prompt.lower()
        env = next((e for k, e in _ENV_KEYWORDS if k in p), "studio")
        night = any(w in p for w in ("night", "pm", "midnight", "11:"))
        total = target_duration_s or 8.0
        each = max(2.0, total / 3)
        return ScenePlan(
            title=prompt.strip()[:60] or "Untitled",
            logline=prompt.strip(),
            aspect_ratio=aspect_ratio,  # type: ignore[arg-type]
            environment=EnvironmentSpec(preset=env, time_of_day="night" if night else "day"),  # type: ignore[arg-type]
            characters=[
                CharacterSpec(id="hero", name="Tunde", role="student", color="#16a34a", height_m=1.75),
                CharacterSpec(id="friend", name="Amaka", role="friend", color="#db2777", height_m=1.65),
            ],
            props=[PropSpec(id="laptop", kind="laptop", position=[2.6, 0.6])],
            shots=[
                ShotSpec(id="establish", description="Establish the location", duration_s=each,
                         camera=CameraSpec(shot_type="establishing", movement="dolly_in"),
                         actions=[ActionSpec(actor_id="hero", type="idle", duration_s=each),
                                  ActionSpec(actor_id="friend", type="talk", duration_s=each)]),
                ShotSpec(id="realise", description="Hero realises something", duration_s=each,
                         camera=CameraSpec(shot_type="close_up", subject_id="hero", movement="dolly_in"),
                         actions=[ActionSpec(actor_id="hero", type="surprised", duration_s=0.8, emotion="surprised")],
                         dialogue=[DialogueLine(speaker_id="hero", text="Ah! My assignment!", emotion="panicked")]),
                ShotSpec(id="react", description="Hero runs, friend laughs", duration_s=each,
                         camera=CameraSpec(shot_type="wide", subject_id="hero", movement="track"),
                         actions=[ActionSpec(actor_id="hero", type="run", duration_s=each * 0.8, to=[2.0, 0.0]),
                                  ActionSpec(actor_id="friend", type="laugh", duration_s=each)]),
            ],
            lighting=LightingSpec(preset="night_lamp" if night else "soft_day"),
        )
