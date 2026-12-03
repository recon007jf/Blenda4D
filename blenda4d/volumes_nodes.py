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
Settings live on the objects (Blender properties) and reach the nodes through drivers; only a change to which objects
there are, their order, or a mode builds the nodes again."""
import math

import bpy

from .particles_nodes import B

SCALE = 100.0           # Blender's mesh/points-to-volume nodes work at this size (they give nothing below ~3 cm voxels)
MIN_BAND = 6            # sampled bands thinner than this mesh to nothing (Blender 5.2)
MAX_RES = 400           # voxels along the longest side at most: past it the voxels grow
FAR = 1.0e3             # the value of voxels outside the box: far outside
FORMULA_KINDS = ("sphere", "cube", "cylinder", "capsule", "torus")
SHAPER, SKIN, FILTER = "volshaper", "volskin", "volfilter"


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
    """How a child enters the volume: formula, mesh, spline, points (a Particle Group), filter or None."""
    k = ob.get("b4d_type")
    if k == FILTER:
        return "filter"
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


# --- children that become a grid first ------------------------------------------------------------------------

def _sampled(b, grid, pos):
    sg = b.new("GeometryNodeSampleGrid", data_type="FLOAT")
    b.put(sg.inputs["Grid"], grid)
    b.put(sg.inputs["Position"], b.vmath("SCALE", pos, scale=SCALE))
    return b.math("DIVIDE", sg.outputs[0], SCALE)


def _band(b, voxel, ob):
    """Band depth in voxels: deep enough for the Blend Radius and the sampled band to mesh."""
    r = _dv(b, ob, "b4d_vc_radius", "var * 0.01")
    return b.math("ADD", b.math("CEIL", b.math("DIVIDE", r, voxel)), float(MIN_BAND))


def from_mesh(b, ob, pos, voxel):
    oi = b.object_info(ob)
    real = b.new("GeometryNodeRealizeInstances")
    b.put(real.inputs[0], oi.outputs["Geometry"])
    tr = b.new("GeometryNodeTransform")
    b.put(tr.inputs[0], real.outputs[0])
    tr.inputs["Scale"].default_value = (SCALE,) * 3
    ms = b.new("GeometryNodeMeshToSDFGrid")
    b.put(ms.inputs["Mesh"], tr.outputs[0])
    b.put(ms.inputs["Voxel Size"], b.math("MULTIPLY", voxel, SCALE))
    b.put(ms.inputs["Band Width"], _band(b, voxel, ob))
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


def from_points(b, ob, pos, voxel):
    """A Particle Group: a ball on every particle, of its own size or of Radius."""
    oi = b.object_info(ob)
    r = _dv(b, ob, "b4d_vc_point_radius", "var * 0.01")
    if ob.b4d_vc_use_psize:
        size = b.new("GeometryNodeInputRadius").outputs[0]
        r = b.math("MULTIPLY", size, _dv(b, ob, "b4d_vc_psize_scale", "var * 0.01"))
    return _sampled(b, _points_sdf(b, oi.outputs["Geometry"], r, voxel), pos)


def from_spline(b, ob, pos, voxel):
    """A spline: balls along it, close enough to read as a tube of Radius."""
    oi = b.object_info(ob)
    r = _dv(b, ob, "b4d_vc_point_radius", "var * 0.01")
    cp = b.new("GeometryNodeCurveToPoints", mode="LENGTH")
    b.put(cp.inputs["Curve"], oi.outputs["Geometry"])
    b.put(cp.inputs["Length"], b.math("MAXIMUM", b.math("MULTIPLY", b.math("MINIMUM", r, voxel), 0.5), 1e-4))
    return _sampled(b, _points_sdf(b, cp.outputs["Points"], r, voxel), pos)


# --- joining a child to the result so far -------------------------------------------------------------------------

def join_sdf(b, acc, d, mode, shape, k):
    """acc and d are distances; k the Blend Radius in metres (0: a hard join)."""
    if acc is None:
        return d if mode == "ADD" else None
    if mode == "SUBTRACT":
        d = b.math("MULTIPLY", d, -1.0)
    if shape == "CHAMFER":
        root = math.sqrt(0.5)
        if mode == "ADD":
            return b.math("MINIMUM", b.math("MINIMUM", acc, d), b.math("MULTIPLY", b.math("SUBTRACT", b.math("ADD", acc, d), k), root))
        return b.math("MAXIMUM", b.math("MAXIMUM", acc, d), b.math("MULTIPLY", b.math("ADD", b.math("ADD", acc, d), k), root))
    return b.math("SMOOTH_MIN" if mode == "ADD" else "SMOOTH_MAX", acc, d, k)


def join_fog(b, acc, f, mode):
    if acc is None:
        return f if mode == "ADD" else None
    if mode == "ADD":
        return b.math("MINIMUM", b.math("ADD", acc, f), 1.0)
    if mode == "SUBTRACT":
        return b.math("MAXIMUM", b.math("SUBTRACT", acc, f), 0.0)
    return b.math("MINIMUM", acc, f)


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


def _filter(b, grid, flt, pos, voxel, fog, topo, background):
    """A Volume Filter on the result so far: a value field read from the filtered grid."""
    before = _read(b, grid, pos)
    if flt.b4d_vf_type == "SMOOTH":
        node = b.new("GeometryNodeGridMedian" if flt.b4d_vf_operator == "MEDIAN" else "GeometryNodeGridMean", data_type="FLOAT")
        b.put(node.inputs["Grid"], grid)
        b.put(node.inputs["Width"], _dv(b, flt, "b4d_vf_width"))
        b.put(node.inputs["Iterations"], _dv(b, flt, "b4d_vf_iterations"))
        after = _read(b, node.outputs[0], pos)
    else:                                                   # Reshape (SDF): move the surface out or in
        off = _dv(b, flt, "b4d_vf_offset", "var * 0.01")
        mode = flt.b4d_vf_reshape
        if mode in ("DILATE", "ERODE"):
            after = b.math("SUBTRACT" if mode == "DILATE" else "ADD", before, off)
        else:                                               # Close: out then in (fills gaps); Open: in then out
            first = b.math("SUBTRACT" if mode == "CLOSE" else "ADD", before, off)
            # the moved surface's own distances again: through polygons and back
            g1 = _to_grid(b, topo, first, background)
            gm = b.new("GeometryNodeGridToMesh")
            b.put(gm.inputs["Grid"], g1)
            gm.inputs["Threshold"].default_value = 0.0          # (its own default is 0.1)
            back = b.new("GeometryNodeMeshToSDFGrid")
            tr = b.new("GeometryNodeTransform")
            b.put(tr.inputs[0], gm.outputs[0])
            tr.inputs["Scale"].default_value = (SCALE,) * 3
            b.put(back.inputs["Mesh"], tr.outputs[0])
            b.put(back.inputs["Voxel Size"], b.math("MULTIPLY", voxel, SCALE))
            b.put(back.inputs["Band Width"], b.math("ADD", b.math("CEIL", b.math("DIVIDE", off, voxel)), float(MIN_BAND)))
            after = b.math("ADD" if mode == "CLOSE" else "SUBTRACT", _sampled(b, back.outputs[0], pos), off)
    strength = _dv(b, flt, "b4d_vf_strength", "var * 0.01")
    return b.math("ADD", before, b.math("MULTIPLY", b.math("SUBTRACT", after, before), strength))


def _read(b, grid, pos):
    sg = b.new("GeometryNodeSampleGrid", data_type="FLOAT")
    b.put(sg.inputs["Grid"], grid)
    b.put(sg.inputs["Position"], pos)
    return sg.outputs[0]


def build_shaper(shaper, layers, skin):
    """layers: [(object, input kind)] in Object Manager order; skin: the Volume Skin above it or None."""
    name = f"Blenda Volume [{shaper.name}]"
    tree = bpy.data.node_groups.get(name)
    if tree is None:
        tree = bpy.data.node_groups.new(name, "GeometryNodeTree")
    tree.nodes.clear()
    tree.interface.clear()
    tree.is_modifier = True
    tree.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    tree["b4d_owner"] = shaper.name
    b = B(tree, bpy.context.scene)
    go = b.new("NodeGroupOutput")
    fog = shaper.b4d_vs_type == "FOG"
    voxel_set = _dv(b, shaper, "b4d_vs_voxel", "max(var, 0.05) * 0.01")
    objs = [o for o, k in layers if k not in ("filter", None)]
    if not objs:
        b.put(go.inputs[0], _empty(b))
        return tree
    # the box: every child's extent, grown by the deepest blend or ball and a few voxels
    join = b.new("GeometryNodeJoinGeometry")
    margin = 0.0
    for o in reversed(objs):
        oi = b.object_info(o)
        real = b.new("GeometryNodeRealizeInstances")
        b.put(real.inputs[0], oi.outputs["Geometry"])
        b.put(join.inputs[0], real.outputs[0])
        margin = b.math("MAXIMUM", margin, b.math("ADD", _dv(b, o, "b4d_vc_radius", "var * 0.01"),
                                                   _dv(b, o, "b4d_vc_point_radius", "var * 0.01")))
    if fog:
        margin = b.math("ADD", margin, _dv(b, shaper, "b4d_vs_falloff", "var * 0.01"))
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
    background = 0.0 if fog else FAR
    acc = None
    falloff = b.math("MAXIMUM", _dv(b, shaper, "b4d_vs_falloff", "var * 0.01"), voxel) if fog else None
    for o, k in layers:
        if k is None:
            continue
        if k == "filter":
            if acc is None or (fog and o.b4d_vf_type != "SMOOTH"):
                continue
            grid = _to_grid(b, topology, acc, background)
            acc = _filter(b, grid, o, pos, voxel, fog, topology, background)
            continue
        d = {"formula": lambda: formula(b, o, pos), "mesh": lambda: from_mesh(b, o, pos, voxel),
             "points": lambda: from_points(b, o, pos, voxel), "spline": lambda: from_spline(b, o, pos, voxel)}[k]()
        mode = o.b4d_vc_mode
        if fog:
            f = b.math("MINIMUM", b.math("MAXIMUM", b.math("DIVIDE", b.math("MULTIPLY", d, -1.0), falloff), 0.0), 1.0)
            acc = join_fog(b, acc, f, mode)
        else:
            acc = join_sdf(b, acc, d, mode, o.b4d_vc_shape, _dv(b, o, "b4d_vc_radius", "var * 0.01"))
    if acc is None:
        b.put(go.inputs[0], _empty(b))
        return tree
    grid = _to_grid(b, topology, acc, background)
    out = []
    if skin is not None or fog:                              # the grid itself: the Skin reads it, Fog renders it
        vol = b.new("GeometryNodeStoreNamedGrid", data_type="FLOAT")
        vol.inputs["Name"].default_value = "density" if fog else "sdf"
        b.put(vol.inputs["Grid"], grid)
        out.append(vol.outputs[0])
    if skin is None and not fog:                             # on its own: the surface, in the viewport only
        gm = b.new("GeometryNodeGridToMesh")
        b.put(gm.inputs["Grid"], grid)
        gm.inputs["Threshold"].default_value = 0.0
        sw = b.new("GeometryNodeSwitch", input_type="GEOMETRY")
        b.put(sw.inputs["Switch"], b.new("GeometryNodeIsViewport").outputs[0])
        b.put(sw.inputs["True"], gm.outputs[0])
        out.append(sw.outputs[0])
    if skin is not None and skin.b4d_vm_sharp and not fog:   # Sharp Edges: the voxels near the surface, for volumes_sharp
        out.append(_band_points(b, grid, voxel))
    if len(out) == 1:
        b.put(go.inputs[0], out[0])
    else:
        j = b.new("GeometryNodeJoinGeometry")
        for g in out:
            b.put(j.inputs[0], g)
        b.put(go.inputs[0], j.outputs[0])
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

def build_skin(skin, shaper):
    name = f"Blenda Volume Skin [{skin.name}]"
    tree = bpy.data.node_groups.get(name)
    if tree is None:
        tree = bpy.data.node_groups.new(name, "GeometryNodeTree")
    tree.nodes.clear()
    tree.interface.clear()
    tree.is_modifier = True
    tree.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    tree["b4d_owner"] = skin.name
    b = B(tree, bpy.context.scene)
    gi, go = b.new("NodeGroupInput"), b.new("NodeGroupOutput")
    if shaper is None:
        b.put(go.inputs[0], _empty(b))
        return tree
    fog = shaper.b4d_vs_type == "FOG"
    if skin.b4d_vm_sharp and not fog:                       # the mesh volumes_sharp.py writes into the Skin itself
        out = gi.outputs[0]
    else:
        oi = b.object_info(shaper)
        gg = b.new("GeometryNodeGetNamedGrid", data_type="FLOAT")
        b.put(gg.inputs[0], oi.outputs["Geometry"])
        gg.inputs["Name"].default_value = "density" if fog else "sdf"
        grid = next(s for s in gg.outputs if s.type != "GEOMETRY")
        voxel = _dv(b, shaper, "b4d_vs_voxel", "max(var, 0.05) * 0.01")
        if fog:
            # densities rise inwards: the surface sits at Voxel Range Threshold of the way from empty to full
            thr = _dv(b, skin, "b4d_vm_threshold", "var * 0.01")
            if skin.b4d_vm_absolute:
                thr = _dv(b, skin, "b4d_vm_surface", "var * 0.01")
            # Grid to Mesh wants values that fall inwards: read the density back negated
            f = b.new("GeometryNodeFieldToGrid", data_type="FLOAT")
            f.grid_items.new("FLOAT", "Value")
            b.put(f.inputs[0], grid)
            b.put(f.inputs[1], b.math("SUBTRACT", thr, _read(b, grid, b.new("GeometryNodeInputPosition").outputs[0])))
            grid, thr = f.outputs[0], 0.0
        elif skin.b4d_vm_absolute:
            thr = _dv(b, skin, "b4d_vm_surface", "var * 0.01")
        else:                                               # 0 %: the innermost voxels, 50 %: the surface, 100 %: outermost
            thr = b.math("MULTIPLY", _dv(b, skin, "b4d_vm_threshold", "(var - 50.0) / 50.0"), b.math("MULTIPLY", voxel, 3.0))
        gm = b.new("GeometryNodeGridToMesh")
        b.put(gm.inputs["Grid"], grid)
        b.put(gm.inputs["Threshold"], thr)
        b.put(gm.inputs["Adaptivity"], _dv(b, skin, "b4d_vm_adaptive", "var * 0.01"))
        out = gm.outputs[0]
    if skin.b4d_vm_polys == "TRIS":
        tri = b.new("GeometryNodeTriangulate")
        b.put(tri.inputs[0], out)
        out = tri.outputs[0]
    from .primitives import _phong
    out = _phong(tree, out)
    b.put(go.inputs[0], out)
    from .node_arrange import arrange
    arrange(tree)
    return tree
