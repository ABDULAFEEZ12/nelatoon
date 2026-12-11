"""Canonical character specification (machine-readable) for the Nelatoon cast.

A cast member is a JSON file in characters/cast/<id>.json validated by `CastMember`.
Every look decision is a choice from toon/library.py plus a few bounded overrides, so
a character can't drift: the same file always compiles to the same parts and sizes.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from .. import face as F
from ... import style
from . import library as L

CAST_DIR = Path(__file__).resolve().parents[1] / "cast"
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def _hex(v: str) -> str:
    if not HEX.match(v or ""):
        raise ValueError(f"expected #rrggbb colour, got {v!r}")
    return v.lower()


class Body(BaseModel):
    preset: str = "student"
    overrides: dict[str, float] = Field(default_factory=dict)
    bust: float = 0.0

    @field_validator("preset")
    @classmethod
    def _p(cls, v):
        if v not in L.PROPORTIONS:
            raise ValueError(f"unknown proportion preset {v!r}")
        return v

    @model_validator(mode="after")
    def _o(self):
        base = L.PROPORTIONS[self.preset]
        for k, v in self.overrides.items():
            if k not in base:
                raise ValueError(f"unknown proportion {k!r}")
            lo, hi = L.PROPORTION_LIMITS.get(k, (base[k] * 0.75, base[k] * 1.25))
            if not lo <= v <= hi:
                raise ValueError(f"proportion {k}={v} outside [{lo:.3f}, {hi:.3f}]")
        return self

    def resolved(self) -> dict:
        return {**L.PROPORTIONS[self.preset], **self.overrides}


class Head(BaseModel):
    shape: str = "block"
    overrides: dict[str, float] = Field(default_factory=dict)

    @field_validator("shape")
    @classmethod
    def _s(cls, v):
        if v not in L.HEAD_SHAPES:
            raise ValueError(f"unknown head shape {v!r}")
        return v

    def resolved(self) -> dict:
        return {**L.HEAD_SHAPES[self.shape], **self.overrides}


class Face(BaseModel):
    overrides: dict[str, float] = Field(default_factory=dict)
    nose: str = "none"
    ears: bool = False
    brow: str = "straight"
    iris: str = "#0b0706"
    lid_tone: float = Field(default=0.88, description="eyelid skin = skin colour x this (reads as a lid)")

    @model_validator(mode="after")
    def _v(self):
        if self.nose not in L.NOSES:
            raise ValueError(f"unknown nose {self.nose!r}")
        if self.brow not in L.BROWS:
            raise ValueError(f"unknown brow {self.brow!r}")
        for k, v in self.overrides.items():
            if k not in L.FACE:
                raise ValueError(f"unknown face rule {k!r}")
            lo, hi = L.FACE_LIMITS.get(k, (L.FACE[k] * 0.7, L.FACE[k] * 1.3))
            if not lo <= v <= hi:
                raise ValueError(f"face {k}={v} outside [{lo}, {hi}]")
        _hex(self.iris)
        return self

    def resolved(self) -> dict:
        return {**L.FACE, **self.overrides}


class Hair(BaseModel):
    style: str
    color: str = "#14100d"
    accent: str = "#b91c1c"          # wraps, bands, beads
    params: dict[str, float] = Field(default_factory=dict)

    @field_validator("style")
    @classmethod
    def _s(cls, v):
        if v not in L.HAIR_STYLES:
            raise ValueError(f"unknown hair style {v!r}")
        return v

    @field_validator("color", "accent")
    @classmethod
    def _c(cls, v):
        return _hex(v)


class Top(BaseModel):
    type: str = "tshirt"
    color: str
    trim: Optional[str] = None
    fit: str = "regular"
    graphic: str = "none"
    graphic_color: str = "#f5f5f4"
    sleeve: Optional[Literal["short", "long", "rolled"]] = None

    @model_validator(mode="after")
    def _v(self):
        if self.type not in L.TOPS:
            raise ValueError(f"unknown top {self.type!r}")
        if self.fit not in L.FITS:
            raise ValueError(f"unknown fit {self.fit!r}")
        if self.graphic not in L.GRAPHICS:
            raise ValueError(f"unknown graphic {self.graphic!r}")
        self.color, self.graphic_color = _hex(self.color), _hex(self.graphic_color)
        self.trim = _hex(self.trim) if self.trim else self.color
        self.sleeve = self.sleeve or L.TOPS[self.type]["sleeve"]
        return self


class Bottom(BaseModel):
    type: str = "jeans"
    color: str = "#1e3a5f"

    @model_validator(mode="after")
    def _v(self):
        if self.type not in L.BOTTOMS:
            raise ValueError(f"unknown bottom {self.type!r}")
        self.color = _hex(self.color)
        return self


class Shoes(BaseModel):
    type: str = "sneaker"
    color: str = "#f5f5f4"
    sole: str = "#e7e5e4"
    sock: Optional[str] = None       # visible sock colour (slides + socks)

    @model_validator(mode="after")
    def _v(self):
        if self.type not in L.SHOES:
            raise ValueError(f"unknown shoes {self.type!r}")
        self.color, self.sole = _hex(self.color), _hex(self.sole)
        self.sock = _hex(self.sock) if self.sock else None
        return self


class Outfit(BaseModel):
    top: Top
    bottom: Bottom
    shoes: Shoes


class Accessory(BaseModel):
    type: str
    color: str = "#334155"
    accent: str = "#f59e0b"
    options: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _v(self):
        if self.type not in L.ACCESSORIES:
            raise ValueError(f"unknown accessory {self.type!r}")
        for k, v in self.options.items():
            allowed = L.ACCESSORIES[self.type].get(k)
            if allowed is None or v not in allowed:
                raise ValueError(f"accessory {self.type}: bad option {k}={v!r}")
        self.color, self.accent = _hex(self.color), _hex(self.accent)
        return self


class Voice(BaseModel):
    """Voice profile: provider-neutral intent + per-provider voice references."""
    speed: float = Field(default=1.0, ge=0.7, le=1.3)
    pitch_hz: float = Field(default=120.0, ge=70.0, le=320.0)
    energy: float = Field(default=0.5, ge=0.0, le=1.0)
    emotional_range: float = Field(default=0.5, ge=0.0, le=1.0)
    pause_style: Literal["clipped", "normal", "drawn_out"] = "normal"
    delivery: str = ""
    stability: float = Field(default=0.5, ge=0.0, le=1.0)
    similarity: float = Field(default=0.75, ge=0.0, le=1.0)
    style: float = Field(default=0.3, ge=0.0, le=1.0)
    provider_voices: dict[str, Optional[str]] = Field(default_factory=dict, description="provider -> voice id")
    model: Optional[str] = None


class Personality(BaseModel):
    preset: str
    summary: str
    comedic_role: str
    expression_tendencies: list[str] = Field(default_factory=list)
    signature_posture: str = ""
    walking_style: str = ""
    typical_reaction: str = ""

    @model_validator(mode="after")
    def _v(self):
        if self.preset not in L.PERSONALITIES:
            raise ValueError(f"unknown personality preset {self.preset!r}")
        for e in self.expression_tendencies:
            if F.ALIASES.get(e, e) not in F.EXPRESSIONS:
                raise ValueError(f"unknown expression {e!r}")
        return self


class CastMember(BaseModel):
    system: Literal["toon-1"] = "toon-1"
    id: str
    name: str
    role: str = "student"
    age_range: str
    gender: Literal["male", "female"]
    height_m: float
    skin: str
    body: Body = Field(default_factory=Body)
    head: Head = Field(default_factory=Head)
    face: Face = Field(default_factory=Face)
    hair: Hair
    outfit: Outfit
    accessories: list[Accessory] = Field(default_factory=list)
    signature_accessory: str = ""
    personality: Personality
    silhouette: str = Field(description="what the black silhouette alone must communicate")
    default_expression: Optional[str] = None
    voice_id: Optional[str] = None
    voice: Optional[Voice] = None

    @model_validator(mode="after")
    def _v(self):
        if not re.match(r"^[a-z][a-z0-9_]*$", self.id):
            raise ValueError("id must be snake_case")
        lo, hi = L.HEIGHT_RANGE_M
        if not lo <= self.height_m <= hi:
            raise ValueError(f"height {self.height_m} outside [{lo}, {hi}]")
        self.skin = _hex(style.SKIN_TONES.get(self.skin, self.skin))
        if self.default_expression is None:
            self.default_expression = L.PERSONALITIES[self.personality.preset]["default_expression"]
        if F.ALIASES.get(self.default_expression, self.default_expression) not in F.EXPRESSIONS:
            raise ValueError(f"unknown default expression {self.default_expression!r}")
        if self.signature_accessory and self.signature_accessory not in {a.type for a in self.accessories}:
            raise ValueError("signature_accessory must be one of the accessories")
        return self


def load_file(path: Path) -> CastMember:
    m = CastMember.model_validate(json.loads(path.read_text(encoding="utf-8")))
    if m.id != path.stem:
        raise ValueError(f"{path.name}: id {m.id!r} must match the file name")
    return m


@lru_cache
def cast() -> dict[str, CastMember]:
    return {p.stem: load_file(p) for p in sorted(CAST_DIR.glob("*.json"))}
