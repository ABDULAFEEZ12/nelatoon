from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from typing import Optional

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    nelavista_data_dir: Path = ROOT / "data"
    ai_provider: str = "mock"
    anthropic_model: str = "claude-opus-5-5"
    anthropic_effort: str = "medium"
    # Read from .env or the environment; SecretStr keeps it out of logs and reprs.
    anthropic_api_key: Optional[SecretStr] = None
    # Voice (TTS) provider: "mock" (offline, deterministic) or "elevenlabs" (needs ELEVENLABS_API_KEY)
    voice_provider: str = "mock"
    elevenlabs_api_key: Optional[SecretStr] = None
    elevenlabs_model: str = "eleven_multilingual_v2"
    render_provider: str = "local"
    blender_path: str = "blender"
    blender_agent_url: str = "http://localhost:8765"
    blender_agent_token: str = ""
    render_engine: str = "CYCLES"
    # geometry/material level baked into scene.blend: preview | standard | cinematic
    asset_quality: str = "preview"

    @property
    def data_dir(self) -> Path:
        p = self.nelavista_data_dir
        p = p if p.is_absolute() else (ROOT / p)
        p.mkdir(parents=True, exist_ok=True)
        return p.resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
