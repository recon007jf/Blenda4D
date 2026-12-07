# SPDX-License-Identifier: GPL-3.0-or-later
"""Fractals: endless 3D fractals from the Asset Browser's Presets tab (Presets > Fractals).

A fractal is a plain cube with one material. The material sends a ray from the camera into the cube and steps it
forward (ray marching) until it meets the fractal's surface, all in shader nodes: a Repeat zone marches the ray, and
inside each step a small node group (the distance estimate) folds and scales the point over and over in a second
Repeat zone to tell how far away the surface is. Each step is as long as that distance, so the march is quick in open
space and fine close up: fly the camera in, even inside the cube, and the detail keeps coming.

It renders the same in EEVEE and Cycles, and in plain Blender with Blenda off: everything is node values in the
material, with no Python while it plays. Scale the cube to make the fractal bigger; key any of its controls to
animate it."""
import os

import bpy

from . import kinds

KIND = "fractal"
LABEL = "Fractal"
ICON = "MESH_ICOSPHERE"
FOLDER = "Presets/Fractals"
LIBRARY = "@presets"
TYPE = "presets"
PREVIEWS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "presets")
NODE = "Fractal"                                      # the group node in the material that holds every control

# --- the fractal types ---------------------------------------------------------------------------------------------
# Each type: its distance estimate, and its own shape controls (socket name, default, min, max, tooltip). "Twist"
# turns the space a little on every fold.
TYPES = {
    "MANDELBOX": {
        "label": "Mandelbox", "de": "box",
        "shape": [("Scale", -1.8, -4.0, 4.0, "How much each fold grows the space; below zero gives soft caves, above "
                                             "zero hard towers"),
                  ("Fold", 1.0, 0.1, 2.0, "Where the box fold turns the space back on itself"),
                  ("Inner Radius", 0.5, 0.01, 2.0, "Points closer than this are pushed out the most"),
                  ("Outer Radius", 1.0, 0.1, 3.0, "Points closer than this are pushed out (a sphere fold)"),
                  ("Twist", 0.0, -1.0, 1.0, "Turns the space a little on every fold")],
        "zoom": 2.2, "iterations": 10, "morph": "Scale",
    },
    "MANDELBULB": {
        "label": "Mandelbulb", "de": "bulb",
        "shape": [("Power", 8.0, 2.0, 16.0, "How many lobes the bulb grows: 8 is the classic shape")],
        "zoom": 1.3, "iterations": 8, "morph": "Power",
    },
    "SPONGE": {
        "label": "Sponge Cube", "de": "sponge",
        "shape": [("Scale", 3.0, 1.5, 4.0, "How much smaller each level of holes is; 3 is the classic sponge"),
                  ("Offset", (1.0, 1.0, 1.0), 0.0, 2.0, "Where each smaller cube sits; change it for other shapes"),
                  ("Twist", 0.0, -1.0, 1.0, "Turns the space a little on every fold")],
        "zoom": 1.15, "iterations": 7, "morph": "Twist",
    },
    "SIERPINSKI": {
        "label": "Sierpinski", "de": "tetra",
        "shape": [("Scale", 2.0, 1.5, 3.0, "How much smaller each level of pyramids is"),
                  ("Offset", (1.0, 1.0, 1.0), 0.0, 2.0, "Where each smaller pyramid sits"),
                  ("Twist", 0.0, -1.0, 1.0, "Turns the space a little on every fold")],
        "zoom": 1.15, "iterations": 12, "morph": "Twist",
    },
    "JULIA": {
        "label": "Julia", "de": "julia",
        "shape": [("Power", 8.0, 2.0, 16.0, "How many lobes it grows"),
                  ("Seed", (0.45, -0.35, 0.2), -1.5, 1.5, "The fixed point every step adds back; small changes give "
                                                          "very different shapes")],
        "zoom": 1.3, "iterations": 8, "morph": "Seed",
    },
}

# Controls every type has: (socket, default, min, max, tooltip)
COMMON = [
    ("Iterations", 10, 1, 30, "How many times the fractal folds: more gives finer detail and takes longer"),
    ("Zoom", 3.0, 0.1, 50.0, "How much of the fractal the cube holds; scale the cube to make it bigger in the scene"),
    ("Center", (0.0, 0.0, 0.0), -10.0, 10.0, "Which part of the fractal sits at the cube's middle"),
    ("Steps", 96, 8, 110, "How many steps each ray may take; raise it if far parts look cut off (Cycles takes "
                          "110 at most)"),
    ("Detail", 1.0, 0.05, 10.0, "How fine the surface is; above 1 shows more, slower"),
    ("Color A", (1.0, 0.42, 0.08, 1.0), None, None, "The first colour of the bands"),
    ("Color B", (0.1, 0.45, 1.0, 1.0), None, None, "The second colour of the bands"),
    ("Bands", 1.0, 0.0, 10.0, "How often the colours change over the surface"),
    ("Brightness", 1.0, 0.0, 20.0, "How bright the surface is"),
    ("Shadows", 1.0, 0.0, 3.0, "How dark the folds and crevices get"),
    ("Glow Color", (0.3, 0.6, 1.0, 1.0), None, None, "The colour of the glow around the edges"),
    ("Glow", 0.5, 0.0, 20.0, "The glow around the edges, where rays pass close to the surface"),
    ("Fog Color", (0.0, 0.0, 0.0, 1.0), None, None, "The colour far parts fade into"),
    ("Fog", 0.0, 0.0, 10.0, "How quickly far parts fade into the fog colour"),
    ("Morph", 0.0, 0.0, 2.0, "How much the shape sways back and forth as the timeline plays (0: still)"),
    ("Morph Speed", 0.1, 0.0, 5.0, "How many times a second the shape sways back and forth"),
    ("Spin", 0.0, -90.0, 90.0, "Turns the fractal slowly inside its cube as the timeline plays, in degrees a second"),
]
TIME = "Time"   # a hidden input keyed to count seconds (two keys, carried on straight): the animation's clock

# --- the presets --------------------------------------------------------------------------------------------------
PRESETS = {
    "fractal_cathedral": {
        "name": "Mandelbox Cathedral",
        "description": "Carved halls and pillars that go on forever, in warm stone with a blue glow. Fly the camera "
                       "in to explore it",
        "tags": ("fractal", "mandelbox", "cave", "cathedral", "infinite", "ray marching", "abstract"),
        "type": "MANDELBOX",
        "values": {"Scale": -2.2, "Zoom": 2.2, "Color A": (1.0, 0.45, 0.12, 1.0), "Color B": (0.95, 0.85, 0.7, 1.0),
                   "Bands": 0.6, "Glow": 0.6, "Glow Color": (0.25, 0.55, 1.0, 1.0)},
    },
    "fractal_city": {
        "name": "Mandelbox City",
        "description": "A dense block of towers and bridges, like a city that keeps folding into itself",
        "tags": ("fractal", "mandelbox", "city", "towers", "sci-fi", "infinite"),
        "type": "MANDELBOX",
        "values": {"Scale": 2.2, "Zoom": 5.4, "Iterations": 12, "Color A": (0.75, 0.8, 0.9, 1.0),
                   "Color B": (0.1, 0.15, 0.3, 1.0), "Bands": 2.0, "Glow": 1.2, "Glow Color": (1.0, 0.45, 0.1, 1.0)},
    },
    "fractal_bulb": {
        "name": "Mandelbulb",
        "description": "The classic 3D fractal bulb, golden and lobed, with endless frills when you fly in close",
        "tags": ("fractal", "mandelbulb", "bulb", "organic", "gold", "infinite"),
        "type": "MANDELBULB",
        "values": {"Power": 8.0, "Color A": (1.0, 0.7, 0.2, 1.0), "Color B": (0.6, 0.12, 0.05, 1.0), "Bands": 1.5,
                   "Glow": 0.8, "Glow Color": (1.0, 0.5, 0.15, 1.0), "Brightness": 1.3},
    },
    "fractal_sponge": {
        "name": "Sponge Cube",
        "description": "A cube full of square holes, with smaller holes in every wall, in cool steel and cyan",
        "tags": ("fractal", "sponge", "menger", "cube", "geometric", "infinite"),
        "type": "SPONGE",
        "values": {"Color A": (0.7, 0.75, 0.8, 1.0), "Color B": (0.2, 0.25, 0.35, 1.0), "Bands": 0.5,
                   "Glow": 1.0, "Glow Color": (0.1, 0.9, 1.0, 1.0)},
    },
    "fractal_pyramid": {
        "name": "Sierpinski Pyramid",
        "description": "A pyramid built from smaller pyramids, all the way down, with a slight twist",
        "tags": ("fractal", "sierpinski", "pyramid", "tetrahedron", "geometric", "infinite"),
        "type": "SIERPINSKI",
        "values": {"Twist": 0.08, "Color A": (0.95, 0.3, 0.6, 1.0), "Color B": (0.25, 0.1, 0.6, 1.0), "Bands": 1.0,
                   "Glow": 1.5, "Glow Color": (0.9, 0.3, 1.0, 1.0)},
    },
    "fractal_julia": {
        "name": "Julia Bloom",
        "description": "A twisting, flower-like fractal; change its Seed for a different bloom every time",
        "tags": ("fractal", "julia", "flower", "organic", "abstract", "infinite"),
        "type": "JULIA",
        "values": {"Power": 4.0, "Seed": (-0.8, -0.2, 0.6), "Zoom": 1.15, "Color A": (0.3, 1.0, 0.6, 1.0),
                   "Color B": (0.05, 0.2, 0.45, 1.0), "Bands": 3.0, "Glow": 1.0,
                   "Glow Color": (0.2, 1.0, 0.7, 1.0)},
    },
}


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


# --- wiring shader nodes -----------------------------------------------------------------------------------------
class _Tree:
    """A few short-hands for wiring a shader node tree."""

    def __init__(self, tree):
        self.t, self.n, self.l = tree, tree.nodes, tree.links

    def put(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.l.new(v, sock)
        elif isinstance(v, bpy.types.Node):
            self.l.new(v.outputs[0], sock)
        elif v is not None:
            sock.default_value = v

    def node(self, typ, ins=None, **props):
        nd = self.n.new(typ)
        for k, v in props.items():
            setattr(nd, k, v)
        for k, v in (ins or {}).items():
            self.put(nd.inputs[k], v)
        return nd

    def m(self, op, a, b=0.0, c=0.0):
        nd = self.node("ShaderNodeMath", operation=op)
        for i, v in enumerate((a, b, c)):
            self.put(nd.inputs[i], v)
        return nd.outputs[0]

    def v(self, op, a, b=(0.0, 0.0, 0.0), s=None):
        nd = self.node("ShaderNodeVectorMath", operation=op)
        self.put(nd.inputs[0], a)
        self.put(nd.inputs[1], b)
        if s is not None:
            self.put(nd.inputs[3], s)
        return nd.outputs[1] if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else nd.outputs[0]

    def xyz(self, a):
        return self.node("ShaderNodeSeparateXYZ", {0: a}).outputs

    def vec(self, x, y, z):
        return self.node("ShaderNodeCombineXYZ", {0: x, 1: y, 2: z}).outputs[0]

    def mix(self, fac, a, b):
        return self.node("ShaderNodeMix", {"Factor": fac, 4: a, 5: b}, data_type="VECTOR").outputs[1]

    def repeat(self, items, iterations):
        """A Repeat zone: items are (name, socket type, start value); returns (its input node, its output node)."""
        ri = self.n.new("GeometryNodeRepeatInput")
        ro = self.n.new("GeometryNodeRepeatOutput")
        ri.pair_with_output(ro)
        for name, typ, _ in items:
            ro.repeat_items.new(typ, name)
        self.put(ri.inputs[0], iterations)
        for i, (_, _, val) in enumerate(items):
            self.put(ri.inputs[i + 1], val)
        return ri, ro

    def close(self, ro, values):
        for i, val in enumerate(values):
            self.put(ro.inputs[i], val)


def _group(name, ins, outs):
    t = bpy.data.node_groups.new(name, "ShaderNodeTree")
    for n, typ, d in ins:
        s = t.interface.new_socket(n, in_out="INPUT", socket_type=typ)
        if d is not None:
            s.default_value = d
    for n, typ in outs:
        t.interface.new_socket(n, in_out="OUTPUT", socket_type=typ)
    g = _Tree(t)
    return g, g.n.new("NodeGroupInput").outputs, g.n.new("NodeGroupOutput")


# --- the distance estimates ----------------------------------------------------------------------------------------
# Each takes a point and tells how far the fractal's surface is at most (Distance), and how close the point came to
# the middle while folding (Trap, which colours the bands). Inputs: Position, Iterations, A, B, C, D, Offset, Twist.

_DE_INS = [("Position", "NodeSocketVector", None), ("Iterations", "NodeSocketInt", 10),
           ("A", "NodeSocketFloat", 0.0), ("B", "NodeSocketFloat", 0.0), ("C", "NodeSocketFloat", 0.0),
           ("D", "NodeSocketFloat", 0.0), ("Offset", "NodeSocketVector", None), ("Twist", "NodeSocketFloat", 0.0)]
_DE_OUTS = [("Distance", "NodeSocketFloat"), ("Trap", "NodeSocketFloat")]


def _twist(g, z, angle):
    return g.node("ShaderNodeVectorRotate", {"Vector": z, "Angle": angle}, rotation_type="Z_AXIS").outputs[0]


def _de_box(name):
    """Box fold, sphere fold, scale, add the start point back; the stretch (dr) keeps the distance true."""
    g, I, go = _group(name, _DE_INS, _DE_OUTS)
    p, scale, fold = I["Position"], I["A"], I["B"]
    mr2 = g.m("MULTIPLY", I["C"], I["C"])
    fr2 = g.m("MULTIPLY", I["D"], I["D"])
    L = g.vec(fold, fold, fold)
    ri, ro = g.repeat([("z", "VECTOR", p), ("dr", "FLOAT", 1.0), ("trap", "FLOAT", 1e6)], I["Iterations"])
    z, dr, trap = ri.outputs[1], ri.outputs[2], ri.outputs[3]
    cz = g.v("MINIMUM", g.v("MAXIMUM", z, g.v("SCALE", L, s=-1.0)), L)
    z = g.v("SUBTRACT", g.v("SCALE", cz, s=2.0), z)                       # box fold
    r2 = g.v("DOT_PRODUCT", z, z)
    k = g.m("MAXIMUM", g.m("DIVIDE", fr2, g.m("MAXIMUM", r2, mr2)), 1.0)   # sphere fold
    z = _twist(g, g.v("SCALE", z, s=k), I["Twist"])
    dr = g.m("MULTIPLY", dr, k)
    z = g.v("ADD", g.v("SCALE", z, s=scale), p)
    dr = g.m("ADD", g.m("MULTIPLY", dr, g.m("ABSOLUTE", scale)), 1.0)
    g.close(ro, [z, dr, g.m("MINIMUM", trap, r2)])
    g.put(go.inputs[0], g.m("DIVIDE", g.v("LENGTH", ro.outputs[0]), g.m("ABSOLUTE", ro.outputs[1])))
    g.put(go.inputs[1], g.m("SQRT", ro.outputs[2]))
    return g.t


def _de_bulb(name, julia):
    """The bulb: raise the point to a power in spherical terms and add the start (or, for Julia, the Seed)."""
    g, I, go = _group(name, _DE_INS, _DE_OUTS)
    p, power = I["Position"], I["A"]
    c = I["Offset"] if julia else p
    ri, ro = g.repeat([("z", "VECTOR", p), ("dr", "FLOAT", 1.0), ("trap", "FLOAT", 1e6)], I["Iterations"])
    z, dr, trap = ri.outputs[1:4]
    r = g.m("MAXIMUM", g.v("LENGTH", z), 1e-6)
    s = g.xyz(z)
    rxy = g.m("SQRT", g.m("ADD", g.m("MULTIPLY", s[0], s[0]), g.m("MULTIPLY", s[1], s[1])))
    theta = g.m("MULTIPLY", g.m("ARCTAN2", rxy, s[2]), power)   # the angle from the pole
    phi = g.m("MULTIPLY", g.m("ARCTAN2", s[1], s[0]), power)
    # (r capped for the step it does not keep: an escaped point raised again would overflow, and on the GPU
    # that infinity turns the kept value into NaN)
    rc = g.m("MINIMUM", r, 2.0)
    rn = g.m("POWER", rc, power)
    dr2 = g.m("ADD", g.m("MULTIPLY", g.m("MULTIPLY", g.m("POWER", rc, g.m("SUBTRACT", power, 1.0)), power),
                         g.m("MINIMUM", dr, 1e12)), 1.0)
    st = g.m("SINE", theta)
    z2 = g.v("ADD", g.v("SCALE", g.vec(g.m("MULTIPLY", st, g.m("COSINE", phi)), g.m("MULTIPLY", st, g.m("SINE", phi)),
                                       g.m("COSINE", theta)), s=rn), c)
    keep = g.m("GREATER_THAN", r, 2.0)                # escaped: it stops changing, so it stays escaped
    g.close(ro, [g.v("ADD", z2, g.v("SCALE", g.v("SUBTRACT", z, z2), s=keep)),
                 g.m("ADD", dr2, g.m("MULTIPLY", g.m("SUBTRACT", dr, dr2), keep)),
                 g.m("MINIMUM", trap, r)])
    rf = g.m("MAXIMUM", g.v("LENGTH", ro.outputs[0]), 1e-6)
    d = g.m("DIVIDE", g.m("MULTIPLY", g.m("MULTIPLY", 0.5, g.m("LOGARITHM", rf, 2.718281828)), rf), ro.outputs[1])
    g.put(go.inputs[0], d)
    g.put(go.inputs[1], ro.outputs[2])
    return g.t


def _de_sponge(name):
    """Fold into one corner (sort the axes), then scale the corner cube up: holes within holes."""
    g, I, go = _group(name, _DE_INS, _DE_OUTS)
    p, scale, off = I["Position"], I["A"], I["Offset"]
    ri, ro = g.repeat([("z", "VECTOR", p), ("dr", "FLOAT", 1.0), ("trap", "FLOAT", 1e6)], I["Iterations"])
    z, dr, trap = ri.outputs[1:4]
    s = g.xyz(g.v("ABSOLUTE", z))
    a, b = g.m("MAXIMUM", s[0], s[1]), g.m("MINIMUM", s[0], s[1])
    x, c1 = g.m("MAXIMUM", a, s[2]), g.m("MINIMUM", a, s[2])
    y, zz = g.m("MAXIMUM", b, c1), g.m("MINIMUM", b, c1)
    z = _twist(g, g.vec(x, y, zz), I["Twist"])
    sm1 = g.m("SUBTRACT", scale, 1.0)
    z = g.v("SUBTRACT", g.v("SCALE", z, s=scale), g.v("SCALE", off, s=sm1))
    o = g.xyz(off)
    s2 = g.xyz(z)
    half = g.m("MULTIPLY", g.m("MULTIPLY", o[2], sm1), 0.5)
    fixz = g.m("SUBTRACT", s2[2], g.m("MULTIPLY", g.m("LESS_THAN", s2[2], g.m("MULTIPLY", half, -1.0)),
                                                g.m("MULTIPLY", g.m("MULTIPLY", o[2], sm1), -1.0)))
    z = g.vec(s2[0], s2[1], fixz)
    g.close(ro, [z, g.m("MULTIPLY", dr, scale), g.m("MINIMUM", trap, g.v("LENGTH", z))])
    q = g.v("SUBTRACT", g.v("ABSOLUTE", ro.outputs[0]), (1.0, 1.0, 1.0))
    qs = g.xyz(q)
    box = g.m("ADD", g.v("LENGTH", g.v("MAXIMUM", q, (0.0, 0.0, 0.0))),
              g.m("MINIMUM", g.m("MAXIMUM", qs[0], g.m("MAXIMUM", qs[1], qs[2])), 0.0))
    g.put(go.inputs[0], g.m("DIVIDE", box, ro.outputs[1]))
    g.put(go.inputs[1], ro.outputs[2])
    return g.t


def _de_tetra(name):
    """Fold across the three planes of a tetrahedron, then scale towards one corner."""
    g, I, go = _group(name, _DE_INS, _DE_OUTS)
    p, scale, off = I["Position"], I["A"], I["Offset"]
    ri, ro = g.repeat([("z", "VECTOR", p), ("dr", "FLOAT", 1.0), ("trap", "FLOAT", 1e6)], I["Iterations"])
    z, dr, trap = ri.outputs[1:4]
    k = 0.70710678
    for n in ((k, k, 0.0), (k, 0.0, k), (0.0, k, k)):
        z = g.v("SUBTRACT", z, g.v("SCALE", n, s=g.m("MULTIPLY", g.m("MINIMUM", g.v("DOT_PRODUCT", z, n), 0.0), 2.0)))
    z = _twist(g, z, I["Twist"])
    z = g.v("SUBTRACT", g.v("SCALE", z, s=scale), g.v("SCALE", off, s=g.m("SUBTRACT", scale, 1.0)))
    g.close(ro, [z, g.m("MULTIPLY", dr, scale), g.m("MINIMUM", trap, g.v("LENGTH", z))])
    d = g.m("DIVIDE", g.m("SUBTRACT", g.v("LENGTH", ro.outputs[0]), 1.0), ro.outputs[1])
    g.put(go.inputs[0], d)
    g.put(go.inputs[1], ro.outputs[2])
    return g.t


def _de(kind):
    name = "Blenda Fractal Distance " + kind.title()
    t = bpy.data.node_groups.get(name)
    if t is None:
        t = {"box": lambda: _de_box(name), "bulb": lambda: _de_bulb(name, False), "julia": lambda: _de_bulb(name, True),
             "sponge": lambda: _de_sponge(name), "tetra": lambda: _de_tetra(name)}[kind]()
    return t


# --- the marcher: one group per type, holding every control -----------------------------------------------------
def _socket_type(default):
    if isinstance(default, int) and not isinstance(default, bool):
        return "NodeSocketInt"
    if isinstance(default, tuple):
        return "NodeSocketColor" if len(default) == 4 else "NodeSocketVector"
    return "NodeSocketFloat"


def controls(tid):
    """Every control of a type, in page order: (socket, default, min, max, tooltip)."""
    t = TYPES[tid]
    out = [COMMON[0]] + t["shape"] + COMMON[1:]
    return [(n, (t["iterations"] if n == "Iterations" else t["zoom"] if n == "Zoom" else d), lo, hi, tip)
            for n, d, lo, hi, tip in out]


def group_name(tid):
    return "Blenda Fractal " + TYPES[tid]["label"]


def fractal_group(tid):
    """The type's marcher group (made once per file)."""
    name = group_name(tid)
    t = bpy.data.node_groups.get(name)
    if t is not None:
        return t
    info = TYPES[tid]
    ins = [("Position", "NodeSocketVector", None), ("Incoming", "NodeSocketVector", None),
           ("Camera", "NodeSocketVector", None), ("Backfacing", "NodeSocketFloat", 0.0),
           (TIME, "NodeSocketFloat", 0.0)]
    g, I, go = _group(name, ins, [("Shader", "NodeSocketShader")])
    tree = g.t
    for s in tree.interface.items_tree:
        if s.item_type == "SOCKET" and s.in_out == "INPUT":
            s.hide_value = True                       # these come from the material's own nodes, or its keys
    for n, d, lo, hi, tip in controls(tid):
        s = tree.interface.new_socket(n, in_out="INPUT", socket_type=_socket_type(d))
        s.default_value = d
        s.description = tip
        if lo is not None and hasattr(s, "min_value"):
            s.min_value, s.max_value = lo, hi
    _march(g, I, go, info)
    tree["b4d_fractal_type"] = tid
    return tree


def _march(g, I, go, info):
    zoom = I["Zoom"]
    shape = {n: I[n] for n, *_ in info["shape"]}
    # Morph: the type's main shape value sways with the clock (a sine wave), Spin turns the ray around the middle
    wave = g.m("MULTIPLY", g.m("SINE", g.m("MULTIPLY", I[TIME], g.m("MULTIPLY", I["Morph Speed"], 6.2831853))),
               I["Morph"])
    tgt = info["morph"]
    if tgt == "Seed":
        shape[tgt] = g.v("ADD", shape[tgt], g.v("SCALE", (0.6, 0.4, -0.3), s=wave))
    else:
        shape[tgt] = g.m("ADD", shape[tgt], g.m("MULTIPLY", wave, 2.0 if tgt == "Power" else 1.0))
    de_tree = _de(info["de"])
    if info["de"] == "box":
        de_in = {"A": shape["Scale"], "B": shape["Fold"], "C": shape["Inner Radius"], "D": shape["Outer Radius"],
                 "Twist": shape["Twist"]}
    elif info["de"] in ("bulb", "julia"):
        de_in = {"A": shape["Power"], "Offset": shape.get("Seed")}
    else:
        de_in = {"A": shape["Scale"], "Offset": shape["Offset"], "Twist": shape["Twist"]}

    def de(pos):
        ins = {"Position": pos, "Iterations": I["Iterations"]}
        ins.update({k: v for k, v in de_in.items() if v is not None})
        return g.node("ShaderNodeGroup", ins, node_tree=de_tree)

    P, Iw, cam, back = I["Position"], I["Incoming"], I["Camera"], I["Backfacing"]
    D = g.v("NORMALIZE", g.v("SCALE", Iw, s=-1.0))
    O = g.mix(back, P, cam)                           # from the cube's face, or from the camera when it is inside
    cs = g.xyz(g.v("ABSOLUTE", cam))
    inside = g.m("LESS_THAN", g.m("MAXIMUM", g.m("MAXIMUM", cs[0], cs[1]), cs[2]), 1.0)
    valid = g.m("MAXIMUM", g.m("SUBTRACT", 1.0, back), inside)
    eps = g.m("DIVIDE", 0.0015, I["Detail"])
    # how far the start is from the camera: the surface counts as reached once the step is smaller than a pixel
    # there, so close up the detail keeps coming and far away the march stops early
    far = g.m("ADD", g.m("MULTIPLY", g.v("DISTANCE", O, cam), g.m("SUBTRACT", 1.0, back)), 0.002)
    turn = g.m("MULTIPLY", g.m("RADIANS", I["Spin"]), I[TIME])
    O = _twist(g, O, turn)                            # turning the ray turns the fractal the other way: same look
    D = _twist(g, D, turn)
    # the zone also carries where it looked last (the normal starts from there), and "far" goes in as an item of
    # its own: Blender 5.2's EEVEE loses a value made outside a zone that is read both inside and after it
    ri, ro = g.repeat([("t", "FLOAT", 0.0), ("hit", "FLOAT", 0.0), ("steps", "FLOAT", 0.0),
                       ("at", "VECTOR", (0.0, 0.0, 0.0)), ("far", "FLOAT", far)], I["Steps"])
    t, hit, st = ri.outputs[1:4]
    far_in = ri.outputs[5]
    pos = g.v("ADD", g.v("SCALE", g.v("ADD", O, g.v("SCALE", D, s=t)), s=zoom), I["Center"])
    d = g.m("DIVIDE", de(pos).outputs[0], zoom)
    miss = g.m("SUBTRACT", 1.0, hit)
    # past the far side of the cube the ray is out: it stops there (a ray from the face never needs more than 3.5)
    going = g.m("MULTIPLY", miss, g.m("LESS_THAN", t, 3.5))
    g.close(ro, [g.m("MINIMUM", g.m("ADD", t, g.m("MULTIPLY", d, miss)), 4.0),   # never past the cube: no overflow
                 g.m("MAXIMUM", hit, g.m("LESS_THAN", d, g.m("MULTIPLY", eps, g.m("ADD", t, far_in)))),
                 g.m("ADD", st, going),                 # the steps it took: many where it passed close (glow, shadow)
                 pos, far_in])
    T, HIT, ST, AT = ro.outputs[0:4]
    GLOW = ST                                         # a ray that grazed the surface took many steps: it glows
    HIT = g.m("MULTIPLY", HIT, g.m("LESS_THAN", T, 3.5))
    hp = AT
    # the surface's normal from four more estimates around the hit (a small tetrahedron)
    h = g.m("MULTIPLY", g.m("MULTIPLY", eps, g.m("ADD", T, far)), zoom)
    nacc, trap = None, None
    for k in ((1, -1, -1), (-1, -1, 1), (-1, 1, -1), (1, 1, 1)):
        dn = de(g.v("ADD", hp, g.v("SCALE", k, s=h)))
        term = g.v("SCALE", k, s=dn.outputs[0])
        nacc = term if nacc is None else g.v("ADD", nacc, term)
        trap = dn.outputs[1]
    N = g.v("NORMALIZE", nacc)
    # light: one from above and one from the camera, so it reads well on a fly-through
    key = g.m("MAXIMUM", g.v("DOT_PRODUCT", N, (0.4, -0.3, 0.866)), 0.0)
    head = g.m("MAXIMUM", g.v("DOT_PRODUCT", N, g.v("SCALE", D, s=-1.0)), 0.0)
    light = g.m("ADD", g.m("ADD", g.m("MULTIPLY", key, 0.6), g.m("MULTIPLY", head, 0.5)), 0.12)
    ao = g.m("POWER", g.m("MAXIMUM", g.m("SUBTRACT", 1.0, g.m("DIVIDE", ST, g.m("MULTIPLY", I["Steps"], 0.5))), 0.0),
             I["Shadows"])
    shade = g.m("MULTIPLY", g.m("MULTIPLY", light, ao), I["Brightness"])
    band = g.m("PINGPONG", g.m("MULTIPLY", trap, I["Bands"]), 1.0)
    base = g.node("ShaderNodeMix", {"Factor": band, 6: I["Color A"], 7: I["Color B"]}, data_type="RGBA").outputs[2]
    lit = g.node("ShaderNodeMix", {"Factor": 1.0, 6: base, 7: g.vec(shade, shade, shade)},
                 data_type="RGBA", blend_type="MULTIPLY").outputs[2]
    fog = g.m("SUBTRACT", 1.0, g.m("EXPONENT", g.m("MULTIPLY", g.m("MULTIPLY", T, I["Fog"]), -1.0)))
    col = g.node("ShaderNodeMix", {"Factor": fog, 6: lit, 7: I["Fog Color"]}, data_type="RGBA").outputs[2]
    surf = g.node("ShaderNodeEmission", {"Color": col, "Strength": 1.0})
    near = g.m("MAXIMUM", g.m("SUBTRACT", g.m("DIVIDE", GLOW, I["Steps"]), 0.1), 0.0)   # 0 for a ray that flew past
    glow_e = g.node("ShaderNodeEmission", {"Color": I["Glow Color"],
                                           "Strength": g.m("MULTIPLY", g.m("MULTIPLY", near, near),
                                                           g.m("MULTIPLY", I["Glow"], 8.0))})
    clear = g.node("ShaderNodeBsdfTransparent")
    missed = g.node("ShaderNodeAddShader", {0: clear, 1: glow_e})
    seen = g.node("ShaderNodeMixShader", {0: HIT, 1: missed, 2: surf})
    g.put(go.inputs[0], g.node("ShaderNodeMixShader", {0: valid, 1: clear, 2: seen}).outputs[0])


def build_material(tid, name="Fractal"):
    """A material whose one group node (named Fractal) is the type's marcher, fed from the material's own nodes."""
    m = bpy.data.materials.new(name)
    m.use_backface_culling = False
    for attr, val in (("surface_render_method", "BLENDED"), ("use_transparency_overlap", False),
                      ("use_transparent_shadow", True)):
        if hasattr(m, attr):
            setattr(m, attr, val)
    m.diffuse_color = (0.12, 0.1, 0.16, 1.0)          # the cube in Solid view
    g = _Tree(m.node_tree)
    g.n.clear()
    tc = g.node("ShaderNodeTexCoord", location=(-900, 200))
    geo = g.node("ShaderNodeNewGeometry", location=(-900, -100))
    cd = g.node("ShaderNodeCameraData", location=(-900, -400))
    # the camera's place = this point + the way back to the camera x its distance; all in the cube's own space
    camw = g.v("ADD", geo.outputs["Position"], g.v("SCALE", geo.outputs["Incoming"], s=cd.outputs["View Distance"]))
    cam = g.node("ShaderNodeVectorTransform", {"Vector": camw}, vector_type="POINT", convert_from="WORLD",
                 convert_to="OBJECT")
    inc = g.node("ShaderNodeVectorTransform", {"Vector": geo.outputs["Incoming"]}, vector_type="VECTOR",
                 convert_from="WORLD", convert_to="OBJECT")
    fr = g.node("ShaderNodeGroup", {"Position": tc.outputs["Object"], "Incoming": inc, "Camera": cam,
                                    "Backfacing": geo.outputs["Backfacing"]}, node_tree=fractal_group(tid))
    fr.name = fr.label = NODE
    fr.location = (-200, 0)
    fr.width = 220
    out = g.node("ShaderNodeOutputMaterial", {"Surface": fr.outputs[0]}, location=(200, 0))
    out.target = "ALL"
    return m


# --- the object --------------------------------------------------------------------------------------------------
def node(ob):
    """The material's Fractal node, which holds every control, or None."""
    m = ob.active_material if ob is not None else None
    if m is None or m.node_tree is None:
        return None
    nd = m.node_tree.nodes.get(NODE)
    return nd if nd is not None and nd.type == "GROUP" and nd.node_tree is not None else None


def type_of(ob):
    nd = node(ob)
    return nd.node_tree.get("b4d_fractal_type") if nd is not None else None


def set_type(ob, tid):
    """Swap the fractal's type: the node takes the new type's group and keeps every value the two share."""
    nd = node(ob)
    if nd is None or tid not in TYPES or nd.node_tree.get("b4d_fractal_type") == tid:
        return
    old = {s.name: _value(s) for s in nd.inputs if not s.is_linked and hasattr(s, "default_value")}
    defaults = {n: d for n, d, *_ in controls(tid)}
    nd.node_tree = fractal_group(tid)
    for s in nd.inputs:
        if s.is_linked or not hasattr(s, "default_value"):
            continue
        if s.name in _OWN or s.name not in old or s.name not in _SHARED:
            s.default_value = defaults.get(s.name, s.default_value)   # these mean something else per type
        else:
            s.default_value = old[s.name]


_SHARED = {n for n, *_ in COMMON}                     # what a Type switch carries over: the look...
_OWN = ("Iterations", "Zoom", "Center")               # ...but not these, which suit each fractal differently


def _value(s):
    v = s.default_value
    return tuple(v) if hasattr(v, "__len__") else v


def _type_items(self, context):
    return [(k, t["label"], f"A {t['label']} fractal") for k, t in TYPES.items()]


def _type_get(self):
    tid = type_of(self)
    return list(TYPES).index(tid) if tid in TYPES else 0


def _type_set(self, value):
    set_type(self, list(TYPES)[value])


def make(context, tid, location=(0.0, 0.0, 0.0), name=None, values=None):
    """A fractal cube at location: a 2 m cube (the mesh must stay -1..1, the march works in its space)."""
    from .primitives import tidy_name
    name = name or TYPES[tid]["label"]
    me = bpy.data.meshes.new(name)
    v = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    me.from_pydata(v, [], f)
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)   # all facing out: the march tells front from back by it
    bm.to_mesh(me)
    bm.free()
    me.update()
    ob = bpy.data.objects.new(name, me)
    context.collection.objects.link(ob)
    tidy_name(ob)
    ob.location = location
    me.materials.append(build_material(tid, name))
    ob["b4d_type"] = KIND
    ob.visible_shadow = False                         # the cube itself casts no shadow
    if values:
        nd = node(ob)
        for k, val in values.items():
            if k in nd.inputs:
                nd.inputs[k].default_value = val
    _clock(context.scene, ob.active_material)
    return ob


def _clock(scene, mat):
    """Key the hidden Time input to count seconds: 0 at frame 0, 1 a second later, carried on in a straight line
    both ways. Plain keys in the material, so it plays the same in plain Blender."""
    sock = mat.node_tree.nodes[NODE].inputs[TIME]
    fps = scene.render.fps / scene.render.fps_base
    for frame, value in ((0.0, 0.0), (fps, 1.0)):
        sock.default_value = value
        sock.keyframe_insert("default_value", frame=frame)
    path = sock.path_from_id("default_value")
    for fc in _fcurves(mat.node_tree):
        if fc.data_path == path:
            fc.extrapolation = "LINEAR"
            for k in fc.keyframe_points:
                k.interpolation = "LINEAR"


def _fcurves(idb):
    ad = idb.animation_data
    act = ad.action if ad else None
    if act is None:
        return []
    if hasattr(act, "fcurves") and not hasattr(ad, "action_slot"):
        return list(act.fcurves)
    try:
        from bpy_extras.anim_utils import action_get_channelbag_for_slot
        bag = action_get_channelbag_for_slot(act, ad.action_slot)
        return list(bag.fcurves) if bag else []
    except ImportError:
        return list(getattr(act, "fcurves", []))


def place(context, a, location=None, target=None):
    """The Asset Browser's drop: a fractal cube where it was dropped (on a model: at the model)."""
    p = PRESETS[a["id"]]
    at = location if location is not None else context.scene.cursor.location.copy()
    if target is not None and location is None:
        at = target.matrix_world.translation.copy()
    ob = make(context, p["type"], at, name=p["name"], values=p["values"])
    ob["b4d_fractal_preset"] = a["id"]
    vl = context.view_layer
    for o in vl.objects:
        o.select_set(False)
    ob.select_set(True)
    vl.objects.active = ob
    return ob


def _create(context):
    p = PRESETS["fractal_cathedral"]
    return make(context, p["type"], context.scene.cursor.location.copy(), values=p["values"])


# --- the Attribute Manager page ----------------------------------------------------------------------------------
# One fold-out group per part; the shape group holds the type's own shape values.
GROUPS = (("shape", "Shape", None),
          ("detail", "Detail", ("Iterations", "Steps", "Detail", "Zoom", "Center")),
          ("colors", "Colors", ("Color A", "Color B", "Bands", "Brightness", "Shadows")),
          ("glow", "Glow", ("Glow Color", "Glow")),
          ("fog", "Depth Fog", ("Fog Color", "Fog")),
          ("anim", "Animation", ("Morph", "Morph Speed", "Spin")))


def _panel(layout, idname, closed=True):
    """A fold-out group (Blender's layout panels): (header, body); body is None while folded."""
    try:
        return layout.panel(idname, default_closed=closed)
    except (AttributeError, TypeError):
        box = layout.box()
        return box, box


def page(col, ob):
    nd = node(ob)
    if nd is None:
        col.label(text="This fractal's material or its Fractal node is missing", icon="ERROR")
        return
    c = col.column()
    c.prop(ob, "b4d_fractal_type", text="Type")
    c.prop(ob, "b4d_fractal_size", text="Size")
    tid = type_of(ob)
    for key, title, names in GROUPS:
        if names is None:
            names = [n for n, *_ in TYPES[tid]["shape"]] if tid in TYPES else []
        head, body = _panel(c, "b4d_fr_" + key, closed=key not in ("shape", "colors"))
        head.label(text=title)
        if body is None:
            continue
        b = body.column()
        for n in names:
            s = nd.inputs.get(n)
            if s is not None and not s.is_linked:
                b.prop(s, "default_value", text=n)
        if key == "anim" and tid in TYPES:
            r = b.row()
            r.enabled = False
            r.label(text=f"Morph sways the {TYPES[tid]['morph']}", icon="INFO")
    r = c.row()
    r.enabled = False
    r.label(text="Fly the camera in: the detail keeps coming", icon="INFO")


def _size_get(self):
    return max(self.scale) * 2.0


def _size_set(self, value):
    self.scale = (value / 2.0,) * 3


def register():
    P = bpy.props
    O = bpy.types.Object
    O.b4d_fractal_type = P.EnumProperty(
        name="Type", items=_type_items, get=_type_get, set=_type_set,
        description="Which fractal: its own shape controls follow; colours and glow carry over")
    O.b4d_fractal_size = P.FloatProperty(
        name="Size", get=_size_get, set=_size_set, min=0.001, soft_max=100.0, unit="LENGTH",
        description="How big the fractal's cube is in the scene (its Scale)")
    kinds.add(KIND, LABEL, ICON, create=_create, tabs=[("FRACTAL", "Fractal")], pages={"FRACTAL": page},
              titles={"FRACTAL": LABEL},
              describe="An endless 3D fractal drawn by the material: fly the camera in for more detail")


def unregister():
    for n in ("b4d_fractal_type", "b4d_fractal_size"):
        if hasattr(bpy.types.Object, n):
            delattr(bpy.types.Object, n)
    kinds.KINDS.pop(KIND, None)
