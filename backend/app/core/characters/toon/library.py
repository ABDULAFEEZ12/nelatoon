"""Nelatoon character system ("toon-1"): the module library every cast member is built from.

One base body, many presets. A character is a *selection* from these tables plus a few
numeric overrides - never a one-off mesh. Everything here is plain data so the cast
specs (characters/cast/*.json) can be validated against it and documented from it.

Units: proportions are fractions of the character's total height (crown of the skull,
hair excluded). Head shapes and face rules are fractions of the head height.
"""
from __future__ import annotations

SYSTEM = "toon-1"

# ------------------------------------------------------------------ body proportions
# The Nelatoon figure is a stack of soft blocks with a constant-width silhouette:
#   head   one big rounded block (about 4 heads tall: bigger than typical block figures,
#          so faces read on a phone)
#   torso  a near-square box; the two leg blocks together fill its width
#   arms   blocks hanging *outside* the torso, about as thick as a leg is wide
#   hands  mitten blocks the width of the arm (can hold props, point)
# Elbows and knees exist (the A-D solver bends them to reach books, sit, turn pages) but
# are hidden inside equal-thickness segments, so limbs read as rigid blocks.
# Fractions of total height (crown of the skull, hair excluded):
#   head: skull height   leg: hip-joint height   torso_w: torso width   chest_d: torso depth
#   arm_w: arm block side   upper_arm / forearm / hand / foot: lengths
PROPORTIONS: dict[str, dict] = {
    "student": {"head": 0.255, "leg": 0.400, "torso_w": 0.290, "chest_d": 0.150, "arm_w": 0.092,
                "upper_arm": 0.130, "forearm": 0.115, "hand": 0.068, "foot": 0.150, "girth": 1.0},
    "lanky": {"head": 0.245, "leg": 0.430, "torso_w": 0.250, "chest_d": 0.130, "arm_w": 0.082,
              "upper_arm": 0.138, "forearm": 0.122, "hand": 0.068, "foot": 0.150, "girth": 0.92},
    "stocky": {"head": 0.265, "leg": 0.370, "torso_w": 0.330, "chest_d": 0.180, "arm_w": 0.104,
               "upper_arm": 0.124, "forearm": 0.110, "hand": 0.068, "foot": 0.150, "girth": 1.12},
    "small": {"head": 0.275, "leg": 0.385, "torso_w": 0.275, "chest_d": 0.145, "arm_w": 0.090,
              "upper_arm": 0.126, "forearm": 0.112, "hand": 0.068, "foot": 0.150, "girth": 1.0},
    "broad": {"head": 0.250, "leg": 0.400, "torso_w": 0.340, "chest_d": 0.170, "arm_w": 0.108,
              "upper_arm": 0.132, "forearm": 0.116, "hand": 0.070, "foot": 0.155, "girth": 1.1},
    "adult": {"head": 0.245, "leg": 0.400, "torso_w": 0.310, "chest_d": 0.190, "arm_w": 0.098,
              "upper_arm": 0.130, "forearm": 0.115, "hand": 0.066, "foot": 0.150, "girth": 1.05},
}
PROPORTION_LIMITS = {"head": (0.22, 0.30), "leg": (0.34, 0.45), "girth": (0.85, 1.2)}
HEIGHT_RANGE_M = (1.45, 1.95)
BLOCK_N = {"torso": 4.4, "limb": 4.0, "hand": 3.6, "shoe": 4.0}   # superellipse exponents (higher = boxier)

# ------------------------------------------------------------------ head shapes
# w, d: width / depth relative to head height. n: superellipse exponent (2 = ellipsoid,
# 4 = nearly a box). jaw / crown: width factor at the bottom / top of the skull.
HEAD_SHAPES: dict[str, dict] = {
    "block": {"w": 0.94, "d": 0.88, "n": 3.6, "jaw": 0.97, "crown": 1.0},
    "tall_block": {"w": 0.84, "d": 0.84, "n": 3.6, "jaw": 0.95, "crown": 0.98},
    "wide_block": {"w": 1.06, "d": 0.88, "n": 3.4, "jaw": 1.0, "crown": 0.96},
    "round_block": {"w": 0.96, "d": 0.92, "n": 2.8, "jaw": 0.92, "crown": 1.0},
    "strong_jaw": {"w": 0.96, "d": 0.88, "n": 3.8, "jaw": 1.06, "crown": 0.92},
    "soft_oval": {"w": 0.88, "d": 0.88, "n": 3.0, "jaw": 0.86, "crown": 1.0},
}

# ------------------------------------------------------------------ face rules
# A graphic, "painted" face on the flat front of the head: shallow eye domes with dark
# pupils (they still rotate to look), thin brow bars, a lid line that carries attitude,
# a drawn mouth. No ears; nose optional. Fractions of head height (z) / head width (x).
FACE = {
    "eye_size": 0.082,          # eyeball radius / head height
    "eye_spacing": 0.20,        # eye centre x / head width
    "eye_height": 0.50,         # eye centre z / head height
    "eye_protrude": 0.32,       # share of the eyeball radius standing proud of the face (shallow dome)
    "iris_ratio": 0.56,         # dark iris+pupil: reads as a painted pupil
    "pupil_ratio": 0.62,
    "lid_upper_edge_deg": 60,   # rest upper lid just touches the top of the pupil
    "lid_lower_edge_deg": 64,
    "brow_height": 1.9,         # brow centre above the eye centre, in eyeball radii
    "brow_length": 0.16,        # / head width
    "brow_thickness": 0.036,    # / head height
    "brow_gain": 3.0,           # amplifies brow raise from the shared expression table (bigger head)
    "nose_height": 0.37,
    "mouth_height": 0.25,
    "mouth_width": 0.24,        # / head width
    "ear_height": 0.47,
}
FACE_LIMITS = {"eye_size": (0.06, 0.10), "eye_spacing": (0.15, 0.26), "mouth_width": (0.16, 0.34)}
NOSES = {"none": None, "button": {"w": 0.09, "h": 0.06, "d": 0.035}, "wide": {"w": 0.13, "h": 0.06, "d": 0.035},
         "long": {"w": 0.08, "h": 0.09, "d": 0.045}, "small": {"w": 0.07, "h": 0.045, "d": 0.03}}
BROWS = {"straight": {"arch": 0.0}, "arched": {"arch": 0.008}, "angled": {"arch": -0.005}, "thick": {"arch": 0.003}}

# ------------------------------------------------------------------ hair
HAIR_STYLES: dict[str, dict] = {
    "low_cut": {"desc": "close crop that follows the head block", "covers_ears": False},
    "fade": {"desc": "short top, faded sides", "covers_ears": False},
    "high_top": {"desc": "tall flat-top block with a sharp line-up", "covers_ears": False},
    "afro": {"desc": "big rounded block afro, strongest silhouette", "covers_ears": True},
    "twists": {"desc": "short chunky twists pointing up and out", "covers_ears": False},
    "puffs": {"desc": "sleek base with two big puffs", "covers_ears": False},
    "braids": {"desc": "chunky box braids to the neck, parted cornrow base", "covers_ears": True},
    "headwrap": {"desc": "fabric head wrap with a front knot", "covers_ears": True},
    "hijab": {"desc": "head covering that frames the face and drapes to the shoulders", "covers_ears": True},
    "bald": {"desc": "clean head (lecturers, elders)", "covers_ears": False},
}

# ------------------------------------------------------------------ wardrobe modules
TOPS = {"tshirt": {"sleeve": "short"}, "polo": {"sleeve": "short"}, "shirt": {"sleeve": "long"},
        "hoodie": {"sleeve": "long"}, "jersey": {"sleeve": "short"}, "lab_coat": {"sleeve": "long"}}
FITS = {"regular": 1.0, "oversized": 1.1, "fitted": 0.95}
GRAPHICS = ("none", "band", "emblem", "pocket", "stripes")
BOTTOMS = ("jeans", "trousers", "shorts", "skirt")
SHOES = ("sneaker", "slides", "sandal", "loafer")
ACCESSORIES = {
    "backpack": {"wear": ("both", "left", "right")},
    "glasses": {"frame": ("square", "round")},
    "lanyard": {},
    "headphones": {},
}
# Faculty colours for departmental / faculty shirts (recurring visual code for the universe)
FACULTY_COLOURS = {"engineering": "#f97316", "sciences": "#16a34a", "medicine": "#dc2626", "law": "#6d28d9",
                   "arts": "#0ea5e9", "social_sciences": "#eab308", "management": "#1d4ed8", "education": "#db2777",
                   "sug": "#111827"}

# ------------------------------------------------------------------ personality presets
# posture is baked into the torso/head geometry (static); the rest is metadata for the
# director and for the future animation hook (idle, walk, reaction). Expression names are
# from characters/face.py.
PERSONALITIES: dict[str, dict] = {
    "overconfident": {"default_expression": "smug", "posture": {"chest_out": 1.0, "slouch": 0.0, "lean_back": 0.6},
                      "walk": "slow swagger, arms loose", "idle": "weight on one leg, looks around",
                      "reaction": "freezes, slow turn to camera"},
    "observant": {"default_expression": "neutral", "posture": {"chest_out": 0.3, "slouch": 0.0, "lean_back": 0.0},
                  "walk": "brisk, purposeful", "idle": "arms folded, watching", "reaction": "side-eye, 'I told you so'"},
    "shortcut": {"default_expression": "suspicious", "posture": {"chest_out": 0.0, "slouch": 0.6, "lean_back": 0.0},
                 "walk": "quick shuffle, phone out", "idle": "glancing around", "reaction": "nervous grin, backs away"},
    "calm_until": {"default_expression": "neutral", "posture": {"chest_out": 0.2, "slouch": 0.0, "lean_back": 0.0},
                   "walk": "steady", "idle": "still, hands clasped", "reaction": "slow blink, then explodes"},
    "connector": {"default_expression": "happy", "posture": {"chest_out": 0.7, "slouch": 0.0, "lean_back": 0.3},
                  "walk": "bouncy, waves at everyone", "idle": "on the phone", "reaction": "'I know a guy' grin"},
    "organised": {"default_expression": "focused", "posture": {"chest_out": 0.4, "slouch": 0.0, "lean_back": 0.0},
                  "walk": "fast, upright", "idle": "checks phone/notes", "reaction": "deadpan stare"},
    "anxious": {"default_expression": "worried", "posture": {"chest_out": 0.0, "slouch": 0.8, "lean_back": 0.0},
                "walk": "small quick steps", "idle": "clutches bag straps", "reaction": "jumps back"},
    "authority": {"default_expression": "deadpan", "posture": {"chest_out": 0.8, "slouch": 0.0, "lean_back": 0.4},
                  "walk": "slow, hands behind back", "idle": "still", "reaction": "one raised brow"},
}
