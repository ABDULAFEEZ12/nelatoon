"""Persistent character definitions.

Recurring Nelatoon characters live in definitions/<id>.json and never change between
scenes: `ref: amaka` always yields the same face, hair, skin, outfit and proportions.
Unnamed extras get a deterministic look derived from their id (same id -> same look).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Optional

from .. import style

DEF_DIR = Path(__file__).parent / "definitions"


@dataclass(frozen=True)
class CharacterDef:
    id: str
    name: str
    height_m: float
    build: str
    bust: float
    skin: str                       # sRGB hex
    face: dict
    hair: dict
    clothing: dict
    accessories: tuple = ()
    personality: str = ""
    default_expression: str = "neutral"
    default_pose: str = "standing"
    voice_id: Optional[str] = None
    persistent: bool = True
    system: str = "legacy"          # "legacy" (frozen A-D look) | "toon-1" (cast/*.json, characters/toon)
    toon: Optional[dict] = None     # the validated toon-1 cast spec (toon.spec.CastMember)


def _skin_hex(v: str) -> str:
    return style.SKIN_TONES.get(v, v if str(v).startswith("#") else "#7a4b2e")


def _from_json(d: dict) -> CharacterDef:
    return CharacterDef(id=d["id"], name=d["name"], height_m=float(d["height_m"]), build=d.get("build", "average"),
                        bust=float(d.get("bust", 0.0)), skin=_skin_hex(d["skin"]), face=dict(d.get("face", {})),
                        hair=dict(d.get("hair", {})), clothing=json.loads(json.dumps(d.get("clothing", {}))),
                        accessories=tuple(d.get("accessories", [])), personality=d.get("personality", ""),
                        default_expression=d.get("default_expression", "neutral"),
                        default_pose=d.get("default_pose", "standing"), voice_id=d.get("voice_id"))


def _from_cast(m) -> CharacterDef:
    o = m.outfit
    return CharacterDef(id=m.id, name=m.name, height_m=m.height_m, build=m.body.preset, bust=m.body.bust, skin=m.skin,
                        face={}, hair={"style": m.hair.style, "color": m.hair.color},
                        clothing={"top": {"type": o.top.type, "color": o.top.color},
                                  "bottom": {"type": o.bottom.type, "color": o.bottom.color},
                                  "shoes": {"type": o.shoes.type, "color": o.shoes.color}},
                        accessories=tuple(a.type for a in m.accessories), personality=m.personality.summary,
                        default_expression=m.default_expression, voice_id=m.voice_id, system=m.system,
                        toon=m.model_dump())


@lru_cache
def definitions() -> dict[str, CharacterDef]:
    """Legacy definitions/*.json, then the toon-1 cast (cast/*.json) on top: a cast member
    replaces a legacy definition with the same id. Ids used by the frozen A-D baselines
    (see tests/test_toon_cast.py) must not appear in the cast until those baselines move."""
    from .toon.spec import cast
    defs = {p.stem: _from_json(json.loads(p.read_text(encoding="utf-8"))) for p in sorted(DEF_DIR.glob("*.json"))}
    defs.update({cid: _from_cast(m) for cid, m in cast().items()})
    return defs


def known_ids() -> list[str]:
    return sorted(definitions())


def _hash(s: str) -> int:
    h = 2166136261
    for ch in s:
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return h


EXTRA_TOPS = ["#b45309", "#1e40af", "#6d28d9", "#be123c", "#15803d", "#0e7490", "#a16207", "#4b5563", "#f4f4f5"]
EXTRA_BOTTOMS = ["#1f2937", "#1e3a5f", "#3f3f46", "#78716c", "#2b4a7a", "#44403c"]
EXTRA_HAIR = ["low_cut", "short_curls", "short_natural", "afro", "puff", "cornrows", "braids", "locs", "ponytail"]


def resolve(spec) -> CharacterDef:
    """CharacterSpec -> CharacterDef. Persistent characters win over anything the plan says
    about looks; extras are derived deterministically from their id."""
    defs = definitions()
    ref = (getattr(spec, "ref", None) or "").strip().lower()
    for cand in (ref, spec.id.lower(), (spec.name or "").strip().lower()):
        if cand and cand in defs:
            return defs[cand]
    h = _hash(spec.id)
    feminine = (h >> 3) % 2 == 0
    tones = list(style.SKIN_TONES.values())
    top_col = spec.color if (spec.color or "").startswith("#") else EXTRA_TOPS[h % len(EXTRA_TOPS)]
    hair_style = EXTRA_HAIR[(h >> 5) % len(EXTRA_HAIR)]
    if not feminine and hair_style in ("puff", "ponytail", "braids"):
        hair_style = "low_cut"
    bottom_type = "skirt" if feminine and (h >> 9) % 3 == 0 else ("jeans" if (h >> 9) % 2 else "trousers")
    return CharacterDef(
        id=spec.id, name=spec.name or spec.id, height_m=max(1.5, min(spec.height_m or 1.72, 1.95)),
        build=["slim", "average", "broad", "average"][(h >> 11) % 4], bust=0.5 if feminine else 0.0,
        skin=tones[(h >> 13) % len(tones)],
        face={"jaw": 0.74 if feminine else 0.82, "chin": 0.1, "cheek": 0.06, "lip_full": 1.05,
              "nose_w": 0.033 if feminine else 0.037, "iris": "#33200f", "lip_color": "#55301f"},
        hair={"style": hair_style, "color": "#130d09"},
        clothing={"top": {"type": ["tshirt", "shirt", "hoodie"][(h >> 15) % 3], "color": top_col, "material": "cotton"},
                  "bottom": {"type": bottom_type, "color": EXTRA_BOTTOMS[(h >> 17) % len(EXTRA_BOTTOMS)],
                             "material": "denim" if bottom_type == "jeans" else "fabric"},
                  "shoes": {"type": ["sneaker", "leather", "sandal"][(h >> 19) % 3], "color": "#2b2b2b"}},
        persistent=False)
