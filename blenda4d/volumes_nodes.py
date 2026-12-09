# SPDX-License-Identifier: GPL-3.0-or-later
"""The nodes of the Volume Shaper and the Volume Skin.

The Volume Shaper turns the objects under it into one volume: a grid of voxels, each holding how far it is from the
surface (SDF: negative inside) or how dense it is (Fog: 0 outside to 1 inside). It works on one box of voxels around
its children: every voxel's value is worked out as a field, child by child in Object Manager order, then written into
the grid once (Field to Grid in Blender).
- Primitives (Sphere, Cube, Cylinder, Capsule, Torus) stay exact formulas: their distance comes from their size, so
  edges stay crisp and nothing is turned into polygons first. Sizes are read from their bounding box, so they follow
  every change live.
- Other polygon objects (and generators, Cloners), splines and particles become a grid first (Mesh to SDF Grid / Points
  to SDF Grid in Blender), which the field then samples. Those nodes give nothing below about 3 cm voxels, so they work
  at SCALE times the size, and their band must be at least 6 voxels deep (measured in Blender 5.2: 3 gives nothing).
- Each child is joined to the result so far by its Mode (Add, Subtract, Intersect), rounded or chamfered by its Blend
  Radius.
- A Volume Filter under the Shaper acts on everything above it: the result so far is written into a grid, filtered and
  read back. (The SDF-only filter nodes refuse grids made by Field to Grid, so Smooth uses the general Mean / Median
  nodes, and Reshape works on the values.)
The Volume Skin turns the Shaper under it into polygons (Grid to Mesh), with Adaptive and a surface threshold; with
Sharp Edges the Shaper also hands over a thin band of voxels, from which volumes_sharp.py builds a mesh that keeps edges.
Every setting is an input on the modifier (Ins below): a child's Mode, Blend and radius sit in a panel named after it,
and every choice is a switch in the nodes, so a file made in Blenda keeps working in plain Blender. Distances are in
metres. Only a change to which objects there are, or their order, builds the nodes again. (A Cube's Fillet reaches its
formula through a plain driver on the Cube's own modifier input, which Blender evaluates without Blenda.)"""
import math

import bpy

from .particles_nodes import B

SCALE = 100.0           # Blender's mesh/points-to-volume nodes work at this size (they give nothing below ~3 cm voxels)
MIN_BAND = 6            # sampled bands thinner than this mesh to nothing (Blender 5.2)
MAX_RES = 400           # voxels along the longest side at most: past it the voxels grow
FAR = 1.0e3             # the value of voxels outside the box: far outside
FORMULA_KINDS = ("sphere", "cube", "cylinder", "capsule", "torus")
SHAPER, SKIN, FILTER, FOLDER = "volshaper", "volskin", "volfilter", "volfolder"


def _dv(b, owner, path, expr="var", extra=()):
    """A Value node driven by owner.path, already holding the driver's value: a tree just built is right before its
    drivers first run."""
    out = b.driven(owner, path, expr, extra)
    try:
        env = {"var": owner.path_resolve(path)}
        for name, ident, p in extra:
            env[name] = ident.path_resolve(p)
        out.default_value = float(eval(expr, {"__builtins__": {}, "max": max, "min": min}, env))
    except Exception:
        pass
    return out


def prim_mod(ob):
    return next((m for m in ob.modifiers if m.type == "NODES" and m.node_group and m.node_group.name.startswith("Blenda ")), None)


def prim_value(ob, name):
    from .primitives import input_slot
    mod = prim_mod(ob)
    if mod is None:
        return None
    try:
        owner, attr = input_slot(mod, name)
        return getattr(owner, attr)
    except Exception:
        return None


def prim_path(ob, name):
    """The data path (from the object) of a primitive's setting, for a driver."""
    from .primitives import input_slot
    mod = prim_mod(ob)
    try:
        owner, attr = input_slot(mod, name)
        return owner.path_from_id(attr) if attr == "value" else f'modifiers["{mod.name}"]{attr}'
    except Exception:
        return None


def axis_of(ob):
    """A primitive's main axis in Blender's own axes, from its Orientation (shown +Y is Blender Z)."""
    from .primitives import cycle_id
    v = prim_value(ob, "Orientation")
    try:
        return (0, 2, 1)[int(cycle_id(ob["b4d_type"], "Orientation", v)) // 2]
    except (TypeError, ValueError, IndexError):
        return 2


def is_formula(ob):
    """True for a primitive that can stay an exact formula: one of the plain shapes, not sliced, nothing under it
    (deformers would change its shape)."""
    k = ob.get("b4d_type")
    if k not in FORMULA_KINDS or prim_mod(ob) is None or len(ob.modifiers) != 1:
        return False
    if any(not c.get("b4d_internal") for c in ob.children):
        return False
    if prim_value(ob, "Slice"):
        return False
    from .primitives import cycle_id
    if k == "sphere" and int(cycle_id("sphere", "Type", prim_value(ob, "Type") or 0)) != 0:
        return False
    return True


def input_kind(ob):
    """How a child enters the volume: formula, mesh, spline, points (a Particle Group), filter, folder or None."""
    k = ob.get("b4d_type")
    if k == FILTER:
        return "filter"
    if k == FOLDER:
        return "folder"
    if k == "pt_group":
        return "points"
    if is_formula(ob):
        return "formula"
    if ob.type == "CURVE" and not ob.data.bevel_depth and not ob.data.extrude and ob.data.bevel_mode != "OBJECT":
        return "spline"
    if ob.type in ("MESH", "CURVE", "FONT", "SURFACE", "META"):
        return "mesh"
    return None


# --- exact distance formulas (p: position in the shape's own space, in metres) ------------------------------------

def _sep(b, v):
    s = b.new("ShaderNodeSeparateXYZ")
    b.put(s.inputs[0], v)
    return s.outputs


def _len2(b, x, y):
    return b.vmath("LENGTH", b.xyz(x, y, 0.0))


def _box(b, p, half, round_r=None):
    h = half if round_r is None else b.vmath("SUBTRACT", half, b.xyz(round_r, round_r, round_r))
    q = b.vmath("SUBTRACT", b.vmath("ABSOLUTE", p), h)
    s = _sep(b, q)
    d = b.math("ADD", b.vmath("LENGTH", b.vmath("MAXIMUM", q, (0.0, 0.0, 0.0))),
               b.math("MINIMUM", b.math("MAXIMUM", s[0], b.math("MAXIMUM", s[1], s[2])), 0.0))
    return d if round_r is None else b.math("SUBTRACT", d, round_r)


def _ellipsoid(b, p, half):
    """Exact for a sphere; close for a stretched one."""
    k = b.vmath("LENGTH", b.vmath("DIVIDE", p, b.vmath("MAXIMUM", half, (1e-6, 1e-6, 1e-6))))
    hs = _sep(b, half)
    return b.math("MULTIPLY", b.math("SUBTRACT", k, 1.0), b.math("MINIMUM", hs[0], b.math("MINIMUM", hs[1], hs[2])))


def _split(b, p, half, axis):
    """(along the axis, across it: two components) of p and of half."""
    ps, hs = _sep(b, p), _sep(b, half)
    other = [i for i in range(3) if i != axis]
    return ps[axis], (ps[other[0]], ps[other[1]]), hs[axis], (hs[other[0]], hs[other[1]])


def _cylinder(b, p, half, axis):
    pa, pc, ha, hc = _split(b, p, half, axis)
    r = b.math("MINIMUM", hc[0], hc[1])
    dx = b.math("SUBTRACT", _len2(b, *pc), r)
    dy = b.math("SUBTRACT", b.math("ABSOLUTE", pa), ha)
    inside = b.math("MINIMUM", b.math("MAXIMUM", dx, dy), 0.0)
    return b.math("ADD", inside, _len2(b, b.math("MAXIMUM", dx, 0.0), b.math("MAXIMUM", dy, 0.0)))


def _capsule(b, p, half, axis):
    pa, pc, ha, hc = _split(b, p, half, axis)
    r = b.math("MINIMUM", hc[0], hc[1])
    line = b.math("MAXIMUM", b.math("SUBTRACT", ha, r), 0.0)
    along = b.math("SUBTRACT", pa, b.math("MINIMUM", b.math("MAXIMUM", pa, b.math("MULTIPLY", line, -1.0)), line))
    return b.math("SUBTRACT", b.vmath("LENGTH", b.xyz(pc[0], pc[1], along)), r)


def _torus(b, p, half, axis):
    pa, pc, ha, hc = _split(b, p, half, axis)
    pipe = ha
    ring = b.math("SUBTRACT", b.math("MINIMUM", hc[0], hc[1]), pipe)
    return b.math("SUBTRACT", _len2(b, b.math("SUBTRACT", _len2(b, *pc), ring), pa), pipe)


def formula(b, ob, pos):
    """The exact distance of a primitive child, in the Shaper's space (metres)."""
    k = ob["b4d_type"]
    local = b.new("GeometryNodeObjectInfo", transform_space="ORIGINAL")
    local.inputs["Object"].default_value = ob
    rel = b.new("GeometryNodeObjectInfo", transform_space="RELATIVE")
    rel.inputs["Object"].default_value = ob
    bb = b.new("GeometryNodeBoundBox")
    b.put(bb.inputs["Geometry"], local.outputs["Geometry"])
    centre = b.vmath("SCALE", b.vmath("ADD", bb.outputs["Min"], bb.outputs["Max"]), scale=0.5)
    half = b.vmath("SCALE", b.vmath("SUBTRACT", bb.outputs["Max"], bb.outputs["Min"]), scale=0.5)
    sep = b.new("FunctionNodeSeparateTransform")
    b.put(sep.inputs[0], rel.outputs["Transform"])
    scale = sep.outputs["Scale"]
    # the point in the shape's own turned frame, its size times the object's scale
    p = b.vmath("SUBTRACT", pos, sep.outputs["Translation"])
    inv = b.new("FunctionNodeInvertRotation")
    b.put(inv.inputs[0], sep.outputs["Rotation"])
    rv = b.new("FunctionNodeRotateVector")
    b.put(rv.inputs["Vector"], p)
    b.put(rv.inputs["Rotation"], inv.outputs[0])
    p = b.vmath("SUBTRACT", rv.outputs[0], b.vmath("MULTIPLY", centre, scale))
    half = b.vmath("ABSOLUTE", b.vmath("MULTIPLY", half, scale))
    if k == "cube":
        on, rad = prim_path(ob, "Fillet"), prim_path(ob, "Fillet Radius")
        r = None
        if on and rad:
            mn = _sep(b, scale)
            r = b.math("MULTIPLY", _dv(b, ob, on, "var * fr * 0.01", extra=(("fr", ob, rad),)),
                       b.math("MINIMUM", b.math("ABSOLUTE", mn[0]), b.math("MINIMUM", b.math("ABSOLUTE", mn[1]), b.math("ABSOLUTE", mn[2]))))
        return _box(b, p, half, r)
    if k == "sphere":
        return _ellipsoid(b, p, half)
    ax = axis_of(ob)
    return {"cylinder": _cylinder, "capsule": _capsule, "torus": _torus}[k](b, p, half, ax)


# --- settings: inputs on the modifier ----------------------------------------------------------------------------

# menus: (label, tip); the first is the default. The labels are what plain Blender's modifier panel shows.
TYPES = (("SDF", "Each voxel holds how far it is from the surface (Signed Distance Field): for solid shapes"),
         ("Fog", "Each voxel holds a density from 0 outside to 1 inside: for smoke, clouds and glows"))
MODES = (("Add", "Joins the object to the volume above it (Union)"),
         ("Subtract", "Cuts the object out of the volume above it"),
         ("Intersect", "Keeps only where the object and the volume above it overlap"))
BLENDS = (("Round", "Rounded over the Blend Radius where the object meets the volume above"),
          ("Chamfer", "Cut at 45 degrees over the Blend Radius where the object meets the volume above"))
FILTERS = (("Smooth", "Softens the volume above: rounds edges and melts small details"),
           ("Reshape", "Grows or shrinks the volume above, or closes gaps and opens thin joins (SDF only)"))
OPERATORS = (("Mean", "Each voxel takes the average of its neighbours"),
             ("Median", "Each voxel takes the middle value of its neighbours: keeps edges better"))
RESHAPES = (("Dilate", "Grows the surface outwards by Offset"), ("Erode", "Shrinks the surface inwards by Offset"),
            ("Close", "Grows then shrinks by Offset: fills gaps narrower than twice Offset"),
            ("Open", "Shrinks then grows by Offset: removes joins thinner than twice Offset"))
POLYS = (("Quads", "Four-sided polygons: clean rows that are easy to edit and subdivide"),
         ("Triangles", "Every polygon split into triangles: for exports and games"))
MATS = (("Blend Colors", "One material for the whole surface, its colour blended from each object's over the Blend "
                         "Radius (the Skin's own material if it has one: give its Base Color the Color attribute)"),
        ("Each Object's", "Each object's own material where it wins; the colours still blend in the Color attribute"))
PANEL_KEY = "b4d_panel:"        # tree[PANEL_KEY + panel name] = the object whose settings the panel holds


class Ins:
    """The settings of a tree under construction, as inputs on its modifier: Blender shows and changes them on the
    modifier panel with or without Blenda. A child's settings sit in a panel named after it."""

    def __init__(self, b, tree):
        self.b, self.t = b, tree
        self.gi = b.new("NodeGroupInput")
        self.panel = None
        for k in [k for k in tree.keys() if k.startswith(PANEL_KEY)]:
            del tree[k]

    def open(self, ob):
        self.panel = self.t.interface.new_panel(ob.name, default_closed=True)
        self.t[PANEL_KEY + ob.name] = ob

    def close(self):
        self.panel = None

    def _new(self, name, typ, desc):
        item = self.t.interface.new_socket(name, in_out="INPUT", socket_type=typ, parent=self.panel)
        item.description = desc
        return item

    def _out(self, item):
        return next(o for o in self.gi.outputs if o.identifier == item.identifier)

    def num(self, name, default, unit="NONE", lo=None, hi=None, desc="", integer=False):
        item = self._new(name, "NodeSocketInt" if integer else "NodeSocketFloat", desc)
        if unit != "NONE":
            item.subtype = unit
        if lo is not None:
            item.min_value = lo
        if hi is not None:
            item.max_value = hi
        item.default_value = default
        return self._out(item)

    def color(self, name, default, desc=""):
        item = self._new(name, "NodeSocketColor", desc)
        item.default_value = tuple(default[:3]) + (1.0,)
        return self._out(item)

    def flag(self, name, default, desc=""):
        item = self._new(name, "NodeSocketBool", desc)
        item.default_value = default
        return self._out(item)

    def menu(self, name, choices, desc=""):
        """-> {label: a boolean, on while that choice is picked}"""
        item = self._new(name, "NodeSocketMenu", desc)
        ms = self.b.new("GeometryNodeMenuSwitch", data_type="INT")
        ms.label = name
        ms.enum_items.clear()
        for i, (label, tip) in enumerate(choices):
            e = ms.enum_items.new(label)
            e.description = tip
        for i, s in enumerate(list(ms.inputs)[1:len(choices) + 1]):
            s.default_value = i
        self.b.put(ms.inputs[0], self._out(item))
        return {label: ms.outputs[label] for label, _tip in choices}


def _sw(b, cond, yes, no, typ="FLOAT"):
    """Blender's Switch: only the side picked is worked out."""
    s = b.new("GeometryNodeSwitch", input_type=typ)
    b.put(s.inputs["Switch"], cond)
    b.put(s.inputs["False"], no)
    b.put(s.inputs["True"], yes)
    return s.outputs[0]


def _or(b, x, y):
    n = b.new("FunctionNodeBooleanMath", operation="OR")
    b.put(n.inputs[0], x)
    b.put(n.inputs[1], y)
    return n.outputs[0]


# --- children that become a grid first ------------------------------------------------------------------------

def _sampled(b, grid, pos):
    sg = b.new("GeometryNodeSampleGrid", data_type="FLOAT")
    b.put(sg.inputs["Grid"], grid)
    b.put(sg.inputs["Position"], b.vmath("SCALE", pos, scale=SCALE))
    return b.math("DIVIDE", sg.outputs[0], SCALE)


def _band(b, voxel, radius):
    """Band depth in voxels: deep enough for the Blend Radius and the sampled band to mesh."""
    return b.math("ADD", b.math("CEIL", b.math("DIVIDE", radius, voxel)), float(MIN_BAND))


def from_mesh(b, ob, pos, voxel, s):
    oi = b.object_info(ob)
    real = b.new("GeometryNodeRealizeInstances")
    b.put(real.inputs[0], oi.outputs["Geometry"])
    tr = b.new("GeometryNodeTransform")
    b.put(tr.inputs[0], real.outputs[0])
    tr.inputs["Scale"].default_value = (SCALE,) * 3
    ms = b.new("GeometryNodeMeshToSDFGrid")
    b.put(ms.inputs["Mesh"], tr.outputs[0])
    b.put(ms.inputs["Voxel Size"], b.math("MULTIPLY", voxel, SCALE))
    b.put(ms.inputs["Band Width"], _band(b, voxel, s["radius"]))
    return _sampled(b, ms.outputs[0], pos)


def _points_sdf(b, pts, radius, voxel):
    tr = b.new("GeometryNodeTransform")
    b.put(tr.inputs[0], pts)
    tr.inputs["Scale"].default_value = (SCALE,) * 3
    ps = b.new("GeometryNodePointsToSDFGrid")
    b.put(ps.inputs["Points"], tr.outputs[0])
    b.put(ps.inputs["Radius"], b.math("MULTIPLY", radius, SCALE))
    b.put(ps.inputs["Voxel Size"], b.math("MULTIPLY", voxel, SCALE))
    return ps.outputs[0]


def from_points(b, ob, pos, voxel, s):
    """A Particle Group: a ball on every particle, of its own size or of Radius."""
    oi = b.object_info(ob)
    own = b.math("MULTIPLY", b.new("GeometryNodeInputRadius").outputs[0], b.math("MULTIPLY", s["psize"], 0.01))
    r = _sw(b, s["use_psize"], own, s["point_radius"])
    return _sampled(b, _points_sdf(b, oi.outputs["Geometry"], r, voxel), pos)


def from_spline(b, ob, pos, voxel, s):
    """A spline: balls along it, close enough to read as a tube of Radius."""
    oi = b.object_info(ob)
    r = s["point_radius"]
    cp = b.new("GeometryNodeCurveToPoints", mode="LENGTH")
    b.put(cp.inputs["Curve"], oi.outputs["Geometry"])
    b.put(cp.inputs["Length"], b.math("MAXIMUM", b.math("MULTIPLY", b.math("MINIMUM", r, voxel), 0.5), 1e-4))
    return _sampled(b, _points_sdf(b, cp.outputs["Points"], r, voxel), pos)


# --- joining a child to the result so far: one node group, used once per child ------------------------------------

JOIN = "Blenda Volume Join"
JOIN_VERSION = 3


def join_group():
    """SDF and Fog, the volume so far and one object's distance in, both volumes joined out. Every choice is a
    switch, so it is the same in plain Blender."""
    t = bpy.data.node_groups.get(JOIN)
    if t is not None and t.get("b4d_version") == JOIN_VERSION:
        return t
    if t is None:
        t = bpy.data.node_groups.new(JOIN, "GeometryNodeTree")
    t.nodes.clear()
    t.interface.clear()
    t["b4d_version"] = JOIN_VERSION
    t.description = ("Joins one object to the volume above it. SDF: distances (metres), Add takes the nearer, Subtract "
                     "and Intersect the farther, blended over Blend Radius. Fog: densities from 0 to 1 (a folder hands in its own as Density). "
                     "Color and Material: the object's colour mixed in over the Blend Radius where its surface wins, and its "
                     "material number where it wins outright")
    sock = {}
    for name, typ, sub in (("SDF", "NodeSocketFloat", "DISTANCE"), ("Fog", "NodeSocketFloat", "FACTOR"),
                           ("Color", "NodeSocketColor", None), ("Material", "NodeSocketFloat", None),
                           ("Object Color", "NodeSocketColor", None), ("Object Material", "NodeSocketFloat", None),
                           ("Distance", "NodeSocketFloat", "DISTANCE"), ("Falloff", "NodeSocketFloat", "DISTANCE"),
                           ("Blend Radius", "NodeSocketFloat", "DISTANCE"), ("Density", "NodeSocketFloat", "FACTOR"),
                           ("Use Density", "NodeSocketBool", None), ("On", "NodeSocketBool", None),
                           ("Subtract", "NodeSocketBool", None), ("Intersect", "NodeSocketBool", None),
                           ("Chamfer", "NodeSocketBool", None)):
        it = t.interface.new_socket(name, in_out="INPUT", socket_type=typ)
        if sub:
            it.subtype = sub
        sock[name] = it
    sock["On"].default_value = True
    t.interface.new_socket("SDF", in_out="OUTPUT", socket_type="NodeSocketFloat")
    t.interface.new_socket("Fog", in_out="OUTPUT", socket_type="NodeSocketFloat")
    t.interface.new_socket("Color", in_out="OUTPUT", socket_type="NodeSocketColor")
    t.interface.new_socket("Material", in_out="OUTPUT", socket_type="NodeSocketFloat")
    b = B(t, bpy.context.scene)
    gi, go = b.new("NodeGroupInput"), b.new("NodeGroupOutput")
    g = {s.name: s for s in gi.outputs if s.name}
    acc, d, k = g["SDF"], g["Distance"], g["Blend Radius"]
    sub, inter, chamfer, on = g["Subtract"], g["Intersect"], g["Chamfer"], g["On"]
    # SDF
    dd = _sw(b, sub, b.math("MULTIPLY", d, -1.0), d)
    root = math.sqrt(0.5)
    add = _sw(b, chamfer,
              b.math("MINIMUM", b.math("MINIMUM", acc, d), b.math("MULTIPLY", b.math("SUBTRACT", b.math("ADD", acc, d), k), root)),
              b.math("SMOOTH_MIN", acc, d, k))
    cut = _sw(b, chamfer,
              b.math("MAXIMUM", b.math("MAXIMUM", acc, dd), b.math("MULTIPLY", b.math("ADD", b.math("ADD", acc, dd), k), root)),
              b.math("SMOOTH_MAX", acc, dd, k))
    b.put(go.inputs["SDF"], _sw(b, on, _sw(b, _or(b, sub, inter), cut, add), acc))
    # Color: how much this object's surface wins here, 0 to 1, rising over the Blend Radius (a step without one)
    lead = _sw(b, _or(b, sub, inter), b.math("SUBTRACT", dd, acc), b.math("SUBTRACT", acc, d))
    w = b.math("MULTIPLY_ADD", b.math("DIVIDE", lead, b.math("MAXIMUM", k, 1e-5)), 0.5, 0.5)
    w = b.math("MULTIPLY", b.math("MINIMUM", b.math("MAXIMUM", w, 0.0), 1.0), on)
    mix = b.vmath("ADD", g["Color"], b.vmath("SCALE", b.vmath("SUBTRACT", g["Object Color"], g["Color"]), scale=w))
    b.put(go.inputs["Color"], mix)
    b.put(go.inputs["Material"], _sw(b, b.math("GREATER_THAN", w, 0.5), g["Object Material"], g["Material"]))
    # Fog: the distance becomes a density that rises over Falloff inside the surface
    acc = g["Fog"]
    f = b.math("MINIMUM", b.math("MAXIMUM", b.math("DIVIDE", b.math("MULTIPLY", d, -1.0), g["Falloff"]), 0.0), 1.0)
    f = _sw(b, g["Use Density"], g["Density"], f)          # a folder: its own result, already a density
    res = _sw(b, inter, b.math("MINIMUM", acc, f),
              _sw(b, sub, b.math("MAXIMUM", b.math("SUBTRACT", acc, f), 0.0), b.math("MINIMUM", b.math("ADD", acc, f), 1.0)))
    b.put(go.inputs["Fog"], _sw(b, on, res, acc))
    from .node_arrange import arrange
    arrange(t)
    return t


# --- the Shaper ---------------------------------------------------------------------------------------------------

def _to_grid(b, topo, value, background):
    f = b.new("GeometryNodeFieldToGrid", data_type="FLOAT")
    f.grid_items.new("FLOAT", "Value")
    b.put(f.inputs[0], topo)
    b.put(f.inputs[1], value)
    bg = b.new("GeometryNodeSetGridBackground", data_type="FLOAT")
    b.put(bg.inputs[0], f.outputs[0])
    b.put(bg.inputs[1], background)
    return bg.outputs[0]


def _read(b, grid, pos):
    sg = b.new("GeometryNodeSampleGrid", data_type="FLOAT")
    b.put(sg.inputs["Grid"], grid)
    b.put(sg.inputs["Position"], pos)
    return sg.outputs[0]


def _folder_panel(ins, o):
    ins.open(o)
    s = {"on": ins.flag("On", True, "The folder and everything in it take part in the volume"),
         "mode": ins.menu("Mode", MODES, "How the folder's result joins the volume above it"),
         "blend": ins.menu("Blend", BLENDS, "The shape of the blend where it meets the volume above (SDF)"),
         "radius": ins.num("Blend Radius", 0.0, "DISTANCE", 0.0, desc="How far the blend reaches: 0 is a hard edge (SDF)")}
    ins.close()
    return s


def _flat(tree):
    """[(object, kind)] of a Shaper's tree, depth first: a folder before what is in it."""
    out = []
    for o, k, sub in tree:
        out.append((o, k))
        if sub:
            out += _flat(sub)
    return out


def children(items):
    """The objects a Shaper is made of, in the order of their material numbers (folders and filters left out)."""
    return [o for o, k in _flat(items) if k not in (None, "filter", "folder")]


def color_of(o):
    """An object's colour: its material's base colour, or its Display Color without a material (RGB)."""
    mat = o.active_material
    if mat is not None:
        nt = mat.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None) if nt is not None else None
        if bsdf is not None and not bsdf.inputs["Base Color"].is_linked:
            return tuple(bsdf.inputs["Base Color"].default_value[:3])
        return tuple(mat.diffuse_color[:3])
    return tuple(o.color[:3])


def color_material():
    """Skin parts of objects without a material: the blended colours (the Color attribute) as a plain surface."""
    name = "Volume Color"
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
        nt = mat.node_tree if mat.node_tree is not None else None
        if nt is None:
            mat.use_nodes = True
            nt = mat.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
            out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
            nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
        at = nt.nodes.new("ShaderNodeAttribute")
        at.attribute_name = "Color"
        at.location = (bsdf.location.x - 260, bsdf.location.y)
        nt.links.new(at.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def materials(items, owner):
    """One material per object number: the object's own, else the owner's (the Skin's), else None (blended colours)."""
    own = owner.active_material if owner is not None else None
    return [o.active_material or own for o in children(items)]


def paint(b, geo, colors, numbers, mats, blend=True, own=None):
    """The Skin's polygons take the volume's colours (the Color attribute, blended) and each object's material where
    it wins: colors / numbers are the Shaper's color and material grids, mats one material per object number (None:
    the blended colours). blend: one material for all (own, else the blended colours') instead."""
    sg = b.new("GeometryNodeSampleGrid", data_type="VECTOR")
    b.put(sg.inputs["Grid"], colors)
    b.put(sg.inputs["Position"], b.new("GeometryNodeInputPosition").outputs[0])
    st = b.new("GeometryNodeStoreNamedAttribute", data_type="FLOAT_COLOR", domain="POINT")
    b.put(st.inputs["Geometry"], geo)
    st.inputs["Name"].default_value = "Color"
    b.put(st.inputs["Value"], sg.outputs[0])
    geo = st.outputs[0]
    if not mats:
        return geo
    # the number at the nearest voxel centre (between two voxels a blend of two numbers would name a third object)
    info = b.new("GeometryNodeGridInfo", data_type="FLOAT")
    b.put(info.inputs[0], numbers)
    tf = b.new("FunctionNodeSeparateTransform")
    b.put(tf.inputs[0], info.outputs["Transform"])
    h, o = tf.outputs["Scale"], tf.outputs["Translation"]
    idx = b.vmath("FLOOR", b.vmath("ADD", b.vmath("DIVIDE", b.vmath("SUBTRACT", b.new("GeometryNodeInputPosition").outputs[0], o), h), b.xyz(0.5, 0.5, 0.5)))
    sn = b.new("GeometryNodeSampleGrid", data_type="FLOAT")
    b.put(sn.inputs["Grid"], numbers)
    b.put(sn.inputs["Position"], b.vmath("ADD", b.vmath("MULTIPLY", idx, h), o))
    number = sn.outputs[0]
    one = b.new("GeometryNodeSetMaterial")                   # Blend Colors
    b.put(one.inputs["Geometry"], geo)
    one.inputs["Material"].default_value = own or color_material()
    first = b.new("GeometryNodeSetMaterial")                 # no object here, or one without a material
    b.put(first.inputs["Geometry"], geo)
    first.inputs["Material"].default_value = color_material()
    geo = first.outputs[0]
    for i, m in enumerate(mats):
        if m is None:
            continue
        sm = b.new("GeometryNodeSetMaterial")
        sm.label = m.name
        b.put(sm.inputs["Geometry"], geo)
        sm.inputs["Material"].default_value = m
        b.put(sm.inputs["Selection"], b.math("LESS_THAN", b.math("ABSOLUTE", b.math("SUBTRACT", number, float(i))), 0.5))
        geo = sm.outputs[0]
    return _sw(b, blend, one.outputs[0], geo, "GEOMETRY")


def _child_panel(ins, o, k):
    ins.open(o)
    s = {"on": ins.flag("On", True, "This object takes part in the volume"),
         "mode": ins.menu("Mode", MODES, "How the object joins the volume above it"),
         "blend": ins.menu("Blend", BLENDS, "The shape of the blend where it meets the volume above (SDF)"),
         "radius": ins.num("Blend Radius", 0.0, "DISTANCE", 0.0, desc="How far the blend reaches: 0 is a hard edge (SDF)"),
         "color": ins.color("Color", color_of(o), "The object's colour on the Skin, mixed over the Blend Radius: its "
                                                 "material's base colour, or its Display Color without one")}
    if k in ("spline", "points"):
        s["point_radius"] = ins.num("Radius", 0.1, "DISTANCE", 0.0, desc="The radius of the tube or the ball each point becomes")
    if k == "points":
        s["use_psize"] = ins.flag("Use Particle Size", False, "Each ball takes its particle's own radius instead of Radius")
        s["psize"] = ins.num("Size", 100.0, "PERCENTAGE", 0.0, desc="The balls' size against each particle's own radius")
    ins.close()
    return s


# A field in a filter's Fields list: each setting its kind shows becomes an input in the filter's panel, named
# "<field>: <setting>" (path on the field object: label, unit, input -> the value on the field (cm, %, degrees)).
FIELD_INPUTS = {"b4d_fd_radius": ("Radius", "DISTANCE", 100.0), "b4d_fd_height": ("Height", "DISTANCE", 100.0),
                "b4d_fd_tube": ("Ring Radius", "DISTANCE", 100.0), "b4d_fd_length": ("Length", "DISTANCE", 100.0),
                "b4d_fd_size[0]": ("Size X", "DISTANCE", 100.0), "b4d_fd_size[1]": ("Size Y", "DISTANCE", 100.0),
                "b4d_fd_size[2]": ("Size Z", "DISTANCE", 100.0), "b4d_fd_angle": ("End Angle", "ANGLE", None),
                "b4d_fd_noise": ("Noise", "BOOL", None), "b4d_fd_seed": ("Seed", "INT", None),
                "b4d_fd_scale": ("Scale", "DISTANCE", 100.0), "b4d_fd_speed": ("Animation Speed", "NONE", 1.0),
                "b4d_fd_inner": ("Inner Offset", "PERCENTAGE", 1.0), "b4d_fd_invert": ("Invert", "BOOL", None),
                "b4d_fd_strength": ("Strength", "PERCENTAGE", 1.0)}
_SHAPE = ("b4d_fd_inner", "b4d_fd_invert", "b4d_fd_strength")
FIELD_SHOWN = {"fd_sphere": ("b4d_fd_radius",) + _SHAPE,
               "fd_box": ("b4d_fd_size[0]", "b4d_fd_size[1]", "b4d_fd_size[2]") + _SHAPE,
               "fd_cylinder": ("b4d_fd_radius", "b4d_fd_height") + _SHAPE, "fd_cone": ("b4d_fd_radius", "b4d_fd_height") + _SHAPE,
               "fd_capsule": ("b4d_fd_radius", "b4d_fd_height") + _SHAPE, "fd_torus": ("b4d_fd_radius", "b4d_fd_tube") + _SHAPE,
               "fd_linear": ("b4d_fd_length", "b4d_fd_invert", "b4d_fd_strength"),
               "fd_radial": ("b4d_fd_angle", "b4d_fd_invert", "b4d_fd_strength"),
               "fd_random": ("b4d_fd_noise", "b4d_fd_seed", "b4d_fd_scale", "b4d_fd_speed", "b4d_fd_invert", "b4d_fd_strength")}
FIELD_ENTRY = {"On": "on", "Opacity": "opacity"}       # the list row's own settings


def field_raw(f, path):
    """A field's setting as the field shows it (cm, %, degrees, True/False)."""
    name, _s, idx = path.partition("[")
    v = getattr(f, name)
    return v[int(idx[:-1])] if idx else v


def field_input_value(f, path):
    """-> what the modifier input holds for this setting (metres, radians)."""
    _label, unit, k = FIELD_INPUTS[path]
    raw = field_raw(f, path)
    if unit == "BOOL":
        return bool(raw)
    if unit == "INT":
        return int(raw)
    if unit == "ANGLE":
        return math.radians(raw)
    return raw / k


def fields_in(flt):
    """The fields in a filter's Fields list that act: [(row, field)]."""
    from . import moclone_fx as fx
    return [(e, e.obj) for e in getattr(flt, "b4d_field_list", []) if fx.is_field(e.obj) and fx._on(e.obj)]


def _field_mask(b, ins, flt):
    """Where the filter works, 0 to 1: the strongest of its fields (each as the same field shapes a Cloner, from
    moclone_fx), or 1 with no fields. Every setting is a modifier input; the field's place comes from Object Info."""
    rows = fields_in(flt)
    if not rows:
        return 1.0
    from . import moclone_fx as fx
    made = {}

    def driven(nodes, owner, path, expr="var"):
        mul = float(expr[4:]) if expr.startswith("var*") else 1.0
        if path not in FIELD_SHOWN.get(owner.get("b4d_type"), ()):   # a setting this kind doesn't use: as it is
            return b.math("MULTIPLY", float(field_raw(owner, path)), mul)
        if (owner.name, path) not in made:
            label, unit, k = FIELD_INPUTS[path]
            name, val, desc = f"{owner.name}: {label}", field_input_value(owner, path), f"{owner.name}'s {label}"
            if unit == "BOOL":
                sock = ins.flag(name, val, desc)
            elif unit == "INT":
                sock = ins.num(name, val, lo=0, desc=desc, integer=True)
            elif unit == "ANGLE":
                sock = b.math("DEGREES", ins.num(name, val, "ANGLE", 0.0, 2.0 * math.pi, desc))
            else:
                sock = b.math("MULTIPLY", ins.num(name, val, unit, 0.0, desc=desc), k)
            made[owner.name, path] = sock
        sock = made[owner.name, path]
        return sock if mul == 1.0 else b.math("MULTIPLY", sock, mul)

    old = fx._driven
    fx._driven = driven
    try:
        v, any_on = 0.0, 0.0
        for row, f in rows:
            fv = fx.field_value(b.n, b.l, f)
            on = ins.flag(f"{f.name}: On", row.on, f"Use {f.name}")
            op = ins.num(f"{f.name}: Opacity", row.opacity, "PERCENTAGE", 0.0, 100.0, f"How much {f.name} counts")
            v = b.math("MAXIMUM", v, b.math("MULTIPLY", fv, b.math("MULTIPLY", on, b.math("MULTIPLY", op, 0.01))))
            any_on = b.math("MAXIMUM", any_on, on)
    finally:
        fx._driven = old
    return _sw(b, b.math("GREATER_THAN", any_on, 0.5), v, 1.0)     # every field off: as with none, everywhere


def _filter_panel(ins, o):
    ins.open(o)
    s = {"on": ins.flag("On", True, "The filter acts"),
         "type": ins.menu("Filter", FILTERS),
         "strength": ins.num("Strength", 100.0, "PERCENTAGE", 0.0, 100.0, "How much of the filter's change is used"),
         "operator": ins.menu("Operator", OPERATORS, "Smooth: how the neighbours are combined"),
         "width": ins.num("Voxel Distance", 1, lo=1, desc="Smooth: how many voxels away the neighbours reach", integer=True),
         "iterations": ins.num("Iterations", 1, lo=1, desc="Smooth: how many times it runs", integer=True),
         "reshape": ins.menu("Mode", RESHAPES, "Reshape: how the surface moves"),
         "offset": ins.num("Offset", 0.05, "DISTANCE", 0.0, desc="Reshape: how far the surface moves")}
    s["mask"] = _field_mask(ins.b, ins, o)
    ins.close()
    return s


def _filter(b, s, acc, fog, pos, voxel, topo):
    """A Volume Filter on the result so far: a value field read from the filtered grid. fog: the Fog volume (Smooth
    only), else the SDF one."""
    background = 0.0 if fog else FAR
    grid = _to_grid(b, topo, acc, background)
    before = _read(b, grid, pos)
    smooth = []
    for typ in ("GeometryNodeGridMean", "GeometryNodeGridMedian"):
        node = b.new(typ, data_type="FLOAT")
        b.put(node.inputs["Grid"], grid)
        b.put(node.inputs["Width"], s["width"])
        b.put(node.inputs["Iterations"], s["iterations"])
        smooth.append(_read(b, node.outputs[0], pos))
    after = _sw(b, s["operator"]["Median"], smooth[1], smooth[0])
    if fog:
        after = _sw(b, s["type"]["Reshape"], before, after)
    else:                                                   # Reshape: move the surface out or in
        off, rs = s["offset"], s["reshape"]
        out_in = _sw(b, rs["Erode"], b.math("ADD", before, off), b.math("SUBTRACT", before, off))
        # Close: out then in (fills gaps); Open: in then out. The moved surface's own distances again: through polygons
        first = _sw(b, rs["Close"], b.math("SUBTRACT", before, off), b.math("ADD", before, off))
        gm = b.new("GeometryNodeGridToMesh")
        b.put(gm.inputs["Grid"], _to_grid(b, topo, first, background))
        gm.inputs["Threshold"].default_value = 0.0          # (its own default is 0.1)
        tr = b.new("GeometryNodeTransform")
        b.put(tr.inputs[0], gm.outputs[0])
        tr.inputs["Scale"].default_value = (SCALE,) * 3
        back = b.new("GeometryNodeMeshToSDFGrid")
        b.put(back.inputs["Mesh"], tr.outputs[0])
        b.put(back.inputs["Voxel Size"], b.math("MULTIPLY", voxel, SCALE))
        b.put(back.inputs["Band Width"], _band(b, voxel, off))
        again = _sampled(b, back.outputs[0], pos)
        twice = _sw(b, rs["Close"], b.math("ADD", again, off), b.math("SUBTRACT", again, off))
        reshaped = _sw(b, _or(b, rs["Close"], rs["Open"]), twice, out_in)
        after = _sw(b, s["type"]["Reshape"], reshaped, after)
    weight = b.math("MULTIPLY", b.math("MULTIPLY", s["strength"], 0.01), s["mask"])   # the fields: where it works
    mixed = b.math("ADD", before, b.math("MULTIPLY", b.math("SUBTRACT", after, before), weight))
    return _sw(b, s["on"], mixed, acc)


def fog_material():
    """Fog renders as smoke: a volume material, set on the grid in the nodes."""
    name = "Volume Fog"
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        nt = mat.node_tree
        for n in list(nt.nodes):
            if n.type != "OUTPUT_MATERIAL":
                nt.nodes.remove(n)
        out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
        pv = nt.nodes.new("ShaderNodeVolumePrincipled")
        nt.links.new(pv.outputs[0], out.inputs["Volume"])
    return mat


def hidden_material():
    """SDF grids are data for the Skin, not smoke: a material with no volume shader, so no engine or viewport draws
    them as fog (without a material, the Rendered viewport shaded the Shaper's grids as a grey haze, Dec 5)."""
    name = "Volume Hidden"
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
        if mat.node_tree is None:
            mat.use_nodes = True
        nt = mat.node_tree
        for n in list(nt.nodes):
            if n.type != "OUTPUT_MATERIAL":
                nt.nodes.remove(n)
        if not any(n.type == "OUTPUT_MATERIAL" for n in nt.nodes):
            nt.nodes.new("ShaderNodeOutputMaterial")
    return mat


def _new_tree(name, owner):
    tree = bpy.data.node_groups.get(name)
    if tree is None:
        tree = bpy.data.node_groups.new(name, "GeometryNodeTree")
    tree.nodes.clear()
    tree.interface.clear()
    tree.is_modifier = True
    tree.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    tree["b4d_owner"] = owner.name
    return tree


def build_shaper(shaper, items, skin):
    """items: [(object, input kind, tree under a folder or None)] in Object Manager order; skin: the Volume Skin above
    it or None. A folder's contents are joined to each other first (its filters act on them only), then the folder's
    result is joined to what is above it by the folder's own Mode."""
    tree = _new_tree(f"Blenda Volume [{shaper.name}]", shaper)
    tree.description = ("Volume Shaper: melts the objects in its panels into one volume, each joined to those above it. "
                        "Distances in metres")
    b = B(tree, bpy.context.scene)
    go = b.new("NodeGroupOutput")
    ins = Ins(b, tree)
    fog = ins.menu("Volume Type", TYPES, "SDF keeps a surface; Fog keeps a density that renders as smoke")["Fog"]
    voxel_set = b.math("MAXIMUM", ins.num("Voxel Size", 0.05, "DISTANCE", 0.0005,
                                          desc="The size of each voxel: smaller is finer and slower. Past 400 voxels "
                                               "along the longest side the voxels grow, so nothing can hang"), 0.0005)
    falloff_set = ins.num("Falloff", 0.1, "DISTANCE", 0.0, desc="Fog: how far in from the surface the density rises from 0 to 1")
    panels = []
    for o, k in _flat(items):
        if k is not None:
            s = _filter_panel(ins, o) if k == "filter" else _folder_panel(ins, o) if k == "folder" else _child_panel(ins, o, k)
            panels.append((o, k, s))
    settings = {o: s for o, _k, s in panels}
    objs = [(o, s) for o, k, s in panels if k not in ("filter", "folder")]
    if not objs:
        b.put(go.inputs[0], _empty(b))
        from .node_arrange import arrange
        arrange(tree)
        return tree
    # the box: every child's extent, grown by the deepest blend or ball, by what the filters can grow it, and a few voxels
    join = b.new("GeometryNodeJoinGeometry")
    margin = _sw(b, fog, falloff_set, 0.0)
    for o, s in reversed(objs):
        oi = b.object_info(o)
        real = b.new("GeometryNodeRealizeInstances")
        b.put(real.inputs[0], oi.outputs["Geometry"])
        b.put(join.inputs[0], real.outputs[0])
        reach = b.math("ADD", s["radius"], s["point_radius"]) if "point_radius" in s else s["radius"]
        margin = b.math("MAXIMUM", margin, reach)
    for o, k, s in panels:
        if k == "filter":
            margin = b.math("ADD", margin, s["offset"])
    bb = b.new("GeometryNodeBoundBox")
    b.put(bb.inputs[0], join.outputs[0])
    size = b.vmath("SUBTRACT", bb.outputs["Max"], bb.outputs["Min"])
    ss = _sep(b, size)
    longest = b.math("MAXIMUM", ss[0], b.math("MAXIMUM", ss[1], ss[2]))
    # the voxels grow past MAX_RES along the longest side, so a tiny Voxel Size can't hang Blender
    voxel = b.math("MAXIMUM", voxel_set, b.math("DIVIDE", b.math("ADD", longest, b.math("MULTIPLY", margin, 2.0)), float(MAX_RES)))
    grow = b.math("ADD", margin, b.math("MULTIPLY", voxel, 3.0))
    lo = b.vmath("SUBTRACT", bb.outputs["Min"], b.xyz(grow, grow, grow))
    lo = b.vmath("SCALE", b.vmath("FLOOR", b.vmath("SCALE", lo, scale=b.math("DIVIDE", 1.0, voxel))), scale=voxel)   # on the voxel lattice
    topo = b.new("GeometryNodeCubeGridTopology")
    res = []
    for i, a in enumerate("XYZ"):
        n = b.math("CEIL", b.math("DIVIDE", b.math("ADD", ss[i], b.math("MULTIPLY", grow, 2.0)), voxel))
        n = b.math("ADD", n, 1.0)
        res.append(n)
        b.put(topo.inputs[f"Resolution {a}"], n)
    b.put(topo.inputs["Bounds Min"], lo)
    b.put(topo.inputs["Bounds Max"], b.vmath("ADD", lo, b.vmath("SCALE", b.xyz(*res), scale=voxel)))
    topology = topo.outputs[0]
    pos = b.new("GeometryNodeInputPosition").outputs[0]
    falloff = b.math("MAXIMUM", falloff_set, voxel)
    jg = join_group()

    number = {o: float(i) for i, o in enumerate(children(items))}

    def chain(items):
        sdf, dens = FAR, 0.0                                # nothing yet: far outside, no density
        col, mat = (0.8, 0.8, 0.8, 1.0), -1.0               # and no object's colour or material
        for o, k, sub in items:
            if k is None:
                continue
            s = settings[o]
            if k == "filter":
                sdf = _filter(b, s, sdf, False, pos, voxel, topology)
                dens = _filter(b, s, dens, True, pos, voxel, topology)
                continue
            if k == "folder":
                d, fd, oc, om = chain(sub or [])
            else:
                oc, om = s["color"], number[o]
                d = {"formula": lambda: formula(b, o, pos), "mesh": lambda: from_mesh(b, o, pos, voxel, s),
                     "points": lambda: from_points(b, o, pos, voxel, s), "spline": lambda: from_spline(b, o, pos, voxel, s)}[k]()
                fd = None
            node = b.new("GeometryNodeGroup")
            node.node_tree = jg
            node.label = o.name
            for name, v in (("SDF", sdf), ("Fog", dens), ("Distance", d), ("Falloff", falloff), ("Blend Radius", s["radius"]),
                            ("On", s["on"]), ("Subtract", s["mode"]["Subtract"]), ("Intersect", s["mode"]["Intersect"]),
                            ("Chamfer", s["blend"]["Chamfer"]), ("Color", col), ("Material", mat),
                            ("Object Color", oc), ("Object Material", om)):
                b.put(node.inputs[name], v)
            if fd is not None:
                b.put(node.inputs["Density"], fd)
                node.inputs["Use Density"].default_value = True
            sdf, dens = node.outputs["SDF"], node.outputs["Fog"]
            col, mat = node.outputs["Color"], node.outputs["Material"]
        return sdf, dens, col, mat

    sdf, dens, col, mat = chain(items)
    grid = _to_grid(b, topology, _sw(b, fog, dens, sdf), _sw(b, fog, 0.0, FAR))
    vol = b.new("GeometryNodeStoreNamedGrid", data_type="FLOAT")
    b.put(vol.inputs["Name"], _sw(b, fog, "density", "sdf", "STRING"))
    b.put(vol.inputs["Grid"], grid)
    # each voxel's blended colour and the number of the object that wins there: the Skin paints its polygons from them
    ftg = b.new("GeometryNodeFieldToGrid", data_type="FLOAT")
    ftg.grid_items.new("VECTOR", "Color")
    ftg.grid_items.new("FLOAT", "Material")
    b.put(ftg.inputs["Topology"], topology)
    b.put(ftg.inputs["Color"], col)
    b.put(ftg.inputs["Material"], mat)
    colors, numbers = ftg.outputs["Color"], ftg.outputs["Material"]
    geo = vol.outputs[0]
    for name, typ, g in (("color", "VECTOR_FLOAT", colors), ("material", "FLOAT", numbers)):
        st = b.new("GeometryNodeStoreNamedGrid", data_type=typ)
        b.put(st.inputs[0], geo)
        st.inputs["Name"].default_value = name
        b.put(st.inputs["Grid"], g)
        geo = st.outputs[0]
    sm = b.new("GeometryNodeSetMaterial")
    b.put(sm.inputs["Geometry"], geo)
    sm.inputs["Material"].default_value = fog_material()
    hm = b.new("GeometryNodeSetMaterial")
    b.put(hm.inputs["Geometry"], geo)
    hm.inputs["Material"].default_value = hidden_material()
    volume = _sw(b, fog, sm.outputs[0], hm.outputs[0], "GEOMETRY")
    if skin is None:                                         # on its own: Fog renders; SDF shows its surface in the viewport only
        gm = b.new("GeometryNodeGridToMesh")
        b.put(gm.inputs["Grid"], grid)
        gm.inputs["Threshold"].default_value = 0.0
        shown = paint(b, gm.outputs[0], colors, numbers, materials(items, None))
        preview = _sw(b, b.new("GeometryNodeIsViewport").outputs[0], shown, _empty(b), "GEOMETRY")
        out = _sw(b, fog, volume, preview, "GEOMETRY")
    elif skin.b4d_vm_sharp:                                  # Sharp Edges: the voxels near the surface too, for volumes_sharp
        j = b.new("GeometryNodeJoinGeometry")
        b.put(j.inputs[0], volume)
        b.put(j.inputs[0], _sw(b, fog, _empty(b), _band_points(b, grid, voxel), "GEOMETRY"))
        out = j.outputs[0]
    else:                                                    # the grid itself: the Skin reads it
        out = volume
    b.put(go.inputs[0], out)
    from .node_arrange import arrange
    arrange(tree)
    return tree


def _band_points(b, grid, voxel):
    """Every voxel within 2.5 voxels of the surface as a point: its value (b4d_d), its slope (b4d_g), its place in
    the grid (b4d_i, b4d_j, b4d_k) and the voxel size (b4d_h)."""
    gp = b.new("GeometryNodeGridToPoints", data_type="FLOAT")
    b.put(gp.inputs[0], grid)
    far = b.math("GREATER_THAN", b.math("ABSOLUTE", gp.outputs["Value"]), b.math("MULTIPLY", voxel, 2.5))
    dl = b.new("GeometryNodeDeleteGeometry", domain="POINT")
    b.put(dl.inputs[0], gp.outputs["Points"])
    b.put(dl.inputs["Selection"], far)
    geo = dl.outputs[0]
    grad = b.new("GeometryNodeGridGradient")
    b.put(grad.inputs[0], grid)
    sg = b.new("GeometryNodeSampleGrid", data_type="VECTOR")
    b.put(sg.inputs["Grid"], grad.outputs[0])
    b.put(sg.inputs["Position"], b.new("GeometryNodeInputPosition").outputs[0])
    for name, typ, val in (("b4d_d", "FLOAT", gp.outputs["Value"]), ("b4d_g", "FLOAT_VECTOR", sg.outputs[0]),
                           ("b4d_i", "INT", gp.outputs["X"]), ("b4d_j", "INT", gp.outputs["Y"]), ("b4d_k", "INT", gp.outputs["Z"]),
                           ("b4d_h", "FLOAT", voxel)):
        geo = b.store(geo, name, typ, val)
    return geo


def _empty(b):
    p = b.new("GeometryNodePoints")
    p.inputs["Count"].default_value = 0
    return p.outputs[0]


# --- the Skin -----------------------------------------------------------------------------------------------------

def build_skin(skin, shaper, items=()):
    tree = _new_tree(f"Blenda Volume Skin [{skin.name}]", skin)
    tree.description = "Volume Skin: turns the Volume Shaper's grid into polygons"
    b = B(tree, bpy.context.scene)
    go = b.new("NodeGroupOutput")
    ins = Ins(b, tree)
    tris = ins.menu("Polygons", POLYS, "Which polygons the surface is made of")["Triangles"]
    absolute = ins.flag("Use Absolute Value", False, "Place the surface at Surface Distance (SDF) or Surface Density (Fog)")
    pct = ins.num("Voxel Range Threshold", 50.0, "PERCENTAGE", 0.0, 100.0,
                  "Where the surface is made: SDF 0 % is the innermost voxels, 50 % the surface, 100 % the outermost; "
                  "Fog: the density the surface sits at")
    surf_d = ins.num("Surface Distance", 0.0, "DISTANCE", desc="SDF with Use Absolute Value: how far from the surface "
                                                               "the polygons are made, negative inside")
    surf_f = ins.num("Surface Density", 0.0, "PERCENTAGE", desc="Fog with Use Absolute Value: the density the surface sits at")
    adaptive = b.math("MULTIPLY", ins.num("Adaptive", 0.0, "PERCENTAGE", 0.0, 100.0,
                                          "Fewer polygons where the surface is flat: 0 keeps every one"), 0.01)
    blend = ins.menu("Materials", MATS, "How the objects' materials reach the surface")["Blend Colors"]
    sharp = ins.flag("Sharp Edges", False, "Keeps corners and edges crisp (made by Blenda: plain Blender keeps the "
                                           "last result)")
    ins.num("Edge Detection", 95.0, "PERCENTAGE", 0.0, 100.0, "Sharp Edges: higher finds weaker edges, lower smooths noise")
    if shaper is None:
        b.put(go.inputs[0], _empty(b))
        return tree
    oi = b.object_info(shaper)
    # SDF: the surface at a distance; the voxel size from the grid itself
    gs = b.new("GeometryNodeGetNamedGrid", data_type="FLOAT")
    b.put(gs.inputs[0], oi.outputs["Geometry"])
    gs.inputs["Name"].default_value = "sdf"
    grid = next(s for s in gs.outputs if s.type != "GEOMETRY")
    info = b.new("GeometryNodeGridInfo", data_type="FLOAT")
    b.put(info.inputs[0], grid)
    st = b.new("FunctionNodeSeparateTransform")
    b.put(st.inputs[0], info.outputs["Transform"])
    voxel = b.math("ABSOLUTE", _sep(b, st.outputs["Scale"])[0])
    # 0 %: the innermost voxels, 50 %: the surface, 100 %: the outermost
    rel = b.math("MULTIPLY", b.math("DIVIDE", b.math("SUBTRACT", pct, 50.0), 50.0), b.math("MULTIPLY", voxel, 3.0))
    m_sdf = b.new("GeometryNodeGridToMesh")
    b.put(m_sdf.inputs["Grid"], grid)
    b.put(m_sdf.inputs["Threshold"], _sw(b, absolute, surf_d, rel))
    b.put(m_sdf.inputs["Adaptivity"], adaptive)
    # Fog: densities rise inwards; Grid to Mesh wants values that fall inwards, so the density is read back negated
    gf = b.new("GeometryNodeGetNamedGrid", data_type="FLOAT")
    b.put(gf.inputs[0], oi.outputs["Geometry"])
    gf.inputs["Name"].default_value = "density"
    dens = next(s for s in gf.outputs if s.type != "GEOMETRY")
    thr = b.math("MULTIPLY", _sw(b, absolute, surf_f, pct), 0.01)
    f = b.new("GeometryNodeFieldToGrid", data_type="FLOAT")
    f.grid_items.new("FLOAT", "Value")
    b.put(f.inputs[0], dens)
    b.put(f.inputs[1], b.math("SUBTRACT", thr, _read(b, dens, b.new("GeometryNodeInputPosition").outputs[0])))
    m_fog = b.new("GeometryNodeGridToMesh")
    b.put(m_fog.inputs["Grid"], f.outputs[0])
    m_fog.inputs["Threshold"].default_value = 0.0
    b.put(m_fog.inputs["Adaptivity"], adaptive)
    both = b.new("GeometryNodeJoinGeometry")                # only one of the two grids is there
    b.put(both.inputs[0], m_sdf.outputs[0])
    b.put(both.inputs[0], m_fog.outputs[0])
    # Sharp Edges: the mesh volumes_sharp.py writes into the Skin itself (SDF; Fog keeps the plain mesher)
    kept = b.new("GeometryNodeJoinGeometry")
    b.put(kept.inputs[0], ins.gi.outputs[0])
    b.put(kept.inputs[0], m_fog.outputs[0])
    out = _sw(b, sharp, kept.outputs[0], both.outputs[0], "GEOMETRY")
    tri = b.new("GeometryNodeTriangulate")
    b.put(tri.inputs[0], out)
    out = _sw(b, tris, tri.outputs[0], out, "GEOMETRY")
    grids = {}
    for name, typ in (("color", "VECTOR"), ("material", "FLOAT")):
        gg = b.new("GeometryNodeGetNamedGrid", data_type=typ)
        b.put(gg.inputs[0], oi.outputs["Geometry"])
        gg.inputs["Name"].default_value = name
        grids[name] = next(s for s in gg.outputs if s.type != "GEOMETRY")
    out = paint(b, out, grids["color"], grids["material"], materials(items, skin), blend, skin.active_material)
    from .primitives import _phong
    out = _phong(tree, out)
    b.put(go.inputs[0], out)
    from .node_arrange import arrange
    arrange(tree)
    return tree
