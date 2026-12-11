"""ElevenLabs voice provider: text-to-speech with character-level timestamps.

POST /v1/text-to-speech/{voice_id}/with-timestamps?output_format=pcm_44100
returns base64 16-bit PCM plus per-character start/end times, which become the
performance timing. The API key comes from settings (ELEVENLABS_API_KEY in .env)
and is never logged or written anywhere.
"""
from __future__ import annotations

import base64
from pathlib import Path
from typing import Optional

import httpx

from ...core.audio import wavio
from .base import MissingCredentials, TimedUnit, VoiceClip, VoiceProfile, VoiceProvider, VoiceProviderError

API = "https://api.elevenlabs.io/v1"
# emotion -> (style delta, stability delta): more style / less stability = more animated delivery
EMOTION_SETTINGS = {"excited": (0.25, -0.15), "shocked": (0.3, -0.2), "surprised": (0.2, -0.15),
                    "angry": (0.3, -0.2), "shouting": (0.35, -0.25), "smug": (0.15, 0.0), "sad": (0.15, -0.05),
                    "tired": (0.0, 0.1), "bored": (-0.1, 0.15), "deadpan": (-0.15, 0.2), "annoyed": (0.15, -0.05),
                    "worried": (0.15, -0.1), "embarrassed": (0.1, -0.05), "disbelief": (0.2, -0.1)}


class ElevenLabsVoiceProvider(VoiceProvider):
    name = "elevenlabs"

    def __init__(self, cache_dir: Path, api_key: Optional[str], default_model: str = "eleven_multilingual_v2",
                 timeout_s: float = 60.0):
        super().__init__(cache_dir)
        self._key = api_key
        self.default_model = default_model
        self.timeout_s = timeout_s

    def _headers(self) -> dict:
        if not self._key:
            raise MissingCredentials("ElevenLabs voice provider needs ELEVENLABS_API_KEY in .env "
                                     "(or set VOICE_PROVIDER=mock to work offline)")
        return {"xi-api-key": self._key, "accept": "application/json"}

    def _synthesize(self, text: str, profile: VoiceProfile, emotion: str, out_wav: Path) -> VoiceClip:
        headers = self._headers()
        if not profile.voice_id:
            raise VoiceProviderError(f"{profile.character}: no ElevenLabs voice_id in the cast voice profile")
        ds, dst = EMOTION_SETTINGS.get(emotion, (0.0, 0.0))
        k = profile.emotional_range
        body = {"text": text, "model_id": profile.model or self.default_model,
                "voice_settings": {"stability": round(min(max(profile.stability + dst * k, 0.0), 1.0), 3),
                                   "similarity_boost": profile.similarity,
                                   "style": round(min(max(profile.style + ds * k, 0.0), 1.0), 3),
                                   "speed": round(min(max(profile.speed, 0.7), 1.2), 3),
                                   "use_speaker_boost": True}}
        url = f"{API}/text-to-speech/{profile.voice_id}/with-timestamps"
        try:
            r = httpx.post(url, params={"output_format": "pcm_44100"}, headers=headers, json=body, timeout=self.timeout_s)
        except httpx.HTTPError as e:
            raise VoiceProviderError(f"ElevenLabs request failed: {type(e).__name__}") from None
        if r.status_code == 401:
            raise MissingCredentials("ElevenLabs rejected the API key (401): check ELEVENLABS_API_KEY")
        if r.status_code >= 400:
            raise VoiceProviderError(f"ElevenLabs error {r.status_code}: {r.text[:300]}")
        d = r.json()
        samples = wavio.pcm16_to_float(base64.b64decode(d["audio_base64"]))
        wavio.write(out_wav, samples, 44100)
        al = d.get("alignment") or d.get("normalized_alignment") or {}
        chars = [TimedUnit(c, round(s, 4), round(e, 4)) for c, s, e in
                 zip(al.get("characters", []), al.get("character_start_times_seconds", []),
                     al.get("character_end_times_seconds", []))]
        return VoiceClip(path=out_wav, sample_rate=44100, duration_s=len(samples) / 44100, chars=chars,
                         provider=self.name)

    def list_voices(self) -> list[dict]:
        r = httpx.get(f"{API}/voices", headers=self._headers(), timeout=self.timeout_s)
        if r.status_code >= 400:
            raise VoiceProviderError(f"ElevenLabs error {r.status_code}")
        return [{"voice_id": v["voice_id"], "name": v.get("name"), "labels": v.get("labels", {})}
                for v in r.json().get("voices", [])]

    def sound_effect(self, prompt: str, duration_s: float, out_wav: Path) -> Path:
        """Text-to-sound (used for ambience beds that are hard to synthesize, e.g. student chatter)."""
        r = httpx.post(f"{API}/sound-generation", params={"output_format": "pcm_44100"}, headers=self._headers(),
                       json={"text": prompt, "duration_seconds": duration_s, "prompt_influence": 0.5},
                       timeout=self.timeout_s)
        if r.status_code >= 400:
            raise VoiceProviderError(f"ElevenLabs sound error {r.status_code}: {r.text[:200]}")
        wavio.write(out_wav, wavio.pcm16_to_float(r.content), 44100)
        return out_wav
