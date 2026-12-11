"""Emit a toon-1 character onto the standard Nelatoon skeleton.

Joint names, hierarchy and face controls are exactly the ones human.py animates
(pelvis/spine/neck/head, eye_*, lid_up_*/lid_lo_*, brow_*, shoulder/elbow/wrist,
hip/knee/ankle, the `mouth` part's shape keys). Only the parts hung on them change.
"""
from __future__ import annotations

from .. import face as F
from ..rig import SIDES
from . import library as L
from .body import ToonBody


def shade(hx: str, k: float) -> str:
    r, g, b = (int(hx[i:i + 2], 16) for i in (1, 3, 5))
    return "#" + "".join(f"{max(0, min(255, round(c * k))):02x}" for c in (r, g, b))


def build_toon(hm) -> None:
    b: ToonBody = hm.b
    d, t = hm.d, hm.d.toon
    T, h, hp, FR, P = b.H, b.head_h, b.head_params, b.face_rules, b.proportions
    S = h / 0.47                                   # feature scale relative to the reference head
    o = t["outfit"]
    top, bot, shoes = o["top"], o["bottom"], o["shoes"]
    pm = hm.pmat
    skin = pm("toon_skin", d.skin)
    lid = pm("toon_skin", shade(d.skin, t["face"]["lid_tone"]))
    hair_m = pm("toon_hair", t["hair"]["color"])
    acc_m = pm("toon_cloth", t["hair"]["accent"])
    top_m = pm("toon_cloth", top["color"])
    trim_m = pm("toon_cloth", top["trim"])
    gfx_m = pm("toon_cloth", top["graphic_color"])
    bot_m = pm("toon_denim" if bot["type"] == "jeans" else "toon_cloth", bot["color"])
    fit = L.FITS[top["fit"]]
    posture = dict(L.PERSONALITIES[t["personality"]["preset"]]["posture"])
    x, y = hm.p.pos[0], hm.p.pos[1]
    root = hm.root_id
    hm.add_obj(id=root, primitive="empty", location=[x, y, 0.0], rotation=[0.0, 0.0, hm.p.yaw])

    def r5(v):
        return [round(c, 5) for c in v]

    def joint(name, parent, loc, rot=None, scale=None, track=True):
        kw = {"scale": [scale] * 3} if scale else {}
        ob = hm.add_obj(id=f"{root}_{name}", primitive="empty", location=r5(loc), rotation=rot or [0.0, 0.0, 0.0],
                        parent_id=parent, rotation_mode="QUATERNION", **kw)
        if track:
            hm.j[name] = ob
        return ob.id

    def part(name, parent, asset, params, slots, loc=None, rot=None, uid=False):
        ob = hm.add_obj(id=f"{root}_{name}", primitive="asset", asset=asset, params=params, material_slots=slots,
                        location=r5(loc or [0, 0, 0]), rotation=rot or [0.0, 0.0, 0.0], parent_id=parent, unique=uid)
        hm.parts[name] = ob
        return ob

    J = hm.J
    pelvis = joint("pelvis", root, J.pelvis)
    spine = joint("spine", pelvis, J.spine)
    neck = joint("neck", spine, J.neck)
    head = joint("head", neck, J.head)
    hp_r = {k: round(v, 5) for k, v in hp.items()}

    # ---------------------------------------------------------------- head & face
    part("head_mesh", head, "toon.head", hp_r, {"skin": skin}, loc=b.head_offset)
    if t["face"].get("ears") and not L.HAIR_STYLES[t["hair"]["style"]]["covers_ears"]:
        for side, sx in SIDES.items():
            part(f"ear_{side}", head, "toon.ear", {"size": round(0.15 * h, 5), "side": sx}, {"skin": skin},
                 loc=b.feature("ear", sx))
    nz = L.NOSES[t["face"]["nose"]]
    if nz:
        part("nose", head, "toon.nose", {"w": round(nz["w"] * h, 5), "h": round(nz["h"] * h, 5),
                                         "d": round(nz["d"] * h, 5)}, {"skin": skin}, loc=b.feature("nose"))
    sclera = pm("toon_teeth", "#f7f5f0")
    iris = pm("toon_rubber", t["face"]["iris"])        # matte dark pupil: the painted-eye read
    shine = pm("toon_teeth", "#ffffff")
    lash = pm("toon_hair", "#0b0806")
    gain = FR["brow_gain"]
    brow_c = pm("toon_hair", t["hair"]["color"] if t["hair"]["style"] not in ("headwrap", "hijab") else "#14100d")
    for side, sx in SIDES.items():
        eye = joint(f"eye_{side}", head, b.feature("eye", sx))
        part(f"eyeball_{side}", eye, "toon.eye", {"r": round(b.eye_r, 5), "pupil_ratio": FR["iris_ratio"]},
             {"sclera": sclera, "pupil": iris, "shine": shine})
        lu = joint(f"lid_up_{side}", head, b.feature("eye", sx), [F.LID_UP_REST, 0, 0])
        part(f"lidmesh_up_{side}", lu, "char.eyelid", {"r": round(b.eye_r, 5), "upper": True,
                                                        "edge_deg": FR["lid_upper_edge_deg"]}, {"skin": lid, "lash": lash})
        ll = joint(f"lid_lo_{side}", head, b.feature("eye", sx), [F.LID_LO_REST, 0, 0])
        part(f"lidmesh_lo_{side}", ll, "char.eyelid", {"r": round(b.eye_r, 5), "upper": False,
                                                        "edge_deg": FR["lid_lower_edge_deg"]}, {"skin": skin, "lash": skin})
        # brow rig: scaled by brow_gain so the shared expression table reads on the big head
        rig = joint(f"browrig_{side}", head, b.browrig_location(sx), scale=gain, track=False)
        br = joint(f"brow_{side}", rig, b.feature("brow", sx))
        bw = L.BROWS[t["face"]["brow"]]
        part(f"browmesh_{side}", br, "toon.brow", {"length": round(FR["brow_length"] * b.head_w / gain, 5),
                                                   "thickness": round(FR["brow_thickness"] * h / gain, 5),
                                                   "arch": round(bw["arch"] * S / gain, 5), "side": sx}, {"hair": brow_c})
    part("mouth", head, "toon.mouth", {"head": hp_r, "zc": round(FR["mouth_height"] * h, 5),
                                       "w": round(FR["mouth_width"] * b.head_w, 5), "scale": round(S, 4)},
         {"inside": pm("toon_mouth", "#2a0d0a"), "teeth": pm("toon_teeth", "#f5f1e8"),
          "tongue": pm("toon_mouth", "#b8434a")}, loc=b.head_offset, uid=True)
    hstyle = t["hair"]["style"]
    if hstyle != "bald":
        part("hair", head, "toon.hair", {"style": hstyle, "head": hp_r, **t["hair"].get("params", {})},
             {"hair": hair_m, "accent": acc_m}, loc=b.head_offset)
    for a in t["accessories"]:
        if a["type"] == "glasses":
            eyes = [[round(v, 5) for v in b.eye_mesh(sx)] for sx in (1.0, -1.0)]
            part("glasses", head, "toon.glasses", {"head": hp_r, "eyes": eyes, "eye_r": round(b.eye_r, 5),
                                                   "frame": a["options"].get("frame", "square")},
                 {"frame": pm("toon_plastic", a["color"])}, loc=b.head_offset)

    # ---------------------------------------------------------------- body (soft blocks)
    part("neck_mesh", neck, "char.neck", {"r": round(b.neck_r, 5), "length": round(b.neck_len, 5)}, {"skin": skin})
    tw2 = b.waist_w / 2
    torso_p = {"L": round(b.spine_len, 5), "w": round(tw2, 5), "chest_d": round(b.chest_d, 5), "bust": b.bust,
               "top": top["type"], "fit": fit, "graphic": top["graphic"], "posture": posture,
               "n": L.BLOCK_N["torso"]}
    part("torso", spine, "toon.torso", torso_p, {"cloth": top_m, "trim": trim_m, "graphic": gfx_m,
                                                  "buttons": pm("toon_plastic", "#f1ede4")})
    part("hips", pelvis, "toon.hips", {"w": round(b.hip_w, 5), "d": round(b.chest_d, 5), "bottom": bot["type"],
                                       "n": L.BLOCK_N["torso"]}, {"cloth": bot_m, "belt": pm("toon_cloth", "#1c1917")})
    if bot["type"] == "skirt":
        part("skirt", pelvis, "toon.skirt", {"w": round(b.hip_w, 5), "d": round(b.chest_d, 5),
                                             "length": round(0.24 * T, 5), "seated": hm.seated}, {"cloth": bot_m})

    a = b.hand_w / 2                      # arm block half side
    nl = L.BLOCK_N["limb"]
    sleeve = top["sleeve"]

    def limb(name, parent, length, r, mat, preset="toon_skin", start=0.0, cuff=False, r1=None):
        part(name, parent, "toon.limb", {"length": round(length, 5), "r0": round(r, 5), "r1": round(r1 or r, 5),
                                         "start": start, "cuff": cuff, "n": nl, "ellip": 1.0, "preset": preset},
             {"main": mat})

    for side, sx in SIDES.items():
        sh = joint(f"shoulder_{side}", spine, J.shoulder(side))
        limb(f"upper_arm_{side}", sh, b.L1, a, skin)
        if sleeve == "short":
            limb(f"sleeve_{side}", sh, b.L1 * 0.45, a * 1.1 * fit, top_m, "toon_cloth", start=0.02, cuff=True)
        else:
            limb(f"sleeve_{side}", sh, b.L1, a * 1.06 * fit, top_m, "toon_cloth", start=0.02)
        el = joint(f"elbow_{side}", sh, [0, 0, -b.L1])
        limb(f"forearm_{side}", el, b.L2, a * 0.97, skin)
        if sleeve != "short":
            ln = b.L2 * (0.88 if sleeve == "long" else 0.3)
            limb(f"forearm_sleeve_{side}", el, ln, a * 1.06 * fit, top_m, "toon_cloth", cuff=True)
        wr = joint(f"wrist_{side}", el, [0, 0, -b.L2])
        part(f"hand_{side}", wr, "toon.hand", {"length": round(b.hand_len, 5), "width": round(b.hand_w, 5), "side": sx,
                                                "pose": hm.hand_pose, "n": L.BLOCK_N["hand"]}, {"skin": skin})

        hpj = joint(f"hip_{side}", pelvis, J.hip(side))
        tr = b.thigh_r
        if bot["type"] in ("jeans", "trousers"):
            limb(f"thigh_{side}", hpj, b.Lt, tr, bot_m, "toon_cloth", start=0.03)
        else:
            limb(f"thigh_{side}", hpj, b.Lt, tr * 0.9, skin)
            if bot["type"] == "shorts":
                limb(f"shorts_{side}", hpj, b.Lt * 0.72, tr * 1.02, bot_m, "toon_cloth", start=0.03, cuff=True)
        kn = joint(f"knee_{side}", hpj, [0, 0, -b.Lt])
        if bot["type"] in ("jeans", "trousers"):
            limb(f"shin_{side}", kn, b.Ls, tr, bot_m, "toon_cloth", cuff=True)
        else:
            limb(f"shin_{side}", kn, b.Ls, tr * 0.9, skin)
        an = joint(f"ankle_{side}", kn, [0, 0, -b.Ls])
        sock = shoes.get("sock")
        part(f"shoe_{side}", an, "toon.shoe", {"length": round(b.foot_len, 5), "ankle_h": round(b.ankle_h, 5),
                                                "width": round(tr * 2.06, 5), "kind": shoes["type"], "sock": bool(sock),
                                                "n": L.BLOCK_N["shoe"]},
             {"upper": pm("toon_cloth", shoes["color"]), "sole": pm("toon_rubber", shoes["sole"]),
              "accent": pm("toon_cloth", sock or shade(shoes["color"], 0.55)), "foot": skin})

    # ---------------------------------------------------------------- accessories on the body
    front = round(b.chest_d * 0.5 * fit, 5)
    for acc in t["accessories"]:
        a = acc
        if a["type"] == "backpack":
            part("backpack", spine, "toon.backpack",
                 {"L": round(b.spine_len, 5), "shoulder": round(tw2, 5), "chest_d": round(b.chest_d, 5),
                  "w": round(tw2 * 1.5, 5), "h": round(b.spine_len * 0.7, 5), "d": round(b.chest_d * 0.6, 5),
                  "wear": a["options"].get("wear", "both"), "front": front, "back": round(b.chest_d * 0.5 * fit, 5)},
                 {"main": pm("toon_cloth", a["color"]), "accent": pm("toon_cloth", a["accent"]),
                  "strap": pm("toon_cloth", shade(a["color"], 0.45))})
        elif a["type"] == "lanyard":
            part("lanyard", spine, "toon.lanyard", {"L": round(b.spine_len, 5), "chest_d": round(b.chest_d, 5),
                                                     "front": front},
                 {"cord": pm("toon_cloth", a["color"]), "card": pm("toon_plastic", "#f8fafc"),
                  "accent": pm("toon_cloth", a["accent"])})
        elif a["type"] == "headphones":
            part("headphones", spine, "toon.headphones", {"L": round(b.spine_len, 5), "chest_d": round(b.chest_d, 5)},
                 {"main": pm("toon_plastic", a["color"]), "accent": pm("toon_plastic", a["accent"])})
