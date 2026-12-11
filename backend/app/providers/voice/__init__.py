"""Voice providers. Pick one with VOICE_PROVIDER (mock | elevenlabs)."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from .base import MissingCredentials, TimedUnit, VoiceClip, VoiceProfile, VoiceProvider, VoiceProviderError


def get_voice_provider(name: str, cache_dir: Path, settings=None) -> VoiceProvider:
    name = (name or "mock").lower()
    if name == "mock":
        from .mock import MockVoiceProvider
        return MockVoiceProvider(cache_dir / "mock")
    if name == "elevenlabs":
        from .elevenlabs import ElevenLabsVoiceProvider
        key: Optional[str] = None
        if settings is not None and settings.elevenlabs_api_key is not None:
            key = settings.elevenlabs_api_key.get_secret_value() or None
        return ElevenLabsVoiceProvider(cache_dir / "elevenlabs", key,
                                       getattr(settings, "elevenlabs_model", "eleven_multilingual_v2"))
    raise VoiceProviderError(f"unknown voice provider {name!r} (use mock or elevenlabs)")


__all__ = ["get_voice_provider", "VoiceProvider", "VoiceProfile", "VoiceClip", "TimedUnit",
           "VoiceProviderError", "MissingCredentials"]
