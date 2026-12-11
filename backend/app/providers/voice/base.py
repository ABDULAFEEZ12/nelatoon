"""VoiceProvider interface: text + a character's voice profile -> audio file + timing.

The rest of Nelatoon only sees `VoiceClip` (a WAV path, its duration and per-character /
per-word timing). Any TTS vendor, a local model or the offline mock can implement this.
Clips are cached by a hash of the full request, so a line is generated (and paid for)
once and every later run is byte-identical.
"""
from __future__ import annotations

import hashlib
import json
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional


class VoiceProviderError(RuntimeError):
    pass


class MissingCredentials(VoiceProviderError):
    pass


@dataclass(frozen=True)
class VoiceProfile:
    """How a character sounds. Provider-specific ids live next to provider-neutral intent."""
    character: str
    provider: str = "mock"
    voice_id: Optional[str] = None          # provider's voice reference
    model: Optional[str] = None
    speed: float = 1.0                       # 0.7 slow .. 1.2 fast
    pitch_hz: float = 120.0                  # nominal speaking pitch (mock uses it; others treat as intent)
    energy: float = 0.5                      # 0 flat .. 1 animated
    emotional_range: float = 0.5             # how far emotion moves the delivery
    pause_style: str = "normal"              # clipped | normal | drawn_out
    delivery: str = ""                       # free text for humans and future directors
    stability: float = 0.5                   # provider knobs (ElevenLabs-style); ignored by others
    similarity: float = 0.75
    style: float = 0.3


@dataclass
class TimedUnit:
    text: str
    start: float
    end: float


@dataclass
class VoiceClip:
    path: Path
    sample_rate: int
    duration_s: float
    chars: list[TimedUnit] = field(default_factory=list)
    words: list[TimedUnit] = field(default_factory=list)
    provider: str = ""
    cache_key: str = ""

    def to_json(self) -> dict:
        d = asdict(self)
        d["path"] = str(self.path)
        return d


def words_from_chars(chars: list[TimedUnit]) -> list[TimedUnit]:
    words, cur = [], []
    for c in chars + [TimedUnit(" ", 0, 0)]:
        if c.text.strip() and c.text not in ",.!?;:…":
            cur.append(c)
        elif cur:
            words.append(TimedUnit("".join(x.text for x in cur), cur[0].start, cur[-1].end))
            cur = []
    return words


class VoiceProvider(ABC):
    name: str = "base"

    def __init__(self, cache_dir: Path):
        self.cache_dir = Path(cache_dir)

    def request_key(self, text: str, profile: VoiceProfile, emotion: str) -> str:
        blob = json.dumps({"provider": self.name, "text": text, "emotion": emotion, "profile": asdict(profile),
                           "v": self.version()}, sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()[:24]

    def version(self) -> str:
        return "1"

    def generate_voice(self, text: str, profile: VoiceProfile, emotion: str = "neutral") -> VoiceClip:
        """Return the clip for this line, from cache when it was generated before."""
        key = self.request_key(text, profile, emotion)
        wav, meta = self.cache_dir / f"{key}.wav", self.cache_dir / f"{key}.json"
        if wav.exists() and meta.exists():
            d = json.loads(meta.read_text(encoding="utf-8"))
            return VoiceClip(path=wav, sample_rate=d["sample_rate"], duration_s=d["duration_s"],
                             chars=[TimedUnit(**c) for c in d["chars"]], words=[TimedUnit(**w) for w in d["words"]],
                             provider=d["provider"], cache_key=key)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        clip = self._synthesize(text, profile, emotion, wav)
        clip.cache_key = key
        if not clip.words:
            clip.words = words_from_chars(clip.chars)
        meta.write_text(json.dumps({k: v for k, v in clip.to_json().items() if k not in ("path", "cache_key")}, indent=1),
                        encoding="utf-8")
        return clip

    @abstractmethod
    def _synthesize(self, text: str, profile: VoiceProfile, emotion: str, out_wav: Path) -> VoiceClip:
        ...
