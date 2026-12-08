# SPDX-License-Identifier: GPL-3.0-or-later
"""Nebula presets: a glowing cloud of gas and dust in space, from the Asset Browser's Presets tab (Presets > Nebulae).

A nebula is one object, its gas, with three parts under it: the stars around it and lights inside it. The gas is a
volume material on a round container mesh. It reads its own settings (colours, density, dust, shape, seed, glow) from
the object's custom properties through Attribute nodes. The stars are a Geometry Nodes modifier on their own object, so
their count, size and brightness are that modifier's inputs. The lights are ordinary point lights. Nothing runs
per frame: no handlers and no drivers. So the nebula renders the same in plain Blender with the add-on switched off,
in EEVEE (fast) and Cycles (best).

How the gas is made: one 3D fractal noise gives the cloud; a slow noise varies the size of its folds and a fine one
tears them. Below a threshold the gas is dense and black with a hard edge; just outside that edge a thin skin of gas
catches the light (Gas Color at the edge, Deep Color further out). So every fold is a dark body with a lit rim, lit
on the side facing the lights and dark in its own shadow. The look depends on where the lights sit: each preset's
key light is among the folds ahead of its front view (from the centre, looking along +Y). The Glow adds a little
light of the gas's own near the lights."""
import math
import os

import bpy
from mathutils import Vector

from . import kinds

KIND = "nebula"
LABEL = "Nebula"
ICON = "VOLUME_DATA"
FOLDER = "Presets/Nebulae"
LIBRARY = "@presets"
TYPE = "presets"
PREVIEWS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "presets")
STARS_GROUP = "Blenda Nebula Stars"
CLOUD, GASD = "Cloud Density", "Gas Density"          # the gas material's ramps that turn the noise into dense and thin gas
EDGE = 0.40                                            # where the dense gas starts on those ramps (Dust Lanes at 0.5)
FALLOFF = "Falloff"                                    # the gas material's ramp node that fades the gas towards its edge
P = "b4d_neb_"                                         # the custom properties the gas material reads
SHAPES = (("SPHERE", "Sphere", "A round cloud"), ("DISC", "Disc", "A flat cloud, like a ring or a galaxy's arm"),
          ("WISPY", "Wispy", "Thin twisting threads of gas, like the shell left by an exploding star"))

# Each preset: the gas's settings (custom properties), its lights (colour, power in watts, where in the cloud) and its
# stars (the star modifier's inputs). Sizes are in the nebula's own units: its radius is 1, the object is scaled to 10.
# The first light is the key: it sits among the folds a third of the radius ahead of the centre, along the front view
# (+Y), so the folds facing it light up and the ones behind it stay dark. The other two are faint fills.
PRESETS = {
    "nebula_crimson": {
        "name": "Crimson Nebula",
        "description": "Towering cliffs of dark gas with glowing red rims, lit by a star hidden among them",
        "tags": ("nebula", "space", "gas", "cloud", "red", "stars", "galaxy", "cosmos"),
        "gas": {"shape": 0, "seed": 4, "density": 1.0, "detail": 0.6, "dust": 0.5, "glow": 30.0, "reach": 1.5,
                "hollow": 0.05, "color_1": (1.0, 0.3, 0.22), "color_2": (0.03, 0.02, 0.16), "hot": (1.0, 0.4, 0.4),
                "dust_color": (0.3, 0.08, 0.05)},
        "lights": [((1.0, 0.42, 0.28), 13000, (0.0, 0.33, 0.0)), ((1.0, 0.42, 0.28), 300, (0.25, 0.5, 0.15)),
                   ((0.7, 0.8, 1.0), 200, (-0.3, 0.6, -0.1))],
        "stars": {"count": 2000, "size": 2.5, "brightness": 1.0, "seed": 4},
    },
    "nebula_blue_veil": {
        "name": "Blue Veil",
        "description": "Cool folds of gas with pale blue rims fading into deep blue haze: calm and deep",
        "tags": ("nebula", "space", "blue", "teal", "gas", "veil", "cloud", "stars", "cosmos"),
        "gas": {"shape": 0, "seed": 8, "density": 1.0, "detail": 0.6, "dust": 0.5, "glow": 30.0, "reach": 1.5,
                "hollow": 0.05, "color_1": (0.55, 0.8, 1.0), "color_2": (0.12, 0.02, 0.06), "hot": (0.4, 0.8, 1.0),
                "dust_color": (0.05, 0.08, 0.15)},
        "lights": [((0.4, 0.72, 1.0), 13000, (0.0, 0.33, 0.0)), ((0.4, 0.72, 1.0), 300, (-0.25, 0.5, 0.15)),
                   ((0.9, 0.95, 1.0), 200, (0.3, 0.6, -0.1))],
        "stars": {"count": 2000, "size": 2.5, "brightness": 1.2, "seed": 8},
    },
    "nebula_wispy_remnant": {
        "name": "Wispy Remnant",
        "description": "Ragged teal-rimmed walls of gas round a bright star, with the blue glow of thin gas beyond",
        "tags": ("nebula", "supernova", "remnant", "wispy", "threads", "space", "teal", "orange", "explosion"),
        "gas": {"shape": 0, "seed": 10, "density": 1.0, "detail": 0.6, "dust": 0.5, "glow": 30.0, "reach": 1.5,
                "hollow": 0.05, "color_1": (0.35, 1.0, 0.8), "color_2": (0.027, 0.0045, 0.006), "hot": (0.6, 1.0, 0.9),
                "dust_color": (0.2, 0.12, 0.08)},
        "lights": [((0.35, 1.0, 0.75), 13000, (0.0, 0.33, 0.0)), ((0.35, 1.0, 0.75), 300, (0.3, 0.5, 0.2)),
                   ((1.0, 0.6, 0.3), 200, (-0.25, 0.6, -0.1))],
        "stars": {"count": 2000, "size": 2.5, "brightness": 1.0, "seed": 10},
    },
    "nebula_golden_disc": {
        "name": "Golden Disc",
        "description": "Billowing gold-rimmed gas in a flat band, over a deep blue haze",
        "tags": ("nebula", "disc", "galaxy", "gold", "orange", "blue", "space", "core", "cosmos"),
        "gas": {"shape": 1, "seed": 12, "density": 1.0, "detail": 0.6, "dust": 0.5, "glow": 30.0, "reach": 1.5,
                "hollow": 0.05, "color_1": (1.0, 0.62, 0.15), "color_2": (0.02, 0.04, 0.2), "hot": (1.0, 0.8, 0.5),
                "dust_color": (0.2, 0.1, 0.04)},
        "lights": [((1.0, 0.55, 0.16), 13000, (0.0, 0.33, 0.0)), ((1.0, 0.55, 0.16), 300, (0.3, 0.5, 0.0)),
                   ((0.7, 0.8, 1.0), 200, (-0.3, 0.6, 0.0))],
        "stars": {"count": 2000, "size": 2.5, "brightness": 1.0, "seed": 12},
    },
}

# The gas settings: (key, label, default, min, max, tooltip). Colours are 3 floats.
GAS = [
    ("shape", "Shape", 0, 0, 2, "Sphere: gas all round. Disc: a flat band of it. Wispy: a hollow shell of it "
                                "(open in the middle)"),
    ("seed", "Seed", 1, 0, 9999, "A different number gives a different cloud of the same kind"),
    ("density", "Density", 1.0, 0.0, 10.0, "How thick the gas is: low lets you see through it, high makes it solid"),
    ("detail", "Detail", 0.6, 0.3, 0.8, "How much fine structure the sheets and threads have (the noise's "
                                        "Roughness)"),
    ("cloud_mult", "Cloud Multiplier", 1.0, 0.0, 20.0, "How solid the dense dark gas is (multiplies the Cloud "
                                                       "Density ramp)"),
    ("gas_mult", "Gas Multiplier", 1.0, 0.0, 20.0, "How thick the thin lit gas round the folds is (multiplies the "
                                                   "Gas Density ramp)"),
    ("dust", "Dust Lanes", 0.5, 0.0, 1.0, "How much of the gas is dense dark dust (the black bodies of the folds)"),
    ("glow", "Gas Glow", 30.0, 0.0, 100.0, "How strongly the gas glows by itself, in its own colours (so it shows "
                                        "against any sky or HDRI, whatever the lights do)"),
    ("reach", "Glow Reach", 1.5, 0.02, 3.0, "How far each light's glow spreads into the gas (1 is the nebula's radius)"),
    ("hollow", "Hollow", 0.05, 0.0, 0.8, "The hole round the first light, so it is not buried in the gas (1 is the "
                                        "nebula's radius)"),
    ("falloff", "Falloff Size", 1.1, 0.2, 3.0, "How far out the gas reaches before the Falloff ramp clears it (1 is "
                                               "the nebula's radius)"),
    ("color_1", "Gas Color", (1.0, 0.4, 0.2), 0.0, 1.0, "The colour of the lit rims of the folds"),
    ("color_2", "Deep Color", (0.03, 0.02, 0.16), 0.0, 1.0, "The colour of the thin gas between the folds (keep it "
                                                              "dark)"),
    ("hot", "Glow Color", (0.5, 0.7, 1.0), 0.0, 1.0, "The colour of the glow near the lights"),
    ("dust_color", "Dust Color", (0.3, 0.15, 0.1), 0.0, 1.0, "A tint for the dark dense gas"),
]


def rows():
    """The presets as Asset Browser entries."""
    out = []
    for pid, p in PRESETS.items():
        png = os.path.join(PREVIEWS, pid + ".png")
        out.append({"name": p["name"], "type": TYPE, "blend": LIBRARY, "library": LIBRARY, "catalog": FOLDER,
                    "tags": list(p["tags"]), "description": p["description"], "id": pid,
                    "preview": png if os.path.exists(png) else "", "mtime": 0})
    return out


def find(name):
    return next((r for r in rows() if r["name"] == name), None)


def owns(a):
    return a.get("id") in PRESETS


# --- the gas's settings, as custom properties --------------------------------------------------------------------
def _set_props(ob, values):
    for key, label, default, lo, hi, tip in GAS:
        v = values.get(key, default)
        name = P + key
        if isinstance(default, tuple):
            ob[name] = tuple(float(c) for c in v)
            ob.id_properties_ui(name).update(subtype="COLOR", min=0.0, max=1.0, soft_min=0.0, soft_max=1.0,
                                             default=list(default), description=tip)
        elif key in ("shape", "seed"):
            ob[name] = int(v)
            if key == "shape":                        # a plain number: the material can't read one with menu items
                tip += " (0 Sphere, 1 Disc, 2 Wispy)"
            ob.id_properties_ui(name).update(min=lo, max=hi, soft_min=lo, soft_max=hi, default=int(default),
                                             description=tip)
        else:
            ob[name] = float(v)
            ob.id_properties_ui(name).update(min=lo, max=hi * 10, soft_min=lo, soft_max=hi, default=float(default),
                                             description=tip)


# --- node helpers --------------------------------------------------------------------------------------------------
class _Tree:
    def __init__(self, nt):
        self.nt = nt
        self.x = 0

    def node(self, kind, x, y, **attrs):
        n = self.nt.nodes.new(kind)
        n.location = (x, y)
        for k, v in attrs.items():
            setattr(n, k, v)
        return n

    def feed(self, sock, val):
        if isinstance(val, bpy.types.NodeSocket):
            self.nt.links.new(val, sock)
        elif val is not None:
            sock.default_value = val

    def math(self, op, a, b=None, x=0, y=0, clamp=False):
        n = self.node("ShaderNodeMath", x, y, operation=op, use_clamp=clamp)
        self.feed(n.inputs[0], a)
        if b is not None:
            self.feed(n.inputs[1], b)
        return n.outputs[0]

    def vmath(self, op, a, b=None, x=0, y=0, scale=None):
        n = self.node("ShaderNodeVectorMath", x, y, operation=op)
        self.feed(n.inputs[0], a)
        if b is not None:
            self.feed(n.inputs[1], b)
        if scale is not None:
            self.feed(n.inputs["Scale"], scale)
        return n.outputs["Value"] if op in ("LENGTH", "DOT_PRODUCT", "DISTANCE") else n.outputs["Vector"]

    def maprange(self, v, a, b, c, d, x=0, y=0, smooth=True):
        n = self.node("ShaderNodeMapRange", x, y, interpolation_type="SMOOTHSTEP" if smooth else "LINEAR",
                      clamp=True)
        self.feed(n.inputs["Value"], v)
        for name, val in (("From Min", a), ("From Max", b), ("To Min", c), ("To Max", d)):
            self.feed(n.inputs[name], val)
        return n.outputs["Result"]

    def noise(self, vec, w, scale, detail, rough=0.55, dist=0.0, x=0, y=0):
        n = self.node("ShaderNodeTexNoise", x, y, noise_dimensions="4D")
        for name, val in (("Vector", vec), ("W", w), ("Scale", scale), ("Detail", detail), ("Roughness", rough),
                          ("Distortion", dist)):
            self.feed(n.inputs[name], val)
        return n

    def attr(self, key, x=0, y=0):
        n = self.node("ShaderNodeAttribute", x, y, attribute_type="OBJECT", attribute_name=P + key, label=key)
        return n

    def mix(self, a, b, fac, x=0, y=0, rgb=False):
        n = self.node("ShaderNodeMix", x, y, data_type="RGBA" if rgb else "FLOAT", clamp_factor=True)
        if rgb:
            self.feed(n.inputs[6], a); self.feed(n.inputs[7], b)
            self.feed(n.inputs[0], fac)
            return n.outputs[2]
        self.feed(n.inputs[2], a); self.feed(n.inputs[3], b)
        self.feed(n.inputs[0], fac)
        return n.outputs[0]


def _gas_material(name, lights):
    """The gas. One 3D noise makes it (a slow noise sets the size of its folds and a fine one tears them). Where the
    noise is low the gas is dense and black, with a hard edge; just outside that edge is a thin skin of gas that
    catches the light. So every fold is a dark body with a lit rim: bright where it faces the lights, dark in its own
    shadow, and the thin gas further out fades to the Deep Color. The lights sit among the folds, ahead of the
    nebula's front view (looking along +Y from the centre)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    t = _Tree(nt)
    col = [0]

    def at():                                          # lay the nodes out in columns, roughly in order
        col[0] += 1
        return (col[0] // 6) * 180 - 3000, (col[0] % 6) * -160

    def M(op, a, b=None, c=None):
        out = t.math(op, a, b, *at())
        if c is not None:
            t.feed(out.node.inputs[2], c)
        return out

    def V(op, a, b=None, scale=None):
        return t.vmath(op, a, b, *at(), scale=scale)

    def N(vec, scale, rough, dist=0.0):
        n = t.node("ShaderNodeTexNoise", *at(), noise_dimensions="3D")
        for k, v in (("Vector", vec), ("Scale", scale), ("Detail", 16.0), ("Roughness", rough), ("Distortion", dist)):
            t.feed(n.inputs[k], v)
        return n.outputs["Fac"]

    def A(key):
        n = t.attr(key, *at())
        return n.outputs["Color"] if isinstance(dict((g[0], g[2]) for g in GAS)[key], tuple) else n.outputs["Fac"]

    def R(v, a, b, c=0.0, d=1.0, smooth=False):
        return t.maprange(v, a, b, c, d, *at(), smooth=smooth)

    # the object's scale, so the gas looks the same however big the nebula is: |world from centre| / |object coords|
    local = t.node("ShaderNodeTexCoord", *at()).outputs["Object"]
    geo = t.node("ShaderNodeNewGeometry", *at())
    info = t.node("ShaderNodeObjectInfo", *at())
    world_r = V("LENGTH", V("SUBTRACT", geo.outputs["Position"], info.outputs["Location"]))
    inv = M("DIVIDE", 1.0, M("MAXIMUM", M("DIVIDE", world_r, M("MAXIMUM", V("LENGTH", local), 0.001)), 0.01))

    # the noise's coordinates: turned so the front view looks at the lit side, and moved by the seed (3D noise is flat
    # at its origin, so the seed always moves it well away)
    rot = t.node("ShaderNodeVectorRotate", *at(), rotation_type="Z_AXIS")
    t.feed(rot.inputs["Vector"], local)
    rot.inputs["Angle"].default_value = math.radians(120.0)
    seed = A("seed")
    off = t.node("ShaderNodeCombineXYZ", *at())
    for i, (k, c) in enumerate(((7.31, 0.0), (3.77, 5.0), (5.13, 11.0))):
        t.feed(off.inputs[i], M("MODULO", M("ADD", M("MULTIPLY", seed, k), c), 40.0))
    p = V("ADD", V("SCALE", rot.outputs["Vector"], scale=1.4), off.outputs[0])

    size = N(p, 0.15, 0.55)                                          # the size of the folds, varying across the cloud
    tear = M("MULTIPLY", N(p, 18.0, 0.6), 0.5)                       # tears the folds into fibres
    n = N(p, size, A("detail"), tear)

    # the outline (opens the gas towards the container, flattens the disc, leaves a shell for the wispy shape) and the
    # hollow round the first light: both lift the noise, so the gas there opens up but keeps its sharp edges
    shape = A("shape")
    is_disc = M("COMPARE", shape, 1.0)
    is_wispy = M("COMPARE", shape, 2.0)
    r = V("LENGTH", local)
    sep = t.node("ShaderNodeSeparateXYZ", *at())
    t.feed(sep.inputs[0], local)
    z = M("ABSOLUTE", sep.outputs[2])
    # the falloff: a ramp over the distance from the centre (white keeps the gas, black clears it), stretched by Falloff
    # Size. The noise decides where the gas gives out, so the outline is ragged and never shows the round container
    ramp = t.node("ShaderNodeValToRGB", *at())
    ramp.name = ramp.label = FALLOFF
    cr = ramp.color_ramp
    cr.interpolation = "EASE"
    cr.elements[0].position, cr.elements[0].color = 0.55, (1.0, 1.0, 1.0, 1.0)
    cr.elements[1].position, cr.elements[1].color = 0.98, (0.0, 0.0, 0.0, 1.0)
    t.feed(ramp.inputs["Fac"], M("DIVIDE", r, M("MAXIMUM", A("falloff"), 0.01)))
    lift = M("MULTIPLY", M("SUBTRACT", 1.0, ramp.outputs["Color"]), 0.3)
    lift = M("MAXIMUM", lift, M("MULTIPLY", is_disc, R(z, 0.12, 0.45, 0.0, 0.3, True)))
    lift = M("MAXIMUM", lift, M("MULTIPLY", is_wispy, R(M("ABSOLUTE", M("SUBTRACT", r, 0.6)), 0.05, 0.3, 0.0, 0.3, True)))
    key = t.node("ShaderNodeTexCoord", *at(), object=lights[0]).outputs["Object"]
    d_key = V("LENGTH", key)
    lift = M("MAXIMUM", lift, R(M("DIVIDE", d_key, M("MAXIMUM", A("hollow"), 0.001)), 0.0, 1.0, 0.12, 0.0, True))
    n = M("ADD", n, lift)

    # dense black body below the edge; a thin skin of lit gas just outside it. Two ramps turn the noise into them (the
    # Cloud Density and Gas Density ramps on the page); Dust Lanes slides the noise under both, so more dust means
    # more of the dark dense gas. The ramps are read at 0.40 for the edge with Dust Lanes at 0.5
    nd = M("SUBTRACT", n, M("MULTIPLY", M("SUBTRACT", A("dust"), 0.5), 0.08))

    def ramp(name, interp, stops):
        r_ = t.node("ShaderNodeValToRGB", *at())
        r_.name = r_.label = name
        r_.color_ramp.interpolation = interp
        for e, (pos, v) in zip(r_.color_ramp.elements, stops):
            e.position, e.color = pos, (v, v, v, 1.0)
        t.feed(r_.inputs["Fac"], nd)
        return r_.outputs["Color"]

    body = M("MULTIPLY", ramp(CLOUD, "CONSTANT", ((0.0, 1.0), (EDGE, 0.0))), 1.0)
    skin = M("MULTIPLY", ramp(GASD, "LINEAR", ((EDGE - 0.04, 1.0), (EDGE + 0.1, 0.0))), 1.0)
    band = t.node("ShaderNodeMapRange", *at(), clamp=True)          # the lit rim's colour, then the thin gas's
    t.feed(band.inputs["Value"], nd)
    band.inputs["From Min"].default_value = EDGE
    band.inputs["From Max"].default_value = EDGE + 0.015
    alb = t.mix(A("color_1"), A("color_2"), band.outputs["Result"], *at(), rgb=True)
    dark = t.mix((0, 0, 0, 1), A("dust_color"), 0.03, *at(), rgb=True)
    color = t.mix(alb, dark, body, *at(), rgb=True)
    dens = A("density")                                              # per object unit (the nebula's radius is 1)
    d = M("ADD", M("MULTIPLY", body, M("MULTIPLY", A("cloud_mult"), 4900.0)),
          M("MULTIPLY", skin, M("MULTIPLY", A("gas_mult"), 1.84)))
    d = M("MULTIPLY", M("MULTIPLY", d, dens), inv)

    # the glow: the thin gas near the lights shines a little by itself, in the Glow Color
    near = None
    for light in lights:
        lc = t.node("ShaderNodeTexCoord", *at(), object=light).outputs["Object"]
        q = M("DIVIDE", V("LENGTH", lc), M("MAXIMUM", A("reach"), 0.001))
        f = M("DIVIDE", 1.0, M("MULTIPLY_ADD", q, q, 1.0))
        near = f if near is None else M("ADD", near, f)
    glow = M("MULTIPLY", M("MULTIPLY", M("MULTIPLY", near, A("glow")), M("SUBTRACT", 1.0, body)), skin)
    glow = M("MULTIPLY", glow, M("MULTIPLY", inv, 0.5))

    pv = t.node("ShaderNodeVolumePrincipled", 900, 300)
    t.feed(pv.inputs["Color"], color)
    pv.inputs["Absorption Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    pv.inputs["Anisotropy"].default_value = 0.0
    t.feed(pv.inputs["Density"], d)
    # it glows in the gas's own colour (the rims in the Gas Color, the thin gas between in the Deep Color), tinted by
    # the Glow Color: the folds keep their dark gaps however strong the glow
    tint = t.node("ShaderNodeMix", *at(), data_type="RGBA", blend_type="MULTIPLY", clamp_result=True)
    tint.inputs[0].default_value = 1.0
    t.feed(tint.inputs[6], alb)
    t.feed(tint.inputs[7], A("hot"))
    t.feed(pv.inputs["Emission Color"], tint.outputs[2])
    t.feed(pv.inputs["Emission Strength"], glow)
    out = t.node("ShaderNodeOutputMaterial", 1200, 300)
    t.feed(out.inputs["Volume"], pv.outputs["Volume"])
    m.cycles.volume_sampling = "MULTIPLE_IMPORTANCE"     # lights inside the gas: sample towards them too
    m.cycles.volume_interpolation = "LINEAR"
    m.diffuse_color = (0.5, 0.2, 0.4, 0.15)
    return m


def _star_material():
    m = bpy.data.materials.get("Nebula Stars")
    if m is not None:
        return m
    m = bpy.data.materials.new("Nebula Stars")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    t = _Tree(nt)
    b = t.node("ShaderNodeAttribute", -600, 100, attribute_type="INSTANCER", attribute_name="b4d_star")
    k = t.node("ShaderNodeAttribute", -600, -100, attribute_type="INSTANCER", attribute_name="b4d_star_temp")
    bb = t.node("ShaderNodeBlackbody", -350, -100)
    t.feed(bb.inputs[0], k.outputs["Fac"])
    em = t.node("ShaderNodeEmission", -100, 0)
    t.feed(em.inputs["Color"], bb.outputs[0])
    t.feed(em.inputs["Strength"], t.math("MULTIPLY", b.outputs["Fac"], 20.0, -350, 150))
    out = t.node("ShaderNodeOutputMaterial", 150, 0)
    t.feed(out.inputs["Surface"], em.outputs[0])
    m.diffuse_color = (1.0, 1.0, 1.0, 1.0)
    return m


def _stars_group():
    """Stars: points spread through a ball round the cloud, each a tiny glowing ball with its own brightness and
    colour temperature (a few bright ones, many faint ones)."""
    g = bpy.data.node_groups.get(STARS_GROUP)
    if g is not None:
        return g
    g = bpy.data.node_groups.new(STARS_GROUP, "GeometryNodeTree")
    g.is_modifier = True
    it = g.interface
    it.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    it.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    for name, kind, dv, lo, hi, tip in (
            ("Count", "NodeSocketInt", 2000, 0, 100000, "How many stars"),
            ("Size", "NodeSocketFloat", 2.5, 0.0, 100.0, "The size of the biggest stars, in thousandths of the nebula's radius"),
            ("Brightness", "NodeSocketFloat", 1.0, 0.0, 100.0, "How bright the stars are"),
            ("Spread", "NodeSocketFloat", 2.5, 0.0, 20.0, "How far out the stars reach (1 is the nebula's radius)"),
            ("Seed", "NodeSocketInt", 1, 0, 9999, "A different number places the stars differently")):
        s = it.new_socket(name, in_out="INPUT", socket_type=kind)
        s.default_value = dv
        s.min_value, s.max_value = lo, hi
        s.description = tip
    nt = g
    t = _Tree(nt)
    gi = t.node("NodeGroupInput", -1400, 0)
    go = t.node("NodeGroupOutput", 900, 0)

    def rand(kind, lo, hi, seed_add, x, y):
        n = t.node("FunctionNodeRandomValue", x, y, data_type=kind)
        want = "VECTOR" if kind == "FLOAT_VECTOR" else "VALUE"
        next(s for s in n.inputs if s.name == "Min" and s.type == want).default_value = lo
        next(s for s in n.inputs if s.name == "Max" and s.type == want).default_value = hi
        outs = next(s for s in n.outputs if s.type == want)
        seed = t.node("ShaderNodeMath", x - 180, y - 120, operation="ADD")
        t.feed(seed.inputs[0], gi.outputs["Seed"]); seed.inputs[1].default_value = seed_add
        t.feed(n.inputs["Seed"], seed.outputs[0])
        return outs

    direction = t.vmath("NORMALIZE", rand("FLOAT_VECTOR", (-1, -1, -1), (1, 1, 1), 0, -1100, 300), None, -900, 300)
    radius = t.math("MULTIPLY", t.math("POWER", rand("FLOAT", 0.0, 1.0, 1, -1100, 100), 0.4, -900, 100),
                    gi.outputs["Spread"], -750, 100)
    pos = t.vmath("SCALE", direction, None, -600, 250, scale=radius)
    pts = t.node("GeometryNodePoints", -400, 300)
    t.feed(pts.inputs["Count"], gi.outputs["Count"])
    t.feed(pts.inputs["Position"], pos)
    ball = t.node("GeometryNodeMeshIcoSphere", -600, -100)
    ball.inputs["Radius"].default_value = 1.0
    ball.inputs["Subdivisions"].default_value = 1
    setm = t.node("GeometryNodeSetMaterial", -400, -100)
    setm.inputs["Material"].default_value = _star_material()
    t.feed(setm.inputs["Geometry"], ball.outputs["Mesh"])
    b = t.math("POWER", rand("FLOAT", 0.0, 1.0, 2, -1100, -300), 10.0, -900, -300)
    size = t.math("MULTIPLY", t.math("MULTIPLY", t.math("MULTIPLY_ADD", b, 0.75, -750, -300), gi.outputs["Size"],
                                     -600, -300), 0.001, -450, -300)
    nt.nodes[-3].inputs[2].default_value = 0.25
    inst = t.node("GeometryNodeInstanceOnPoints", -150, 200)
    t.feed(inst.inputs["Points"], pts.outputs[0])
    t.feed(inst.inputs["Instance"], setm.outputs[0])
    t.feed(inst.inputs["Scale"], size)
    bright = t.math("MULTIPLY", t.math("MULTIPLY_ADD", b, 12.0, -400, -500), gi.outputs["Brightness"], -250, -500)
    nt.nodes[-2].inputs[2].default_value = 0.01
    st = t.node("GeometryNodeStoreNamedAttribute", 100, 200, data_type="FLOAT", domain="INSTANCE")
    st.inputs["Name"].default_value = "b4d_star"
    t.feed(st.inputs["Geometry"], inst.outputs[0])
    t.feed(st.inputs["Value"], bright)
    st2 = t.node("GeometryNodeStoreNamedAttribute", 350, 200, data_type="FLOAT", domain="INSTANCE")
    st2.inputs["Name"].default_value = "b4d_star_temp"
    t.feed(st2.inputs["Geometry"], st.outputs[0])
    t.feed(st2.inputs["Value"], rand("FLOAT", 3200.0, 14000.0, 3, 100, -100))
    join = t.node("GeometryNodeJoinGeometry", 650, 0)
    t.feed(join.inputs[0], st2.outputs[0])
    t.feed(go.inputs[0], join.outputs[0])
    return g


# --- building ------------------------------------------------------------------------------------------------------
def _container(name):
    """A round mesh the gas fills: an ico sphere a little bigger than the cloud (radius 1.12)."""
    import bmesh
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.12)
    bm.to_mesh(me)
    bm.free()
    return me


def _child(context, root, name, data, role):
    from .primitives import tidy_name
    ob = bpy.data.objects.new(name, data)
    context.collection.objects.link(ob)
    tidy_name(ob)
    ob.parent = root
    ob["b4d_neb_role"] = role
    return ob


def parts(root, role):
    return [o for o in root.children if o.get("b4d_neb_role") == role]


def nebula_of(ob):
    while ob is not None:
        if ob.get("b4d_type") == KIND:
            return ob
        ob = ob.parent
    return None


def build(context, pid, location=None):
    """Make preset pid at location (else the 3D cursor). Returns the gas object (the top object)."""
    from .primitives import tidy_name
    p = PRESETS[pid]
    where = Vector(location) if location is not None else context.scene.cursor.location.copy()
    root = bpy.data.objects.new(p["name"], _container(p["name"]))
    context.collection.objects.link(root)
    tidy_name(root)
    root["b4d_type"] = KIND
    root["b4d_nebula"] = pid
    root.location = where
    root.scale = (10.0, 10.0, 10.0)
    # drawn normally (a Wire display would keep the gas out of the Rendered viewport); in Solid view the container is
    # a see-through ball in the gas colour (the material's viewport colour has a low alpha)
    root.visible_shadow = False
    _set_props(root, p["gas"])

    lights = []
    for i, (color, power, at) in enumerate(p["lights"]):
        ld = bpy.data.lights.new(f"{root.name} Light {i + 1}", "POINT")
        ld.color = color
        ld.energy = power
        ld.shadow_soft_size = 0.05
        lo = _child(context, root, "Core Light" if i == 0 else f"Light {i + 1}", ld, "light")
        lo.location = at
        lights.append(lo)

    stars = _child(context, root, "Stars", bpy.data.meshes.new(f"{root.name} Stars"), "stars")
    mod = stars.modifiers.new("Stars", "NODES")
    mod.node_group = _stars_group()
    _set_stars(mod, p["stars"])

    root.data.materials.append(_gas_material(f"{root.name} Gas", lights))
    _sharpen(context.scene)
    return root


def _socket(mod, name):
    item = next((i for i in mod.node_group.interface.items_tree
                 if getattr(i, "in_out", "") == "INPUT" and i.name == name), None)
    return item.identifier if item is not None else None


def slot(mod, name):
    """(owner, attribute) of a star modifier's input: Blender 5 keeps them in mod.properties.inputs, older versions as
    an ID property mod[identifier]. None if the input is gone."""
    sid = _socket(mod, name) if mod.node_group is not None else None
    if sid is None:
        return None
    props = getattr(mod, "properties", None)
    if props is not None and hasattr(props, "inputs"):
        holder = getattr(props.inputs, sid, None)
        return (holder, "value") if holder is not None else None
    return mod, f'["{sid}"]'


def _set_stars(mod, values):
    for key, v in values.items():
        s = slot(mod, key.title())
        if s is None:
            continue
        owner, attr = s
        if attr.startswith("["):
            owner[attr[2:-2]] = v
        else:
            setattr(owner, attr, v)


def place(context, a, location=None, target=None):
    """The Asset Browser's drop: the nebula comes in where it was dropped (onto an object: at that object)."""
    at = location
    if target is not None:
        at = target.matrix_world.translation.copy()
    if at is not None:
        at = Vector(at) + Vector((0.0, 0.0, 10.0))  # it sits on the point it was dropped on, not half under the floor
    root = build(context, a["id"], location=at)
    vl = context.view_layer
    for o in vl.objects:
        o.select_set(False)
    root.select_set(True)
    vl.objects.active = root
    return root


# --- the Attribute Manager page ------------------------------------------------------------------------------------
def _section(col, key, title, closed=False):
    """A foldable section of the page (Blender's own sub-panel: click its header to fold it; Blender remembers which
    are open). Where a sub-panel can't be drawn, a plain heading."""
    try:
        head, body = col.panel("B4D_NEB_" + key, default_closed=closed)
        head.label(text=title)
        return body
    except (AttributeError, RuntimeError, TypeError):
        col.label(text=title)
        return col.column()


def page(col, ob):
    root = nebula_of(ob)
    if root is None:
        col.label(text="Not a nebula", icon="ERROR")
        return
    gas = {k: (label, tip) for k, label, *_r, tip in GAS}

    def row(c, key):
        name = P + key
        if name in root:
            c.prop(root, f'["{name}"]', text=gas[key][0])

    c = _section(col, "NEBULA", "Shape and Colors")
    if c:
        if hasattr(type(root), "b4d_neb_shape_pick"):
            r = c.row()
            r.prop(root, "b4d_neb_shape_pick", expand=True)
        else:
            row(c, "shape")
        row(c, "seed")
        c.separator()
        for key in ("color_2", "color_1", "hot", "dust_color"):
            row(c, key)

    mat = root.active_material
    nodes = mat.node_tree.nodes if mat and mat.node_tree else {}
    c = _section(col, "DENSITY", "Density")
    if c:
        for key in ("density", "detail", "dust", "hollow"):
            row(c, key)
        for node, text, key in ((CLOUD, "Cloud Density (noise to dense dark gas)", "cloud_mult"),
                                (GASD, "Gas Density (noise to thin lit gas)", "gas_mult")):
            c.separator()
            if nodes.get(node) is not None:
                c.label(text=text)
                c.template_color_ramp(nodes[node], "color_ramp", expand=True)
            row(c, key)

    c = _section(col, "FALLOFF", "Falloff")
    if c:
        if nodes.get(FALLOFF) is not None:
            c.label(text="White keeps the gas, black clears it")
            c.template_color_ramp(nodes[FALLOFF], "color_ramp", expand=True)
        row(c, "falloff")

    c = _section(col, "LIGHTS", "Lights")
    if c:
        for lo in parts(root, "light"):
            if lo.data is None:
                continue
            c.prop(lo.data, "color", text=lo.name)
            c.prop(lo.data, "energy", text="Power")
        row(c, "glow")
        row(c, "reach")

    st = next(iter(parts(root, "stars")), None)
    mod = next((m for m in st.modifiers if m.type == "NODES" and m.node_group is not None), None) if st else None
    if mod is not None:
        c = _section(col, "STARS", "Stars")
        if c:
            for name, label in (("Count", "Star Count"), ("Brightness", "Star Brightness"), ("Size", "Star Size"),
                                ("Spread", "Star Spread")):
                proxy = "b4d_neb_star_" + name.lower()
                if hasattr(type(root), proxy):
                    c.prop(root, proxy, text=label)       # (sets the input and refreshes the stars)
                    continue
                s = slot(mod, name)
                if s is not None:
                    c.prop(s[0], s[1], text=label)

    c = _section(col, "QUALITY", "Quality")
    if c:
        _quality(c, bpy.context)
    r = col.row(); r.enabled = False
    r.label(text="Every setting is on the parts and material too", icon="INFO")


def _quality(c, context):
    """The render quality rows. These are the scene's own settings (shared by every volume in the scene), shown here so
    the nebula's sharpness and speed can be set without leaving its page."""
    sc = context.scene
    c.label(text="Scene settings, shared by all volumes")
    if hasattr(type(sc), "b4d_neb_engine"):
        r = c.row()
        r.use_property_split = False
        r.prop(sc, "b4d_neb_engine", expand=True)                      # switches the scene's render engine
    tab = "CYCLES" if sc.render.engine == "CYCLES" else "EEVEE"
    if tab == "EEVEE":
        e = sc.eevee
        c.label(text="Volumetric Resolution")
        r = c.row()
        r.use_property_split = False
        r.prop(e, "volumetric_tile_size", expand=True)
        c.prop(e, "taa_render_samples", text="Render Samples")
        c.prop(e, "taa_samples", text="Viewport Samples")
        c.separator()
        c.prop(e, "volumetric_samples", text="Volume Steps")
        c.prop(e, "use_volumetric_shadows", text="Volumetric Shadows")
        r = c.row()
        r.active = e.use_volumetric_shadows
        r.prop(e, "volumetric_shadow_samples", text="Volumetric Shadow Samples")
        return
    cy = getattr(sc, "cycles", None)
    if cy is None:
        c.label(text="Cycles is not enabled", icon="INFO")
        return
    c.prop(cy, "samples", text="Render Samples")
    c.prop(cy, "preview_samples", text="Viewport Samples")
    c.prop(cy, "use_denoising", text="Denoise")
    c.separator()
    c.prop(cy, "volume_step_rate", text="Volume Step Rate")
    c.prop(cy, "volume_preview_step_rate", text="Viewport Step Rate")
    c.prop(cy, "volume_max_steps", text="Max Volume Steps")


def _engine_get(self):
    return 1 if self.render.engine == "CYCLES" else 0


def _engine_set(self, v):
    """Nothing stored: it is the scene's own render engine. EEVEE's identifier has changed between Blender versions,
    so the one this Blender offers is used."""
    if v == 1:
        self.render.engine = "CYCLES"
        return
    for name in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            self.render.engine = name
            return
        except TypeError:
            continue


def _sharpen(sc):
    """A new nebula wants EEVEE's volumes at 1:2 at least (1:8, Blender's default, blurs its edges away). Only ever
    makes the scene sharper, never coarser."""
    try:
        if int(sc.eevee.volumetric_tile_size) > 2:
            sc.eevee.volumetric_tile_size = "2"
    except (AttributeError, TypeError, ValueError):
        pass


def _shape_get(self):
    return int(self.get(P + "shape", 0))


def _shape_set(self, v):
    self[P + "shape"] = int(v)
    self.update_tag()


def _stars_slot(root, name):
    st = next(iter(parts(root, "stars")), None)
    mod = next((m for m in st.modifiers if m.type == "NODES" and m.node_group is not None), None) if st else None
    return slot(mod, name) if mod is not None else None


def _star_proxy(name, default):
    """A row for one of the star modifier's inputs, on the nebula itself. Setting it also tags the stars object: a
    value set through the modifier's properties from Python (or a page) does not re-evaluate it by itself."""
    def get(self):
        s = _stars_slot(self, name)
        if s is None:
            return default
        owner, attr = s
        return owner.path_resolve(attr) if attr.startswith("[") else getattr(owner, attr)

    def set(self, value):
        s = _stars_slot(self, name)
        if s is None:
            return
        owner, attr = s
        if attr.startswith("["):
            owner[attr[2:-2]] = value
        else:
            setattr(owner, attr, value)
        owner.id_data.update_tag()
    return {"get": get, "set": set}


STAR_PROPS = ("b4d_neb_star_count", "b4d_neb_star_brightness", "b4d_neb_star_size", "b4d_neb_star_spread")


def register():
    O, Pr = bpy.types.Object, bpy.props
    O.b4d_neb_star_count = Pr.IntProperty(name="Star Count", min=0, soft_max=20000, description="How many stars",
                                          **_star_proxy("Count", 2000))
    O.b4d_neb_star_brightness = Pr.FloatProperty(name="Star Brightness", min=0.0, soft_max=10.0,
                                                 description="How bright the stars are",
                                                 **_star_proxy("Brightness", 1.0))
    O.b4d_neb_star_size = Pr.FloatProperty(name="Star Size", min=0.0, soft_max=20.0,
                                           description="The size of the biggest stars, in thousandths of the "
                                                       "nebula's radius", **_star_proxy("Size", 2.5))
    O.b4d_neb_star_spread = Pr.FloatProperty(name="Star Spread", min=0.0, soft_max=10.0,
                                             description="How far out the stars reach (1 is the nebula's radius)",
                                             **_star_proxy("Spread", 2.5))
    bpy.types.Object.b4d_neb_shape_pick = bpy.props.EnumProperty(
        name="Shape", items=[(i, l, d, n) for n, (i, l, d) in enumerate(SHAPES)], get=_shape_get, set=_shape_set,
        description="The nebula's shape (the custom property b4d_neb_shape: 0 Sphere, 1 Disc, 2 Wispy)")
    bpy.types.Scene.b4d_neb_engine = bpy.props.EnumProperty(
        name="Render Engine", items=[("EEVEE", "EEVEE", "Render with EEVEE"), ("CYCLES", "Cycles", "Render with Cycles")],
        get=_engine_get, set=_engine_set,
        description="The scene's render engine (the same setting as Render Properties > Render Engine)")
    kinds.add(KIND, LABEL, ICON, tabs=[("NEBULA", "Nebula")], pages={"NEBULA": page}, titles={"NEBULA": LABEL},
              describe="A glowing cloud of gas and dust in space, with stars and lights inside")


def unregister():
    if hasattr(bpy.types.Scene, "b4d_neb_engine"):
        del bpy.types.Scene.b4d_neb_engine
    for n in ("b4d_neb_shape_pick",) + STAR_PROPS:
        if hasattr(bpy.types.Object, n):
            delattr(bpy.types.Object, n)
    kinds.KINDS.pop(KIND, None)
