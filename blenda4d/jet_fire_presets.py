# SPDX-License-Identifier: GPL-3.0-or-later
"""Jet Fire presets: a jet afterburner or rocket plume from the Asset Browser's Presets tab (Presets > Jet Fire).

No simulation: the plume is a few nested glowing shapes made by one Geometry Nodes group ("Blenda Jet Fire") on a
single object. A pointed core, a wider outer glow, a row of shock diamonds with flat discs across the flow (so the
plume still reads from behind) and a bright orb at the nozzle. Each shape fades at its edges by the angle it is seen
at (Layer Weight), so together they look like a glowing gas, and a noise texture streams along the plume.

Every control is an input of the object's node modifier (Throttle, Length, Width, the colours, the number of shock
diamonds, pulse and flow), so it can be keyframed, and the flicker and flow run on the scene's time inside the nodes.
The saved file plays the same in plain Blender with no add-on: no scripts, no drivers. The plume leaves the nozzle (the
object's origin) along its local -Z axis."""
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
MATERIAL = "Blenda Jet Fire"
VERSION = 1

# The node group's inputs: (name, socket type, default, min, max, tooltip). The page shows them in this order.
INPUTS = (
    ("Throttle", "NodeSocketFloat", 1.0, 0.0, 1.0,
     "How hard the engine burns: 0 is off, 1 full power (the plume grows, brightens, and the outer glow and shock "
     "diamonds come in). Keyframe it to light the engine up or shut it down"),
    ("Shape", "NodeSocketMenu", "Jet", None, None,
     "Jet: a long, tight afterburner flame. Rocket: a fuller plume that widens as it goes"),
    ("Length", "NodeSocketFloat", 4.0, 0.05, 1000.0, "How long the plume is at full throttle"),
    ("Width", "NodeSocketFloat", 0.5, 0.01, 100.0, "The plume's radius at the nozzle"),
    ("Core Color", "NodeSocketColor", (1.0, 0.62, 0.28, 1.0), None, None, "The colour of the hot, pointed core"),
    ("Outer Color", "NodeSocketColor", (0.18, 0.35, 1.0, 1.0), None, None, "The colour of the wide outer glow"),
    ("Diamond Color", "NodeSocketColor", (1.0, 0.75, 0.45, 1.0), None, None,
     "The colour of the shock diamonds (the bright knots along the flame)"),
    ("Diamonds", "NodeSocketInt", 5, 0, 12, "How many shock diamonds the plume has (0 for none)"),
    ("Brightness", "NodeSocketFloat", 1.0, 0.0, 20.0, "How brightly the whole plume glows"),
    ("Pulse Speed", "NodeSocketFloat", 6.0, 0.0, 60.0, "How fast the flame flickers (flickers a second, roughly)"),
    ("Pulse Amount", "NodeSocketFloat", 0.15, 0.0, 1.0, "How much the flame's length and glow flicker"),
    ("Flow Speed", "NodeSocketFloat", 12.0, 0.0, 200.0,
     "How fast the streaks in the flame stream away from the nozzle, in metres a second"),
)

PRESETS = {
    "jet_afterburner": {
        "name": "Afterburner",
        "description": "A jet engine's afterburner: an orange core in a blue glow with a row of shock diamonds. "
                       "Lies along the X axis; drop it on the engine's nozzle",
        "tags": ("jet", "afterburner", "engine", "exhaust", "flame", "fighter", "thrust", "shock diamonds"),
        "values": {"Shape": "Jet", "Length": 4.0, "Width": 0.5, "Diamonds": 5,
                   "Core Color": (1.0, 0.55, 0.22, 1.0), "Outer Color": (0.16, 0.32, 1.0, 1.0),
                   "Diamond Color": (1.0, 0.72, 0.42, 1.0), "Pulse Speed": 8.0, "Pulse Amount": 0.12,
                   "Flow Speed": 14.0, "Brightness": 1.0},
        "rotation": (0.0, -math.pi / 2, 0.0),         # the plume goes along +X
        "lift": 1.6,                                  # widths above the drop point
    },
    "jet_rocket": {
        "name": "Rocket Plume",
        "description": "A rocket engine's plume: a white-hot core in a widening orange flame. Points down; drop it "
                       "on the rocket's nozzle",
        "tags": ("rocket", "engine", "plume", "exhaust", "flame", "launch", "thrust", "booster"),
        "values": {"Shape": "Rocket", "Length": 6.0, "Width": 0.6, "Diamonds": 3,
                   "Core Color": (1.0, 0.82, 0.55, 1.0), "Outer Color": (1.0, 0.42, 0.08, 1.0),
                   "Diamond Color": (1.0, 0.9, 0.7, 1.0), "Pulse Speed": 10.0, "Pulse Amount": 0.18,
                   "Flow Speed": 20.0, "Brightness": 0.8},
        "rotation": (0.0, 0.0, 0.0),                  # the plume goes down
        "lift": "length",                             # its tail at the drop point
    },
    "jet_ion": {
        "name": "Blue Thruster",
        "description": "A spaceship's thruster: a cool white-blue core in a violet glow with tight shock diamonds. "
                       "Lies along the X axis; drop it on the engine",
        "tags": ("thruster", "spaceship", "sci-fi", "ion", "engine", "blue", "exhaust", "plasma"),
        "values": {"Shape": "Jet", "Length": 2.5, "Width": 0.35, "Diamonds": 7,
                   "Core Color": (0.55, 0.75, 1.0, 1.0), "Outer Color": (0.42, 0.16, 1.0, 1.0),
                   "Diamond Color": (0.75, 0.88, 1.0, 1.0), "Pulse Speed": 14.0, "Pulse Amount": 0.06,
                   "Flow Speed": 10.0, "Brightness": 0.9},
        "rotation": (0.0, -math.pi / 2, 0.0),
        "lift": 1.6,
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


# --- the node group --------------------------------------------------------------------------------------------------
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
            sock.default_value = v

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

    def add(self, a, b):
        return self.math("ADD", a, b)

    def lerp(self, a, b, k):
        """a + (b - a) k, for numbers a and b."""
        return self.math("MULTIPLY_ADD", k, b - a, a)

    def smooth(self, v, lo, hi):
        n = self.node("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP", clamp=True)
        self.put(n.inputs["Value"], v)
        n.inputs["From Min"].default_value = lo
        n.inputs["From Max"].default_value = hi
        return n.outputs["Result"]

    def xyz(self, x, y, z):
        n = self.node("ShaderNodeCombineXYZ")
        for i, v in enumerate((x, y, z)):
            self.put(n.inputs[i], v)
        return n.outputs[0]

    def store(self, geo, name, value, data_type="FLOAT"):
        n = self.node("GeometryNodeStoreNamedAttribute", data_type=data_type, domain="POINT")
        self.put(n.inputs["Geometry"], geo)
        n.inputs["Name"].default_value = name
        self.put(n.inputs["Value"], value)
        return n.outputs[0]

    def tag(self, geo, color, glow, edge, mask=1.0):
        """What the material reads from each shape: its colour, glow, how sharply its edges fade, a soft mask."""
        geo = self.store(geo, "jf_color", color, "FLOAT_COLOR")
        geo = self.store(geo, "jf_glow", glow)
        geo = self.store(geo, "jf_edge", edge)
        return self.store(geo, "jf_mask", mask)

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


def _interface(g):
    for name, stype, default, lo, hi, tip in INPUTS:
        s = g.interface.new_socket(name, in_out="INPUT", socket_type=stype)
        s.description = tip
        if stype != "NodeSocketMenu":
            s.default_value = default
        if lo is not None:
            s.min_value, s.max_value = lo, hi
        if name == "Throttle":
            s.subtype = "FACTOR"
        elif name in ("Length", "Width"):
            s.subtype = "DISTANCE"
    g.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")


def _fill(g):
    """The plume: core, outer glow, shock diamonds with their discs, nozzle orb; then what the material reads."""
    g.nodes.clear()
    b = _Tree(g)
    gi = b.node("NodeGroupInput")
    go = b.node("NodeGroupOutput")
    inp = gi.outputs

    # Jet (0) or Rocket (1)
    ms = b.node("GeometryNodeMenuSwitch", data_type="FLOAT")
    ms.enum_items[0].name = "Jet"
    ms.enum_items[1].name = "Rocket"
    ms.inputs["Jet"].default_value = 0.0
    ms.inputs["Rocket"].default_value = 1.0
    b.put(ms.inputs["Menu"], inp["Shape"])
    rk = ms.outputs[0]

    # the flicker: slow noise on the scene's time, -1..1 times Pulse Amount (two of them, out of step)
    secs = b.node("GeometryNodeInputSceneTime").outputs["Seconds"]
    phase = b.mul(secs, inp["Pulse Speed"])

    def pulse(offset):
        n = b.node("ShaderNodeTexNoise", noise_dimensions="1D")
        b.put(n.inputs["W"], b.add(phase, offset))
        n.inputs["Scale"].default_value = 1.0
        n.inputs["Detail"].default_value = 2.0
        return b.mul(b.math("SUBTRACT", n.outputs["Fac"], 0.5), 2.0, inp["Pulse Amount"])

    p_len, p_glow = pulse(0.0), pulse(17.3)

    thr = b.math("MAXIMUM", inp["Throttle"], 0.0)
    thr = b.math("MINIMUM", thr, 1.0)
    L = b.mul(inp["Length"], b.lerp(0.3, 1.0, thr), b.add(1.0, p_len))
    W = b.mul(inp["Width"], b.lerp(0.65, 1.0, thr))
    glow = b.mul(thr, inp["Brightness"], b.add(1.0, b.mul(p_glow, 0.6)))

    # the core: pointed, short (Jet) or long (Rocket), smoothed with a Subdivision Surface
    core_len = b.mul(L, b.lerp(0.5, 0.4, rk))
    core_r = lambda t: b.mul(W, 0.5, b.math("POWER", b.math("SUBTRACT", 1.0, t), 0.55))
    core = b.tube(core_len, core_r, points=16, sides=16)
    sub = b.node("GeometryNodeSubdivisionSurface")
    b.put(sub.inputs["Mesh"], core)
    sub.inputs["Level"].default_value = 1
    core = b.tag(sub.outputs[0], inp["Core Color"], b.mul(glow, 1.5), 1.8)

    # the outer glow: nearly straight (Jet) or flaring wide (Rocket), rounded off at the end
    flare = b.lerp(0.12, 1.5, rk)

    def halo_r(t):
        grow = b.math("MULTIPLY_ADD", t, flare, 0.95)
        end = b.math("SQRT", b.math("MAXIMUM", b.math("SUBTRACT", 1.0, b.math("POWER", t, 2.2)), 0.0))
        return b.mul(W, grow, end)

    halo = b.tube(L, halo_r, points=24, sides=24, caps=False)
    halo_glow = b.mul(glow, b.smooth(thr, 0.25, 1.0), b.lerp(0.12, 0.2, rk))
    hz = b.node("ShaderNodeSeparateXYZ")
    b.put(hz.inputs[0], b.node("GeometryNodeInputPosition").outputs[0])
    h_in = b.smooth(b.math("DIVIDE", b.mul(hz.outputs["Z"], -1.0), L), 0.0, 0.1)   # it fades in off the nozzle
    halo = b.tag(halo, inp["Outer Color"], halo_glow, 1.2, h_in)

    # the shock diamonds: a row of bright spindles, smaller further out, each with a disc across the flow
    n_d = b.math("MAXIMUM", inp["Diamonds"], 1.0)
    start = b.lerp(0.1, 0.14, rk)
    span = b.lerp(0.72, 0.6, rk)
    line = b.node("GeometryNodeMeshLine", mode="OFFSET")
    b.put(line.inputs["Count"], inp["Diamonds"])
    line.inputs["Start Location"].default_value = (0.0, 0.0, 0.0)
    line.inputs["Offset"].default_value = (0.0, 0.0, 0.0)
    idx = b.node("GeometryNodeInputIndex").outputs[0]
    frac = b.math("DIVIDE", idx, n_d)                 # 0 for the first, nearly 1 for the last
    step = b.mul(L, b.math("DIVIDE", span, n_d))
    z = b.mul(-1.0, b.add(b.mul(L, start), b.mul(idx, step)))
    sp = b.node("GeometryNodeSetPosition")
    b.put(sp.inputs["Geometry"], line.outputs[0])
    b.put(sp.inputs["Position"], b.xyz(0.0, 0.0, z))
    size = b.mul(W, 0.42, b.math("MULTIPLY_ADD", frac, -0.55, 1.0))
    dfade = b.math("MULTIPLY_ADD", frac, -0.5, 1.0)  # the far ones dimmer
    pts = b.store(sp.outputs[0], "jf_dfade", dfade)

    ball = b.node("GeometryNodeMeshUVSphere")
    ball.inputs["Segments"].default_value = 16
    ball.inputs["Rings"].default_value = 10
    ball.inputs["Radius"].default_value = 1.0
    io = b.node("GeometryNodeInstanceOnPoints")
    b.put(io.inputs["Points"], pts)
    b.put(io.inputs["Instance"], ball.outputs["Mesh"])
    b.put(io.inputs["Scale"], b.xyz(size, size, b.mul(step, 0.6)))
    ri = b.node("GeometryNodeRealizeInstances")
    b.put(ri.inputs["Geometry"], io.outputs[0])
    dfa = b.node("GeometryNodeInputNamedAttribute", data_type="FLOAT")
    dfa.inputs["Name"].default_value = "jf_dfade"
    d_glow = b.mul(glow, b.smooth(thr, 0.3, 0.85), 0.7, dfa.outputs["Attribute"])
    diamonds = b.tag(ri.outputs[0], inp["Diamond Color"], d_glow, 2.6)

    disc = b.node("GeometryNodeMeshCircle", fill_type="TRIANGLE_FAN")
    disc.inputs["Vertices"].default_value = 24
    disc.inputs["Radius"].default_value = 1.0
    # soft from the middle out: the fan's centre point is 1, its rim 0
    pos = b.node("GeometryNodeInputPosition").outputs[0]
    rim = b.node("ShaderNodeVectorMath", operation="LENGTH")
    b.put(rim.inputs[0], pos)
    disc_geo = b.store(disc.outputs[0], "jf_disc", b.math("SUBTRACT", 1.0, rim.outputs["Value"], clamp=True))
    io2 = b.node("GeometryNodeInstanceOnPoints")
    b.put(io2.inputs["Points"], pts)
    b.put(io2.inputs["Instance"], disc_geo)
    s2 = b.mul(size, 1.7)
    b.put(io2.inputs["Scale"], b.xyz(s2, s2, 1.0))
    ri2 = b.node("GeometryNodeRealizeInstances")
    b.put(ri2.inputs["Geometry"], io2.outputs[0])
    dm = b.node("GeometryNodeInputNamedAttribute", data_type="FLOAT")
    dm.inputs["Name"].default_value = "jf_disc"
    discs = b.tag(ri2.outputs[0], inp["Diamond Color"], b.mul(d_glow, 0.35), 2.0, dm.outputs["Attribute"])
    has_d = b.node("FunctionNodeCompare", data_type="INT", operation="GREATER_THAN")
    b.put(has_d.inputs[0], inp["Diamonds"])
    has_d.inputs[1].default_value = 0

    # the nozzle orb: a bright ball where the flame leaves the engine, and a disc behind it
    orb = b.node("GeometryNodeMeshUVSphere")
    orb.inputs["Segments"].default_value = 24
    orb.inputs["Rings"].default_value = 12
    b.put(orb.inputs["Radius"], b.mul(W, 0.42))
    tr = b.node("GeometryNodeTransform")
    b.put(tr.inputs["Geometry"], orb.outputs["Mesh"])
    b.put(tr.inputs["Translation"], b.xyz(0.0, 0.0, b.mul(W, -0.15)))
    tr.inputs["Scale"].default_value = (1.0, 1.0, 1.4)
    orb_geo = b.tag(tr.outputs[0], inp["Core Color"], b.mul(glow, 0.7), 2.5)

    join = b.node("GeometryNodeJoinGeometry")
    sw = b.node("GeometryNodeSwitch", input_type="GEOMETRY")
    b.put(sw.inputs["Switch"], has_d.outputs[0])
    j2 = b.node("GeometryNodeJoinGeometry")
    for geo in (discs, diamonds):
        b.put(j2.inputs[0], geo)
    b.put(sw.inputs["True"], j2.outputs[0])
    for geo in (sw.outputs[0], orb_geo, halo, core):
        b.put(join.inputs[0], geo)

    # along the plume: 0 at the nozzle, 1 at its end; and the flow, where the streaking texture is read from
    sep = b.node("ShaderNodeSeparateXYZ")
    b.put(sep.inputs[0], b.node("GeometryNodeInputPosition").outputs[0])
    t = b.math("DIVIDE", b.mul(sep.outputs["Z"], -1.0), L, clamp=True)
    geo = b.store(join.outputs[0], "jf_t", t)
    flow = b.node("ShaderNodeVectorMath", operation="ADD")
    b.put(flow.inputs[0], b.node("GeometryNodeInputPosition").outputs[0])
    b.put(flow.inputs[1], b.xyz(0.0, 0.0, b.mul(secs, inp["Flow Speed"])))
    geo = b.store(geo, "jf_flow", flow.outputs[0], "FLOAT_VECTOR")
    smooth = b.node("GeometryNodeSetShadeSmooth")
    b.put(smooth.inputs["Geometry"], geo)
    sm = b.node("GeometryNodeSetMaterial")
    b.put(sm.inputs["Geometry"], smooth.outputs[0])
    sm.inputs["Material"].default_value = material()

    # off: nothing at all
    on = b.node("FunctionNodeCompare", data_type="FLOAT", operation="GREATER_THAN")
    b.put(on.inputs[0], inp["Throttle"])
    on.inputs[1].default_value = 0.001
    out = b.node("GeometryNodeSwitch", input_type="GEOMETRY")
    b.put(out.inputs["Switch"], on.outputs[0])
    b.put(out.inputs["True"], sm.outputs[0])
    b.put(go.inputs[0], out.outputs[0])
    _arrange(g)


def _arrange(g):
    """A tidy enough layout: each node one column right of what feeds it."""
    depth = {}

    def d(n, seen=()):
        if n in depth:
            return depth[n]
        ins = [l.from_node for l in g.links if l.to_node == n and l.from_node not in seen]
        depth[n] = 1 + max((d(m, seen + (n,)) for m in ins), default=-1)
        return depth[n]

    rows = {}
    for n in g.nodes:
        k = d(n)
        n.location = (k * 220.0, -rows.get(k, 0) * 180.0)
        rows[k] = rows.get(k, 0) + 1


def group():
    """The Blenda Jet Fire node group, made (or brought up to date) once and shared by every jet fire."""
    g = bpy.data.node_groups.get(GROUP)
    if g is not None and g.bl_idname == "GeometryNodeTree" and g.get("b4d_version", 0) >= VERSION:
        return g
    if g is None or g.bl_idname != "GeometryNodeTree":
        g = bpy.data.node_groups.new(GROUP, "GeometryNodeTree")
        _interface(g)
    _fill(g)
    for s in g.interface.items_tree:
        if s.item_type == "SOCKET" and s.socket_type == "NodeSocketMenu":
            s.default_value = "Jet"
    g["b4d_version"] = VERSION
    return g


# --- the material ----------------------------------------------------------------------------------------------------
def material():
    """Emission added over full transparency: the shapes glow and add up, fading at the edges they turn away on
    (Layer Weight's Facing), towards the plume's end, and with streaks of noise flowing along it."""
    m = bpy.data.materials.get(MATERIAL)
    if m is not None and m.get("b4d_version", 0) >= VERSION:
        return m
    if m is None:
        m = bpy.data.materials.new(MATERIAL)
    m.use_nodes = True
    m.diffuse_color = (1.0, 0.6, 0.3, 0.25)             # Solid view: a see-through orange, not a solid sausage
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

    def attr(name, kind="Fac"):
        n = b.node("ShaderNodeAttribute", attribute_type="GEOMETRY", attribute_name=name)
        return n.outputs[kind]

    lw = b.node("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.5
    edge = b.math("POWER", b.math("SUBTRACT", 1.0, lw.outputs["Facing"], clamp=True), attr("jf_edge"))
    along = b.math("POWER", b.math("SUBTRACT", 1.0, attr("jf_t"), clamp=True), 1.6)
    mask = b.math("POWER", attr("jf_mask"), 2.0)

    mp = b.node("ShaderNodeMapping")
    b.put(mp.inputs["Vector"], attr("jf_flow", "Vector"))
    mp.inputs["Scale"].default_value = (4.0, 4.0, 0.25)  # streaks: slow along the plume, quick around it
    nz = b.node("ShaderNodeTexNoise")
    b.put(nz.inputs["Vector"], mp.outputs[0])
    nz.inputs["Scale"].default_value = 2.5
    nz.inputs["Detail"].default_value = 1.5
    nz.inputs["Roughness"].default_value = 0.55
    tex = b.node("ShaderNodeMapRange", clamp=True)
    b.put(tex.inputs["Value"], nz.outputs["Fac"])
    tex.inputs["From Min"].default_value = 0.35
    tex.inputs["From Max"].default_value = 0.68
    tex.inputs["To Min"].default_value = 0.4
    tex.inputs["To Max"].default_value = 1.6

    strength = b.mul(attr("jf_glow"), edge, along, mask, tex.outputs["Result"], 6.0)
    em = b.node("ShaderNodeEmission")
    b.put(em.inputs["Color"], attr("jf_color", "Color"))
    b.put(em.inputs["Strength"], strength)
    tp = b.node("ShaderNodeBsdfTransparent")
    add = b.node("ShaderNodeAddShader")
    b.put(add.inputs[0], tp.outputs[0])
    b.put(add.inputs[1], em.outputs[0])
    out = b.node("ShaderNodeOutputMaterial")
    b.put(out.inputs["Surface"], add.outputs[0])
    _arrange(t)
    m["b4d_version"] = VERSION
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


def make(context, pid="jet_afterburner", location=None):
    """A jet fire object at location (else the 3D cursor) set to preset pid."""
    p = PRESETS[pid]
    me = bpy.data.meshes.new(p["name"])
    ob = bpy.data.objects.new(p["name"], me)
    (context.collection or context.scene.collection).objects.link(ob)
    ob["b4d_type"] = KIND
    ob["b4d_jet_fire"] = pid
    mod = ob.modifiers.new(GROUP, "NODES")
    mod.node_group = group()
    for k, v in p["values"].items():
        set_value(ob, k, v)
    ob.rotation_euler = p["rotation"]
    for k in ("visible_shadow",):                     # a glow casts no shadow
        if hasattr(ob, k):
            setattr(ob, k, False)
    where = Vector(location) if location is not None else context.scene.cursor.location.copy()
    lift = p["values"]["Length"] if p["lift"] == "length" else p["lift"] * p["values"]["Width"]
    ob.location = where + Vector((0.0, 0.0, lift))
    sc = context.scene
    cy = getattr(sc, "cycles", None)
    if cy is not None and cy.transparent_max_bounces < 24:
        cy.transparent_max_bounces = 24               # the nested shapes need more than the default 8 to see through
    return ob


def place(context, a, location=None, target=None):
    """The Asset Browser's drop: into space it lands on the floor there; onto an object it goes on it where it was
    dropped and moves with it."""
    ob = make(context, a["id"], location=location)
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
    ob.select_set(True)
    vl.objects.active = ob
    return ob


# --- the Attribute Manager page ---------------------------------------------------------------------------------------
PAGE = (("Throttle",), None, ("Shape",), ("Length",), ("Width",), None,
        ("Core Color",), ("Outer Color",), ("Diamond Color",), ("Brightness",), None,
        ("Diamonds",), ("Pulse Speed",), ("Pulse Amount",), ("Flow Speed",))


def page(col, ob):
    mod = modifier(ob)
    if mod is None:
        col.label(text="This jet fire's node modifier was taken off", icon="ERROR")
        return
    c = col.column()
    for row in PAGE:
        if row is None:
            c.separator()
            continue
        try:
            owner, attr = slot(mod, row[0])
        except KeyError:
            continue
        c.prop(owner, attr, text=row[0])
    c.separator()
    r = c.row()
    r.enabled = False
    r.label(text="Keyframe Throttle to light it up or shut it down", icon="INFO")


def register():
    from . import kinds
    kinds.add(KIND, LABEL, ICON, tabs=[("JET", "Jet Fire")], pages={"JET": page}, titles={"JET": LABEL},
              describe="A glowing jet or rocket flame: its throttle, size, colours and flicker")


def unregister():
    from . import kinds
    kinds.KINDS.pop(KIND, None)
