"""AIProvider interface: natural-language prompt -> ScenePlan.

Any LLM vendor (or a rules engine) can implement this. The rest of the system
only ever sees a validated ScenePlan.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from ...core.plan_schema import ScenePlan


class AIProviderError(RuntimeError):
    pass


class AIProvider(ABC):
    name: str = "base"

    @abstractmethod
    def generate_plan(self, prompt: str, *, aspect_ratio: str = "16:9", target_duration_s: Optional[float] = None) -> ScenePlan:
        ...
