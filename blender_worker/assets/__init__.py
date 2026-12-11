"""Nelatoon asset library (Blender side).

The compiler references assets by name ("furniture.library_desk", "char.head", ...)
with explicit parameters (sizes, styles, colours come from the Python side). Each
builder returns a `Builder` (see mesh.py). Meshes are cached per (name, params,
quality), so 30 identical chairs share one mesh datablock. Assets with shape keys
are built per object (`unique`), because shape-key values live on the mesh.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

_BUILDERS: dict = {}
_CACHE: dict = {}


@dataclass
class AssetMesh:
    mesh: object
    slots: list
    defaults: dict
    modifiers: list = field(default_factory=list)   # [("SUBSURF", {...}), ("BEVEL", {...})]
    unique: bool = False


def asset(name: str, organic: bool = False, unique: bool = False, smooth_angle: float | None = 35.0):
    def deco(fn):
        _BUILDERS[name] = (fn, organic, unique, smooth_angle)
        return fn
    return deco


def names() -> list[str]:
    _load()
    return sorted(_BUILDERS)


def _load():
    if _BUILDERS:
        return
    from . import architecture, character, furniture, hair, props, toon  # noqa: F401  (registers builders)


def build(name: str, params: dict, quality: dict, uid: str = "") -> AssetMesh:
    _load()
    if name not in _BUILDERS:
        raise KeyError(f"unknown asset '{name}'")
    fn, organic, unique, smooth_angle = _BUILDERS[name]
    key = (name, json.dumps(params, sort_keys=True), json.dumps(quality, sort_keys=True), uid if unique else "")
    if key in _CACHE:
        return _CACHE[key]
    b = fn(dict(params), quality)
    me = b.finish(None if organic else smooth_angle)
    mods = []
    if organic and quality.get("subdiv", 1) > 0 and not params.get("no_subdiv"):
        mods.append(("SUBSURF", {"levels": 1, "render_levels": quality.get("subdiv", 1)}))
    am = AssetMesh(me, list(b.slots), dict(b.slot_defaults), mods, unique)
    _CACHE[key] = am
    return am
