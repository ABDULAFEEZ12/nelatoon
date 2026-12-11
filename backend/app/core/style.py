"""Nelatoon style system: every visual constant lives here.

Characters, assets, materials, lights, cameras and render settings read these values;
no other module should invent its own proportions, colours or ratios. Change the
look of the whole studio by editing this file.

The Nelatoon look: designed stylized 3D. Slightly enlarged heads, eyes and hands for
readability; soft but intentional forms; warm skin with subsurface glow; tactile
cloth and wood; soft key light with a clear rim for separation; filmic AgX tone.
"""
from __future__ import annotations

# ----------------------------------------------------------------- quality levels
# The same ScenePlan renders at any level. "preview" must stay fast on a laptop CPU.
QUALITY = {
    "preview": {"subdiv": 1, "ring": 12, "bevel_segments": 1, "engine_hint": "EEVEE", "fill_shadows": False,
                "shadow_scale": 0.5,
                "eevee_raytracing": False, "eevee_samples": 12, "cycles_samples": 24, "dof": True},
    "standard": {"subdiv": 2, "ring": 16, "bevel_segments": 2, "engine_hint": "EEVEE", "fill_shadows": True,
                 "shadow_scale": 1.0,
                 "eevee_raytracing": True, "eevee_samples": 24, "cycles_samples": 64, "dof": True},
    "cinematic": {"subdiv": 2, "ring": 24, "bevel_segments": 3, "engine_hint": "CYCLES", "fill_shadows": True,
                  "shadow_scale": 1.0,
                  "eevee_raytracing": True, "eevee_samples": 64, "cycles_samples": 192, "dof": True},
}

# ----------------------------------------------------------------- characters
# Fractions of total height unless noted. Stylization: ~1/6.3 head (real adult ~1/7.5).
CHARACTER = {
    "stylization": 0.6,                 # 0 = realistic, 1 = very cartoony (scales head/eyes/hands)
    "head_height": 0.158,               # crown to chin
    "head_width": 0.118,
    "head_depth": 0.138,
    "neck_length": 0.045,
    "neck_radius": 0.032,
    "spine_length": 0.265,              # pelvis joint -> shoulder line
    "shoulder_half_width": 0.112,
    "chest_depth": 0.125,
    "waist_width": 0.165,
    "hip_half_width": 0.058,            # hip joint offset
    "pelvis_width": 0.2,
    "upper_arm": 0.172,
    "forearm": 0.152,                   # elbow -> wrist
    "hand_length": 0.108,               # wrist -> fingertip (enlarged ~10%)
    "hand_width": 0.058,
    "thigh": 0.245,
    "shin": 0.238,
    "ankle_height": 0.038,
    "foot_length": 0.155,
    "eye_radius": 0.0118,               # x height; eyes ~25% larger than realistic
    "eye_spacing": 0.0265,              # half distance between eye centres, x height
    "iris_ratio": 0.58,                 # iris radius / eyeball radius (as seen)
    "pupil_ratio": 0.42,                # pupil radius / iris radius
    "builds": {                         # girth multipliers
        "slim": {"girth": 0.9, "chest": 0.92, "hips": 0.95},
        "average": {"girth": 1.0, "chest": 1.0, "hips": 1.0},
        "broad": {"girth": 1.12, "chest": 1.1, "hips": 1.05},
        "curvy": {"girth": 1.02, "chest": 1.02, "hips": 1.15},
    },
    "seated_head_pitch_max": 28.0,      # deg; more and the chin meets the chest
    "neck_share": 0.45,                 # share of head pitch taken by the neck joint
    "eye_yaw_max": 28.0, "eye_pitch_max": 34.0,
    "blink_interval": (2.3, 4.6), "blink_frames": (2, 3),   # close, open
}

SKIN_TONES = {  # named tones used by character definitions (sRGB hex)
    "deep": "#4a2c1d", "deep_warm": "#5a3825", "rich": "#6b4226", "medium_deep": "#7a4b2e",
    "medium": "#8d5a3b", "warm_brown": "#9c6644",
}

# ----------------------------------------------------------------- geometry
GEOMETRY = {
    "bevel_width": 0.006,               # default hard-surface edge bevel (m)
    "furniture_bevel": 0.008,
    "smooth_angle_deg": 35.0,           # hard-surface auto-smooth angle
    "organic_subdiv": True,             # characters use subdivision surfaces
    "max_faces_per_asset": 60000,
}

# ----------------------------------------------------------------- materials
# Physical response per material family. Colours come from the scene; these are the "feel".
MATERIALS = {
    "skin": {"roughness": 0.46, "specular": 0.45, "subsurface": 0.22, "sss_radius": [1.0, 0.38, 0.22],
             "sss_scale": 0.012, "variation": 0.06, "bump": 0.04},
    "hair": {"roughness": 0.62, "specular": 0.35, "sheen": 0.25, "variation": 0.12, "bump": 0.6},
    "cotton": {"roughness": 0.86, "specular": 0.25, "sheen": 0.35, "variation": 0.05, "bump": 0.05},
    "denim": {"roughness": 0.8, "specular": 0.25, "sheen": 0.2, "variation": 0.14, "bump": 0.12},
    "fabric": {"roughness": 0.82, "specular": 0.25, "sheen": 0.3, "variation": 0.06, "bump": 0.06},
    "leather": {"roughness": 0.45, "specular": 0.4, "variation": 0.05, "bump": 0.03},
    "rubber": {"roughness": 0.7, "specular": 0.3, "variation": 0.02, "bump": 0.0},
    "wood": {"roughness": 0.48, "specular": 0.4, "variation": 0.1, "grain_scale": 16.0, "distortion": 2.5, "bump": 0.03,
             "coat": 0.15},
    "painted_wood": {"roughness": 0.55, "specular": 0.4, "variation": 0.03, "bump": 0.01},
    "floor_wood": {"roughness": 0.38, "specular": 0.45, "variation": 0.12, "plank_width": 0.16, "coat": 0.25,
                   "grain_scale": 34.0, "distortion": 1.5},
    "metal": {"roughness": 0.32, "metallic": 1.0, "variation": 0.03},
    "plastic": {"roughness": 0.38, "specular": 0.5, "variation": 0.02},
    "glass": {"roughness": 0.02, "transmission": 1.0, "ior": 1.45},
    "paper": {"roughness": 0.9, "specular": 0.2, "variation": 0.03},
    "paper_text": {"roughness": 0.9, "specular": 0.2, "line_spacing": 0.006, "ink": 0.55},
    "cardboard": {"roughness": 0.85, "variation": 0.08},
    "concrete": {"roughness": 0.9, "variation": 0.1, "bump": 0.08},
    "plaster": {"roughness": 0.92, "specular": 0.3, "variation": 0.025, "bump": 0.01},
    "ceramic": {"roughness": 0.18, "specular": 0.5},
    "eye_sclera": {"roughness": 0.12, "specular": 0.6, "subsurface": 0.1},
    "eye_iris": {"roughness": 0.2, "specular": 0.5},
    "eye_pupil": {"roughness": 0.1, "specular": 0.6},
    "lips": {"roughness": 0.42, "specular": 0.45, "subsurface": 0.2},
    # toon-1 character system: deliberately clean (no noise, no micro bump)
    "toon_skin": {"roughness": 0.55, "specular": 0.35, "variation": 0.0},
    "toon_cloth": {"roughness": 0.82, "specular": 0.25, "variation": 0.0},
    "toon_denim": {"roughness": 0.8, "specular": 0.25, "variation": 0.02},
    "toon_hair": {"roughness": 0.72, "specular": 0.25, "variation": 0.025},
    "toon_plastic": {"roughness": 0.4, "specular": 0.45, "variation": 0.0},
    "toon_rubber": {"roughness": 0.72, "specular": 0.3, "variation": 0.0},
    "toon_mouth": {"roughness": 0.6, "specular": 0.2, "variation": 0.0},
    "toon_teeth": {"roughness": 0.35, "specular": 0.4, "variation": 0.0},
    "emissive": {"strength": 6.0},
    "screen": {"strength": 2.2},
}

# ----------------------------------------------------------------- lighting
LIGHTING = {
    "view_transform": "AgX",
    "look": "AgX - Medium High Contrast",
    "exposure": 0.0,
    "key_fill_ratio": 3.0,              # key : fill intensity
    "rim_ratio": 0.8,                   # rim relative to key
    "key_size": 1.6, "fill_size": 2.4, "rim_size": 0.8,
    "sun_angle_deg": 1.5,               # sun disk size -> shadow softness
    "rigs": {
        # sun: strength (W/m2), elevation, azimuth offset from window normal; key: watts at ~2.5 m
        "library_day": {"sun": 3.2, "sun_elev": 38, "sun_color": "#fff1dc", "sky": "#bcd7f2", "world": 0.55,
                        "panel": 70, "panel_color": "#fff6ea", "window_fill": 110, "window_color": "#dcecff",
                        "key": 70, "key_color": "#fff3e3", "rim_color": "#e6f0ff", "practical": 18},
        "library_evening": {"sun": 2.0, "sun_elev": 12, "sun_color": "#ffb36b", "sky": "#e9a06a", "world": 0.25,
                            "panel": 90, "panel_color": "#ffe2bf", "window_fill": 40, "window_color": "#ffb36b",
                            "key": 55, "key_color": "#ffd9a8", "rim_color": "#ffc58a", "practical": 30},
        "lecture_day": {"sun": 3.0, "sun_elev": 40, "sun_color": "#fff1dc", "sky": "#bcd7f2", "world": 0.5,
                        "panel": 110, "panel_color": "#ffffff", "window_fill": 90, "window_color": "#dcecff",
                        "key": 60, "key_color": "#fff6ec", "rim_color": "#e6f0ff", "practical": 0},
        "hostel_night": {"sun": 0.0, "sun_elev": 30, "sun_color": "#9db7ff", "sky": "#0b1020", "world": 0.05,
                         "panel": 35, "panel_color": "#ffd9a8", "window_fill": 4, "window_color": "#1e3a8a",
                         "key": 35, "key_color": "#ffd59a", "rim_color": "#7da2ff", "practical": 40},
        "cinematic_neutral": {"sun": 2.5, "sun_elev": 35, "sun_color": "#fff4e6", "sky": "#c7d9ee", "world": 0.45,
                              "panel": 80, "panel_color": "#fff8f0", "window_fill": 80, "window_color": "#e3efff",
                              "key": 70, "key_color": "#fff4e6", "rim_color": "#eaf2ff", "practical": 15},
        "dramatic": {"sun": 0.4, "sun_elev": 20, "sun_color": "#ffe0b0", "sky": "#1a1f2b", "world": 0.06,
                     "panel": 12, "panel_color": "#ffffff", "window_fill": 10, "window_color": "#9db7ff",
                     "key": 110, "key_color": "#ffe9cc", "rim_color": "#9db7ff", "practical": 25},
        "comedy": {"sun": 3.5, "sun_elev": 45, "sun_color": "#fff6e8", "sky": "#cfe3f7", "world": 0.7,
                   "panel": 120, "panel_color": "#ffffff", "window_fill": 120, "window_color": "#e3efff",
                   "key": 60, "key_color": "#fff8ee", "rim_color": "#eef4ff", "practical": 10},
    },
    # legacy ScenePlan lighting presets -> rig per environment
    "preset_map": {
        "soft_day": "{env}_day", "bright": "comedy", "warm_evening": "{env}_evening",
        "night_lamp": "hostel_night", "dramatic": "dramatic",
    },
}

# ----------------------------------------------------------------- camera
CAMERA = {
    # shot type -> (distance m, height m or None = subject eye level, lens mm, f-stop)
    "framing": {
        "establishing": (6.5, 2.3, 22, 8.0),
        "wide": (4.6, 1.75, 26, 5.6),
        "medium_wide": (2.6, 1.3, 35, 4.0),
        "medium": (2.2, None, 40, 2.8),
        "medium_close": (1.6, None, 45, 2.8),
        "close_up": (1.15, None, 55, 2.2),
        "extreme_close_up": (0.7, None, 70, 2.0),
        "two_shot": (3.2, None, 32, 4.0),
        "over_the_shoulder": (1.0, None, 40, 2.8),
    },
    "push_amount": 0.3,                 # dolly_in shortens distance by this fraction
    "character_azimuth": 30.0,          # default 3/4 angle on characters (deg off their facing)
    "max_speed_mps": 0.6,
    "headroom": 0.07,                   # min gap between head top and frame top (fraction of frame)
    "head_top_y": {"portrait": 0.5, "landscape": 0.58},   # where the head top sits (normalised, +1 = top edge)
    "edge_margin": 0.9,                 # subject points must project inside +-this (normalised)
    "wall_margin": 0.35,
    "sensor_mm": 36.0,
    "dof_preview": True,
}

# ----------------------------------------------------------------- animation
# House timing. Frames are at 24 fps. Characters scale these with their acting traits later.
# Phase D: camera-aware staging. Outward looks are cheated toward the lens so the face stays readable
# (face-away = horizontal angle between the look and the direction to the camera; 45 = three-quarter view).
STAGING = {"enabled": True, "max_face_away_deg": 45.0, "knee_deg": 10.0,
           "outward_elevation_deg": -25.0, "elevation_band_deg": 10.0,   # below -35 deg: never cheated
           "protect_radius_m": 0.6,                                     # targets near another character's head
           "warn_cheat_deg": 30.0}

ANIMATION = {
    "layers_enabled": {"look": True, "expression_beats": True, "overlap": True},
    # eyes lead: a saccade is fast (3-4 frames) with a tiny overshoot
    "saccade": {"frames": 3, "ease_in": 1.2, "ease_out": 2.6, "overshoot": 0.04},
    "micro_saccade": {"interval_s": (0.55, 1.7), "deg": 1.1, "frames": 2},
    "reading": {"fixation_s": (0.22, 0.34), "line_step": 0.035, "line_len": 0.11},
    # head follows the eyes: later, slower, only part of the way for small moves
    # eye_comfort_deg: on big turns the head covers all but this much, so the eyes rest near centre
    # instead of straining at their limit; ease_in 1.6: a prompt start; lifting/lowering the head is
    # slower per degree than turning it (pitch_frames_per_10deg), so look-ups don't snap
    "head": {"lag_frames": 4, "turn_frames_per_10deg": 1.3, "min_turn_frames": 8, "pitch_frames_per_10deg": 2.6, "share": 0.82, "yaw_max": 70.0,
             "threshold_deg": 9.0, "overshoot": 0.05, "overshoot_max_deg": 2.5, "ease_in": 1.6, "ease_out": 2.6, "eye_comfort_deg": 12.0},
    "neck": {"lead_frames": 1},                       # neck leads the head slightly (successive breaking)
    # very large turns (beyond excess_from_deg) are carried by the chest, up to yaw_max
    "chest": {"lag_frames": 8, "share_yaw": 0.22, "share_pitch": 0.25, "freq": 1.1, "zeta": 0.82,
              "excess_from_deg": 75.0, "yaw_max": 40.0},
    "shoulders": {"settle_deg": 1.4, "lag_frames": 3},
    "hands": {"freq": 3.2, "zeta": 0.8, "arc_lift": 0.03},
    "springs": {                                      # subtle, believable follow-through (not rubber)
        "head": {"freq": 4.5, "zeta": 0.7, "response": 0.0},   # settle on top of the designed move
        "neck": {"freq": 2.8, "zeta": 0.85, "response": 0.0},
        "chest": {"freq": 1.4, "zeta": 0.8, "response": 0.0},
        "lean": {"freq": 1.1, "zeta": 0.85, "response": 0.0},
    },
    "blink": {"on_turn_deg": 20.0, "on_expression": True, "min_gap_frames": 10},
    "expression": {"ramp_frames": 7, "brow_lead": 0, "eye_lag": 2, "mouth_lag": 4},
    "anticipation": {"look_up": 0.12, "notice": 0.06, "reach": 0.08},
    "alive": {"head_drift_deg": 0.7, "drift_hz": 0.22, "breath_s": 3.6},
}

# ----------------------------------------------------------------- compositing
COMPOSITING = {"vignette": 0.18, "bloom": 0.05, "saturation": 1.04, "contrast": 0.0}


def quality(level: str) -> dict:
    return QUALITY.get(level, QUALITY["preview"])
