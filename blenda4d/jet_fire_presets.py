# SPDX-License-Identifier: GPL-3.0-or-later
"""Jet Fire presets: a jet afterburner or rocket plume from the Asset Browser's Presets tab (Presets > Jet Fire).

No simulation: the plume is nested glowing shapes made by one Geometry Nodes group ("Blenda Jet Fire") on a single
object, plus a light. Its elements:
  Core Plume     a pointed inner cone (smoothed with a Subdivision Surface)
  Outer Plume    a wider glow round it
  Shock Diamonds a row of bright knots along the flow
  Rear Glow      flat discs across the flow, so the plume still reads from behind
  Nozzle Glow    a bright orb where the flame leaves the engine
  Light          a point light at the nozzle that lights the scene round it
Each shape has its own material built the same way: its texture, faded to black at its outline (Layer Weight), goes
into a Principled BSDF's colour, alpha and emission, so brightness is opacity. The two plumes are painted with
procedural textures: stacks of soft bands and a crisp, lumpy flame edge with glowing hot spots, all from noise nodes
(no image files), wrapped round the plume and sliding round it about a fifth of a turn every frame, so it flickers.

One master Throttle (0 off, 1 full power; keyframe it) drives them all: each element has the throttle point where it
kicks in and how long it takes to fade in, its own frames on and off, colours, brightness, size, scroll and flicker.
They are inputs of the node modifier and of each element's material, so everything can be keyframed, and the file
plays the same in plain Blender with no add-on: no scripts, and the light's one driver is a plain expression that needs
no Python. The plume leaves the nozzle (the object's origin) along its local -Z axis.

The folder also holds the Jet Engine (jet_engine/): an afterburning engine with a rigged thrust-vectoring nozzle and an
Afterburner in it."""
import math
import os

import bpy
from mathutils import Vector

FOLDER = "Presets/Jet Fire"
LIBRARY = "@presets"
TYPE = "presets"
PREVIEWS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "presets")

KIND = "jet_fire"
LABEL = "Jet Fire"
ICON = "FORCE_WIND"
GROUP = "Blenda Jet Fire"
VERSION = 5
TAU = 2.0 * math.pi

# The node group's inputs: (name, socket type, default, min, max, tooltip).
INPUTS = (
    ("Throttle", "NodeSocketFloat", 1.0, 0.0, 1.0,
     "How hard the engine burns: 0 is off, 1 full power. Each element comes in at its own throttle point, so the "
     "plume builds up element by element. Keyframe it to light the engine up or shut it down"),
    ("Shape", "NodeSocketMenu", "Jet", None, None,
     "Jet: a long, tight afterburner flame. Rocket: a fuller plume that widens as it goes"),
    ("Length", "NodeSocketFloat", 4.0, 0.05, 1000.0, "How long the plume is at full throttle"),
    ("Width", "NodeSocketFloat", 0.5, 0.01, 100.0, "The plume's radius at the nozzle"),
    ("Brightness", "NodeSocketFloat", 1.0, 0.0, 20.0, "How brightly the whole plume glows"),
    ("Tint", "NodeSocketColor", (1.0, 0.35, 0.1, 1.0), None, None,
     "A colour laid over the whole engine, every element at once: it keeps each texture's light and dark, only "
     "its hue changes (with Tint Amount)"),
    ("Tint Amount", "NodeSocketFloat", 0.0, 0.0, 1.0, "How much of the Tint is laid over it: 0 none, 1 all of it"),
    ("Pulse Speed", "NodeSocketFloat", 6.0, 0.0, 60.0, "How fast the whole flame surges in length (surges a second)"),
    ("Pulse Amount", "NodeSocketFloat", 0.1, 0.0, 1.0, "How much the whole flame surges in length and glow"),
    ("Core Size", "NodeSocketFloat", 1.0, 0.0, 10.0, "How wide the core plume is"),
    ("Core Length", "NodeSocketFloat", 1.0, 0.0, 2.0, "How far along the plume the core reaches"),
    ("Outer Size", "NodeSocketFloat", 1.0, 0.0, 10.0, "How wide the outer plume is"),
    ("Diamonds", "NodeSocketInt", 5, 0, 12, "How many shock diamonds the plume has (0 for none)"),
    ("Diamond Size", "NodeSocketFloat", 1.0, 0.0, 10.0, "How big the shock diamonds are"),
    ("Rear Size", "NodeSocketFloat", 1.0, 0.0, 10.0, "How big the glowing discs across the flow are"),
    ("Nozzle Size", "NodeSocketFloat", 1.0, 0.0, 10.0, "How big the glow at the nozzle is"),
    ("Core Material", "NodeSocketMaterial", None, None, None, "The core plume's material"),
    ("Outer Material", "NodeSocketMaterial", None, None, None, "The outer plume's material"),
    ("Diamond Material", "NodeSocketMaterial", None, None, None, "The shock diamonds' material"),
    ("Rear Material", "NodeSocketMaterial", None, None, None, "The rear glow's material"),
    ("Nozzle Material", "NodeSocketMaterial", None, None, None, "The nozzle glow's material"),
)

# The elements, in the page's order: (key, label, the material input, its texture, its size rows on the modifier).
ELEMENTS = (
    ("core", "Core Plume", "Core Material", "stack", (("Core Size", "Size"), ("Core Length", "Length"))),
    ("outer", "Outer Plume", "Outer Material", "stack", (("Outer Size", "Size"),)),
    ("diamond", "Shock Diamonds", "Diamond Material", "glow", (("Diamond Size", "Size"), ("Diamonds", "Count"))),
    ("rear", "Rear Glow", "Rear Material", "glow", (("Rear Size", "Size"),)),
    ("nozzle", "Nozzle Glow", "Nozzle Material", "glow", (("Nozzle Size", "Size"),)),
)
# The texture nodes of each kind of material, in the page's order: (node name, its swatches on the element's main rows).
TEXTURES = {
    "edge": (("Flame Edge", ("Blue 1", "Blue 2", "Blue 3", "Warm 1", "Orange")),),
    "stack": (("Flame Edge", ("Blue 1",)), ("Salmon Cloud", ("Color",)), ("Bright Band", ("Color",)),
              ("Lavender Band", ("Color",)), ("Red Band", ("Color",)), ("Brick Band", ("Color",))),
    "glow": (("Glow", ("Color", "Center Color")),),
}

# The Afterburner's look (where each plume sits on the shared texture, as the method places each element's UVs): the
# core on the blue edge and the salmon cloud, stretched to the tail; the other presets start from it and only recolour
# it with the engine's Tint, so they share its soft volume, its smooth sleeve and its fading diamonds.
AFTERBURNER_LOOK = {
    "core": {"Element": {"Tail Fade": 1.6, "Edge Fade": 2.0, "Brightness": 2.0},
             "Flame Edge": {"Edge Position": 0.02},
             "Salmon Cloud": {"Position": 0.03, "Below": 0.02, "Above": 1.2, "Strength": 0.45,
                              "Variation": 0.0, "Blotches": 0.0,
                              "Color": (1.0, 0.52, 0.6, 1), "Second Color": (0.98, 0.55, 0.78, 1)},
             "Bright Band": {"On": False},
             "Lavender Band": {"On": False}, "Red Band": {"On": False}, "Brick Band": {"On": False}},
    "diamond": {"Element": {"Brightness": 1.6, "Edge Fade": 4.0},
                "Glow": {"Color": (1.0, 0.72, 0.8, 1), "Center Color": (1.0, 0.94, 0.95, 1)}},
    "nozzle": {"Element": {"On": False}},     # the plume starts bright at the nozzle itself, no orb before it
}

PRESETS = {
    "jet_afterburner": {
        "name": "Afterburner",
        "description": "A jet engine's afterburner: a blue flame edge at the nozzle, warm bands and a broad orange "
                       "glow, with a row of shock diamonds. Lies along the X axis; drop it on the engine's nozzle",
        "tags": ("jet", "afterburner", "engine", "exhaust", "flame", "fighter", "thrust", "shock diamonds"),
        "values": {"Shape": "Jet", "Length": 6.6, "Width": 0.5, "Diamonds": 4, "Pulse Speed": 8.0,
                   "Pulse Amount": 0.08, "Brightness": 1.0, "Core Size": 1.1, "Core Length": 1.75,
                   "Outer Size": 0.9, "Diamond Size": 1.0, "Nozzle Size": 0.7},
        "materials": AFTERBURNER_LOOK,
        "light": (1.0, 0.55, 0.3),
        "rotation": (0.0, -math.pi / 2, 0.0),         # the plume goes along +X
        "lift": 1.6,                                  # widths above the drop point
    },
    "jet_rocket": {
        "name": "Rocket Plume",
        "description": "A rocket engine's plume: the afterburner's soft flame in a warm orange, fuller and widening "
                       "as it goes. Points down; drop it on the rocket's nozzle",
        "tags": ("rocket", "engine", "plume", "exhaust", "flame", "launch", "thrust", "booster"),
        "values": {"Shape": "Rocket", "Length": 6.0, "Width": 0.6, "Diamonds": 3, "Pulse Speed": 8.0,
                   "Pulse Amount": 0.08, "Brightness": 1.0, "Core Size": 1.1, "Core Length": 1.75,
                   "Outer Size": 0.9, "Diamond Size": 1.0, "Nozzle Size": 0.7,
                   "Tint": (1.0, 0.42, 0.12, 1.0), "Tint Amount": 1.0},
        "materials": AFTERBURNER_LOOK,
        "light": (1.0, 0.6, 0.3),
        "rotation": (0.0, 0.0, 0.0),                  # the plume goes down
        "lift": "length",                             # its tail at the drop point
    },
    "jet_ion": {
        "name": "Blue Thruster",
        "description": "A spaceship's thruster: the afterburner's soft flame, short and cool blue. Lies along the X "
                       "axis; drop it on the engine",
        "tags": ("thruster", "spaceship", "sci-fi", "ion", "engine", "blue", "exhaust", "plasma"),
        "values": {"Shape": "Jet", "Length": 3.5, "Width": 0.35, "Diamonds": 3, "Pulse Speed": 10.0,
                   "Pulse Amount": 0.06, "Brightness": 1.0, "Core Size": 1.1, "Core Length": 1.75,
                   "Outer Size": 0.9, "Diamond Size": 1.0, "Nozzle Size": 0.7,
                   "Tint": (0.2, 0.5, 1.0, 1.0), "Tint Amount": 1.0},
        "materials": AFTERBURNER_LOOK,
        "light": (0.45, 0.55, 1.0),
        "rotation": (0.0, -math.pi / 2, 0.0),
        "lift": 1.6,
    },
    "jet_engine": {
        "name": "Jet Engine",
        "description": "A military afterburning jet engine with a thrust-vectoring nozzle and an Afterburner in it. "
                       "Move the circle behind the nozzle to aim it, scale it to open or close it; the flame follows. "
                       "Keyframe the engine's Throttle to light it up",
        "tags": ("jet", "engine", "turbofan", "afterburner", "thrust vectoring", "nozzle", "rig", "fighter"),
        "engine": True,
    },
}
FLAMES = tuple(pid for pid, p in PRESETS.items() if not p.get("engine"))     # the plumes (the engine is built apart)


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


# --- building node trees ---------------------------------------------------------------------------------------------
class _Tree:
    """Small helpers for building a node tree: numbers or sockets go in, sockets come out."""

    def __init__(self, tree):
        self.t = tree

    def node(self, kind, **props):
        n = self.t.nodes.new(kind)
        for k, v in props.items():
            setattr(n, k, v)
        return n

    def put(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.t.links.new(v, sock)
        elif v is not None:
            try:
                sock.default_value = v
            except ValueError:                        # a colour into a vector input
                sock.default_value = v[:3]

    def math(self, op, a, b=None, c=None, clamp=False):
        n = self.node("ShaderNodeMath", operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b, c)):
            self.put(n.inputs[i], v)
        return n.outputs[0]

    def mul(self, *vals):
        out = vals[0]
        for v in vals[1:]:
            out = self.math("MULTIPLY", out, v)
        return out

    def add(self, *vals):
        out = vals[0]
        for v in vals[1:]:
            out = self.math("ADD", out, v)
        return out

    def sub(self, a, b):
        return self.math("SUBTRACT", a, b)

    def lerp(self, a, b, k):
        """a + (b - a) k, for numbers a and b."""
        return self.math("MULTIPLY_ADD", k, b - a, a)

    def smooth(self, v, lo, hi, smooth=True):
        n = self.node("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP" if smooth else "LINEAR", clamp=True)
        self.put(n.inputs["Value"], v)
        self.put(n.inputs["From Min"], lo)
        self.put(n.inputs["From Max"], hi)
        return n.outputs["Result"]

    def gauss(self, x, c, w, power=2.0):
        """exp(-(|x - c| / w)^power)"""
        d = self.math("DIVIDE", self.math("ABSOLUTE", self.sub(x, c)), w)
        return self.math("EXPONENT", self.mul(self.math("POWER", d, power), -1.0))

    def above(self, x, c, w, power=2.0):
        """exp(-(max(x - c, 0) / w)^power): 1 below c, falling off above it."""
        d = self.math("DIVIDE", self.math("MAXIMUM", self.sub(x, c), 0.0), w)
        return self.math("EXPONENT", self.mul(self.math("POWER", d, power), -1.0))

    def xyz(self, x, y, z):
        n = self.node("ShaderNodeCombineXYZ")
        for i, v in enumerate((x, y, z)):
            self.put(n.inputs[i], v)
        return n.outputs[0]

    def vec(self, op, a, b=None, scale=None):
        n = self.node("ShaderNodeVectorMath", operation=op)
        self.put(n.inputs[0], a)
        if b is not None:
            self.put(n.inputs[1], b)
        if scale is not None:
            self.put(n.inputs["Scale"], scale)
        return n.outputs[0] if op not in ("LENGTH", "DOT_PRODUCT", "DISTANCE") else n.outputs["Value"]

    def tint(self, color, k):
        """color times the number k."""
        return self.vec("SCALE", color, scale=k)

    def mix(self, a, b, k):
        """a + (b - a) k, for colours."""
        return self.vec("ADD", a, self.vec("SCALE", self.vec("SUBTRACT", b, a), scale=k))

    def sum(self, *cols):
        out = cols[0]
        for c in cols[1:]:
            out = self.vec("ADD", out, c)
        return out

    # GN only
    def store(self, geo, name, value, data_type="FLOAT"):
        n = self.node("GeometryNodeStoreNamedAttribute", data_type=data_type, domain="POINT")
        self.put(n.inputs["Geometry"], geo)
        n.inputs["Name"].default_value = name
        self.put(n.inputs["Value"], value)
        return n.outputs[0]

    def position(self):
        return self.node("GeometryNodeInputPosition").outputs[0]

    def ring_and_v(self, geo, v):
        """What the textures are read with: jf_ring, the point's direction round the plume's axis, and jf_v, how
        far along the shape it is (0 at the nozzle end, 1 at the far end)."""
        geo = self.store(geo, "jf_ring", self.vec("MULTIPLY", self.position(), (1.0, 1.0, 0.0)), "FLOAT_VECTOR")
        geo = self.store(geo, "jf_mask", 1.0)            # fully lit; the rear discs soften theirs from the middle out
        return self.store(geo, "jf_v", v)

    def z(self):
        s = self.node("ShaderNodeSeparateXYZ")
        self.put(s.inputs[0], self.position())
        return s.outputs["Z"]

    def tube(self, length, radius_of_t, points=24, sides=24, caps=True):
        """A round shape along -Z from the nozzle: radius_of_t(t) gives its radius at t (0 at the nozzle, 1 at the
        end) as a field."""
        line = self.node("GeometryNodeCurvePrimitiveLine")
        line.inputs["Start"].default_value = (0.0, 0.0, 0.0)
        self.put(line.inputs["End"], self.xyz(0.0, 0.0, self.math("MULTIPLY", length, -1.0)))
        rs = self.node("GeometryNodeResampleCurve")
        self.put(rs.inputs["Curve"], line.outputs[0])
        rs.inputs["Count"].default_value = points
        t = self.node("GeometryNodeSplineParameter").outputs["Factor"]
        sr = self.node("GeometryNodeSetCurveRadius")
        self.put(sr.inputs["Curve"], rs.outputs[0])
        self.put(sr.inputs["Radius"], radius_of_t(t))
        circ = self.node("GeometryNodeCurvePrimitiveCircle")
        circ.inputs["Resolution"].default_value = sides
        circ.inputs["Radius"].default_value = 1.0
        cm = self.node("GeometryNodeCurveToMesh")
        self.put(cm.inputs["Curve"], sr.outputs[0])
        self.put(cm.inputs["Profile Curve"], circ.outputs[0])
        if "Fill Caps" in cm.inputs:
            cm.inputs["Fill Caps"].default_value = caps
        if "Scale" in cm.inputs:                      # Blender 4.2+: the radius goes in as Scale
            self.put(cm.inputs["Scale"], self.node("GeometryNodeInputRadius").outputs[0])
        return cm.outputs[0]


def _arrange(g):
    """A tidy enough layout: each node one column right of what feeds it."""
    depth = {}

    def d(n, seen=()):
        if n in depth:
            return depth[n]
        ins = [l.from_node for l in g.links if l.to_node == n and l.from_node not in seen]
        depth[n] = 1 + max((d(m, seen + (n,)) for m in ins), default=-1)
        return depth[n]

    rows_ = {}
    for n in g.nodes:
        k = d(n)
        n.location = (k * 220.0, -rows_.get(k, 0) * 180.0)
        rows_[k] = rows_.get(k, 0) + 1


def _sockets(g, specs, outputs):
    """specs: (name, socket type, default, min, max, tooltip); outputs: (name, socket type)."""
    for name, stype, default, lo, hi, tip in specs:
        s = g.interface.new_socket(name, in_out="INPUT", socket_type=stype)
        s.description = tip
        if default is not None and stype not in ("NodeSocketMenu",):
            s.default_value = default
        if lo is not None:
            s.min_value, s.max_value = lo, hi
    for name, stype in outputs:
        g.interface.new_socket(name, in_out="OUTPUT", socket_type=stype)


def _fresh_group(name, kind):
    g = bpy.data.node_groups.get(name)
    if g is not None and g.bl_idname == kind and g.get("b4d_version", 0) >= VERSION:
        return g, False
    if g is not None:
        g.name = name + " (old)"
    g = bpy.data.node_groups.new(name, kind)
    g["b4d_version"] = VERSION
    return g, True


# --- the geometry ----------------------------------------------------------------------------------------------------
def _fill(g):
    """The plume's shapes, each with its material and what its textures are read with."""
    b = _Tree(g)
    inp = b.node("NodeGroupInput").outputs
    go = b.node("NodeGroupOutput")

    ms = b.node("GeometryNodeMenuSwitch", data_type="FLOAT")      # Jet (0) or Rocket (1)
    ms.enum_items[0].name = "Jet"
    ms.enum_items[1].name = "Rocket"
    ms.inputs["Jet"].default_value = 0.0
    ms.inputs["Rocket"].default_value = 1.0
    b.put(ms.inputs["Menu"], inp["Shape"])
    rk = ms.outputs[0]

    st = b.node("GeometryNodeInputSceneTime")
    secs, frame = st.outputs["Seconds"], st.outputs["Frame"]
    phase = b.mul(secs, inp["Pulse Speed"])

    def pulse(offset):
        n = b.node("ShaderNodeTexNoise", noise_dimensions="1D")
        b.put(n.inputs["W"], b.add(phase, offset))
        n.inputs["Scale"].default_value = 1.0
        n.inputs["Detail"].default_value = 2.0
        return b.mul(b.sub(n.outputs["Fac"], 0.5), 2.0, inp["Pulse Amount"])

    p_len, p_glow = pulse(0.0), pulse(17.3)
    thr = b.math("MINIMUM", b.math("MAXIMUM", inp["Throttle"], 0.0), 1.0)
    L = b.mul(inp["Length"], b.lerp(0.3, 1.0, thr), b.add(1.0, p_len))
    W = b.mul(inp["Width"], b.lerp(0.65, 1.0, thr))
    glow = b.mul(inp["Brightness"], b.add(1.0, b.mul(p_glow, 0.6)))

    def material(geo, name):
        sm = b.node("GeometryNodeSetMaterial")
        b.put(sm.inputs["Geometry"], geo)
        b.put(sm.inputs["Material"], inp[name])
        return sm.outputs[0]

    def along(length):
        return b.math("DIVIDE", b.mul(b.z(), -1.0), length, clamp=True)

    # core plume: an open tube, nearly parallel for its first part, then narrowing slowly to an open far end a good
    # deal smaller than the nozzle end; never a point, no caps;
    # smoothed with a Subdivision Surface
    core_len = b.mul(L, b.lerp(0.5, 0.42, rk), inp["Core Length"])
    cw = b.mul(W, 0.5, inp["Core Size"])

    def core_r(t):
        return b.mul(cw, b.math("MULTIPLY_ADD", b.sub(1.0, b.math("POWER", t, 3.0)), 0.6, 0.4))

    # warpy, not a clean tube, and not one shell: three warped shells of a little different width and length lie on
    # top of each other (as the method layers its sausages), each with its own lumps and its own place on the
    # texture, so where they cross the glow knots up unevenly. The lumps bulge and pinch in proportion to the width,
    # and each shell kinks a little side to side towards the tail.
    layers = []
    for n, (rs, ls, seed, turn, vs) in enumerate(((1.0, 1.0, 0.0, 0.0, 1.0), (0.7, 1.08, 7.3, 2.1, 0.9),
                                                    (1.25, 0.8, 13.9, 4.2, 1.15))):
        lay_len = b.mul(core_len, ls)
        shell = b.tube(lay_len, lambda t: b.mul(core_r(t), rs), points=48, sides=24, caps=False)
        tc = along(lay_len)
        lump = b.node("ShaderNodeTexNoise")
        b.put(lump.inputs["Vector"], b.vec("ADD", b.vec("SCALE", b.position(),
                                                        scale=b.math("DIVIDE", 1.0, b.math("MAXIMUM", W, 0.001))),
                                           (seed, seed * 0.7, seed * 1.3)))
        lump.inputs["Scale"].default_value = 1.4
        lump.inputs["Detail"].default_value = 3.0
        lump.inputs["Roughness"].default_value = 0.55
        kink = b.node("ShaderNodeTexNoise", noise_dimensions="1D")
        b.put(kink.inputs["W"], b.math("MULTIPLY_ADD", tc, 2.2, seed))
        kink.inputs["Scale"].default_value = 1.0
        kink.inputs["Detail"].default_value = 1.0
        amt = b.math("MULTIPLY_ADD", b.mul(core_r(tc), rs), 0.6, b.mul(cw, 0.12, tc))
        off = b.vec("SCALE", b.vec("SUBTRACT", lump.outputs["Color"], b.xyz(0.5, 0.5, 0.5)), scale=amt)
        bend = b.vec("SCALE", b.xyz(b.sub(kink.outputs["Fac"], 0.5), b.sub(kink.outputs["Color"], 0.5), 0.0),
                     scale=b.mul(cw, 0.7, tc))    # each shell its own bend, so they part into strands at the tail
        warp = b.node("GeometryNodeSetPosition")
        b.put(warp.inputs["Geometry"], shell)
        b.put(warp.inputs["Offset"], b.vec("ADD", b.vec("MULTIPLY", off, b.xyz(1.0, 1.0, 0.3)), bend))
        sub = b.node("GeometryNodeSubdivisionSurface")
        b.put(sub.inputs["Mesh"], warp.outputs[0])
        sub.inputs["Level"].default_value = 1
        geo = b.ring_and_v(sub.outputs[0], b.math("MINIMUM", b.mul(tc, vs), 1.0))
        if turn:                                      # its own place round the texture
            rot = b.node("ShaderNodeVectorRotate", rotation_type="Z_AXIS")
            ring = b.node("GeometryNodeInputNamedAttribute", data_type="FLOAT_VECTOR")
            ring.inputs["Name"].default_value = "jf_ring"
            b.put(rot.inputs["Vector"], ring.outputs[0])
            rot.inputs["Angle"].default_value = turn
            geo = b.store(geo, "jf_ring", rot.outputs[0], "FLOAT_VECTOR")
        layers.append(geo)
    lj = b.node("GeometryNodeJoinGeometry")
    for geo in reversed(layers):
        b.put(lj.inputs[0], geo)
    core = material(lj.outputs[0], "Core Material")

    # outer plume: nearly straight (Jet) or flaring wide (Rocket), rounded off at the end
    flare = b.lerp(0.12, 1.5, rk)
    ow = b.mul(W, inp["Outer Size"])

    def outer_r(t):
        grow = b.math("MULTIPLY_ADD", t, flare, 0.95)
        end = b.math("SQRT", b.math("MAXIMUM", b.sub(1.0, b.math("POWER", t, 2.2)), 0.0))
        return b.mul(ow, grow, end)

    outer = b.tube(L, outer_r, points=32, sides=32, caps=False)
    # its texture read only over the edge and the haze above it (as the method lays the sleeve's UVs on texture 1's
    # blue band): bright blue at the nozzle, a lavender sleeve fading along it (a Jet; a Rocket reads it all)
    outer = material(b.ring_and_v(outer, along(L)), "Outer Material")

    # shock diamonds: a row of bright spindles, smaller further out, each with a disc across the flow (rear glow)
    n_d = b.math("MAXIMUM", inp["Diamonds"], 1.0)
    start = b.lerp(0.1, 0.14, rk)
    span = b.lerp(0.55, 0.6, rk)
    line = b.node("GeometryNodeMeshLine", mode="OFFSET")
    b.put(line.inputs["Count"], inp["Diamonds"])
    line.inputs["Offset"].default_value = (0.0, 0.0, 0.0)
    idx = b.node("GeometryNodeInputIndex").outputs[0]
    frac = b.math("DIVIDE", idx, n_d)
    step = b.mul(L, b.math("DIVIDE", span, n_d))
    sp = b.node("GeometryNodeSetPosition")
    b.put(sp.inputs["Geometry"], line.outputs[0])
    b.put(sp.inputs["Position"], b.xyz(0.0, 0.0, b.mul(-1.0, b.add(b.mul(L, start), b.mul(idx, step)))))
    size = b.mul(W, 0.42, b.math("POWER", b.math("MULTIPLY_ADD", frac, -0.85, 1.0), 1.5))   # each next one much smaller
    pts = b.store(sp.outputs[0], "jf_dfade", b.math("POWER", b.sub(1.0, frac), 1.6))   # and dimmer: the first leads

    ball = b.node("GeometryNodeMeshUVSphere")
    ball.inputs["Segments"].default_value = 16
    ball.inputs["Rings"].default_value = 10
    ball.inputs["Radius"].default_value = 1.0
    ball_geo = b.ring_and_v(ball.outputs["Mesh"], b.mul(b.sub(1.0, b.z()), 0.5))
    io = b.node("GeometryNodeInstanceOnPoints")
    b.put(io.inputs["Points"], pts)
    b.put(io.inputs["Instance"], ball_geo)
    ds = b.mul(size, inp["Diamond Size"])
    b.put(io.inputs["Scale"], b.xyz(ds, ds, b.mul(ds, 1.3)))     # round soft spots, their own size, not the spacing
    ri = b.node("GeometryNodeRealizeInstances")
    b.put(ri.inputs["Geometry"], io.outputs[0])
    fade = b.node("GeometryNodeInputNamedAttribute", data_type="FLOAT")
    fade.inputs["Name"].default_value = "jf_dfade"
    diamonds = material(b.store(ri.outputs[0], "jf_mask", fade.outputs[0]), "Diamond Material")

    disc = b.node("GeometryNodeMeshCircle", fill_type="TRIANGLE_FAN")
    disc.inputs["Vertices"].default_value = 24
    disc.inputs["Radius"].default_value = 1.0
    rim = b.vec("LENGTH", b.position())
    disc_geo = b.store(b.ring_and_v(disc.outputs[0], rim), "jf_mask", b.sub(1.0, rim))  # soft from the middle out
    io2 = b.node("GeometryNodeInstanceOnPoints")
    b.put(io2.inputs["Points"], pts)
    b.put(io2.inputs["Instance"], disc_geo)
    s2 = b.mul(size, 1.7, inp["Rear Size"])
    b.put(io2.inputs["Scale"], b.xyz(s2, s2, 1.0))
    ri2 = b.node("GeometryNodeRealizeInstances")
    b.put(ri2.inputs["Geometry"], io2.outputs[0])
    rear = material(ri2.outputs[0], "Rear Material")

    # nozzle glow: a bright ball where the flame leaves the engine
    orb = b.node("GeometryNodeMeshUVSphere")
    orb.inputs["Segments"].default_value = 24
    orb.inputs["Rings"].default_value = 12
    orb.inputs["Radius"].default_value = 1.0
    orb_geo = b.ring_and_v(orb.outputs["Mesh"], b.mul(b.sub(1.0, b.z()), 0.5))
    tr = b.node("GeometryNodeTransform")
    b.put(tr.inputs["Geometry"], orb_geo)
    b.put(tr.inputs["Translation"], b.xyz(0.0, 0.0, b.mul(W, -0.15)))
    orr = b.mul(W, 0.42, inp["Nozzle Size"])
    b.put(tr.inputs["Scale"], b.xyz(orr, orr, b.mul(orr, 1.4)))
    nozzle = material(tr.outputs[0], "Nozzle Material")

    join = b.node("GeometryNodeJoinGeometry")
    for geo in (rear, diamonds, nozzle, outer, core):
        b.put(join.inputs[0], geo)
    # what every element's material reads, packed three to a vector, since Metal gives a shader only 31 buffers and
    # each attribute it reads takes one (nine overflowed it on Blender 5.3): jf_ring holds the direction round the
    # plume (x, y; its z is always 0) and how far along it is (z, from jf_v); jf_clock the master throttle, the frame
    # and the time; jf_look the element's mask, the master glow and the Tint Amount; jf_tint the Tint
    def named(name, kind="FLOAT"):
        n = b.node("GeometryNodeInputNamedAttribute", data_type=kind)
        n.inputs["Name"].default_value = name
        return n.outputs[0]

    rs = b.node("ShaderNodeSeparateXYZ")
    b.put(rs.inputs[0], named("jf_ring", "FLOAT_VECTOR"))
    geo = b.store(join.outputs[0], "jf_ring", b.xyz(rs.outputs["X"], rs.outputs["Y"], named("jf_v")), "FLOAT_VECTOR")
    geo = b.store(geo, "jf_clock", b.xyz(thr, frame, secs), "FLOAT_VECTOR")
    geo = b.store(geo, "jf_look", b.xyz(named("jf_mask"), glow, inp["Tint Amount"]), "FLOAT_VECTOR")
    geo = b.store(geo, "jf_tint", inp["Tint"], "FLOAT_COLOR")
    smooth = b.node("GeometryNodeSetShadeSmooth")
    b.put(smooth.inputs["Geometry"], geo)

    on = b.node("FunctionNodeCompare", data_type="FLOAT", operation="GREATER_THAN")   # off: nothing at all
    b.put(on.inputs[0], inp["Throttle"])
    on.inputs[1].default_value = 0.001
    out = b.node("GeometryNodeSwitch", input_type="GEOMETRY")
    b.put(out.inputs["Switch"], on.outputs[0])
    b.put(out.inputs["True"], smooth.outputs[0])
    b.put(go.inputs[0], out.outputs[0])
    _arrange(g)


def group():
    """The Blenda Jet Fire node group, made (or brought up to date) once and shared by every jet fire."""
    g, new = _fresh_group(GROUP, "GeometryNodeTree")
    if new:
        _sockets(g, INPUTS, (("Geometry", "NodeSocketGeometry"),))
        for s in g.interface.items_tree:
            if s.item_type == "SOCKET" and s.in_out == "INPUT":
                if s.name == "Throttle":
                    s.subtype = "FACTOR"
                elif s.name in ("Length", "Width"):
                    s.subtype = "DISTANCE"
        _fill(g)
        for s in g.interface.items_tree:
            if s.item_type == "SOCKET" and s.socket_type == "NodeSocketMenu":
                s.default_value = "Jet"
    return g


# --- the shader groups -----------------------------------------------------------------------------------------------
def _attr(b, name, out="Fac"):
    return b.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=name).outputs[out]


def _packed(b, name):
    """The three numbers packed in the geometry's vector attribute name (see the end of _fill)."""
    s = b.node("ShaderNodeSeparateXYZ")
    b.put(s.inputs[0], _attr(b, name, "Vector"))
    return s.outputs["X"], s.outputs["Y"], s.outputs["Z"]


def _noise(b, ring, seed, freq, detail=0.0, offset=0.0, raw=False):
    """Noise round the plume, 0..1, about freq bumps round it, tiling (read on a circle)."""
    v = b.vec("SCALE", ring, scale=b.math("DIVIDE", freq, TAU))
    v = b.vec("ADD", v, b.xyz(0.0, 0.0, b.math("MULTIPLY_ADD", seed, 1.37, offset)))
    n = b.node("ShaderNodeTexNoise", noise_dimensions="3D")
    b.put(n.inputs["Vector"], v)
    n.inputs["Scale"].default_value = 1.0
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = 0.5
    if raw:
        return n.outputs["Fac"]
    return b.smooth(n.outputs["Fac"], 0.22, 0.78, smooth=False)


def _spots(b, ring, seed, count, width, offset=0.0):
    """Soft, rounded bumps of random height round the plume, about count of them: the tops of a noise. width (as
    a share of the way round) sets how sharp they are."""
    n = _noise(b, ring, b.add(seed, 11.0), b.mul(count, 1.5), 0.0, offset, raw=True)
    lo = b.math("MULTIPLY_ADD", b.math("MINIMUM", b.math("DIVIDE", 0.03, width), 3.0), 0.03, 0.42)
    return b.mul(b.smooth(n, lo, 0.78), 1.4)


def _texture_inputs():
    return (("Ring", "NodeSocketVector", None, None, None, "Round the plume (from the Element node)"),
            ("V", "NodeSocketFloat", 0.0, None, None, "Along the plume (from the Element node)"),
            ("Seed", "NodeSocketFloat", 0.0, 0.0, 1000.0, "Change it for a different pattern"),
            ("On", "NodeSocketBool", True, None, None, "Show this part of the texture"))


def _on(b, gi, col):
    return b.tint(col, b.math("MULTIPLY", gi["On"], 1.0))


def flame_edge_group():
    """A crisp, lumpy flame edge glowing blue with hot spots, a lit body under it fading to black, a haze, a warm
    blotchy band and a broad orange glow above it. Every part's place, size, colours and variation are inputs."""
    g, new = _fresh_group("Blenda Jet Flame Edge", "ShaderNodeTree")
    if not new:
        return g
    _sockets(g, _texture_inputs() + (
        ("Edge Position", "NodeSocketFloat", 0.137, 0.0, 1.0, "Where the flame edge sits along the plume"),
        ("Lumpiness", "NodeSocketFloat", 1.0, 0.0, 4.0, "How lumpy and rocky the edge line is"),
        ("Glow Height", "NodeSocketFloat", 0.011, 0.0, 0.2, "How far the blue glow rises off the edge"),
        ("Glow Strength", "NodeSocketFloat", 1.3, 0.0, 10.0, "How bright the blue edge glow is"),
        ("Hotspots", "NodeSocketFloat", 8.0, 0.0, 40.0, "How many hot spots run round the edge"),
        ("Hotspot Strength", "NodeSocketFloat", 0.75, 0.0, 5.0, "How much brighter the hot spots are"),
        ("Hot Blobs", "NodeSocketFloat", 0.0, 0.0, 5.0, "Round glowing blobs sitting on the line at the hot spots"),
        ("Blue 1", "NodeSocketColor", (0.40, 0.36, 1.0, 1.0), None, None, "The edge glow's colours: it drifts "
                                                                              "between these three round the plume"),
        ("Blue 2", "NodeSocketColor", (0.26, 0.36, 1.0, 1.0), None, None, "The edge glow's second colour"),
        ("Blue 3", "NodeSocketColor", (0.32, 0.54, 1.0, 1.0), None, None, "The edge glow's third colour; the hot "
                                                                              "spots lean to it"),
        ("Body Color", "NodeSocketColor", (0.42, 0.44, 0.85, 1.0), None, None, "The lit band under the edge"),
        ("Body Strength", "NodeSocketFloat", 1.0, 0.0, 5.0, "How bright the band under the edge is"),
        ("Haze Color", "NodeSocketColor", (0.45, 0.38, 0.75, 1.0), None, None, "The haze just above the edge"),
        ("Haze", "NodeSocketFloat", 1.0, 0.0, 5.0, "How strong the haze above the edge is"),
        ("Warm Position", "NodeSocketFloat", 0.215, 0.0, 1.0, "Where the warm band sits along the plume"),
        ("Warm Strength", "NodeSocketFloat", 0.42, 0.0, 5.0, "How bright the warm band is"),
        ("Warm 1", "NodeSocketColor", (0.98, 0.72, 0.58, 1.0), None, None, "The warm band's colours: peach..."),
        ("Warm 2", "NodeSocketColor", (0.95, 0.64, 0.60, 1.0), None, None, "...pink..."),
        ("Warm 3", "NodeSocketColor", (0.85, 0.66, 0.72, 1.0), None, None, "...and mauve"),
        ("Orange Position", "NodeSocketFloat", 0.66, 0.0, 1.0, "Where the broad orange glow sits along the plume"),
        ("Orange Width", "NodeSocketFloat", 0.10, 0.0, 1.0, "How broad the orange glow is"),
        ("Orange Strength", "NodeSocketFloat", 0.9, 0.0, 5.0, "How bright the orange glow is"),
        ("Orange", "NodeSocketColor", (0.85, 0.40, 0.10, 1.0), None, None, "The broad glow's colour"),
        ("Particles", "NodeSocketFloat", 0.3, 0.0, 3.0, "Tiny dim streaks flying along the plume"),
    ), (("Color", "NodeSocketColor"),))
    b = _Tree(g)
    gi = b.node("NodeGroupInput").outputs
    go = b.node("NodeGroupOutput")
    ring, V, seed = gi["Ring"], gi["V"], gi["Seed"]
    E, k = gi["Edge Position"], gi["Lumpiness"]

    # the edge: smooth wander, dense rounded lumps, a little grit; crisp (a hairline of antialiasing)
    wander = b.sub(_noise(b, ring, seed, 4.0, 2.0, 0.1), 0.5)
    lump = b.math("MAXIMUM", _noise(b, ring, seed, 22.0, 0.0, 0.2), b.mul(_noise(b, ring, seed, 37.0, 0.0, 0.3), 0.9))
    grit = b.sub(_noise(b, ring, seed, 90.0, 0.0, 0.4), 0.5)
    ridge_s = b.math("MULTIPLY_ADD", wander, 0.012, E)
    ridge = b.add(ridge_s, b.mul(b.sub(lump, 0.5), 0.016, k), b.mul(grit, 0.0015, k))
    d = b.sub(V, ridge)
    aa = b.smooth(d, -0.0015, 0.0015)
    # the body under it: a lit band of steady thickness with a soft, slow wave below, black below that
    wave = b.add(b.sub(ridge_s, 0.030), b.mul(b.sub(_noise(b, ring, seed, 3.0, 1.0, 0.5), 0.5), 0.010))
    band = b.smooth(V, b.sub(wave, 0.012), b.add(wave, 0.006))
    shade = b.math("MULTIPLY_ADD", b.smooth(V, wave, ridge_s), 0.22, 0.10)
    body = b.tint(gi["Body Color"], b.mul(b.sub(1.0, aa), band, shade, gi["Body Strength"]))
    # the blue glow: hard at the edge, one-sided up; bright and dim along it, with hot spots
    hot = _spots(b, ring, seed, gi["Hotspots"], 0.03, 0.6)
    base = b.math("MULTIPLY_ADD", _noise(b, ring, seed, 22.0, 3.0, 0.7), 0.65, 0.45)
    height = b.mul(gi["Glow Height"], b.math("MULTIPLY_ADD", hot, 0.55, 1.0))
    glow = b.mul(aa, b.above(V, ridge, height, 1.6), b.math("MULTIPLY_ADD", hot, gi["Hotspot Strength"], base))
    blobs = b.mul(aa, hot, b.gauss(d, 0.008, 0.018), gi["Hot Blobs"])
    hue = b.smooth(_noise(b, ring, seed, 24.0, 2.0, 0.8), 0.3, 0.7, smooth=False)
    c12 = b.mix(gi["Blue 1"], gi["Blue 2"], b.math("MINIMUM", b.mul(hue, 2.0), 1.0))
    col = b.mix(c12, gi["Blue 3"], b.math("MAXIMUM", b.sub(b.mul(hue, 2.0), 1.0), 0.0))
    col = b.mix(col, gi["Blue 3"], b.mul(b.math("MINIMUM", hot, 1.0), 0.4))
    blue = b.tint(col, b.mul(b.add(glow, blobs), gi["Glow Strength"]))
    # the haze above the edge, the warm band, the orange glow
    hz = b.mul(b.smooth(V, ridge, b.add(ridge, 0.015)), b.math("EXPONENT", b.mul(
        b.math("DIVIDE", b.math("MAXIMUM", b.sub(b.sub(V, ridge), 0.02), 0.0), 0.07), -1.0)),
        b.math("MULTIPLY_ADD", _noise(b, ring, seed, 5.0, 2.0, 0.9), 0.20, 0.16), gi["Haze"])
    haze = b.tint(gi["Haze Color"], hz)
    wl = b.add(0.20, b.mul(_spots(b, ring, seed, 11.0, 0.035, 1.1), 0.55),
               b.mul(_noise(b, ring, seed, 7.0, 3.0, 1.2), 0.35))
    wh = _noise(b, ring, seed, 4.0, 2.0, 1.3)
    w12 = b.mix(gi["Warm 1"], gi["Warm 2"], b.math("MINIMUM", b.mul(wh, 2.0), 1.0))
    wcol = b.mix(w12, gi["Warm 3"], b.math("MAXIMUM", b.sub(b.mul(wh, 2.0), 1.0), 0.0))
    warm = b.tint(wcol, b.mul(b.gauss(V, gi["Warm Position"], 0.030), wl, gi["Warm Strength"]))
    tint = b.tint((0.5, 0.45, 0.9, 1.0), b.mul(b.gauss(V, b.add(gi["Warm Position"], 0.04), 0.02), 0.10,
                                               _noise(b, ring, seed, 6.0, 2.0, 1.4), gi["Warm Strength"], 2.4))
    orange = b.tint(gi["Orange"], b.mul(b.gauss(V, gi["Orange Position"], gi["Orange Width"]),
                                        b.math("MULTIPLY_ADD", _noise(b, ring, seed, 5.0, 3.0, 1.5), 0.35, 0.45),
                                        gi["Orange Strength"]))
    # particles: sparse tiny streaks stretched along the plume
    pv = b.vec("SCALE", ring, scale=160.0 / TAU)
    pv = b.vec("ADD", b.vec("MULTIPLY", pv, (1.0, 1.0, 0.0)), b.xyz(seed, 0.0, b.mul(V, 60.0)))
    vo = b.node("ShaderNodeTexVoronoi", voronoi_dimensions="3D", feature="F1")
    b.put(vo.inputs["Vector"], pv)
    sep = b.node("ShaderNodeSeparateColor")
    b.put(sep.inputs[0], vo.outputs["Color"])
    keep = b.smooth(sep.outputs[0], 0.955, 0.965, smooth=False)
    dot = b.mul(b.sub(1.0, b.smooth(vo.outputs["Distance"], 0.03, 0.14)), keep, b.smooth(V, ridge, b.add(ridge, 0.03)),
                b.sub(1.0, b.smooth(V, 0.85, 0.95)), gi["Particles"])
    parts = b.tint((0.8, 0.75, 0.75, 1.0), dot)
    b.put(go.inputs["Color"], _on(b, gi, b.sum(body, blue, haze, warm, tint, orange, parts)))
    _arrange(g)
    return g


class _Mock:
    """The pieces texture 1 (the approved mock) is drawn from, as nodes: u round the plume (0..1, tiling), tiling 1D
    value noise, fractal sums of it, and soft bumps at random places round the plume."""

    def __init__(self, b, ring, seed):
        self.b, self.seed = b, seed
        ang = b.math("ARCTAN2", b.vec("DOT_PRODUCT", ring, (0.0, 1.0, 0.0)), b.vec("DOT_PRODUCT", ring, (1.0, 0.0, 0.0)))
        self.u = b.math("FRACT", b.math("DIVIDE", ang, TAU))

    def rand(self, i, salt):
        """A random 0..1 for the whole number i (the same everywhere for the same i, seed and salt)."""
        w = self.b.node("ShaderNodeTexWhiteNoise", noise_dimensions="1D")
        self.b.put(w.inputs["W"], self.b.math("MULTIPLY_ADD", self.seed, 1009.0, self.b.add(i, salt * 101.0 + 0.5)))
        return w.outputs["Value"]

    def vn(self, freq, salt):
        """Value noise round the plume: freq random heights, eased between (it tiles: the last eases into the first)."""
        b = self.b
        t = b.mul(self.u, float(freq))
        i = b.math("FLOOR", t)
        f = b.smooth(b.sub(t, i), 0.0, 1.0)
        r0 = self.rand(b.math("FLOORED_MODULO", i, float(freq)), salt)
        r1 = self.rand(b.math("FLOORED_MODULO", b.add(i, 1.0), float(freq)), salt)
        return b.math("MULTIPLY_ADD", b.sub(r1, r0), f, r0)

    def fbm(self, salt, base, octaves=5, gain=0.5):
        b, a, total, out = self.b, 1.0, 0.0, None
        for k in range(octaves):
            n = b.mul(self.vn(base * 2 ** k, salt + k), a)
            out = n if out is None else b.add(out, n)
            total += a
            a *= gain
        return b.mul(out, 1.0 / total)

    def spots(self, count, salt, width):
        """About count soft bumps of random height (0.3..1) round the plume, one at a random place in each of count
        equal parts of the way round."""
        b = self.b
        n = b.math("MAXIMUM", b.math("FLOOR", count), 1.0)
        i = b.math("FLOOR", b.mul(self.u, n))
        out = None
        for j in (-1.0, 0.0, 1.0):
            cell = b.math("FLOORED_MODULO", b.add(i, j), n)
            c = b.math("DIVIDE", b.add(b.add(i, j), self.rand(cell, salt)), n)
            d = b.math("ABSOLUTE", b.sub(b.math("FLOORED_MODULO", b.add(b.sub(self.u, c), 0.5), 1.0), 0.5))
            a = b.math("MULTIPLY_ADD", self.rand(cell, salt + 0.37), 0.7, 0.3)
            k = b.mul(b.gauss(d, 0.0, width), a)
            out = k if out is None else b.add(out, k)
        return out

    def random_spots(self, count, salt, width, density=3.0):
        """About count soft bumps of random height (0.3..1) at fully random places round the plume (they can bunch up
        or leave gaps): density times as many slots as bumps, each holding one at a random place with a chance of
        1 in density."""
        b = self.b
        n = b.math("MAXIMUM", b.math("FLOOR", b.mul(count, density)), 1.0)
        i = b.math("FLOOR", b.mul(self.u, n))
        out = None
        for j in (-3.0, -2.0, -1.0, 0.0, 1.0, 2.0, 3.0):
            cell = b.math("FLOORED_MODULO", b.add(i, j), n)
            keep = b.math("LESS_THAN", self.rand(cell, salt + 0.71), 1.0 / density)
            c = b.math("DIVIDE", b.add(b.add(i, j), self.rand(cell, salt)), n)
            d = b.math("ABSOLUTE", b.sub(b.math("FLOORED_MODULO", b.add(b.sub(self.u, c), 0.5), 1.0), 0.5))
            a = b.math("MULTIPLY_ADD", self.rand(cell, salt + 0.37), 0.7, 0.3)
            k = b.mul(b.gauss(d, 0.0, width), a, keep)
            out = k if out is None else b.add(out, k)
        return out


def texture1_group():
    """Texture 1, the approved flame edge (the mock), layer for layer: a crisp, rocky edge with a lit navy band under
    it, a blue glow rising off it with hot spots, a blue-violet haze, a warm blotchy band, a faint dark-blue gap and a
    broad orange band, and a few dim streaks. Same inputs as the flame edge, so the page is unchanged."""
    g, new = _fresh_group("Blenda Jet Texture 1", "ShaderNodeTree")
    if not new:
        return g
    _sockets(g, _texture_inputs() + (
        ("Edge Position", "NodeSocketFloat", 0.137, 0.0, 1.0, "Where the flame edge sits along the plume"),
        ("Lumpiness", "NodeSocketFloat", 1.0, 0.0, 4.0, "How lumpy and rocky the edge line is"),
        ("Glow Height", "NodeSocketFloat", 0.009, 0.0, 0.2, "How far the blue glow rises off the edge"),
        ("Glow Strength", "NodeSocketFloat", 1.3, 0.0, 10.0, "How bright the blue edge glow is"),
        ("Hotspots", "NodeSocketFloat", 8.0, 0.0, 40.0, "How many hot spots run round the edge"),
        ("Hotspot Strength", "NodeSocketFloat", 0.75, 0.0, 5.0, "How much brighter the hot spots are"),
        ("Hot Blobs", "NodeSocketFloat", 0.0, 0.0, 5.0, "Round glowing blobs sitting on the line at the hot spots"),
        ("Blue 1", "NodeSocketColor", (0.40, 0.36, 1.0, 1.0), None, None, "The edge glow's colours: it drifts "
                                                                              "between these three round the plume"),
        ("Blue 2", "NodeSocketColor", (0.26, 0.36, 1.0, 1.0), None, None, "The edge glow's second colour"),
        ("Blue 3", "NodeSocketColor", (0.32, 0.54, 1.0, 1.0), None, None, "The edge glow's third colour; the hot "
                                                                              "spots lean to it"),
        ("Body Color", "NodeSocketColor", (0.42, 0.44, 0.85, 1.0), None, None, "The lit band under the edge"),
        ("Body Strength", "NodeSocketFloat", 1.0, 0.0, 5.0, "How bright the band under the edge is"),
        ("Haze Color", "NodeSocketColor", (0.45, 0.38, 0.75, 1.0), None, None, "The haze just above the edge"),
        ("Haze", "NodeSocketFloat", 1.0, 0.0, 5.0, "How strong the haze above the edge is"),
        ("Warm Position", "NodeSocketFloat", 0.215, 0.0, 1.0, "Where the warm band sits along the plume"),
        ("Warm Strength", "NodeSocketFloat", 0.55, 0.0, 5.0, "How bright the warm band is"),
        ("Warm 1", "NodeSocketColor", (0.95, 0.62, 0.55, 1.0), None, None, "The warm band's colour; it drifts to "
                                                                               "Warm 2 and Warm 3 round the plume"),
        ("Warm 2", "NodeSocketColor", (0.95, 0.62, 0.55, 1.0), None, None, "The warm band's second colour"),
        ("Warm 3", "NodeSocketColor", (0.95, 0.62, 0.55, 1.0), None, None, "The warm band's third colour"),
        ("Orange Position", "NodeSocketFloat", 0.66, 0.0, 1.0, "Where the broad orange glow sits along the plume"),
        ("Orange Width", "NodeSocketFloat", 0.10, 0.0, 1.0, "How broad the orange glow is"),
        ("Orange Strength", "NodeSocketFloat", 0.9, 0.0, 5.0, "How bright the orange glow is"),
        ("Orange", "NodeSocketColor", (0.85, 0.40, 0.10, 1.0), None, None, "The broad glow's colour"),
        ("Particles", "NodeSocketFloat", 1.0, 0.0, 3.0, "Dim streaks flying along the plume"),
    ), (("Color", "NodeSocketColor"),))
    b = _Tree(g)
    gi = b.node("NodeGroupInput").outputs
    go = b.node("NodeGroupOutput")
    V, k = gi["V"], gi["Lumpiness"]
    M = _Mock(b, gi["Ring"], gi["Seed"])
    px = 1.0 / 1266.0                                   # the mock's pixel, for its antialiased edge

    # 1 the ridge: crisp, lumpy, multi-scale
    lump = b.math("MAXIMUM", M.vn(22, 13), b.mul(M.vn(37, 14), 0.9))
    ridge_s = b.math("MULTIPLY_ADD", b.sub(M.fbm(11, 4, 3), 0.5), 0.012, gi["Edge Position"])
    ridge = b.add(ridge_s, b.mul(b.sub(lump, 0.5), 0.016, k), b.mul(b.sub(M.vn(90, 15), 0.5), 0.004, k))
    d = b.sub(V, ridge)
    aa = b.smooth(d, -px * 1.2, px * 1.2)
    # 2 the body under it: a lit navy band with a smooth wavy lower edge, black below
    wave = b.add(b.sub(ridge_s, 0.030), b.mul(b.sub(M.fbm(16, 3, 2), 0.5), 0.010))
    band = b.smooth(V, b.sub(wave, 0.012), b.add(wave, 0.006))
    shade = b.math("MULTIPLY_ADD", b.smooth(V, wave, ridge_s), 0.22, 0.10)
    deep = b.mul(b.smooth(V, 0.0, 0.10), b.sub(1.0, band), 0.05)
    body = b.sum(b.tint(gi["Body Color"], b.mul(band, shade, gi["Body Strength"])), b.tint((0.3, 0.35, 0.8, 1.0), deep))
    body = b.tint(body, b.sub(1.0, aa))
    # 3 the blue glow: hard at the ridge, one-sided up; many blues, hot spots
    hot = M.random_spots(gi["Hotspots"], 21, 0.03)
    tall = M.random_spots(2.0, 23, 0.022)                 # two or three random spots stand taller
    base = b.math("MULTIPLY_ADD", M.fbm(22, 8, 4), 0.65, 0.45)
    height = b.mul(gi["Glow Height"], b.math("MULTIPLY_ADD", hot, 0.008 / 0.009, b.math("MULTIPLY_ADD", tall, 2.2, 1.0)))
    glow = b.mul(aa, b.above(V, ridge, height, 1.6),
                 b.math("MULTIPLY_ADD", b.add(hot, b.mul(tall, 0.6)), gi["Hotspot Strength"], base))
    hue = b.smooth(M.fbm(24, 5, 3), 0.3, 0.7, smooth=False)
    c12 = b.mix(gi["Blue 1"], gi["Blue 2"], b.math("MINIMUM", b.mul(hue, 2.0), 1.0))
    col = b.mix(c12, gi["Blue 3"], b.math("MAXIMUM", b.sub(b.mul(hue, 2.0), 1.0), 0.0))
    col = b.mix(col, gi["Blue 3"], b.mul(b.math("MINIMUM", hot, 1.0), 0.4))
    blue = b.tint(col, b.mul(glow, gi["Glow Strength"]))
    core = b.mul(aa, b.math("EXPONENT", b.mul(b.math("MAXIMUM", d, 0.0), -1.0 / 0.005)), hot, hot, 0.2)
    blobs = b.mul(aa, hot, b.gauss(d, 0.008, 0.018), gi["Hot Blobs"])
    blue = b.sum(blue, b.tint((0.40, 0.62, 1.0, 1.0), core), b.tint(col, blobs))
    # 4 the blue-violet haze between the line and the warm band
    hz = b.mul(b.smooth(V, ridge, b.add(ridge, 0.015)), b.math("EXPONENT", b.mul(
        b.math("MAXIMUM", b.sub(b.sub(V, ridge), 0.02), 0.0), -1.0 / 0.07)),
        b.math("MULTIPLY_ADD", M.fbm(31, 5), 0.20, 0.16), gi["Haze"])
    haze = b.tint(gi["Haze Color"], hz)
    # 5 the warm band, blotchy round the plume
    wl = b.add(0.18, b.mul(M.spots(6.0, 41, 0.06), 0.6), b.mul(M.fbm(42, 6), 0.25))
    wh = M.fbm(43, 3, 2)
    w12 = b.mix(gi["Warm 1"], gi["Warm 2"], b.math("MINIMUM", b.mul(wh, 2.0), 1.0))
    wcol = b.mix(w12, gi["Warm 3"], b.math("MAXIMUM", b.sub(b.mul(wh, 2.0), 1.0), 0.0))
    warm = b.tint(wcol, b.mul(b.gauss(V, gi["Warm Position"], 0.028), wl, gi["Warm Strength"]))
    # 6 a dark gap with a faint blue-violet glow, then the broad orange band
    gap = b.tint((0.3, 0.3, 0.8, 1.0), b.mul(b.gauss(V, b.add(gi["Warm Position"], 0.085), 0.05),
                                             b.math("MULTIPLY_ADD", M.fbm(61, 4), 0.05, 0.03)))
    orange = b.tint(gi["Orange"], b.mul(b.gauss(V, gi["Orange Position"], gi["Orange Width"]),
                                        b.math("MULTIPLY_ADD", M.fbm(51, 5), 0.35, 0.45), gi["Orange Strength"]))
    # 7 particulate: a few dim streaks stretched along the plume (about 30, between 0.17 and 0.9 along it)
    nu, nv = 180.0, 40.0
    cu = b.math("FLOOR", b.mul(M.u, nu))
    cv = b.math("FLOOR", b.mul(V, nv))
    wn = b.node("ShaderNodeTexWhiteNoise", noise_dimensions="4D")
    b.put(wn.inputs["Vector"], b.xyz(cu, cv, 0.0))
    b.put(wn.inputs["W"], b.math("MULTIPLY_ADD", gi["Seed"], 1009.0, 7.5))
    rnd = b.node("ShaderNodeSeparateColor")
    b.put(rnd.inputs[0], wn.outputs["Color"])
    keep = b.math("GREATER_THAN", wn.outputs["Value"], 1.0 - 30.0 / (nu * nv * 0.73))
    px_u = b.math("DIVIDE", b.add(cu, b.math("MULTIPLY_ADD", rnd.outputs[0], 0.4, 0.3)), nu)
    px_v = b.math("DIVIDE", b.add(cv, b.math("MULTIPLY_ADD", rnd.outputs[1], 0.3, 0.35)), nv)
    sl = b.math("MULTIPLY_ADD", rnd.outputs[2], 0.002, 0.003)               # length 0.003..0.005 along
    sw = b.math("MULTIPLY_ADD", rnd.outputs[2], 0.0005, 0.0008)             # width 0.0008..0.0013 round
    sa = b.math("MULTIPLY_ADD", rnd.outputs[1], 0.23, 0.12)                 # strength 0.12..0.35
    dx = b.math("ABSOLUTE", b.sub(b.math("FLOORED_MODULO", b.add(b.sub(M.u, px_u), 0.5), 1.0), 0.5))
    streak = b.mul(keep, sa, b.gauss(dx, 0.0, sw), b.gauss(V, px_v, sl),
                   b.smooth(V, 0.17, 0.171, smooth=False), b.sub(1.0, b.smooth(V, 0.9, 0.901, smooth=False)),
                   gi["Particles"])
    parts = b.tint((0.8, 0.75, 0.75, 1.0), streak)
    b.put(go.inputs["Color"], _on(b, gi, b.sum(body, blue, haze, warm, gap, orange, parts)))
    _arrange(g)
    return g


def band_group():
    """A soft band across the plume: soft below and above, optionally a row of small rounded peaks on its top
    edge, its brightness varying round the plume."""
    g, new = _fresh_group("Blenda Jet Band", "ShaderNodeTree")
    if not new:
        return g
    _sockets(g, _texture_inputs() + (
        ("Position", "NodeSocketFloat", 0.5, 0.0, 1.0, "Where the band sits along the plume"),
        ("Below", "NodeSocketFloat", 0.03, 0.0, 1.0, "How soft its near side is"),
        ("Above", "NodeSocketFloat", 0.03, 0.0, 1.0, "How soft its far side is"),
        ("Color", "NodeSocketColor", (0.55, 0.3, 0.27, 1.0), None, None, "The band's colour"),
        ("Second Color", "NodeSocketColor", (0.55, 0.3, 0.27, 1.0), None, None,
         "The colour it drifts to round the plume (the same as Color for none)"),
        ("Strength", "NodeSocketFloat", 0.75, 0.0, 10.0, "How bright the band is"),
        ("Peaks", "NodeSocketFloat", 0.0, 0.0, 0.2, "How tall the small rounded peaks along its top are"),
        ("Peak Count", "NodeSocketFloat", 10.0, 0.0, 60.0, "How many peaks run round it"),
        ("Variation", "NodeSocketFloat", 0.3, 0.0, 1.0, "How much its brightness varies round the plume"),
        ("Blotches", "NodeSocketFloat", 0.0, 0.0, 2.0, "Brighter blotches round it"),
    ), (("Color", "NodeSocketColor"),))
    b = _Tree(g)
    gi = b.node("NodeGroupInput").outputs
    go = b.node("NodeGroupOutput")
    ring, V, seed, v0 = gi["Ring"], gi["V"], gi["Seed"], gi["Position"]
    top = b.add(v0, b.mul(gi["Peaks"], _spots(b, ring, seed, gi["Peak Count"], 0.022, 2.1)))
    lo = b.above(b.mul(V, -1.0), b.mul(v0, -1.0), gi["Below"])
    hi = b.above(V, top, gi["Above"])
    var = gi["Variation"]
    vary = b.add(b.sub(1.0, var), b.mul(var, 2.0, _noise(b, ring, seed, 6.0, 3.0, 2.2)))
    blot = b.math("MULTIPLY_ADD", _spots(b, ring, seed, 9.0, 0.06, 2.3), gi["Blotches"], 1.0)
    hue = _noise(b, ring, seed, 4.0, 2.0, 2.4)
    col = b.mix(gi["Color"], gi["Second Color"], hue)
    b.put(go.inputs["Color"], _on(b, gi, b.tint(col, b.mul(lo, hi, vary, blot, gi["Strength"]))))
    _arrange(g)
    return g


def bright_band_group():
    """A thick bright band with a crisp, wavy near edge, a soft far side and streaky brightness round the plume."""
    g, new = _fresh_group("Blenda Jet Bright Band", "ShaderNodeTree")
    if not new:
        return g
    _sockets(g, _texture_inputs() + (
        ("Position", "NodeSocketFloat", 0.505, 0.0, 1.0, "Where the band's crisp edge sits along the plume"),
        ("Thickness", "NodeSocketFloat", 0.016, 0.0, 0.3, "How thick the bright body is"),
        ("Color", "NodeSocketColor", (0.80, 0.78, 1.0, 1.0), None, None, "The band's colour"),
        ("Strength", "NodeSocketFloat", 1.6, 0.0, 10.0, "How bright the band is"),
        ("Streaks", "NodeSocketFloat", 0.7, 0.0, 3.0, "Bright streaks round it"),
        ("Wave", "NodeSocketFloat", 0.004, 0.0, 0.1, "How much its crisp edge waves"),
    ), (("Color", "NodeSocketColor"),))
    b = _Tree(g)
    gi = b.node("NodeGroupInput").outputs
    go = b.node("NodeGroupOutput")
    ring, V, seed = gi["Ring"], gi["V"], gi["Seed"]
    e2 = b.add(gi["Position"], b.mul(gi["Wave"], b.sub(_noise(b, ring, seed, 6.0, 2.0, 3.1), 0.5)))
    d = b.sub(V, e2)
    a2 = b.smooth(d, -0.0015, 0.0015)
    streaks = b.add(0.65, b.mul(_noise(b, ring, seed, 40.0, 2.0, 3.2), 0.35),
                    b.mul(_spots(b, ring, seed, 12.0, 0.010, 3.3), gi["Streaks"]))
    body = b.mul(b.above(d, gi["Thickness"], gi["Thickness"]), b.smooth(d, 0.0, 0.004))
    tail = b.mul(b.math("EXPONENT", b.mul(b.math("DIVIDE", b.math("MAXIMUM", d, 0.0), 0.03), -1.0)), 0.12)
    k = b.mul(a2, b.add(body, tail), streaks, gi["Strength"])
    b.put(go.inputs["Color"], _on(b, gi, b.tint(gi["Color"], k)))
    _arrange(g)
    return g


def glow_group():
    """A soft glow: its colour at the rim, a hotter colour where it faces you."""
    g, new = _fresh_group("Blenda Jet Glow", "ShaderNodeTree")
    if not new:
        return g
    _sockets(g, (("Color", "NodeSocketColor", (1.0, 0.72, 0.42, 1.0), None, None, "The glow's colour"),
                 ("Center Color", "NodeSocketColor", (1.0, 0.92, 0.8, 1.0), None, None,
                  "The colour where it faces you, its hottest part")),
             (("Color", "NodeSocketColor"),))
    b = _Tree(g)
    gi = b.node("NodeGroupInput").outputs
    go = b.node("NodeGroupOutput")
    lw = b.node("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    k = b.math("POWER", b.sub(1.0, lw.outputs["Facing"]), 3.0)
    b.put(go.inputs["Color"], b.mix(gi["Color"], gi["Center Color"], k))
    _arrange(g)
    return g


# The texture's slide round the plume, in turns a frame: a constant driver on the frame, as fast as 1/5.3 of a turn a
# frame, so it reads as flicker, not turning (5.3 does not divide evenly into the frame rate).
SCROLL = 1.0 / 5.3
# How soon the outline fade eases off as the view turns to run along the plume (the power on how end-on it is: 1 eases
# from the first turn away from the side, 2 keeps the side look further round).
ALONG_EASE = 1.0

# Each element's own timing, brightness and animation (the Element node in its material).
ELEMENT_INPUTS = (
    ("On", "NodeSocketBool", True, None, None, "Show this element"),
    ("Kicks In At", "NodeSocketFloat", 0.0, 0.0, 1.0, "The throttle point where this element starts to show"),
    ("Fade", "NodeSocketFloat", 0.2, 0.0, 1.0, "How much more throttle it takes to come in fully"),
    ("From Frame", "NodeSocketFloat", -100000.0, -100000.0, 100000.0, "The frame it comes on (with Fade Frames)"),
    ("To Frame", "NodeSocketFloat", 100000.0, -100000.0, 100000.0, "The frame it goes off (with Fade Frames)"),
    ("Fade Frames", "NodeSocketFloat", 6.0, 0.0, 1000.0, "How many frames it takes to come on and go off"),
    ("Brightness", "NodeSocketFloat", 1.0, 0.0, 50.0, "How brightly it glows"),
    ("Scroll Speed", "NodeSocketFloat", SCROLL, -2.0, 2.0, "How far its texture slides round the plume each frame, "
     "in turns. About 0.19 (1/5.3) reads as flicker, not turning; lower it for a slow visible turn"),
    ("Flicker", "NodeSocketFloat", 0.15, 0.0, 1.0, "How much it flickers"),
    ("Flicker Rate", "NodeSocketFloat", 8.0, 0.0, 100.0, "How fast it flickers (flickers a second)"),
    ("Edge Fade", "NodeSocketFloat", 1.2, 0.0, 10.0, "How quickly it fades where it turns away from you"),
    ("Tail Fade", "NodeSocketFloat", 1.0, 0.0, 10.0, "How much it fades towards its far end"),
    ("Seed", "NodeSocketFloat", 0.0, 0.0, 1000.0, "A different flicker"),
)


def element_group():
    """Reads what the plume's geometry carries and gives the element's textures where to read (Ring, V: Ring slides
    round the plume Scroll Speed turns every frame), how much of it shows now (Strength: on, throttle point, frames,
    flicker, tail), how sharply it fades at its outline (Edge Fade) and how brightly it glows (Brightness)."""
    g, new = _fresh_group("Blenda Jet Element", "ShaderNodeTree")
    if not new:
        return g
    _sockets(g, ELEMENT_INPUTS, (("Ring", "NodeSocketVector"), ("V", "NodeSocketFloat"), ("Strength", "NodeSocketFloat"),
                                 ("Edge Fade", "NodeSocketFloat"), ("Brightness", "NodeSocketFloat")))
    b = _Tree(g)
    gi = b.node("NodeGroupInput").outputs
    go = b.node("NodeGroupOutput")
    thr, fr, t = _packed(b, "jf_clock")
    rx, ry, v = _packed(b, "jf_ring")
    mask_in, glow, _amount = _packed(b, "jf_look")
    rot = b.node("ShaderNodeVectorRotate", rotation_type="Z_AXIS")
    b.put(rot.inputs["Vector"], b.vec("NORMALIZE", b.xyz(rx, ry, 0.0)))
    b.put(rot.inputs["Angle"], b.mul(fr, gi["Scroll Speed"], TAU))      # constant, every frame, never eased
    b.put(go.inputs["Ring"], rot.outputs[0])
    b.put(go.inputs["V"], v)
    kin = b.smooth(thr, gi["Kicks In At"], b.add(gi["Kicks In At"], b.math("MAXIMUM", gi["Fade"], 0.001)))
    ff = b.math("MAXIMUM", gi["Fade Frames"], 0.001)
    on_f = b.math("DIVIDE", b.sub(fr, gi["From Frame"]), ff, clamp=True)
    off_f = b.math("DIVIDE", b.sub(gi["To Frame"], fr), ff, clamp=True)
    n = b.node("ShaderNodeTexNoise", noise_dimensions="1D")
    b.put(n.inputs["W"], b.math("MULTIPLY_ADD", t, gi["Flicker Rate"], b.mul(gi["Seed"], 7.1)))
    n.inputs["Scale"].default_value = 1.0
    n.inputs["Detail"].default_value = 2.0
    flick = b.math("MAXIMUM", b.add(1.0, b.mul(b.sub(n.outputs["Fac"], 0.5), 2.0, gi["Flicker"])), 0.0)
    tail = b.math("POWER", b.math("SUBTRACT", 1.0, v, clamp=True), gi["Tail Fade"])
    mask = b.math("POWER", mask_in, 2.0)
    s = b.mul(b.math("MULTIPLY", gi["On"], 1.0), kin, on_f, off_f, flick, tail, mask, glow)
    b.put(go.inputs["Strength"], s)
    b.put(go.inputs["Edge Fade"], gi["Edge Fade"])
    b.put(go.inputs["Brightness"], gi["Brightness"])
    _arrange(g)
    return g


# The texture layout of each kind: (node name, group, its input values). Positions follow the plume from the nozzle.
STACK = (
    ("Flame Edge", flame_edge_group, {"Edge Position": 0.075, "Lumpiness": 1.35, "Glow Height": 0.009,
                                      "Hot Blobs": 1.8, "Hotspots": 9.0, "Hotspot Strength": 0.4,
                                      "Blue 1": (0.55, 0.50, 1.0, 1), "Blue 2": (0.50, 0.50, 1.0, 1),
                                      "Blue 3": (0.62, 0.60, 1.0, 1), "Body Color": (0.45, 0.44, 0.80, 1),
                                      "Body Strength": 1.3, "Haze": 0.0, "Warm Strength": 0.0,
                                      "Orange Strength": 0.0, "Seed": 3.0}),
    ("Salmon Cloud", band_group, {"Position": 0.12, "Below": 0.035, "Above": 0.075, "Color": (0.88, 0.55, 0.48, 1),
                                  "Second Color": (0.88, 0.55, 0.48, 1), "Strength": 0.36, "Variation": 0.3,
                                  "Blotches": 1.0, "Seed": 4.0}),
    ("Bright Band", bright_band_group, {"Position": 0.505, "Seed": 5.0}),
    ("Lavender Band", band_group, {"Position": 0.64, "Below": 0.022, "Above": 0.025, "Color": (0.60, 0.46, 0.82, 1),
                                   "Second Color": (0.72, 0.48, 0.76, 1), "Strength": 0.85, "Peaks": 0.012,
                                   "Peak Count": 18.0, "Variation": 0.35, "Seed": 6.0}),
    ("Red Band", band_group, {"Position": 0.785, "Below": 0.03, "Above": 0.03, "Color": (0.55, 0.24, 0.24, 1),
                              "Second Color": (0.55, 0.24, 0.24, 1), "Strength": 0.7, "Peaks": 0.010,
                              "Peak Count": 10.0, "Variation": 0.3, "Seed": 7.0}),
    ("Brick Band", band_group, {"Position": 0.915, "Below": 0.035, "Above": 0.035, "Color": (0.55, 0.30, 0.27, 1),
                                "Second Color": (0.55, 0.30, 0.27, 1), "Strength": 0.75, "Variation": 0.25,
                                "Seed": 8.0}),
)
LAYOUT = {
    "stack": STACK,
    "edge": (("Flame Edge", texture1_group, {"Seed": 1.0}),),
    "glow": (("Glow", glow_group, {}),),
}
# Where each element reads the one shared texture, where it differs from the texture's own layout (as the method
# slides each piece's UVs onto its own bands of the same picture): the outer plume only on the lavender band, the band
# stretched from the nozzle to the tail so the sleeve fades smoothly along it, its colour barely varying.
WINDOWS = {
    "outer": {"Flame Edge": {"On": False}, "Salmon Cloud": {"On": False}, "Bright Band": {"On": False},
              "Red Band": {"On": False}, "Brick Band": {"On": False},
              "Lavender Band": {"Position": 0.0, "Below": 0.001, "Above": 0.55, "Strength": 0.5, "Peaks": 0.0,
                                "Variation": 0.08, "Color": (0.50, 0.48, 1.0, 1),
                                "Second Color": (0.58, 0.50, 0.95, 1)}},
}
# Each element's Element node values, where they differ from the defaults.
ELEMENT_VALUES = {
    "core": {"Kicks In At": 0.0, "Fade": 0.15, "Brightness": 3.0, "Edge Fade": 1.0, "Tail Fade": 0.35,
             "Scroll Speed": SCROLL, "Seed": 1.0},
    "outer": {"Kicks In At": 0.25, "Fade": 0.5, "Brightness": 0.3, "Edge Fade": 1.5, "Tail Fade": 0.8,
              "Scroll Speed": SCROLL, "Seed": 2.0},
    "diamond": {"Kicks In At": 0.3, "Fade": 0.55, "Brightness": 2.0, "Edge Fade": 3.0, "Tail Fade": 0.0,
                "Scroll Speed": 0.0, "Flicker": 0.25, "Seed": 3.0},
    "rear": {"Kicks In At": 0.3, "Fade": 0.55, "Brightness": 0.05, "Edge Fade": 2.0, "Tail Fade": 0.0,
             "Scroll Speed": 0.0, "Seed": 4.0},
    "nozzle": {"Kicks In At": 0.0, "Fade": 0.1, "Brightness": 0.05, "Edge Fade": 7.0, "Tail Fade": 0.0,
               "Scroll Speed": 0.0, "Flicker": 0.1, "Seed": 5.0},
}


# How white-hot a colour must be (its lowest channel, linear) to keep its white under the engine's Tint: none below the
# first value, all of it above the second.
WHITE_HOT = (0.1, 0.3)


def tone(b, col):
    """The textures are drawn as on screen (their colours are screen colours, as picked): compress each pixel on its
    brightest channel so it keeps its hue and never clips to white, then turn it into linear light for rendering."""
    sep = b.node("ShaderNodeSeparateColor")
    b.put(sep.inputs[0], col)
    L = b.add(b.math("MAXIMUM", b.math("MAXIMUM", sep.outputs[0], sep.outputs[1]), sep.outputs[2]), 1e-6)
    k = b.math("DIVIDE", b.sub(1.0, b.math("EXPONENT", b.mul(L, -2.2))), L)
    gm = b.node("ShaderNodeGamma")
    b.put(gm.inputs["Color"], b.tint(col, k))
    gm.inputs["Gamma"].default_value = 2.2
    return gm.outputs[0]


def make_material(name, key, texture, values=None):
    """An element's own material, built as the afterburner method builds its one shared shader: the texture, faded to
    black at the outline (Layer Weight Facing, blend 0.7, inverted, as the factor of a Mix from black), goes into a
    Principled BSDF's Base Color, Alpha and Emission Color, emission strength 5. Black is see-through, so brightness is
    opacity. The Element node adds this element's own controls: what shows when (Strength, into the texture), how
    sharply it fades at its outline (a power on the inverted facing) and how brightly it glows (times the 5)."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.diffuse_color = (1.0, 0.6, 0.3, 0.25)           # Solid view: a see-through orange, not a solid shape
    for k, v in (("surface_render_method", "BLENDED"), ("use_transparency_overlap", True),
                 ("blend_method", "BLEND"), ("use_backface_culling", False)):
        if hasattr(m, k):
            try:
                setattr(m, k, v)
            except (TypeError, ValueError):
                pass
    t = m.node_tree
    t.nodes.clear()
    b = _Tree(t)
    el = b.node("ShaderNodeGroup", node_tree=element_group(), name="Element", label="Element")
    for k, v in {**ELEMENT_VALUES.get(key, {}), **((values or {}).get("Element") or {})}.items():
        el.inputs[k].default_value = v                # the element's defaults, then the preset's own
    cols = []
    for node_name, maker, defaults in LAYOUT[texture]:
        n = b.node("ShaderNodeGroup", node_tree=maker(), name=node_name, label=node_name)
        for k, v in defaults.items():
            n.inputs[k].default_value = v
        for src in (WINDOWS.get(key, {}), values or {}):
            for k, v in (src.get(node_name) or {}).items():
                n.inputs[k].default_value = v
        if "Ring" in n.inputs:
            b.put(n.inputs["Ring"], el.outputs["Ring"])
            b.put(n.inputs["V"], el.outputs["V"])
        cols.append(n.outputs["Color"])
    tex = b.tint(tone(b, b.sum(*cols) if len(cols) > 1 else cols[0]), el.outputs["Strength"])
    if key == "core":                                 # (the outer sleeve stays smooth)
        # the plumes thin out in soft strands, not evenly: see-through streaks round the plume that grow from
        # nothing at the nozzle to most of the way at the tail, as a glowing volume breaks up
        st = b.node("ShaderNodeTexNoise")
        b.put(st.inputs["Vector"], b.vec("ADD", el.outputs["Ring"], b.xyz(0.0, 0.0, b.mul(el.outputs["V"], 0.5))))  # long, smooth
        st.inputs["Scale"].default_value = 2.2
        st.inputs["Detail"].default_value = 0.3
        st.inputs["Roughness"].default_value = 0.4
        st.inputs["Distortion"].default_value = 0.15
        strand = b.smooth(st.outputs["Fac"], 0.35, 0.65)
        reach = b.mul(b.math("POWER", el.outputs["V"], 1.3), 0.85)
        tex = b.tint(tex, b.math("MULTIPLY_ADD", b.sub(strand, 1.0), reach, 1.0))
        # and it is not one solid fill: soft lighter and darker streaks all the way along, smooth and drawn out along
        # the flow (as if blurred along it), the bright ones hot
        mo = b.node("ShaderNodeTexNoise")
        b.put(mo.inputs["Vector"], b.vec("ADD", el.outputs["Ring"], b.xyz(0.0, 0.0, b.mul(el.outputs["V"], 0.9))))
        mo.inputs["Scale"].default_value = 2.5
        mo.inputs["Detail"].default_value = 0.8
        mo.inputs["Roughness"].default_value = 0.5
        mottle = b.smooth(mo.outputs["Fac"], 0.28, 0.72)
        V = el.outputs["V"]
        floor = b.lerp(0.55, 0.1, b.math("MINIMUM", b.mul(V, 1.4), 1.0))     # mostly filled near the nozzle, gaps further out
        hot = b.mul(b.gauss(V, 0.2, 0.12), mottle, 0.8)                      # hot streaks a little way out
        fine = b.node("ShaderNodeTexNoise")                                   # and finer streaks in them, faint
        b.put(fine.inputs["Vector"], b.vec("ADD", el.outputs["Ring"], b.xyz(0.0, 0.0, b.mul(V, 2.5))))
        fine.inputs["Scale"].default_value = 7.0
        fine.inputs["Detail"].default_value = 1.0
        grain = b.math("MULTIPLY_ADD", b.sub(fine.outputs["Fac"], 0.5), 0.3, 1.0)
        level = b.add(floor, b.mul(b.sub(1.5, floor), b.math("POWER", mottle, 1.3)))
        tex = b.tint(tex, b.mul(b.add(level, hot), grain))
    # the engine's Tint, laid over every element alike: a Color blend keeps the texture's light and dark, swaps its hue
    # (but not the white-hot parts: where all three channels are high, the diamonds' and nozzle's hearts, it turns
    # white, as metal and gas that hot glow white whatever the flame's colour)
    sep = b.node("ShaderNodeSeparateColor")
    b.put(sep.inputs[0], tex)
    low = b.math("MINIMUM", b.math("MINIMUM", sep.outputs[0], sep.outputs[1]), sep.outputs[2])
    white = b.smooth(low, WHITE_HOT[0], WHITE_HOT[1])
    tn = b.node("ShaderNodeMix", name="Tint", data_type="RGBA", blend_type="COLOR")
    b.put(tn.inputs[0], _packed(b, "jf_look")[2])
    b.put(tn.inputs[6], tex)
    b.put(tn.inputs[7], b.mix(_attr(b, "jf_tint", "Color"), (1.0, 1.0, 1.0, 1.0), white))
    tex = tn.outputs[2]
    lw = b.node("ShaderNodeLayerWeight", name="Layer Weight")
    lw.inputs["Blend"].default_value = 0.7
    inv = b.node("ShaderNodeInvert", name="Invert Color")
    inv.inputs["Fac"].default_value = 1.0
    b.put(inv.inputs["Color"], lw.outputs["Facing"])
    # seen along the plume (from behind the nozzle or from its tail), every wall of the long thin shells is edge-on, so
    # the outline fade alone would leave nothing but the round diamonds: the more the view runs along the plume (its
    # local -Z), the less the outline fades, a glow seen down its length filling in as hot gas does. From the side the
    # fade is as before.
    ax = b.node("ShaderNodeVectorTransform", vector_type="VECTOR", convert_from="OBJECT", convert_to="WORLD")
    ax.inputs["Vector"].default_value = (0.0, 0.0, 1.0)
    along = b.math("ABSOLUTE", b.vec("DOT_PRODUCT", b.vec("NORMALIZE", ax.outputs["Vector"]),
                                     b.node("ShaderNodeNewGeometry").outputs["Incoming"]))
    fade = b.mul(el.outputs["Edge Fade"], b.sub(1.0, b.math("POWER", along, ALONG_EASE)))
    fac = b.math("POWER", inv.outputs["Color"], fade)
    mx = b.node("ShaderNodeMix", name="Mix", data_type="RGBA", blend_type="MIX", clamp_result=True, clamp_factor=True)
    b.put(mx.inputs[0], fac)                              # (the colour sockets: Factor, A and B, and Result)
    mx.inputs[6].default_value = (0.0, 0.0, 0.0, 1.0)
    b.put(mx.inputs[7], tex)
    res = mx.outputs[2]
    bs = b.node("ShaderNodeBsdfPrincipled", name="Principled BSDF")
    bs.inputs["Metallic"].default_value = 0.0
    bs.inputs["Roughness"].default_value = 1.0
    bs.inputs["IOR"].default_value = 1.5
    for name in ("Base Color", "Alpha", "Emission Color"):
        b.put(bs.inputs[name], res)
    b.put(bs.inputs["Emission Strength"], b.mul(el.outputs["Brightness"], 5.0))
    out = b.node("ShaderNodeOutputMaterial")
    b.put(out.inputs["Surface"], bs.outputs["BSDF"])
    _arrange(t)
    m["b4d_jet_element"] = key
    return m


# --- the object --------------------------------------------------------------------------------------------------------
def modifier(ob):
    return next((m for m in ob.modifiers if m.type == "NODES" and m.node_group is not None
                 and m.node_group.name.startswith(GROUP)), None)


def slot(mod, name):
    from .primitives import input_slot
    return input_slot(mod, name)


def get(ob, name):
    owner, attr = slot(modifier(ob), name)
    return getattr(owner, attr) if attr == "value" else owner[attr[2:-2]]


def set_value(ob, name, value):
    mod = modifier(ob)
    owner, attr = slot(mod, name)
    if attr == "value":
        owner.value = value
    else:
        mod[attr[2:-2]] = value
    ob.update_tag()


def element_material(ob, key):
    name = next(e[2] for e in ELEMENTS if e[0] == key)
    try:
        return get(ob, name)
    except (KeyError, AttributeError):
        return None


def light_of(ob):
    return next((c for c in ob.children if c.get("b4d_jf_light")), None)


# The light's settings: custom properties on the light object, read by its energy's driver.
LIGHT_PROPS = (
    ("b4d_jf_on", "On", True, False, True, "Show the light"),
    ("b4d_jf_power", "Brightness", 40.0, 0.0, 100000.0, "How bright the light is at full throttle (watts)"),
    ("b4d_jf_kick", "Kicks In At", 0.05, 0.0, 1.0, "The throttle point where the light starts to come on"),
    ("b4d_jf_fade", "Fade", 0.6, 0.0, 1.0, "How much more throttle it takes to come on fully"),
    ("b4d_jf_start", "From Frame", -100000.0, -100000.0, 100000.0, "The frame it comes on (with Fade Frames)"),
    ("b4d_jf_end", "To Frame", 100000.0, -100000.0, 100000.0, "The frame it goes off (with Fade Frames)"),
    ("b4d_jf_ff", "Fade Frames", 6.0, 0.0, 1000.0, "How many frames it takes to come on and go off"),
    ("b4d_jf_flicker", "Flicker", 0.15, 0.0, 1.0, "How much it flickers"),
    ("b4d_jf_rate", "Flicker Rate", 1.0, 0.0, 10.0, "How fast it flickers"),
)


def _light(context, ob, color):
    data = bpy.data.lights.new(ob.name + " Light", "POINT")
    data.color = color
    data.shadow_soft_size = 0.3
    lo = bpy.data.objects.new(ob.name + " Light", data)
    (context.collection or context.scene.collection).objects.link(lo)
    lo.parent = ob
    lo.location = (0.0, 0.0, -0.6 * get(ob, "Width"))
    lo["b4d_jf_light"] = True
    for key, _label, default, lo_, hi, tip in LIGHT_PROPS:
        lo[key] = default
        ui = lo.id_properties_ui(key)
        if isinstance(default, bool):
            ui.update(description=tip)                    # a checkbox
        elif isinstance(default, int):
            ui.update(min=lo_, max=hi, description=tip)
        else:
            ui.update(min=lo_, max=hi, soft_min=lo_, soft_max=hi, description=tip)
    # energy = on x brightness x the throttle point x its frames x flicker: a plain expression, no Python needed
    fc = data.driver_add("energy")
    d = fc.driver
    d.type = "SCRIPTED"
    owner, attr = slot(modifier(ob), "Throttle")
    path = owner.path_from_id(attr) if attr == "value" else 'modifiers["%s"]%s' % (modifier(ob).name, attr)
    for vname, target, p in (("thr", ob, path),) + tuple((k[7:], lo, f'["{k}"]') for k, *_ in LIGHT_PROPS):
        v = d.variables.new()
        v.name = vname
        v.targets[0].id = target
        v.targets[0].data_path = p
    d.expression = ("on * power * smoothstep(kick, kick + max(fade, 0.001), thr)"
                    " * clamp((frame - start) / max(ff, 0.001), 0, 1)"
                    " * clamp((end - frame) / max(ff, 0.001), 0, 1)"
                    " * (1 + flicker * sin(frame * rate * 1.7) * sin(frame * rate * 0.63 + 1.3))")
    return lo


def make(context, pid="jet_afterburner", location=None):
    """A jet fire object at location (else the 3D cursor) set to preset pid, with its materials and light."""
    p = PRESETS[pid]
    if p.get("engine"):
        from . import jet_engine
        return jet_engine.make(context, location)
    me = bpy.data.meshes.new(p["name"])
    ob = bpy.data.objects.new(p["name"], me)
    (context.collection or context.scene.collection).objects.link(ob)
    ob["b4d_type"] = KIND
    ob["b4d_jet_fire"] = pid
    mod = ob.modifiers.new(GROUP, "NODES")
    mod.node_group = group()
    for key, label, mat_input, texture, _sizes in ELEMENTS:
        m = make_material(f"{ob.name} {label}", key, texture, p["materials"].get(key))
        set_value(ob, mat_input, m)
        me.materials.append(m)                        # (listed on the object too, so the Material Manager shows them)
    for k, v in p["values"].items():
        set_value(ob, k, v)
    ob.rotation_euler = p["rotation"]
    if hasattr(ob, "visible_shadow"):
        ob.visible_shadow = False                     # a glow casts no shadow
    where = Vector(location) if location is not None else context.scene.cursor.location.copy()
    lift = p["values"]["Length"] if p["lift"] == "length" else p["lift"] * p["values"]["Width"]
    ob.location = where + Vector((0.0, 0.0, lift))
    _light(context, ob, p["light"])
    cy = getattr(context.scene, "cycles", None)
    if cy is not None and cy.transparent_max_bounces < 32:
        cy.transparent_max_bounces = 32               # the nested shapes need more than the default 8 to see through
    return ob


def place(context, a, location=None, target=None):
    """The Asset Browser's drop: into space it lands on the floor there; onto an object it goes on it where it was
    dropped and moves with it."""
    ob = make(context, a["id"], location=location)
    if PRESETS[a["id"]].get("engine"):
        target = None                                 # the engine stands on its own, on the floor
    if target is not None and target != ob and target.type in ("MESH", "CURVE", "SURFACE", "META", "FONT", "EMPTY"):
        if location is not None:
            ob.location = Vector(location)            # on the model: the nozzle where it was dropped
        context.view_layer.update()
        mw = ob.matrix_world.copy()
        ob.parent = target
        ob.matrix_world = mw
    vl = context.view_layer
    for o in vl.objects:
        o.select_set(False)
    sel = ob
    if PRESETS[a["id"]].get("engine"):                # the engine: its Nozzle Control, ready to move with the gizmo
        from . import jet_engine
        sel = jet_engine.control_of(ob) or ob
    sel.select_set(True)
    vl.objects.active = sel
    return ob


# --- the Attribute Manager page ---------------------------------------------------------------------------------------
MASTER = ("Throttle", None, "Shape", "Length", "Width", "Brightness", "Tint", "Tint Amount", "Pulse Speed",
          "Pulse Amount")
MAIN_ROWS = ("Brightness",)                           # then the size rows, then:
TIMING_ROWS = ("Kicks In At", "Fade")
ANIM_ROWS = ("Scroll Speed", "Flicker", "Flicker Rate")
MORE_ROWS = ("From Frame", "To Frame", "Fade Frames", "Edge Fade", "Tail Fade", "Seed")
SKIP = {"Ring", "V"}


def _panel(layout, idname, closed=True):
    """A collapsible group (Blender's layout panels); (header, body), body None while folded."""
    try:
        return layout.panel(idname, default_closed=closed)
    except (AttributeError, TypeError):
        box = layout.box()
        return box, box


def _sock(col, node, name, text=None):
    s = node.inputs.get(name)
    if s is not None and not s.is_linked:
        col.prop(s, "default_value", text=text or name)


def _texture_rows(col, node):
    for s in node.inputs:
        if s.name in SKIP or s.is_linked or s.name == "On":
            continue
        col.prop(s, "default_value", text=s.name)


def page(col, ob):
    mod = modifier(ob)
    if mod is None:
        col.label(text="This jet fire's node modifier was taken off", icon="ERROR")
        return
    c = col.column()
    for name in MASTER:
        if name is None:
            c.separator()
            continue
        try:
            owner, attr = slot(mod, name)
        except KeyError:
            continue
        c.prop(owner, attr, text=name)
    c.separator()
    for key, label, mat_input, texture, sizes in ELEMENTS:
        m = element_material(ob, key)
        el = m.node_tree.nodes.get("Element") if m is not None and m.node_tree else None
        head, body = _panel(c, f"b4d_jf_{key}", closed=key != "core")
        if el is None:
            head.label(text=f"{label}: its material was taken off", icon="ERROR")
            continue
        head.prop(el.inputs["On"], "default_value", text=label)
        if body is None:
            continue
        b = body.column()
        b.active = el.inputs["On"].default_value
        for node_name, swatches in TEXTURES[texture]:
            n = m.node_tree.nodes.get(node_name)
            if n is not None:
                for s in swatches:
                    _sock(b, n, s, s if len(TEXTURES[texture]) == 1 else node_name if len(swatches) == 1 else f"{node_name} {s}")
        for name in MAIN_ROWS:
            _sock(b, el, name)
        for name, text in sizes:
            try:
                owner, attr = slot(mod, name)
                b.prop(owner, attr, text=text)
            except KeyError:
                pass
        for name in TIMING_ROWS + ANIM_ROWS:
            _sock(b, el, name)
        h2, more = _panel(b, f"b4d_jf_{key}_more")
        h2.label(text="Timing and Edges")
        if more is not None:
            for name in MORE_ROWS:
                _sock(more, el, name)
        h3, tex = _panel(b, f"b4d_jf_{key}_tex")
        h3.label(text="Texture")
        if tex is not None:
            for node_name, _sw in TEXTURES[texture]:
                n = m.node_tree.nodes.get(node_name)
                if n is None:
                    continue
                if "On" in n.inputs:
                    tex.prop(n.inputs["On"], "default_value", text=node_name)
                else:
                    tex.label(text=node_name)
                t = tex.column()
                t.active = n.inputs["On"].default_value if "On" in n.inputs else True
                _texture_rows(t, n)
                tex.separator()
    lo = light_of(ob)
    head, body = _panel(c, "b4d_jf_light")
    if lo is None:
        head.label(text="Light: it was deleted", icon="ERROR")
    else:
        head.prop(lo, '["b4d_jf_on"]', text="Light")
        if body is not None:
            b = body.column()
            b.prop(lo.data, "color", text="Color")
            for key, label, *_ in LIGHT_PROPS[1:]:
                if key in ("b4d_jf_start", "b4d_jf_end", "b4d_jf_ff"):
                    continue
                b.prop(lo, f'["{key}"]', text=label)
                if key == "b4d_jf_power":
                    b.prop(lo.data, "shadow_soft_size", text="Size")
            h2, more = _panel(b, "b4d_jf_light_more")
            h2.label(text="Timing")
            if more is not None:
                for key, label, *_ in LIGHT_PROPS:
                    if key in ("b4d_jf_start", "b4d_jf_end", "b4d_jf_ff"):
                        more.prop(lo, f'["{key}"]', text=label)
    c.separator()
    r = c.row()
    r.enabled = False
    r.label(text="Keyframe Throttle to light it up or shut it down", icon="INFO")


def register():
    from . import kinds
    kinds.add(KIND, LABEL, ICON, tabs=[("JET", "Jet Fire")], pages={"JET": page}, titles={"JET": LABEL},
              describe="A glowing jet or rocket flame: one throttle, and each element's timing, colours and flicker")
    from . import jet_engine
    jet_engine.register()


def unregister():
    from . import kinds, jet_engine
    kinds.KINDS.pop(KIND, None)
    jet_engine.unregister()
