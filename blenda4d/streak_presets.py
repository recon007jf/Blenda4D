# SPDX-License-Identifier: GPL-3.0-or-later
"""Light Streak presets: a glowing comet of light that travels along a spline (Asset Browser > Presets > Light Streaks).

A Light Streak is one object. Its Geometry Nodes engine ("Blenda Light Streak") lays short, overlapping boxes along the
spline, each turned along it, and gives every box a few numbers of its own: how bright it is and its colour. One shared
volume material works out the light inside each box from the box's own coordinates: bright on the centre line, falling
off smoothly to the box's sides and fading out towards its two neighbours, so the boxes blend into one smooth tube that
bends with the spline. Nothing is turned into voxels, so it stays quick to change and to render.

Travel moves it along the spline (keyframe it), Length may run past the spline's ends, and strands can wind round the
centre line (braided, curled). Every control is an input of the object's Geometry Nodes modifier, and the colours are
too, so linked copies (Alt+D) share the material yet keep their own colours and travel. No handlers and no drivers:
the file plays the same in plain Blender."""
import math
import os

import bpy
from mathutils import Matrix, Vector

from . import kinds

KIND = "light_streak"
LABEL = "Light Streak"
ICON = "SHADERFX"
FOLDER = "Presets/Light Streaks"
LIBRARY = "@presets"
TYPE = "presets"
PREVIEWS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "presets")
ENGINE = "Blenda Light Streak"
MATERIAL = "Blenda Light Streak"
VERSION = 4

# The engine's inputs: (name, socket type, default, min, max, tooltip). The page shows them in PAGE's order.
INPUTS = (
    ("Path", "NodeSocketObject", None, None, None, "The spline the streak travels along"),
    ("Travel", "NodeSocketFloat", 0.5, -1.0, 2.0,
     "Where the streak is along its path: at 0 its head is at the path's start, at 1 its tail has left the end. "
     "Keyframe it to make it fly"),
    ("Length", "NodeSocketFloat", 0.4, 0.0, 4.0,
     "How long the streak is, as a share of the path (1 is the whole path; more runs past its ends)"),
    ("Head Fade", "NodeSocketFloat", 0.15, 0.0, 1.0, "How softly the front fades in, as a share of the length"),
    ("Tail Fade", "NodeSocketFloat", 0.6, 0.0, 1.0, "How softly the tail fades out, as a share of the length"),
    ("End Fade", "NodeSocketFloat", 0.05, 0.0, 0.5,
     "How softly the streak fades where the path starts and ends, as a share of the path"),
    ("Thickness", "NodeSocketFloat", 0.12, 0.0, 2.0, "The radius of the centre beam"),
    ("Taper", "NodeSocketFloat", 0.4, 0.0, 1.0, "How much thinner the tail is than the head"),
    ("Brightness", "NodeSocketFloat", 20.0, 0.0, 500.0, "How much light the centre beam gives"),
    ("Hot Core", "NodeSocketFloat", 0.6, 0.0, 1.0, "How white-hot the middle of the beam is"),
    ("Head Color", "NodeSocketColor", (1.0, 0.85, 0.5, 1.0), None, None, "The colour at the front"),
    ("Middle Color", "NodeSocketColor", (1.0, 0.35, 0.08, 1.0), None, None, "The colour halfway along"),
    ("Tail Color", "NodeSocketColor", (0.5, 0.05, 0.6, 1.0), None, None, "The colour at the tail"),
    ("Strands", "NodeSocketInt", 0, 0, 16, "How many strands wind round the centre beam"),
    ("Strand Thickness", "NodeSocketFloat", 0.04, 0.0, 1.0, "The radius of each strand"),
    ("Strand Brightness", "NodeSocketFloat", 12.0, 0.0, 500.0, "How much light each strand gives"),
    ("Spread", "NodeSocketFloat", 0.15, 0.0, 5.0, "How far the strands are from the centre line"),
    ("Twist", "NodeSocketFloat", 2.0, -50.0, 50.0, "How many turns the strands make round the centre, head to tail"),
    ("Curl", "NodeSocketFloat", 0.0, 0.0, 5.0, "How much the strands wander off in loose curls"),
    ("Wavelength", "NodeSocketFloat", 1.0, 0.01, 20.0, "How long one curl is"),
    ("Smoothness", "NodeSocketFloat", 1.0, 0.25, 4.0,
     "How many pieces the streak is laid out in: more follows tight bends better, fewer is quicker"),
)

PAGE = ("Path", None, "Travel", "Length", "Head Fade", "Tail Fade", "End Fade", None,
        "Thickness", "Taper", "Brightness", "Hot Core", None, "Head Color", "Middle Color", "Tail Color", None,
        "Strands", "Strand Thickness", "Strand Brightness", "Spread", "Twist", "Curl", "Wavelength", None,
        "Smoothness")

# --- the presets ---------------------------------------------------------------------------------------------------
PRESETS = {
    "streak_comet": {
        "name": "Comet",
        "description": "A white-hot head with a long glowing tail that cools from gold to violet as it flies along "
                       "a spline. Drop it on a spline to use that path",
        "tags": ("comet", "streak", "light", "trail", "glow", "magic", "path"),
        "values": {"Length": 0.45, "Head Fade": 0.08, "Tail Fade": 0.8, "Thickness": 0.14, "Taper": 0.7,
                   "Brightness": 20.0, "Hot Core": 0.8, "Head Color": (1.0, 0.85, 0.55, 1.0),
                   "Middle Color": (1.0, 0.4, 0.08, 1.0), "Tail Color": (0.45, 0.06, 0.7, 1.0),
                   "Strands": 2, "Strand Thickness": 0.035, "Strand Brightness": 12.0, "Spread": 0.18,
                   "Twist": 1.5},
    },
    "streak_energy_braid": {
        "name": "Energy Braid",
        "description": "Three strands of blue energy braided tightly round a bright core",
        "tags": ("energy", "braid", "strands", "magic", "spell", "beam", "streak", "light"),
        "values": {"Length": 0.55, "Head Fade": 0.1, "Tail Fade": 0.5, "Thickness": 0.06, "Taper": 0.3,
                   "Brightness": 14.0, "Hot Core": 0.7, "Head Color": (0.75, 0.95, 1.0, 1.0),
                   "Middle Color": (0.1, 0.55, 1.0, 1.0), "Tail Color": (0.25, 0.05, 0.9, 1.0),
                   "Strands": 3, "Strand Thickness": 0.045, "Strand Brightness": 16.0, "Spread": 0.2,
                   "Twist": 6.0},
    },
    "streak_neon_ribbon": {
        "name": "Neon Trail",
        "description": "A soft, wide pink-to-blue trail of light, long enough to fill the whole path",
        "tags": ("neon", "trail", "ribbon", "soft", "light", "streak", "motion"),
        "values": {"Length": 1.1, "Head Fade": 0.2, "Tail Fade": 0.7, "End Fade": 0.08, "Thickness": 0.22,
                   "Taper": 0.5, "Brightness": 7.0, "Hot Core": 0.35, "Head Color": (1.0, 0.45, 0.85, 1.0),
                   "Middle Color": (0.85, 0.1, 0.6, 1.0), "Tail Color": (0.1, 0.25, 1.0, 1.0), "Strands": 0},
    },
    "streak_plasma_swirl": {
        "name": "Plasma Swirl",
        "description": "Six loose, curling strands of green plasma swirling round a thin beam",
        "tags": ("plasma", "swirl", "curl", "strands", "energy", "streak", "light", "magic"),
        "values": {"Length": 0.5, "Head Fade": 0.12, "Tail Fade": 0.6, "Thickness": 0.05, "Taper": 0.4,
                   "Brightness": 10.0, "Hot Core": 0.6, "Head Color": (0.85, 1.0, 0.7, 1.0),
                   "Middle Color": (0.2, 1.0, 0.45, 1.0), "Tail Color": (0.0, 0.35, 0.5, 1.0),
                   "Strands": 6, "Strand Thickness": 0.03, "Strand Brightness": 10.0, "Spread": 0.25,
                   "Twist": 3.0, "Curl": 0.25, "Wavelength": 1.2, "Smoothness": 1.5},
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


# --- a little help for building node trees -------------------------------------------------------------------------
class _Tree:
    def __init__(self, tree):
        self.t = tree
        self.x = 0

    def node(self, kind, inputs=None, **props):
        n = self.t.nodes.new(kind)
        n.location = (self.x, 0)
        self.x += 30
        for k, v in props.items():
            setattr(n, k, v)
        for k, v in (inputs or {}).items():
            self.put(n.inputs[k], v)
        return n

    def put(self, sock, v):
        if v is None:
            return
        if isinstance(v, bpy.types.NodeSocket):
            self.t.links.new(v, sock)
        elif isinstance(v, bpy.types.Node):
            self.t.links.new(v.outputs[0], sock)
        else:
            sock.default_value = v

    def math(self, op, a, b=None, c=None, clamp=False):
        n = self.node("ShaderNodeMath", operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b, c)):
            self.put(n.inputs[i], v)
        return n.outputs[0]

    def vmath(self, op, a, b=None, scale=None):
        n = self.node("ShaderNodeVectorMath", operation=op)
        self.put(n.inputs[0], a)
        self.put(n.inputs[1], b)
        if scale is not None:
            self.put(n.inputs["Scale"], scale)
        out = n.outputs["Value"] if op in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else n.outputs["Vector"]
        return out

    def smooth(self, edge0, edge1, v):
        """0 at edge0, 1 at edge1, smoothly (either way round)."""
        n = self.node("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP", clamp=True)
        self.put(n.inputs["Value"], v)
        self.put(n.inputs["From Min"], edge0)
        self.put(n.inputs["From Max"], edge1)
        return n.outputs["Result"]

    @staticmethod
    def by_id(socks, ident):
        return next(s for s in socks if s.identifier == ident)

    def mix_color(self, f, a, b):
        n = self.node("ShaderNodeMix", data_type="RGBA", clamp_factor=True)
        self.put(self.by_id(n.inputs, "Factor_Float"), f)
        self.put(self.by_id(n.inputs, "A_Color"), a)
        self.put(self.by_id(n.inputs, "B_Color"), b)
        return n.outputs[2]

    def mix(self, f, a, b):
        n = self.node("ShaderNodeMix", data_type="FLOAT", clamp_factor=False)
        self.put(self.by_id(n.inputs, "Factor_Float"), f)
        self.put(self.by_id(n.inputs, "A_Float"), a)
        self.put(self.by_id(n.inputs, "B_Float"), b)
        return n.outputs[0]


def _store(T, geo, name, value, kind):
    n = T.node("GeometryNodeStoreNamedAttribute", data_type=kind, domain="POINT")
    T.put(n.inputs["Geometry"], geo)
    n.inputs["Name"].default_value = name
    T.put(n.inputs["Value"], value)
    return n.outputs[0]


def _named(T, name, kind="FLOAT"):
    n = T.node("GeometryNodeInputNamedAttribute", data_type=kind)
    n.inputs["Name"].default_value = name
    return n.outputs["Attribute"]


# --- the engine ----------------------------------------------------------------------------------------------------
def engine():
    """The Geometry Nodes group that lays the streak's boxes along its path (made once per file)."""
    g = bpy.data.node_groups.get(ENGINE)
    if g is not None and g.get("b4d_version") == VERSION:
        return g
    if g is None:
        g = bpy.data.node_groups.new(ENGINE, "GeometryNodeTree")
    g.nodes.clear()
    g.interface.clear()
    g["b4d_version"] = VERSION
    g.is_modifier = True
    g.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    for name, st, dv, lo, hi, tip in INPUTS:
        s = g.interface.new_socket(name, in_out="INPUT", socket_type=st)
        s.description = tip
        if dv is not None:
            s.default_value = dv
        if lo is not None:
            s.min_value, s.max_value = lo, hi
    if g.interface.items_tree.get("Path"):
        pass
    T = _Tree(g)
    gi = T.node("NodeGroupInput")
    go = T.node("NodeGroupOutput")
    I = gi.outputs.get

    # the path, in the streak's own space
    info = T.node("GeometryNodeObjectInfo", {"Object": I("Path")}, transform_space="RELATIVE")
    path = info.outputs["Geometry"]
    total = T.node("GeometryNodeCurveLength", {"Curve": path}).outputs[0]

    # where the head and the tail are, as shares of the path
    L = T.math("MAXIMUM", I("Length"), 0.0001)
    head = T.math("MULTIPLY", I("Travel"), T.math("ADD", L, 1.0))
    tail = T.math("SUBTRACT", head, L)
    a = T.math("MAXIMUM", tail, 0.0, clamp=False)
    a = T.math("MINIMUM", a, 1.0)
    b = T.math("MINIMUM", head, 1.0)
    b = T.math("MAXIMUM", b, 0.0)
    seen = T.math("SUBTRACT", b, a)                       # the share of the path that shows

    trim = T.node("GeometryNodeTrimCurve", {"Curve": path}, mode="FACTOR")
    T.put(trim.inputs["Start"], a)
    T.put(trim.inputs["End"], b)
    # pieces: about two per thickness of the thinnest part shown, times Smoothness
    thin = T.math("MINIMUM", I("Thickness"),
                  T.node("GeometryNodeSwitch", {"Switch": T.math("GREATER_THAN", I("Strands"), 0.5),
                                                "False": 1e6, "True": I("Strand Thickness")},
                         input_type="FLOAT").outputs[0])
    thin = T.math("MAXIMUM", thin, 0.005)
    count = T.math("DIVIDE", T.math("MULTIPLY", T.math("MULTIPLY", seen, total), I("Smoothness")),
                   T.math("MULTIPLY", thin, 3.0))
    count = T.math("MINIMUM", T.math("CEIL", count), 1500.0)
    count = T.math("MAXIMUM", count, 2.0)
    res = T.node("GeometryNodeResampleCurve", {"Curve": trim.outputs[0]})
    res.inputs["Mode"].default_value = "Count"
    T.put(res.inputs["Count"], count)
    spine = res.outputs[0]

    # each point's place: u along the path, g along the streak (0 tail, 1 head)
    fac = T.node("GeometryNodeSplineParameter").outputs["Factor"]
    u = T.mix(fac, a, b)
    gpos = T.math("DIVIDE", T.math("SUBTRACT", u, tail), L)
    spine = _store(T, spine, "b4d_g", gpos, "FLOAT")
    spine = _store(T, spine, "b4d_u", u, "FLOAT")
    G = _named(T, "b4d_g")
    U = _named(T, "b4d_u")

    # strands: copies of the centre line, wound round it
    dup = T.node("GeometryNodeDuplicateElements", {"Geometry": spine, "Amount": I("Strands")}, domain="SPLINE")
    k = dup.outputs["Duplicate Index"]
    tangent = T.node("GeometryNodeInputTangent").outputs[0]
    normal = T.node("GeometryNodeInputNormal").outputs[0]
    binormal = T.vmath("CROSS_PRODUCT", tangent, normal)
    turn = T.math("ADD", T.math("DIVIDE", k, T.math("MAXIMUM", I("Strands"), 1.0)),
                  T.math("MULTIPLY", I("Twist"), T.math("SUBTRACT", 1.0, G)))
    ang = T.math("MULTIPLY", turn, 2 * math.pi)
    radial = T.vmath("ADD", T.vmath("SCALE", normal, scale=T.math("COSINE", ang)),
                     T.vmath("SCALE", binormal, scale=T.math("SINE", ang)))
    taper = T.math("SUBTRACT", 1.0, T.math("MULTIPLY", I("Taper"), T.math("SUBTRACT", 1.0, G)))
    off = T.vmath("SCALE", radial, scale=T.math("MULTIPLY", I("Spread"), taper))
    pos = T.node("GeometryNodeInputPosition").outputs[0]
    nz = T.node("ShaderNodeTexNoise", {"Vector": T.vmath("SCALE", pos, scale=T.math("DIVIDE", 1.0,
                                                          T.math("MAXIMUM", I("Wavelength"), 0.01))),
                                       "W": k, "Scale": 1.0, "Detail": 1.0}, noise_dimensions="4D")
    curl = T.vmath("SCALE", T.vmath("SUBTRACT", nz.outputs["Color"], (0.5, 0.5, 0.5)),
                   scale=T.math("MULTIPLY", I("Curl"), 2.0))
    off = T.vmath("ADD", off, curl)
    strands = T.node("GeometryNodeSetPosition", {"Geometry": dup.outputs[0], "Offset": off}).outputs[0]
    strands = _store(T, strands, "b4d_r", T.math("MULTIPLY", I("Strand Thickness"), T.math("MULTIPLY", taper, 3.0)),
                     "FLOAT")
    strands = _store(T, strands, "b4d_k", I("Strand Brightness"), "FLOAT")
    spine = _store(T, spine, "b4d_r", T.math("MULTIPLY", I("Thickness"), T.math("MULTIPLY", taper, 3.0)), "FLOAT")
    spine = _store(T, spine, "b4d_k", I("Brightness"), "FLOAT")
    join = T.node("GeometryNodeJoinGeometry")
    T.put(join.inputs[0], strands)
    T.put(join.inputs[0], spine)
    geo = join.outputs[0]

    # brightness and colour of each piece: soft at the head, the tail and the path's ends
    fade = T.math("MULTIPLY", T.smooth(0.0, T.math("MAXIMUM", I("Tail Fade"), 0.0001), G),
                  T.smooth(1.0, T.math("SUBTRACT", 1.0, T.math("MAXIMUM", I("Head Fade"), 0.0001)), G))
    ends = T.math("MULTIPLY", T.smooth(0.0, T.math("MAXIMUM", I("End Fade"), 0.0001), U),
                  T.smooth(1.0, T.math("SUBTRACT", 1.0, T.math("MAXIMUM", I("End Fade"), 0.0001)), U))
    live = T.math("MULTIPLY", T.math("GREATER_THAN", head, 0.0), T.math("LESS_THAN", tail, 1.0))
    glow = T.math("MULTIPLY", T.math("MULTIPLY", fade, ends), T.math("MULTIPLY", live, _named(T, "b4d_k")))
    col = T.mix_color(T.math("MULTIPLY", G, 2.0, clamp=True), I("Tail Color"), I("Middle Color"))
    col = T.mix_color(T.math("SUBTRACT", T.math("MULTIPLY", G, 2.0), 1.0, clamp=True), col, I("Head Color"))
    geo = _store(T, geo, "b4d_glow", glow, "FLOAT")
    geo = _store(T, geo, "b4d_color", col, "FLOAT_COLOR")
    geo = _store(T, geo, "b4d_core", I("Hot Core"), "FLOAT")

    # one box per point, turned along the line: as long as two pieces, as wide as the line is thick
    sl = T.node("GeometryNodeSplineLength")
    step = T.math("DIVIDE", sl.outputs["Length"], T.math("MAXIMUM", T.math("SUBTRACT", sl.outputs["Point Count"],
                                                                             1.0), 1.0))
    r = _named(T, "b4d_r")
    scale = T.node("ShaderNodeCombineXYZ", {"X": T.math("MAXIMUM", step, 0.0001), "Y": r, "Z": r})
    rot = T.node("FunctionNodeAlignRotationToVector", {"Vector": tangent}, axis="X")
    keep = T.math("GREATER_THAN", T.math("MULTIPLY", _named(T, "b4d_glow"), r), 0.0)
    # (an eight-sided tube piece along X, just wide enough for the round light inside it: a round tube in Solid view)
    cyl = T.node("GeometryNodeMeshCylinder", {"Vertices": 8, "Radius": 1.0 / math.cos(math.pi / 8), "Depth": 2.0},
                 fill_type="NGON")
    box = T.node("GeometryNodeTransform", {"Geometry": cyl.outputs["Mesh"], "Rotation": (0.0, math.pi / 2, 0.0)})
    inst = T.node("GeometryNodeInstanceOnPoints", {"Points": geo, "Selection": keep, "Instance": box.outputs[0],
                                                     "Rotation": rot.outputs[0], "Scale": scale.outputs[0]})
    sm = T.node("GeometryNodeSetMaterial", {"Geometry": inst.outputs[0]})
    sm.inputs["Material"].default_value = material()
    T.put(go.inputs[0], sm.outputs[0])
    return g


def material():
    """The one volume material every streak shares: it reads each box's own brightness and colour."""
    m = bpy.data.materials.get(MATERIAL)
    if m is not None and m.get("b4d_version") == VERSION:
        return m
    if m is None:
        m = bpy.data.materials.new(MATERIAL)
    m["b4d_version"] = VERSION
    m.use_nodes = True
    m.diffuse_color = (1.0, 0.86, 0.62, 1.0)            # how Solid view shows the streak's pieces
    nt = m.node_tree
    nt.nodes.clear()
    T = _Tree(nt)
    out = T.node("ShaderNodeOutputMaterial")
    tc = T.node("ShaderNodeTexCoord")
    xyz = T.node("ShaderNodeSeparateXYZ", {"Vector": tc.outputs["Object"]})
    x, y, z = xyz.outputs

    def attr(name):
        n = T.node("ShaderNodeAttribute", attribute_type="INSTANCER", attribute_name=name)
        return n

    # fade towards the neighbouring boxes (the overlapping boxes add up to one even line)...
    along = T.math("SUBTRACT", 1.0, T.math("ABSOLUTE", x), clamp=True)
    # ...and across: a bright line (the Thickness is a third of the box's half-width) in a soft halo of glow
    r2 = T.math("ADD", T.math("MULTIPLY", y, y), T.math("MULTIPLY", z, z))
    edge = T.math("SUBTRACT", 1.0, r2, clamp=True)           # nothing at the box's sides
    line = T.math("EXPONENT", T.math("MULTIPLY", r2, -10.0))
    halo = T.math("MULTIPLY", T.math("EXPONENT", T.math("MULTIPLY", r2, -3.0)), 0.2)
    side = T.math("MULTIPLY", T.math("ADD", line, halo), edge)
    core = T.math("EXPONENT", T.math("MULTIPLY", r2, -40.0))
    glow = attr("b4d_glow")
    strength = T.math("MULTIPLY", T.math("MULTIPLY", along, side), glow.outputs["Fac"])
    hot = T.math("MULTIPLY", core, attr("b4d_core").outputs["Fac"])
    color = T.mix_color(hot, attr("b4d_color").outputs["Color"], (1.0, 1.0, 1.0, 1.0))
    em = T.node("ShaderNodeEmission", {"Color": color, "Strength": strength})
    T.put(out.inputs["Volume"], em.outputs[0])
    return m


def _input_id(mod, name):
    item = mod.node_group.interface.items_tree.get(name) if mod.node_group else None
    return item.identifier if item is not None else None


def modifier(ob):
    return next((m for m in ob.modifiers if m.type == "NODES" and m.node_group is not None
                 and m.node_group.name.startswith(ENGINE)), None)


def slot(ob, name):
    """(owner, attribute) of one of the streak's inputs, for drawing, setting and keyframing; None if it has none."""
    from .primitives import input_slot
    mod = modifier(ob)
    ident = _input_id(mod, name) if mod is not None else None
    return input_slot(mod, ident) if ident is not None else None


def set_input(ob, name, value):
    s = slot(ob, name)
    if s is None:
        return
    owner, attr = s
    value = tuple(value) if isinstance(value, (tuple, list)) else value
    if attr == "value":
        owner.value = value
    else:
        owner[attr[2:-2]] = value
    ob.update_tag()                                   # (set from Python, the modifier is not re-run by itself)


def get_input(ob, name):
    s = slot(ob, name)
    if s is None:
        return None
    owner, attr = s
    return owner.value if attr == "value" else owner[attr[2:-2]]


# --- making one ----------------------------------------------------------------------------------------------------
def _standin_path(context, name):
    """A sweeping path to fly along, when the preset is dropped into empty space."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("BEZIER")
    # a rising swirl: one and a quarter turns round the spot it was dropped on, 3 m across
    pts = [(2.6 * math.cos(a), 2.6 * math.sin(a), 0.4 + 2.2 * i / 7)
           for i, a in ((i, -math.pi * 0.6 + i * math.tau * 1.25 / 7) for i in range(8))]
    sp.bezier_points.add(len(pts) - 1)
    for bp, p in zip(sp.bezier_points, pts):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    ob = bpy.data.objects.new(name, cu)
    context.collection.objects.link(ob)
    return ob


def create(context, pid=None, location=None, path=None):
    """A Light Streak (preset pid, else the plain one) on path, else on a new stand-in path at location."""
    from .primitives import tidy_name
    p = PRESETS.get(pid) or {"name": LABEL, "values": {}}
    sc = context.scene
    where = Vector(location) if location is not None else sc.cursor.location.copy()
    me = bpy.data.meshes.new(p["name"])
    ob = bpy.data.objects.new(p["name"], me)
    ob["b4d_type"] = KIND
    if pid:
        ob["b4d_streak_preset"] = pid
    context.collection.objects.link(ob)
    tidy_name(ob)
    me.materials.append(material())
    mod = ob.modifiers.new("Light Streak", "NODES")
    mod.node_group = engine()
    if path is None:
        ob.location = where
        path = _standin_path(context, ob.name + " Path")
        path.parent = ob
        tidy_name(path)
    else:
        ob.matrix_world = path.matrix_world.copy()
    set_input(ob, "Path", path)
    for k, v in p["values"].items():
        set_input(ob, k, v)
    # it flies along the path over the scene's frames (Travel keyframed: plain Blender plays it back)
    owner, attr = slot(ob, "Travel")
    fs, fe = sc.frame_start, sc.frame_end
    for fr, v in ((fs, 0.0), (fe, 1.0)):
        set_input(ob, "Travel", v)
        owner.keyframe_insert(attr, frame=fr)
    if ob.animation_data and ob.animation_data.action:
        _linear(ob.animation_data.action)
    render_settings(sc)
    ob.update_tag()
    return ob


def render_settings(sc):
    """Volumes that render quickly and sharply: Cycles marches through them in steps (Biased volumes, about sixteen
    times quicker here, with the same look), and EEVEE's volume grid is made fine enough for thin strands."""
    cy = getattr(sc, "cycles", None)
    if cy is not None and hasattr(cy, "volume_biased"):
        cy.volume_biased = True
    ee = sc.eevee
    if int(ee.volumetric_tile_size) > 2:
        ee.volumetric_tile_size = "2"
    ee.volumetric_samples = max(ee.volumetric_samples, 128)


def _linear(action):
    """Even speed along the path."""
    try:
        curves = action.fcurves
    except AttributeError:                            # layered actions (Blender 4.4 and later)
        curves = [fc for layer in action.layers for strip in layer.strips
                  for bag in strip.channelbags for fc in bag.fcurves]
    for fc in curves:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"


def place(context, a, location=None, target=None):
    """The Asset Browser's drop: onto a spline, the streak flies along it; into space, it brings a path of its own."""
    path = target if target is not None and target.type == "CURVE" else None
    ob = create(context, a["id"], location=location, path=path)
    vl = context.view_layer
    for o in vl.objects:
        o.select_set(False)
    ob.select_set(True)
    vl.objects.active = ob
    return ob


# --- the Attribute Manager page ------------------------------------------------------------------------------------
def page(col, ob):
    mod = modifier(ob)
    if mod is None:
        col.label(text="This streak's engine was taken off", icon="ERROR")
        return
    c = col.column()
    for name in PAGE:
        if name is None:
            c.separator()
            continue
        s = slot(ob, name)
        if s is None:
            continue
        r = c.row()
        if name in ("Strand Thickness", "Strand Brightness", "Spread", "Twist", "Curl", "Wavelength"):
            r.active = (get_input(ob, "Strands") or 0) > 0
        r.prop(s[0], s[1], text=name)
    if get_input(ob, "Path") is None:
        r = c.row(); r.enabled = False
        r.label(text="Pick a spline for it to travel along", icon="INFO")
    sc = bpy.context.scene
    c.separator()
    c.label(text="Rendering (whole scene)")
    if hasattr(getattr(sc, "cycles", None), "volume_biased"):
        c.prop(sc.cycles, "volume_biased", text="Fast Volumes (Cycles)")
    c.prop(sc.eevee, "volumetric_tile_size", text="Volume Detail (EEVEE)")


def _create(context):
    return create(context)


def register():
    kinds.add(KIND, LABEL, ICON, create=_create, tabs=[("STREAK", "Streak")], pages={"STREAK": page},
              titles={"STREAK": LABEL},
              describe="A glowing streak of light that travels along a spline")


def unregister():
    kinds.KINDS.pop(KIND, None)
