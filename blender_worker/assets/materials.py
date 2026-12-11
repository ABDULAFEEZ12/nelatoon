"""Procedural material library (runs inside Blender).

`make(id, preset, rgba, params)` builds a Principled-BSDF material whose *response*
comes from the preset family (skin, cotton, denim, wood, paper...) and whose colour
comes from the scene. `params` are the style values sent by the compiler
(core/style.py MATERIALS), so the look is tuned in one place.
Subtle procedural variation (noise colour shift + micro bump) keeps surfaces from
looking like flat RGB. Everything works in EEVEE and Cycles.
"""
from __future__ import annotations

import bpy

_CACHE: dict[str, bpy.types.Material] = {}


def _set(bsdf, name, value):
    if name in bsdf.inputs:
        try:
            bsdf.inputs[name].default_value = value
        except (TypeError, ValueError):
            pass


def _mul(c, k):
    return [min(1.0, c[0] * k), min(1.0, c[1] * k), min(1.0, c[2] * k), 1.0]


def make(mid: str, preset: str | None, rgba, params: dict | None = None) -> bpy.types.Material:
    if mid in _CACHE:
        return _CACHE[mid]
    p = dict(params or {})
    mat = bpy.data.materials.new(mid)
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf = nodes.get("Principled BSDF")
    out = nodes.get("Material Output")
    col = list(rgba)[:3] + [1.0]
    _set(bsdf, "Base Color", col)
    _set(bsdf, "Roughness", p.get("roughness", 0.6))
    _set(bsdf, "Metallic", p.get("metallic", 0.0))
    _set(bsdf, "Specular IOR Level", p.get("specular", 0.5))
    mat.diffuse_color = col
    preset = preset or "plastic"

    coord = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    links.new(coord.outputs["Object"], mapping.inputs["Vector"])

    def noise(scale, detail=3.0, rough=0.5):
        n = nodes.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail
        if "Roughness" in n.inputs:
            n.inputs["Roughness"].default_value = rough
        links.new(mapping.outputs["Vector"], n.inputs["Vector"])
        return n

    def colour_variation(amount, scale, dark=0.82, light=1.12):
        if amount <= 0:
            return
        n = noise(scale)
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = _mul(col, 1 - amount * (1 - dark) * 4)
        ramp.color_ramp.elements[1].color = _mul(col, 1 + amount * (light - 1) * 4)
        ramp.color_ramp.elements[0].position = 0.3
        ramp.color_ramp.elements[1].position = 0.7
        links.new(n.outputs["Fac"], ramp.inputs["Fac"])
        links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    def bump(strength, scale, distance=0.002, source=None):
        if strength <= 0:
            return
        b = nodes.new("ShaderNodeBump")
        b.inputs["Strength"].default_value = strength
        b.inputs["Distance"].default_value = distance
        src = source or noise(scale, 6.0, 0.6)
        links.new(src.outputs["Fac"] if "Fac" in src.outputs else src.outputs[0], b.inputs["Height"])
        links.new(b.outputs["Normal"], bsdf.inputs["Normal"])

    if preset in ("skin", "lips", "eye_sclera"):
        _set(bsdf, "Subsurface Weight", p.get("subsurface", 0.2))
        _set(bsdf, "Subsurface Radius", p.get("sss_radius", [1.0, 0.4, 0.25]))
        _set(bsdf, "Subsurface Scale", p.get("sss_scale", 0.01))
        colour_variation(p.get("variation", 0.05), 40.0, 0.9, 1.06)
        bump(p.get("bump", 0.03), 180.0, 0.0008)
    elif preset in ("cotton", "fabric", "denim", "hair"):
        _set(bsdf, "Sheen Weight", p.get("sheen", 0.3))
        _set(bsdf, "Sheen Roughness", 0.5)
        colour_variation(p.get("variation", 0.05), 25.0 if preset != "hair" else 60.0)
        if preset == "denim":
            wave = nodes.new("ShaderNodeTexWave")
            wave.wave_type = "BANDS"
            wave.bands_direction = "DIAGONAL"
            wave.inputs["Scale"].default_value = 260.0
            wave.inputs["Distortion"].default_value = 2.0
            links.new(mapping.outputs["Vector"], wave.inputs["Vector"])
            bump(p.get("bump", 0.12), 0, 0.0006, source=wave)
        elif preset == "hair":
            bump(p.get("bump", 0.6), 220.0, 0.003)
        else:
            bump(p.get("bump", 0.05), 400.0, 0.0006)
    elif preset in ("wood", "floor_wood", "painted_wood"):
        _set(bsdf, "Coat Weight", p.get("coat", 0.0))
        _set(bsdf, "Coat Roughness", 0.25)
        if preset == "painted_wood":
            colour_variation(p.get("variation", 0.03), 12.0)
        else:
            src = coord.outputs["Object"]
            if preset == "floor_wood":
                brick = nodes.new("ShaderNodeTexBrick")
                brick.inputs["Scale"].default_value = 1.0
                brick.inputs["Brick Width"].default_value = 1.4
                brick.inputs["Row Height"].default_value = p.get("plank_width", 0.18)
                brick.inputs["Mortar Size"].default_value = 0.002
                brick.inputs["Color1"].default_value = _mul(col, 1.08)
                brick.inputs["Color2"].default_value = _mul(col, 0.86)
                brick.inputs["Mortar"].default_value = _mul(col, 0.45)
                links.new(src, brick.inputs["Vector"])
            wave = nodes.new("ShaderNodeTexWave")
            wave.inputs["Scale"].default_value = p.get("grain_scale", 6.0)
            wave.inputs["Distortion"].default_value = p.get("distortion", 6.0)
            wave.inputs["Detail"].default_value = 3.0
            links.new(mapping.outputs["Vector"], wave.inputs["Vector"])
            ramp = nodes.new("ShaderNodeValToRGB")
            v = p.get("variation", 0.18)
            ramp.color_ramp.elements[0].color = _mul(col, 1 - v)
            ramp.color_ramp.elements[1].color = _mul(col, 1 + v * 0.6)
            links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
            if preset == "floor_wood":
                mix = nodes.new("ShaderNodeMix")
                mix.data_type = "RGBA"
                mix.blend_type = "MULTIPLY"
                mix.inputs["Factor"].default_value = 1.0
                links.new(brick.outputs["Color"], mix.inputs["A"])
                links.new(ramp.outputs["Color"], mix.inputs["B"])
                gain = nodes.new("ShaderNodeMix")
                gain.data_type = "RGBA"
                gain.blend_type = "DIVIDE"
                gain.inputs["Factor"].default_value = 1.0
                links.new(mix.outputs["Result"], gain.inputs["A"])
                gain.inputs["B"].default_value = col
                links.new(gain.outputs["Result"], bsdf.inputs["Base Color"])
                bump(0.25, 0, 0.001, source=brick)
            else:
                links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
                bump(p.get("bump", 0.03), 0, 0.0008, source=wave)
    elif preset == "metal":
        _set(bsdf, "Metallic", 1.0)
        colour_variation(p.get("variation", 0.03), 30.0)
    elif preset == "glass":
        _set(bsdf, "Transmission Weight", p.get("transmission", 1.0))
        _set(bsdf, "IOR", p.get("ior", 1.45))
        _set(bsdf, "Roughness", p.get("roughness", 0.02))
        if hasattr(mat, "surface_render_method"):  # EEVEE Next: see-through glass
            mat.surface_render_method = "BLENDED"
        _set(bsdf, "Alpha", 0.25)
    elif preset in ("paper", "cardboard", "concrete", "plaster"):
        colour_variation(p.get("variation", 0.03), 18.0)
        bump(p.get("bump", 0.01), 300.0, 0.0005)
    elif preset == "paper_text":
        # ruled "text": thin dark bands across the page
        wave = nodes.new("ShaderNodeTexWave")
        wave.wave_type = "BANDS"
        wave.bands_direction = "Y"
        wave.wave_profile = "SAW"
        wave.inputs["Scale"].default_value = 1.0 / max(p.get("line_spacing", 0.006), 1e-4) / 6.28
        links.new(coord.outputs["Object"], wave.inputs["Vector"])
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = _mul(col, 1 - p.get("ink", 0.5))
        ramp.color_ramp.elements[0].position = 0.0
        ramp.color_ramp.elements[1].color = col
        ramp.color_ramp.elements[1].position = 0.22
        links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
        links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    elif preset in ("emissive", "screen", "light_panel", "sky_window"):
        _set(bsdf, "Emission Color", col)
        _set(bsdf, "Emission Strength", p.get("strength", 5.0))
    elif preset == "eye_iris":
        # radial iris: darker rim, lighter centre
        grad = nodes.new("ShaderNodeTexGradient")
        grad.gradient_type = "SPHERICAL"
        links.new(coord.outputs["Object"], grad.inputs["Vector"])
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = _mul(col, 0.45)
        ramp.color_ramp.elements[1].color = _mul(col, 1.35)
        links.new(grad.outputs["Fac"], ramp.inputs["Fac"])
        links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    else:  # plastic, rubber, ceramic, leather...
        colour_variation(p.get("variation", 0.02), 20.0)
        bump(p.get("bump", 0.0), 200.0, 0.0005)

    if p.get("emission"):
        _set(bsdf, "Emission Color", col)
        _set(bsdf, "Emission Strength", float(p["emission"]))
    out.location = (600, 0)
    _CACHE[mid] = mat
    return mat
