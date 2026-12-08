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
import math
import os

import bpy
from mathutils import Matrix, Vector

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
    ("Light Angle", -120.0, -180.0, 180.0, "Where the light that casts the fractal's shadows stands around the scene, "
                                          "in degrees (Match the Scene's Sun sets it from your sun lamp)"),
    ("Light Height", 35.0, -90.0, 90.0, "How high that light stands, in degrees: low gives long shadows"),
    ("Shadow Softness", 0.25, 0.0, 1.0, "How soft the edges of the cast shadows are"),
    ("Shadow Strength", 0.85, 0.0, 1.0, "How dark the cast shadows are; below 1 the sky and other lights fill them"),
    ("Own Light", 0.0, 0.0, 20.0, "A light of the fractal's own from that direction, for a scene without lights "
                                  "(0: lit only by the scene's lamps and world)"),
    ("Own Light Color", (1.0, 0.9, 0.78, 1.0), None, None, "The colour of the fractal's own light"),
    ("Morph", 0.0, 0.0, 2.0, "How much the shape sways back and forth as the timeline plays (0: still)"),
    ("Morph Speed", 0.1, 0.0, 5.0, "How many times a second the shape sways back and forth"),
    ("Spin", 0.0, -90.0, 90.0, "Turns the fractal slowly inside its cube as the timeline plays, in degrees a second"),
]
EDGE = 1.002      # the cube mesh reaches a hair past the fractal's -1..1 (see make)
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


# --- cut shapes ----------------------------------------------------------------------------------------------------
# Up to three basic shapes cut into the fractal (or keep only what is inside them), like a boolean. Each shape is a
# wire mesh, a child of the fractal's cube; plain drivers (no Python) copy its place, turn and size into the material,
# so moving the shape moves the cut, in plain Blender too.
CUTS = 3
CUT_SHAPES = (("SPHERE", "Sphere", "MESH_UVSPHERE"), ("BOX", "Box", "MESH_CUBE"),
              ("CYLINDER", "Cylinder", "MESH_CYLINDER"), ("PLANE", "Plane", "MESH_PLANE"))
CUT_MODES = ("Cut Away", "Keep Inside")
CUT_SOFT = "Cut Softness"


def _cut_ins():
    """The cut sockets: they sit right after Time, before the controls, so their places never move when the Type
    changes (the drivers find them by place)."""
    out = [(CUT_SOFT, "NodeSocketFloat", 0.0)]
    for i in range(1, CUTS + 1):
        out += [(f"Cut {i} Shape", "NodeSocketInt", 0), (f"Cut {i} Mode", "NodeSocketInt", 0),
                (f"Cut {i} Location", "NodeSocketVector", (0.0, 0.0, 0.0)),
                (f"Cut {i} Rotation", "NodeSocketVector", (0.0, 0.0, 0.0)),
                (f"Cut {i} Size", "NodeSocketVector", (1.0, 1.0, 1.0))]
    return out


def _cuts_group():
    """Takes the fractal's distance at a point and carves the shapes out of it (or keeps only their inside)."""
    name = "Blenda Fractal Cuts"
    t = bpy.data.node_groups.get(name)
    if t is not None:
        return t
    ins = [("Distance", "NodeSocketFloat", 0.0), ("Trap", "NodeSocketFloat", 0.0),
           ("Position", "NodeSocketVector", None), ("Center", "NodeSocketVector", None),
           ("Zoom", "NodeSocketFloat", 1.0), ("Spin", "NodeSocketFloat", 0.0), (TIME, "NodeSocketFloat", 0.0)]
    g, I, go = _group(name, ins + _cut_ins(), [("Distance", "NodeSocketFloat"), ("Trap", "NodeSocketFloat")])
    zoom = I["Zoom"]
    # back to the cube's own space (a point in the cube, -1..1), turned back for Spin: the shapes stay where they are
    c = g.v("SCALE", g.v("SUBTRACT", I["Position"], I["Center"]), s=g.m("DIVIDE", 1.0, zoom))
    c = _twist(g, c, g.m("MULTIPLY", g.m("MULTIPLY", g.m("RADIANS", I["Spin"]), I[TIME]), -1.0))
    d = g.m("DIVIDE", I["Distance"], zoom)
    k = g.m("MAXIMUM", g.m("MULTIPLY", I[CUT_SOFT], 0.3), 1e-5)

    def smax(a, b):                                   # a soft max: a rounded edge where the two meet
        h = g.m("MAXIMUM", g.m("SUBTRACT", k, g.m("ABSOLUTE", g.m("SUBTRACT", a, b))), 0.0)
        return g.m("ADD", g.m("MAXIMUM", a, b), g.m("DIVIDE", g.m("MULTIPLY", g.m("MULTIPLY", h, h), 0.25), k))

    for i in range(1, CUTS + 1):
        shape = I[f"Cut {i} Shape"]
        q = g.node("ShaderNodeVectorRotate", {"Vector": g.v("SUBTRACT", c, I[f"Cut {i} Location"]),
                                              "Rotation": I[f"Cut {i} Rotation"]},
                   rotation_type="EULER_XYZ", invert=True).outputs[0]
        s = g.v("MAXIMUM", g.v("ABSOLUTE", I[f"Cut {i} Size"]), (1e-4, 1e-4, 1e-4))
        qs, ss = g.xyz(q), g.xyz(s)
        small = g.m("MINIMUM", g.m("MINIMUM", ss[0], ss[1]), ss[2])
        sphere = g.m("MULTIPLY", g.m("SUBTRACT", g.v("LENGTH", g.v("DIVIDE", q, s)), 1.0), small)
        bq = g.v("SUBTRACT", g.v("ABSOLUTE", q), s)
        bqs = g.xyz(bq)
        box = g.m("ADD", g.v("LENGTH", g.v("MAXIMUM", bq, (0.0, 0.0, 0.0))),
                  g.m("MINIMUM", g.m("MAXIMUM", bqs[0], g.m("MAXIMUM", bqs[1], bqs[2])), 0.0))
        rxy = g.v("LENGTH", g.vec(g.m("DIVIDE", qs[0], ss[0]), g.m("DIVIDE", qs[1], ss[1]), 0.0))
        dxy = g.m("MULTIPLY", g.m("SUBTRACT", rxy, 1.0), g.m("MINIMUM", ss[0], ss[1]))
        dz = g.m("SUBTRACT", g.m("ABSOLUTE", qs[2]), ss[2])
        cyl = g.m("ADD", g.v("LENGTH", g.vec(g.m("MAXIMUM", dxy, 0.0), g.m("MAXIMUM", dz, 0.0), 0.0)),
                  g.m("MINIMUM", g.m("MAXIMUM", dxy, dz), 0.0))
        plane = g.m("MULTIPLY", qs[2], -1.0)          # the plane's solid side is the one its +Z (its normal) faces
        cut = None
        for n, sd in enumerate((sphere, box, cyl, plane), 1):
            term = g.m("MULTIPLY", sd, g.m("COMPARE", shape, float(n), 0.5))
            cut = term if cut is None else g.m("ADD", cut, term)
        away = smax(d, g.m("MULTIPLY", cut, -1.0))
        keep = smax(d, cut)
        res = g.m("ADD", away, g.m("MULTIPLY", g.m("SUBTRACT", keep, away), g.m("GREATER_THAN", I[f"Cut {i} Mode"], 0.5)))
        on = g.m("GREATER_THAN", shape, 0.5)
        d = g.m("ADD", d, g.m("MULTIPLY", g.m("SUBTRACT", res, d), on))
    g.put(go.inputs[0], g.m("MULTIPLY", d, zoom))
    g.put(go.inputs[1], I["Trap"])
    return g.t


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


def fractal_group(tid, cuts=False):
    """The type's marcher group (made once per file). A fractal with cut shapes takes the group's twin that carves
    them (the same sockets), so one without pays nothing for them."""
    name = group_name(tid) + (" Cut" if cuts else "")
    t = bpy.data.node_groups.get(name)
    if t is not None:
        return t
    info = TYPES[tid]
    ins = [("Position", "NodeSocketVector", None), ("Incoming", "NodeSocketVector", None),
           ("Camera", "NodeSocketVector", None), ("Backfacing", "NodeSocketFloat", 0.0),
           (TIME, "NodeSocketFloat", 0.0)] + _cut_ins()
    g, I, go = _group(name, ins, [("Shader", "NodeSocketShader")])
    tree = g.t
    for s in tree.interface.items_tree:
        if s.item_type == "SOCKET" and s.in_out == "INPUT":
            s.hide_value = True                       # these come from the material's own nodes, or its keys
    soft = tree.interface.items_tree[CUT_SOFT]
    soft.min_value, soft.max_value = 0.0, 1.0
    soft.description = "How rounded the edges of the cuts are"
    for n, d, lo, hi, tip in controls(tid):
        s = tree.interface.new_socket(n, in_out="INPUT", socket_type=_socket_type(d))
        s.default_value = d
        s.description = tip
        if lo is not None and hasattr(s, "min_value"):
            s.min_value, s.max_value = lo, hi
    _march(g, I, go, info, cuts)
    tree["b4d_fractal_type"] = tid
    tree["b4d_fractal_cuts"] = cuts
    return tree


def _march(g, I, go, info, cuts=False):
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

    cuts_tree = _cuts_group()
    cut_ins = {n: I[n] for n, *_ in _cut_ins()}
    cut_ins.update({"Center": I["Center"], "Zoom": I["Zoom"], "Spin": I["Spin"], TIME: I[TIME]})

    def de(pos):
        ins = {"Position": pos, "Iterations": I["Iterations"]}
        ins.update({k: v for k, v in de_in.items() if v is not None})
        f = g.node("ShaderNodeGroup", ins, node_tree=de_tree)
        if not cuts:
            return f
        # then the cut shapes carve it: the march, the normal and the shadows all see the carved fractal
        return g.node("ShaderNodeGroup", dict(cut_ins, Position=pos, Distance=f.outputs[0], Trap=f.outputs[1]),
                      node_tree=cuts_tree)

    P, Iw, cam, back = I["Position"], I["Incoming"], I["Camera"], I["Backfacing"]
    D = g.v("NORMALIZE", g.v("SCALE", Iw, s=-1.0))
    O = g.mix(back, P, cam)                           # from the cube's face, or from the camera when it is inside
    cs = g.xyz(g.v("ABSOLUTE", cam))
    inside = g.m("LESS_THAN", g.m("MAXIMUM", g.m("MAXIMUM", cs[0], cs[1]), cs[2]), EDGE)   # (a floor under it counts)
    lpath = g.node("ShaderNodeLightPath")
    shadow_ray = lpath.outputs["Is Shadow Ray"]
    # Cycles tells how far a ray came (EEVEE does not): the parts below that only Cycles needs hang on it
    cycles = g.m("GREATER_THAN", lpath.outputs["Ray Length"], 1e-6)
    valid = g.m("MAXIMUM", g.m("SUBTRACT", 1.0, back), inside)
    eps = g.m("DIVIDE", 0.0015, I["Detail"])
    # how far the start is from the camera: the surface counts as reached once the step is smaller than a pixel
    # there, so close up the detail keeps coming and far away the march stops early
    # (a shadow ray, on its way from some other surface to a lamp, has no camera: it takes the surface exactly, so
    # the fractal's shadow on the ground has the fractal's own shape)
    far = g.m("ADD", g.m("MULTIPLY", g.m("MULTIPLY", g.v("DISTANCE", O, cam), g.m("SUBTRACT", 1.0, back)),
                         g.m("SUBTRACT", 1.0, shadow_ray)), 0.002)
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
    # the light that casts the shadows: a direction in the world (so it stays put when the cube turns)
    az, el = g.m("RADIANS", I["Light Angle"]), g.m("RADIANS", I["Light Height"])
    ce = g.m("COSINE", el)
    sw = g.vec(g.m("MULTIPLY", ce, g.m("COSINE", az)), g.m("MULTIPLY", ce, g.m("SINE", az)), g.m("SINE", el))
    L = g.node("ShaderNodeVectorTransform", {"Vector": sw}, vector_type="VECTOR", convert_from="WORLD",
               convert_to="OBJECT").outputs[0]
    L = _twist(g, g.v("NORMALIZE", L), turn)
    # its cast shadow: a second march from the surface toward the light. Whatever it passes close to darkens the
    # point, softly at the edges (the nearer a miss, the darker), so the shapes throw real shadows on each other
    sharp = g.m("ADD", g.m("MULTIPLY", g.m("SUBTRACT", 1.0, I["Shadow Softness"]), 30.0), 2.0)
    start = g.m("MULTIPLY", h, 4.0)
    reach = g.m("MULTIPLY", zoom, 3.5)                # across the whole cube
    # (everything it reads from outside goes in as an item: Blender 5.2's EEVEE needs that, see the march)
    si, so = g.repeat([("s", "FLOAT", start), ("lit", "FLOAT", 1.0),
                       ("from", "VECTOR", g.v("ADD", hp, g.v("SCALE", N, s=start))), ("to", "VECTOR", L),
                       ("least", "FLOAT", g.m("MULTIPLY", h, 2.0)), ("k", "FLOAT", sharp), ("reach", "FLOAT", reach),
                       ("most", "FLOAT", zoom)], 40)
    ss, sl, s0, sL, sh, sk, sr, sz = si.outputs[1:9]
    sd = de(g.v("ADD", s0, g.v("SCALE", sL, s=ss))).outputs[0]
    on = g.m("LESS_THAN", ss, sr)
    g.close(so, [g.m("ADD", ss, g.m("MULTIPLY", g.m("MINIMUM", g.m("MAXIMUM", sd, sh), sz), on)),
                 g.m("MINIMUM", sl, g.m("ADD", g.m("MULTIPLY", g.m("DIVIDE", g.m("MULTIPLY", sk, sd), ss), on),
                                        g.m("SUBTRACT", 1.0, on))),
                 s0, sL, sh, sk, sr, sz])
    shadow = g.m("MAXIMUM", g.m("MINIMUM", so.outputs[1], 1.0), 0.0)
    shadow = g.m("MULTIPLY", shadow, g.m("SUBTRACT", 3.0, g.m("MULTIPLY", shadow, 2.0)))   # smooth
    facing = g.m("MULTIPLY", g.m("MAXIMUM", g.v("DOT_PRODUCT", N, L), 0.0), shadow)
    dark = g.m("SUBTRACT", 1.0, g.m("MULTIPLY", I["Shadow Strength"], g.m("SUBTRACT", 1.0, shadow)))
    # deep in the folds less light gets in (how many steps the ray took to get there)
    ao = g.m("POWER", g.m("MAXIMUM", g.m("SUBTRACT", 1.0, g.m("DIVIDE", ST, g.m("MULTIPLY", I["Steps"], 0.5))), 0.0),
             I["Shadows"])
    band = g.m("PINGPONG", g.m("MULTIPLY", trap, I["Bands"]), 1.0)
    base = g.node("ShaderNodeMix", {"Factor": band, 6: I["Color A"], 7: I["Color B"]}, data_type="RGBA").outputs[2]
    k = g.m("MULTIPLY", g.m("MULTIPLY", ao, dark), I["Brightness"])
    albedo = g.v("SCALE", base, s=k)
    # a real surface: the scene's lamps and its world (an HDRI too) light it, along the fractal's own normal
    Nw = g.node("ShaderNodeVectorTransform", {"Vector": _twist(g, N, g.m("MULTIPLY", turn, -1.0))},
                vector_type="NORMAL", convert_from="OBJECT", convert_to="WORLD").outputs[0]
    bsdf = g.node("ShaderNodeBsdfPrincipled", {"Base Color": albedo, "Roughness": 0.8, "Normal": Nw})
    # Cycles lights the cube's face only from in front of the face; the surface it shows may lie deeper and face a
    # light behind that face (inside a cut, a hole, a cave): a translucent layer turned to the surface takes that
    # light. (EEVEE lights the surface whichever way the face points, so there it stays black.)
    # (only where the light stands behind the face: in front of it the surface is lit already)
    behind = g.m("LESS_THAN", g.v("DOT_PRODUCT", g.node("ShaderNodeNewGeometry").outputs["True Normal"], sw), 0.0)
    back = g.node("ShaderNodeBsdfTranslucent", {"Color": g.v("SCALE", albedo, s=g.m("MULTIPLY", cycles, behind)),
                                                "Normal": g.v("SCALE", Nw, s=-1.0)})
    bsdf = g.node("ShaderNodeAddShader", {0: bsdf, 1: back})
    own = g.node("ShaderNodeEmission", {"Color": g.v("MULTIPLY", g.v("SCALE", base, s=ao), I["Own Light Color"]),
                                        "Strength": g.m("MULTIPLY", g.m("MULTIPLY", facing, I["Own Light"]),
                                                        I["Brightness"])})
    lit_s = g.node("ShaderNodeAddShader", {0: bsdf, 1: own})
    fog = g.m("SUBTRACT", 1.0, g.m("EXPONENT", g.m("MULTIPLY", g.m("MULTIPLY", T, I["Fog"]), -1.0)))
    surf = g.node("ShaderNodeMixShader", {0: fog, 1: lit_s, 2: g.node("ShaderNodeEmission", {"Color": I["Fog Color"]})})
    near = g.m("MAXIMUM", g.m("SUBTRACT", g.m("DIVIDE", GLOW, I["Steps"]), 0.1), 0.0)   # 0 for a ray that flew past
    glow_e = g.node("ShaderNodeEmission", {"Color": I["Glow Color"],
                                           "Strength": g.m("MULTIPLY", g.m("MULTIPLY", near, near),
                                                           g.m("MULTIPLY", I["Glow"], 8.0))})
    clear = g.node("ShaderNodeBsdfTransparent")
    missed = g.node("ShaderNodeAddShader", {0: clear, 1: glow_e})
    seen = g.node("ShaderNodeMixShader", {0: HIT, 1: missed, 2: surf})
    out = g.node("ShaderNodeMixShader", {0: valid, 1: clear, 2: seen})
    # Cycles' shadow rays from the cube's own face start beside the surface it shows, not on it: they would shadow it
    # by mistake, so they pass, and the fractal's own shadow march (above) shades it instead
    # (on the face exactly: a floor the fractal stands on lies a hair inside it, at 1, and keeps its shadow)
    own_face = g.m("COMPARE", g.m("MAXIMUM", g.m("MAXIMUM", cs[0], cs[1]), cs[2]), EDGE, 0.0005)
    selfshadow = g.m("MULTIPLY", g.m("MULTIPLY", shadow_ray, own_face), cycles)
    g.put(go.inputs[0], g.node("ShaderNodeMixShader", {0: selfshadow, 1: out, 2: clear}).outputs[0])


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
    # where this ray set out = this point + the way back x how far it came; all in the cube's own space. For what the
    # camera sees that is the camera; for light bouncing off a floor it is that floor, so the fractal shades and
    # shadows it too. (Cycles tells how far a ray came; where an engine does not, the camera's distance stands in.)
    lp = g.node("ShaderNodeLightPath", location=(-1100, -400))
    rl = lp.outputs["Ray Length"]
    came = g.m("ADD", rl, g.m("MULTIPLY", cd.outputs["View Distance"], g.m("LESS_THAN", rl, 1e-6)))
    camw = g.v("ADD", geo.outputs["Position"], g.v("SCALE", geo.outputs["Incoming"], s=came))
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


def _has_cuts(nd):
    return bool(nd.node_tree.get("b4d_fractal_cuts"))


def _swap_tree(nd, tree):
    """Give the node another marcher group, keeping every value it holds (keys and drivers find their sockets by
    place, and the places stay the same)."""
    old = {s.name: _value(s) for s in nd.inputs if not s.is_linked and hasattr(s, "default_value")}
    nd.node_tree = tree
    for s in nd.inputs:
        if s.name in old and not s.is_linked and hasattr(s, "default_value"):
            s.default_value = old[s.name]


def set_type(ob, tid):
    """Swap the fractal's type: the node takes the new type's group and keeps every value the two share."""
    nd = node(ob)
    if nd is None or tid not in TYPES or nd.node_tree.get("b4d_fractal_type") == tid:
        return
    old = {s.name: _value(s) for s in nd.inputs if not s.is_linked and hasattr(s, "default_value")}
    defaults = {n: d for n, d, *_ in controls(tid)}
    nd.node_tree = fractal_group(tid, _has_cuts(nd))
    for s in nd.inputs:
        if s.is_linked or not hasattr(s, "default_value"):
            continue
        if s.name in _OWN or s.name not in old or s.name not in _SHARED and not s.name.startswith("Cut "):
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
    # (a hair bigger than the fractal's -1..1, so a fractal stood on a floor never shares the floor's plane: the two
    # would fight over which is hit first, and the floor under it would lose its light)
    v = [(x, y, z) for x in (-EDGE, EDGE) for y in (-EDGE, EDGE) for z in (-EDGE, EDGE)]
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
    ob.visible_shadow = True                          # its shadow is the fractal's: the march decides where light passes
    if values:
        nd = node(ob)
        for k, val in values.items():
            if k in nd.inputs:
                nd.inputs[k].default_value = val
    _clock(context.scene, ob.active_material)
    match_sun(ob, context.scene)                      # its shadows fall the way the scene's sun shines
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


def scene_sun(scene):
    """The scene's sun lamp, if it has one (the first one that renders)."""
    for o in scene.objects:
        if o.type == "LIGHT" and o.data.type == "SUN" and not o.hide_render:
            return o
    return None


def match_sun(ob, scene):
    """Point the fractal's shadows the way the scene's sun shines (a lamp shines down its own -Z, so the way to the
    sun is its +Z). A copy of the values, nothing that runs per frame: the file plays the same without Blenda."""
    sun, nd = scene_sun(scene), node(ob)
    if sun is None or nd is None:
        return False
    z = (sun.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
    nd.inputs["Light Angle"].default_value = math.degrees(math.atan2(z.y, z.x))
    nd.inputs["Light Height"].default_value = math.degrees(math.asin(max(-1.0, min(1.0, z.z))))
    return True


class B4D_OT_fractal_match_sun(bpy.types.Operator):
    bl_idname = "b4d.fractal_match_sun"
    bl_label = "Match the Scene's Sun"
    bl_description = "Point the fractal's cast shadows the way the scene's sun lamp shines"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        ob = context.active_object
        if ob is None or node(ob) is None:
            self.report({"WARNING"}, "Select a fractal first")
            return {"CANCELLED"}
        if not match_sun(ob, context.scene):
            self.report({"WARNING"}, "This scene has no sun lamp: add one, or set Light Angle and Light Height")
            return {"CANCELLED"}
        return {"FINISHED"}


# --- the cut shapes' objects --------------------------------------------------------------------------------------
_CUT_CHANNELS = (("Location", ("LOC_X", "LOC_Y", "LOC_Z")), ("Rotation", ("ROT_X", "ROT_Y", "ROT_Z")),
                 ("Size", ("SCALE_X", "SCALE_Y", "SCALE_Z")))


def _cut_mesh(shape):
    """The shape's wire, the size the cut has at scale 1: a sphere of radius 1, a 2 m box, a cylinder 1 across
    and 2 tall, a 2 m plane."""
    import bmesh
    bm = bmesh.new()
    if shape == "SPHERE":
        bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=1.0)
    elif shape == "BOX":
        bmesh.ops.create_cube(bm, size=2.0)
    elif shape == "CYLINDER":
        bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=1.0, radius2=1.0, depth=2.0)
    else:
        bmesh.ops.create_grid(bm, x_segments=4, y_segments=4, size=1.0)
    me = bpy.data.meshes.new("Cut " + dict((k, l) for k, l, _ in CUT_SHAPES)[shape])
    bm.to_mesh(me)
    bm.free()
    return me


def _cut_driver_path(i, part):
    return f'nodes["{NODE}"].inputs["Cut {i} {part}"].default_value'


def cut_object(ob, i):
    """The shape that drives cut i of this fractal (read from its drivers), or None."""
    m = ob.active_material if ob is not None else None
    ad = m.node_tree.animation_data if m is not None and m.node_tree is not None else None
    if ad is None:
        return None
    nd = node(ob)
    sock = nd.inputs.get(f"Cut {i} Location") if nd is not None else None
    if sock is None:
        return None
    paths = {_cut_driver_path(i, "Location"), sock.path_from_id("default_value")}
    for fc in ad.drivers:
        if fc.data_path in paths and fc.driver.variables:
            return fc.driver.variables[0].targets[0].id
    return None


def _drop_cut_drivers(m, nd, i):
    ad = m.node_tree.animation_data
    if ad is None:
        return
    paths = {_cut_driver_path(i, part) for part, _ in _CUT_CHANNELS}
    paths |= {nd.inputs[f"Cut {i} {part}"].path_from_id("default_value") for part, _ in _CUT_CHANNELS}
    for fc in [fc for fc in ad.drivers if fc.data_path in paths]:
        ad.drivers.remove(fc)


def cut_slots(ob):
    """[(slot, shape id or None, the shape's object or None)] for the cuts in use."""
    nd = node(ob)
    out = []
    if nd is None or "Cut 1 Shape" not in nd.inputs:
        return out
    for i in range(1, CUTS + 1):
        n = nd.inputs[f"Cut {i} Shape"].default_value
        if n > 0:
            out.append((i, CUT_SHAPES[n - 1][0] if n <= len(CUT_SHAPES) else None, cut_object(ob, i)))
    return out


def add_cut(context, ob, shape):
    """A new cut shape inside the fractal: a wire mesh, a child of the cube, whose place drives the cut."""
    nd = node(ob)
    if nd is None or "Cut 1 Shape" not in nd.inputs:
        return None
    used = {i for i, *_ in cut_slots(ob)}
    free = [i for i in range(1, CUTS + 1) if i not in used]
    if not free:
        return None
    i = free[0]
    cut = bpy.data.objects.new(f"{ob.name} Cut {dict((k, l) for k, l, _ in CUT_SHAPES)[shape]}", _cut_mesh(shape))
    for col in ob.users_collection:
        col.objects.link(cut)
    cut.parent = ob
    cut.matrix_parent_inverse.identity()              # its place is in the cube's own space, -1..1
    cut.scale = (0.5, 0.5, 0.5) if shape != "PLANE" else (1.2, 1.2, 1.2)
    cut.display_type = "WIRE"
    cut.hide_render = True
    cut.visible_camera = cut.visible_shadow = False
    cut.show_in_front = True
    cut["b4d_fractal_cut"] = shape
    m = ob.active_material
    if not _has_cuts(nd):
        _swap_tree(nd, fractal_group(type_of(ob), True))
    _drop_cut_drivers(m, nd, i)
    for part, channels in _CUT_CHANNELS:
        sock = nd.inputs[f"Cut {i} {part}"]
        for axis, ch in enumerate(channels):
            fc = sock.driver_add("default_value", axis)
            drv = fc.driver
            drv.type = "AVERAGE"                      # a plain copy: no Python runs, so it works with Blenda off
            for v in list(drv.variables):
                drv.variables.remove(v)
            var = drv.variables.new()
            var.type = "TRANSFORMS"
            t = var.targets[0]
            t.id = cut
            t.transform_type = ch
            t.transform_space = "LOCAL_SPACE"         # relative to the fractal it is a child of
            if part == "Rotation":
                t.rotation_mode = "XYZ"
    nd.inputs[f"Cut {i} Mode"].default_value = 0
    nd.inputs[f"Cut {i} Shape"].default_value = [k for k, *_ in CUT_SHAPES].index(shape) + 1
    m.node_tree.update_tag()
    return cut


def remove_cut(ob, i):
    """Stop cut i and delete its shape."""
    nd = node(ob)
    if nd is None:
        return
    cut = cut_object(ob, i)
    _drop_cut_drivers(ob.active_material, nd, i)
    nd.inputs[f"Cut {i} Shape"].default_value = 0
    if not cut_slots(ob) and _has_cuts(nd):
        _swap_tree(nd, fractal_group(type_of(ob), False))
    if cut is not None and cut.get("b4d_fractal_cut"):
        me = cut.data
        bpy.data.objects.remove(cut)
        if me is not None and me.users == 0:
            bpy.data.meshes.remove(me)


def cut_ok(ob, cut):
    """The drivers read the shape's own place, so it must be the fractal's child with no hidden offset (Ctrl+P
    parenting adds one)."""
    return cut.parent == ob and cut.matrix_parent_inverse == Matrix.Identity(4)


def fix_cut(ob, cut):
    mw = cut.matrix_world.copy()
    cut.parent = ob
    cut.matrix_parent_inverse.identity()
    cut.matrix_world = mw


def _fractal_of(context):
    ob = context.active_object
    if ob is not None and node(ob) is None and ob.get("b4d_fractal_cut") and ob.parent is not None:
        ob = ob.parent                                # a cut shape is selected: its fractal
    return ob if ob is not None and node(ob) is not None else None


class B4D_OT_fractal_add_cut(bpy.types.Operator):
    bl_idname = "b4d.fractal_add_cut"
    bl_label = "Add a Cut Shape"
    bl_description = "Cut a basic shape out of the fractal: move, turn and scale the shape to move the cut"
    bl_options = {"REGISTER", "UNDO"}
    shape: bpy.props.EnumProperty(items=[(k, l, f"Cut a {l.lower()} out of the fractal", ic, n)
                                         for n, (k, l, ic) in enumerate(CUT_SHAPES)])

    def execute(self, context):
        ob = _fractal_of(context)
        if ob is None:
            self.report({"WARNING"}, "Select a fractal first")
            return {"CANCELLED"}
        cut = add_cut(context, ob, self.shape)
        if cut is None:
            self.report({"WARNING"}, f"A fractal takes {CUTS} cut shapes at most: remove one first")
            return {"CANCELLED"}
        return {"FINISHED"}


_CUT_ACTIONS = [("SELECT", "Select", "Select the shape to move, turn or scale it"),
                ("AWAY", "Cut Away", "Take away what is inside the shape"),
                ("KEEP", "Keep Inside", "Keep only what is inside the shape"),
                ("REMOVE", "Remove", "Stop this cut and delete its shape"),
                ("FIX", "Fix", "Make the shape a plain child of the fractal again, where it stands, so the cut "
                               "follows it")]


class B4D_OT_fractal_cut(bpy.types.Operator):
    bl_idname = "b4d.fractal_cut"
    bl_label = "Cut Shape"
    bl_description = "Select, change or remove this cut shape"
    bl_options = {"REGISTER", "UNDO"}
    slot: bpy.props.IntProperty(min=1, max=CUTS, default=1)
    action: bpy.props.EnumProperty(items=_CUT_ACTIONS)

    @classmethod
    def description(cls, context, props):
        return {k: d for k, _, d in _CUT_ACTIONS}.get(props.action, "")

    def execute(self, context):
        ob = _fractal_of(context)
        if ob is None:
            return {"CANCELLED"}
        nd = node(ob)
        if self.action == "REMOVE":
            remove_cut(ob, self.slot)
        elif self.action == "FIX":
            cut = cut_object(ob, self.slot)
            if cut is not None:
                fix_cut(ob, cut)
        elif self.action in ("AWAY", "KEEP"):
            nd.inputs[f"Cut {self.slot} Mode"].default_value = int(self.action == "KEEP")
        else:
            cut = cut_object(ob, self.slot)
            if cut is None:
                self.report({"WARNING"}, "This cut's shape is gone: remove the cut")
                return {"CANCELLED"}
            vl = context.view_layer
            for o in vl.objects:
                o.select_set(False)
            cut.hide_set(False)
            cut.select_set(True)
            vl.objects.active = cut
        return {"FINISHED"}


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
          ("sun", "Light and Shadow", ("Light Angle", "Light Height", "Shadow Softness", "Shadow Strength",
                                       "Own Light", "Own Light Color")),
          ("anim", "Animation", ("Morph", "Morph Speed", "Spin")),
          ("cut", "Cut Shapes", ()))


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
        if key == "sun":
            b.operator(B4D_OT_fractal_match_sun.bl_idname, icon="LIGHT_SUN")
        if key == "cut":
            _cut_page(b, ob, nd)
        if key == "anim" and tid in TYPES:
            r = b.row()
            r.enabled = False
            r.label(text=f"Morph sways the {TYPES[tid]['morph']}", icon="INFO")
    r = c.row()
    r.enabled = False
    r.label(text="Fly the camera in: the detail keeps coming", icon="INFO")


def _cut_page(b, ob, nd):
    if "Cut 1 Shape" not in nd.inputs:
        b.label(text="Add this fractal again from Presets > Fractals to cut shapes", icon="INFO")
        return
    slots = cut_slots(ob)
    r = b.row(align=True)
    r.enabled = len(slots) < CUTS
    for k, l, ic in CUT_SHAPES:
        r.operator(B4D_OT_fractal_add_cut.bl_idname, text=l, icon=ic).shape = k
    for i, shape, cut in slots:
        box = b.box().column(align=True)
        h = box.row(align=True)
        ic = dict((k, c) for k, _, c in CUT_SHAPES).get(shape, "QUESTION")
        if cut is not None:
            op = h.operator(B4D_OT_fractal_cut.bl_idname, text=cut.name, icon=ic, emboss=False)
        else:
            h.label(text="(its shape was deleted)", icon="ERROR")
            op = None
        if op is not None:
            op.slot, op.action = i, "SELECT"
        op = h.operator(B4D_OT_fractal_cut.bl_idname, text="", icon="X", emboss=False)
        op.slot, op.action = i, "REMOVE"
        if cut is not None and not cut_ok(ob, cut):
            w = box.row(align=True)
            w.alert = True
            w.label(text="Not a plain child of the fractal", icon="ERROR")
            op = w.operator(B4D_OT_fractal_cut.bl_idname, text="Fix")
            op.slot, op.action = i, "FIX"
        mode = nd.inputs[f"Cut {i} Mode"].default_value
        r = box.row(align=True)
        for n, (act, label) in enumerate((("AWAY", CUT_MODES[0]), ("KEEP", CUT_MODES[1]))):
            op = r.operator(B4D_OT_fractal_cut.bl_idname, text=label, depress=mode == n)
            op.slot, op.action = i, act
    s = nd.inputs.get(CUT_SOFT)
    if slots and s is not None:
        b.prop(s, "default_value", text="Softness")
    r = b.row()
    r.enabled = False
    r.label(text="Move, turn and scale a shape to move its cut", icon="INFO")


def _size_get(self):
    return max(self.scale) * 2.0


def _size_set(self, value):
    self.scale = (value / 2.0,) * 3


_CLASSES = (B4D_OT_fractal_match_sun, B4D_OT_fractal_add_cut, B4D_OT_fractal_cut)


def register():
    P = bpy.props
    O = bpy.types.Object
    O.b4d_fractal_type = P.EnumProperty(
        name="Type", items=_type_items, get=_type_get, set=_type_set,
        description="Which fractal: its own shape controls follow; colours and glow carry over")
    O.b4d_fractal_size = P.FloatProperty(
        name="Size", get=_size_get, set=_size_set, min=0.001, soft_max=100.0, unit="LENGTH",
        description="How big the fractal's cube is in the scene (its Scale)")
    for c in _CLASSES:
        bpy.utils.register_class(c)
    kinds.add(KIND, LABEL, ICON, create=_create, tabs=[("FRACTAL", "Fractal")], pages={"FRACTAL": page},
              titles={"FRACTAL": LABEL},
              describe="An endless 3D fractal drawn by the material: fly the camera in for more detail")


def unregister():
    for n in ("b4d_fractal_type", "b4d_fractal_size"):
        if hasattr(bpy.types.Object, n):
            delattr(bpy.types.Object, n)
    kinds.KINDS.pop(KIND, None)
    for c in reversed(_CLASSES):
        if getattr(c, "is_registered", False):
            bpy.utils.unregister_class(c)
