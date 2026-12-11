# SPDX-License-Identifier: GPL-3.0-or-later
"""The nodes of a Particle Group: one Geometry Nodes simulation that every emitter, force and mapper feeds.

Each simulated step runs the group's stages in Object Manager order (an emitter adds particles, a force changes their
velocity, a mapper changes their colour), then moves every particle by its velocity, ages it and removes the ones past
their lifetime. Particles are points of a point cloud carrying:
  velocity (vector, m/s), Color (RGBA), radius (m), age and lifetime (seconds, lifetime 0 = forever), id (int).
Settings live on the emitter, force and mapper objects (Blender properties, so they can be keyed) and reach the nodes
through drivers on Value nodes; only adding, removing or reordering stages, or changing a mode, builds the nodes again.

The step is split into separate functions (emit, forces, mappers, integrate) that only read and write those
attributes, so another back end (a GPU viewport preview) could run the same stages later."""
import contextlib
import math

import os
import bpy

# Blender's own axes: an emitter fires along its local +Y (the shown Z axis), its shape lies in its local XZ plane.
AXIS = (0.0, 1.0, 0.0)


_SOCKET_TYPES = {"VALUE": "NodeSocketFloat", "INT": "NodeSocketInt", "BOOLEAN": "NodeSocketBool",
                 "VECTOR": "NodeSocketVector", "RGBA": "NodeSocketColor", "ROTATION": "NodeSocketRotation",
                 "MATRIX": "NodeSocketMatrix", "STRING": "NodeSocketString", "GEOMETRY": "NodeSocketGeometry",
                 "OBJECT": "NodeSocketObject", "COLLECTION": "NodeSocketCollection", "IMAGE": "NodeSocketImage",
                 "MATERIAL": "NodeSocketMaterial"}


class _Links:
    """b.l: links.new that may cross a stage group's edge (B.link)."""

    def __init__(self, b):
        self.b = b

    def new(self, a, c, *_args):
        return self.b.link(a, c)


def remove_stages(tree):
    """The stage groups an earlier build of tree made (no longer used once its nodes are cleared)."""
    for name in list(tree.get("b4d_stage_groups", [])):
        g = bpy.data.node_groups.get(name)
        if g is not None and g.get("b4d_stage_of") == tree.name and g.users == 0:
            bpy.data.node_groups.remove(g)
    tree["b4d_stage_groups"] = []


class B:
    """A node tree under construction, with small helpers that take sockets or plain numbers."""

    def __init__(self, tree, scene):
        self.t, self.n, self.scene = tree, tree.nodes, scene
        self.l = _Links(self)   # links.new works across stage groups (see stage)
        self.root = tree
        self.subs = {}          # stage group (by pointer) -> its boundary: group node, its inputs and outputs so far
        self.stage_groups = []  # names of the stage groups made, removed on the next build
        self.needs = set()
        self.push = []          # [(mesh of loose vertices with b4d_push, [body names])] from Collide stages
        self.mask = None        # while a stage under Conditions is built: 1 for the particles they pass
        self.gate = None        # with Substeps: 1 on a frame's first substep (emitters make that frame's particles then)
        self.iteration = None   # with Substeps: which substep (random draws differ from one to the next)
        self.carriers = []      # names of the emitters with objects under them: their particles show those objects
        self.last = {}          # emitter name -> where it was on the last frame (a simulation state): births between
        self.want = set()       # the events a Spawn listens for: "HIT", "DEATH"
        self.events = {"HIT": [], "DEATH": []}   # this step's: points where particles hit or died (see _events)
        self.group = None       # the Particle Group being built
        self.members = None     # its cluster (particles.cluster), the first simulating them all; else None
        self.handout = []       # new particles a Spawn puts into another group, leaving with the group's geometry

    # --- stages in their own node groups ------------------------------------------------------------------------
    # Every node made or linked in a tree costs time that grows with the tree (Blender updates the whole tree each
    # time), so one tree of a thousand nodes took seconds to build. Each stage (an emitter, a force) is built in its own
    # small group instead, and a link that crosses into or out of one becomes a group input or output of it, made as
    # it is first needed. The nodes, and so the results, are the same; the world tree holds a group node per stage.

    @contextlib.contextmanager
    def stage(self, label):
        if self.t != self.root:                         # (stages do not nest: an inner one is part of the outer)
            yield
            return
        g = bpy.data.node_groups.new(f".B4D Particle Stage", "GeometryNodeTree")
        g["b4d_stage_of"] = self.root.name
        self.stage_groups.append(g.name)
        node = self.root.nodes.new("GeometryNodeGroup")
        node.node_tree = g
        node.label = label
        self.subs[g.as_pointer()] = {"tree": g, "node": node, "gi": g.nodes.new("NodeGroupInput"),
                                     "go": g.nodes.new("NodeGroupOutput"), "ins": {}, "outs": {}}
        self.t, self.n = g, g.nodes
        try:
            yield
        finally:
            self.t, self.n = self.root, self.root.nodes
        from .node_arrange import arrange_later
        arrange_later(g, "grid")

    def _port(self, sub, sock, in_out):
        """The group socket sock crosses by: an input fed from the world tree, or an output of a socket inside."""
        key = sock.as_pointer()
        seen = sub["ins" if in_out == "INPUT" else "outs"]
        if key in seen:
            return seen[key]
        kind = _SOCKET_TYPES.get(sock.type)
        if kind is None:
            raise TypeError(f"a {sock.type} socket cannot cross into a stage group")
        item = sub["tree"].interface.new_socket(sock.name or "Value", in_out=in_out, socket_type=kind)
        node, ident = sub["node"], item.identifier
        if in_out == "INPUT":
            self.root.links.new(sock, next(x for x in node.inputs if x.identifier == ident))
            seen[key] = next(x for x in sub["gi"].outputs if x.identifier == ident)
        else:
            sub["tree"].links.new(sock, next(x for x in sub["go"].inputs if x.identifier == ident))
            seen[key] = next(x for x in node.outputs if x.identifier == ident)
        return seen[key]

    def link(self, a, c):
        ta, tc = a.id_data, c.id_data
        if ta != tc:
            if ta != self.root:                         # out of the stage a was made in
                a = self._port(self.subs[ta.as_pointer()], a, "OUTPUT")
            if tc != self.root:                         # into the stage c is in
                a = self._port(self.subs[tc.as_pointer()], a, "INPUT")
        return tc.links.new(a, c)

    def new(self, typ, **attrs):
        node = self.n.new(typ)
        for k, v in attrs.items():
            setattr(node, k, v)
        return node

    def put(self, sock, value):
        if hasattr(value, "is_output"):
            self.link(value, sock)
        else:
            sock.default_value = value

    def math(self, op, a, b=None, c=None):
        m = self.new("ShaderNodeMath", operation=op)
        self.put(m.inputs[0], a)
        if b is not None:
            self.put(m.inputs[1], b)
        if c is not None:
            self.put(m.inputs[2], c)
        return m.outputs[0]

    def vmath(self, op, a, b=None, scale=None, c=None):
        m = self.new("ShaderNodeVectorMath", operation=op)
        self.put(m.inputs[0], a)
        if b is not None:
            self.put(m.inputs[1], b)
        if c is not None:
            self.put(m.inputs[2], c)
        if scale is not None:
            self.put(m.inputs["Scale"], scale)
        return m.outputs["Value" if op in ("LENGTH", "DOT_PRODUCT", "DISTANCE") else "Vector"]

    def imath(self, op, a, b=None):
        m = self.new("FunctionNodeIntegerMath", operation=op)
        self.put(m.inputs[0], a)
        if b is not None:
            self.put(m.inputs[1], b)
        return m.outputs[0]

    def xyz(self, x, y, z):
        c = self.new("ShaderNodeCombineXYZ")
        for i, v in enumerate((x, y, z)):
            self.put(c.inputs[i], v)
        return c.outputs[0]

    def driven(self, owner, path, expr="var", extra=()):
        """A Value node driven by owner.path; extra: (name, id, path) variables (an id may be a Scene)."""
        node = self.new("ShaderNodeValue")
        d = node.outputs[0].driver_add("default_value").driver
        d.type = "SCRIPTED"
        v = d.variables.new(); v.name = "var"; v.type = "SINGLE_PROP"
        if isinstance(owner, bpy.types.Scene):
            v.targets[0].id_type = "SCENE"
        v.targets[0].id = owner
        v.targets[0].data_path = path
        for name, ident, p in extra:
            w = d.variables.new(); w.name = name; w.type = "SINGLE_PROP"
            if isinstance(ident, bpy.types.Scene):
                w.targets[0].id_type = "SCENE"
            w.targets[0].id = ident
            w.targets[0].data_path = p
        d.expression = expr
        return node.outputs[0]

    def fps(self):
        return ("fps", self.scene, "render.fps")

    def attr(self, name, typ):
        a = self.new("GeometryNodeInputNamedAttribute", data_type=typ)
        a.inputs["Name"].default_value = name
        return a.outputs["Attribute"]

    def store(self, geo, name, typ, value, selection=None):
        st = self.new("GeometryNodeStoreNamedAttribute", data_type=typ, domain="POINT")
        self.l.new(geo, st.inputs["Geometry"])
        st.inputs["Name"].default_value = name
        self.put(st.inputs["Value"], value)
        if self.mask is not None:                       # under Conditions: only the particles they pass change
            selection = self.mask if selection is None else self.math("MULTIPLY", self.mask, selection)
        if selection is not None:
            self.put(st.inputs["Selection"], selection)
        return st.outputs["Geometry"]

    def rand(self, ident, seed, salt):
        """A random float in 0..1 for each particle, from its id, the stage's seed and a salt."""
        r = self.new("FunctionNodeRandomValue", data_type="FLOAT")
        self.put(r.inputs["ID"], ident)
        self.put(r.inputs["Seed"], self.math("ADD", seed, float(salt)))
        return r.outputs["Value"]

    def spread(self, base, u, amount):
        """base + amount * (u - 0.5): the variance is a spread in the value's own units, half each way (a speed of 100
        with a variance of 50 gives 75 to 125), never below 0."""
        return self.math("MAXIMUM", self.math("MULTIPLY_ADD", self.math("SUBTRACT", u, 0.5), amount, base), 0.0)

    def object_info(self, ob):
        oi = self.new("GeometryNodeObjectInfo", transform_space="RELATIVE")
        oi.inputs["Object"].default_value = ob
        return oi


# --- emitter -----------------------------------------------------------------------------------------------------

def _count(b, e, dt):
    """How many particles the emitter makes this step."""
    t = b.new("GeometryNodeInputSceneTime")
    frame, sec = t.outputs["Frame"], t.outputs["Seconds"]
    start = b.driven(e, "b4d_pe_start")
    mode = e.b4d_pe_mode
    if mode == "SHOT":
        hit = b.math("COMPARE", frame, start, 0.5)
        return b.math("MULTIPLY", hit, b.driven(e, "b4d_pe_count"))
    if mode == "PULSE":
        since = b.math("SUBTRACT", frame, start)
        every = b.math("MAXIMUM", b.driven(e, "b4d_pe_interval"), 1.0)
        on = b.math("MULTIPLY", b.math("COMPARE", b.math("FLOORED_MODULO", b.math("ROUND", since), every), 0.0, 0.5),
                    b.math("GREATER_THAN", since, -0.5))
        return b.math("MULTIPLY", on, b.driven(e, "b4d_pe_count"))
    # Constant: rate per second, counted from the start so fractions carry over from step to step
    start_sec = b.driven(e, "b4d_pe_start", "var / fps", (b.fps(),))
    stop = b.driven(e, "b4d_pe_stop")
    rate = b.driven(e, "b4d_pe_rate", "var * fps" if e.b4d_pe_per == "FRAME" else "var", (b.fps(),))
    now = b.math("SUBTRACT", sec, start_sec)
    before = b.math("SUBTRACT", now, dt)
    n = b.math("SUBTRACT", b.math("FLOOR", b.math("MULTIPLY", rate, b.math("MAXIMUM", now, 0.0))),
               b.math("FLOOR", b.math("MULTIPLY", rate, b.math("MAXIMUM", before, 0.0))))
    running = b.math("MAXIMUM", b.math("LESS_THAN", stop, 0.5), b.math("LESS_THAN", frame, b.math("ADD", stop, 0.5)))
    return b.math("MULTIPLY", n, running)


def _shape_point(b, e, ident, seed):
    """Where on the emitter's shape a particle is born, in the emitter's own space."""
    shape = e.b4d_pe_shape
    u, v, w = (b.rand(ident, seed, s) for s in (11, 12, 13))
    sx = b.driven(e, "b4d_pe_size[0]", "var * 0.01")
    sy = b.driven(e, "b4d_pe_size[1]", "var * 0.01")           # shown Y: Blender Z
    sz = b.driven(e, "b4d_pe_size[2]", "var * 0.01")           # shown Z: Blender Y, along the emission
    if shape == "RECTANGLE":
        return b.xyz(b.math("MULTIPLY", b.math("SUBTRACT", u, 0.5), sx), 0.0, b.math("MULTIPLY", b.math("SUBTRACT", v, 0.5), sy))
    if shape == "CUBE":
        return b.xyz(b.math("MULTIPLY", b.math("SUBTRACT", u, 0.5), sx), b.math("MULTIPLY", b.math("SUBTRACT", w, 0.5), sz),
                     b.math("MULTIPLY", b.math("SUBTRACT", v, 0.5), sy))
    rad = b.driven(e, "b4d_pe_radius", "var * 0.01")
    if shape == "CIRCLE":
        r = b.math("MULTIPLY", b.math("SQRT", u), rad)
        a = b.math("MULTIPLY", v, 2 * math.pi)
        return b.xyz(b.math("MULTIPLY", r, b.math("COSINE", a)), 0.0, b.math("MULTIPLY", r, b.math("SINE", a)))
    if shape == "SPHERE":
        r = b.math("MULTIPLY", b.math("POWER", u, 1.0 / 3.0), rad)
        return b.vmath("SCALE", _unit(b, v, w), scale=r)
    return b.xyz(0.0, 0.0, 0.0)                  # Point


def _unit(b, u, v):
    """An even random direction from two random numbers."""
    z = b.math("MULTIPLY_ADD", u, 2.0, -1.0)
    s = b.math("SQRT", b.math("MAXIMUM", b.math("SUBTRACT", 1.0, b.math("MULTIPLY", z, z)), 0.0))
    a = b.math("MULTIPLY", v, 2 * math.pi)
    return b.xyz(b.math("MULTIPLY", s, b.math("COSINE", a)), b.math("MULTIPLY", s, b.math("SINE", a)), z)


def _direction(b, e, ident, seed, local_pos):
    mode = e.b4d_pe_direction
    u, v = b.rand(ident, seed, 21), b.rand(ident, seed, 22)
    if mode == "RANDOM":
        return _unit(b, u, v)
    if mode == "RADIAL":
        return b.vmath("NORMALIZE", b.vmath("ADD", local_pos, b.vmath("SCALE", _unit(b, u, v), scale=1e-5)))
    # Axis: along +Y, spread inside a cone of the Spread angle (Custom: the same cone turned onto the Vector)
    cos_max = b.driven(e, "b4d_pe_spread", "cos(var / 2)")
    c = b.math("SUBTRACT", 1.0, b.math("MULTIPLY", u, b.math("SUBTRACT", 1.0, cos_max)))
    s = b.math("SQRT", b.math("MAXIMUM", b.math("SUBTRACT", 1.0, b.math("MULTIPLY", c, c)), 0.0))
    a = b.math("MULTIPLY", v, 2 * math.pi)
    cone = b.xyz(b.math("MULTIPLY", s, b.math("COSINE", a)), c, b.math("MULTIPLY", s, b.math("SINE", a)))
    if mode != "CUSTOM":
        return cone
    want = b.xyz(b.driven(e, "b4d_pe_vector[0]"), b.driven(e, "b4d_pe_vector[2]"), b.driven(e, "b4d_pe_vector[1]"))  # X, Y, Z as shown
    want = b.vmath("ADD", want, b.xyz(0.0, 1e-7, 0.0))
    al = b.new("FunctionNodeAlignRotationToVector", axis="Y")
    b.put(al.inputs["Vector"], want)
    rv = b.new("FunctionNodeRotateVector")
    b.put(rv.inputs["Vector"], cone); b.put(rv.inputs["Rotation"], al.outputs[0])
    return rv.outputs[0]


def _brightness(b, image, src, uv):
    """How bright image is on mesh src, at each point's spot on it (a field): 0 black, 1 white. The UVs are read from
    the nearest spot on the surface (the points don't carry them)."""
    near = b.new("GeometryNodeSampleNearestSurface", data_type="FLOAT_VECTOR")
    b.l.new(src, near.inputs["Mesh"]); b.put(near.inputs["Value"], b.attr(uv, "FLOAT_VECTOR"))
    b.put(near.inputs["Sample Position"], b.new("GeometryNodeInputPosition").outputs[0])
    tex = b.new("GeometryNodeImageTexture", extension="EXTEND")        # (repeating would bleed the far edge in)
    tex.inputs["Image"].default_value = image
    b.put(tex.inputs["Vector"], near.outputs[0])
    sep = b.new("FunctionNodeSeparateColor"); b.put(sep.inputs[0], tex.outputs["Color"])
    lum = b.math("MULTIPLY_ADD", sep.outputs[0], 0.2126, b.math("MULTIPLY_ADD", sep.outputs[1], 0.7152, b.math("MULTIPLY", sep.outputs[2], 0.0722)))
    return b.math("MINIMUM", b.math("MAXIMUM", lum, 0.0), 1.0)


def _mesh_points(b, e, count, seed, src_ob=None, how=None, image=None, uv=None):
    """Up to count points on the Mesh Emitter's object (its Surface, its Points or inside its Volume), each with the
    direction it leaves in stored as "_n": the surface normal (a random direction inside a volume). A Basic Emitter
    under an object passes that object and its Emit From (Polygon Center and Edges too), and for Surface an image
    whose brightness on the object's UVs (uv) sets where particles are born."""
    src = b.object_info(src_ob or e.b4d_pe_object).outputs["Geometry"]
    frame = b.new("GeometryNodeInputSceneTime").outputs["Frame"]
    step_seed = b.math("ADD", b.math("MULTIPLY", frame, 7919.0), b.math("MULTIPLY", seed, 104729.0))   # new spots each frame
    idx = b.new("GeometryNodeInputIndex").outputs[0]
    how = how or e.b4d_pe_source
    sel, wmap = _restriction(b, e), _weight(b, e)
    if how in ("POLYCENTER", "EDGES") and (sel is not None or wmap is not None):     # only the chosen faces or edges
        keep = sel if sel is not None else b.math("GREATER_THAN", wmap, 0.0)
        dg = b.new("GeometryNodeDeleteGeometry", domain="FACE" if how == "POLYCENTER" else "EDGE")
        b.l.new(src, dg.inputs["Geometry"]); b.put(dg.inputs["Selection"], b.math("LESS_THAN", keep, 0.5))
        src = dg.outputs[0]
    if how == "POLYCENTER":                                             # the middle of a face at random, out along its normal
        pts = b.new("GeometryNodePoints"); b.put(pts.inputs["Count"], count)
        ds = b.new("GeometryNodeAttributeDomainSize", component="MESH"); b.l.new(src, ds.inputs["Geometry"])
        n = ds.outputs["Face Count"]
        fi = b.math("MINIMUM", b.math("FLOOR", b.math("MULTIPLY", b.rand(idx, step_seed, 76), n)), b.math("SUBTRACT", n, 1.0))

        def on_face(field):
            si = b.new("GeometryNodeSampleIndex", data_type="FLOAT_VECTOR", domain="FACE")
            b.l.new(src, si.inputs["Geometry"]); b.put(si.inputs["Value"], field); b.put(si.inputs["Index"], fi)
            return si.outputs[0]
        b.put(pts.inputs["Position"], on_face(b.new("GeometryNodeInputPosition").outputs[0]))
        out = b.store(pts.outputs[0], "_n", "FLOAT_VECTOR", on_face(b.new("GeometryNodeInputNormal").outputs["Normal"]))
        return _none_without(b, out, n)
    if how == "EDGES":                                                  # anywhere along the edges, evenly by length
        m2c = b.new("GeometryNodeMeshToCurve"); b.l.new(src, m2c.inputs["Mesh"])
        sc = b.new("GeometryNodeSampleCurve", data_type="FLOAT", mode="FACTOR", use_all_curves=True)
        b.l.new(m2c.outputs[0], sc.inputs["Curves"]); b.put(sc.inputs["Factor"], b.rand(idx, step_seed, 77))
        pts = b.new("GeometryNodePoints"); b.put(pts.inputs["Count"], count)
        b.put(pts.inputs["Position"], sc.outputs["Position"])
        near = b.new("GeometryNodeSampleNearestSurface", data_type="FLOAT_VECTOR")
        b.l.new(src, near.inputs["Mesh"]); b.put(near.inputs["Value"], b.new("GeometryNodeInputNormal").outputs["Normal"])
        b.put(near.inputs["Sample Position"], sc.outputs["Position"])
        out = b.store(pts.outputs[0], "_n", "FLOAT_VECTOR", near.outputs[0])
        ds = b.new("GeometryNodeAttributeDomainSize", component="MESH"); b.l.new(src, ds.inputs["Geometry"])
        return _none_without(b, out, ds.outputs["Edge Count"])
    if how == "POINTS":
        if sel is not None or wmap is not None:                         # only the chosen points (and none weighing 0)
            keep = sel if sel is not None else True
            if wmap is not None:
                keep = b.math("MULTIPLY", keep if sel is not None else 1.0, b.math("GREATER_THAN", wmap, 0.0))
            dg = b.new("GeometryNodeDeleteGeometry", domain="POINT")
            b.l.new(src, dg.inputs["Geometry"]); b.put(dg.inputs["Selection"], b.math("LESS_THAN", keep, 0.5))
            src = dg.outputs[0]
        pts = b.new("GeometryNodePoints")
        b.put(pts.inputs["Count"], count)
        ds = b.new("GeometryNodeAttributeDomainSize", component="MESH")
        b.l.new(src, ds.inputs["Geometry"])
        vi = b.math("MINIMUM", b.math("FLOOR", b.math("MULTIPLY", b.rand(idx, step_seed, 71), ds.outputs["Point Count"])),
                    b.math("SUBTRACT", ds.outputs["Point Count"], 1.0))

        def on_vertex(field):
            si = b.new("GeometryNodeSampleIndex", data_type="FLOAT_VECTOR", domain="POINT")
            b.l.new(src, si.inputs["Geometry"]); b.put(si.inputs["Value"], field); b.put(si.inputs["Index"], vi)
            return si.outputs[0]
        b.put(pts.inputs["Position"], on_vertex(b.new("GeometryNodeInputPosition").outputs[0]))
        out = b.store(pts.outputs[0], "_n", "FLOAT_VECTOR", on_vertex(b.new("GeometryNodeInputNormal").outputs["Normal"]))
        if wmap is not None:                                            # a point weighing 0.3 keeps 3 in 10 of its particles
            si = b.new("GeometryNodeSampleIndex", data_type="FLOAT", domain="POINT")
            b.l.new(src, si.inputs["Geometry"]); b.put(si.inputs["Value"], wmap); b.put(si.inputs["Index"], vi)
            thin = b.new("GeometryNodeDeleteGeometry", domain="POINT")
            b.l.new(out, thin.inputs["Geometry"])
            b.put(thin.inputs["Selection"], b.math("GREATER_THAN", b.rand(idx, step_seed, 72), si.outputs[0]))
            out = thin.outputs[0]
        return out
    if how == "VOLUME":
        m2v = b.new("GeometryNodeMeshToVolume")
        b.l.new(src, m2v.inputs["Mesh"])
        bb = b.new("GeometryNodeBoundBox")
        b.l.new(src, bb.inputs["Geometry"])
        ext = b.vmath("SUBTRACT", bb.outputs["Max"], bb.outputs["Min"])
        sep = b.new("ShaderNodeSeparateXYZ"); b.put(sep.inputs[0], ext)
        box = b.math("MAXIMUM", b.math("MULTIPLY", b.math("MULTIPLY", sep.outputs[0], sep.outputs[1]), sep.outputs[2]), 1e-9)
        dv = b.new("GeometryNodeDistributePointsInVolume")
        b.l.new(m2v.outputs[0], dv.inputs["Volume"])
        b.put(dv.inputs["Density"], b.math("DIVIDE", b.math("MULTIPLY_ADD", count, 3.0, 8.0), box))   # (a box holds more)
        b.put(dv.inputs["Seed"], step_seed)
        pts = b.store(dv.outputs[0], "_n", "FLOAT_VECTOR", _unit(b, b.rand(idx, step_seed, 74), b.rand(idx, step_seed, 75)))
    else:                                                                   # Surface: evenly by area
        area = b.new("GeometryNodeInputMeshFaceArea").outputs[0]
        st = b.new("GeometryNodeAttributeStatistic", data_type="FLOAT", domain="FACE")
        b.l.new(src, st.inputs["Geometry"])
        b.put(st.inputs["Attribute"], area if wmap is None else b.math("MULTIPLY", area, wmap))    # the area that emits
        dp = b.new("GeometryNodeDistributePointsOnFaces", distribute_method="RANDOM")
        b.l.new(src, dp.inputs["Mesh"])
        if sel is not None:
            b.put(st.inputs["Selection"], sel)
            b.put(dp.inputs["Selection"], sel)
        dens = b.math("DIVIDE", b.math("MULTIPLY_ADD", count, 1.3, 8.0), b.math("MAXIMUM", st.outputs["Sum"], 1e-9))
        if image is not None and uv is not None:
            # how bright the image is on average over the surface, from a fixed sample of 4000 spots
            probe = b.new("GeometryNodeDistributePointsOnFaces", distribute_method="RANDOM")
            b.l.new(src, probe.inputs["Mesh"])
            b.put(probe.inputs["Density"], b.math("DIVIDE", 4000.0, b.math("MAXIMUM", st.outputs["Sum"], 1e-9)))
            if sel is not None:
                b.put(probe.inputs["Selection"], sel)
            mean = b.new("GeometryNodeAttributeStatistic", data_type="FLOAT", domain="POINT")
            b.l.new(probe.outputs["Points"], mean.inputs["Geometry"])
            b.put(mean.inputs["Attribute"], _brightness(b, image, src, uv))
            dens = b.math("DIVIDE", dens, b.math("MAXIMUM", mean.outputs["Mean"], 0.02))
        b.put(dp.inputs["Density"], dens if wmap is None else b.math("MULTIPLY", dens, wmap))
        b.put(dp.inputs["Seed"], step_seed)
        pts = b.store(dp.outputs["Points"], "_n", "FLOAT_VECTOR", dp.outputs["Normal"])
        if image is not None and uv is not None:
            dark = b.new("GeometryNodeDeleteGeometry", domain="POINT"); b.l.new(pts, dark.inputs["Geometry"])
            b.put(dark.inputs["Selection"], b.math("GREATER_THAN", b.rand(idx, step_seed, 78), _brightness(b, image, src, uv)))
            pts = dark.outputs[0]
    # a few more were made than asked for: shuffle them and keep count (spots in face order would favour the first faces)
    sort = b.new("GeometryNodeSortElements", domain="POINT")
    b.l.new(pts, sort.inputs["Geometry"]); b.put(sort.inputs["Sort Weight"], b.rand(idx, step_seed, 73))
    trim = b.new("GeometryNodeDeleteGeometry", domain="POINT")
    b.l.new(sort.outputs[0], trim.inputs["Geometry"]); b.put(trim.inputs["Selection"], b.math("GREATER_THAN", idx, b.math("SUBTRACT", count, 0.5)))
    return trim.outputs[0]


def _none_without(b, pts, n):
    """No particles from an object with none of what they are born on (no faces, no edges)."""
    dg = b.new("GeometryNodeDeleteGeometry", domain="POINT"); b.l.new(pts, dg.inputs["Geometry"])
    b.put(dg.inputs["Selection"], b.math("LESS_THAN", n, 0.5))
    return dg.outputs[0]


def _restriction(b, e):
    """The Mesh Emitter's Restriction (a Point or Polygon Selection: a true/false attribute) as a field, or None."""
    name = getattr(e, "b4d_pe_restrict", "")
    if not name or e.b4d_pe_source == "VOLUME":
        return None
    return b.attr(name, "BOOLEAN")


def _weight(b, e):
    """The Mesh Emitter's Vertex Map (a vertex group: 0 emits nothing, 1 emits fully) as a field, or None."""
    name = getattr(e, "b4d_pe_map", "")
    if not name or e.b4d_pe_source == "VOLUME":
        return None
    return b.attr(name, "FLOAT")


def _spline_points(b, e, count, seed, ident):
    """count points on the Spline Emitter's spline (at its points, or along it at random or every Interval), each
    with the way it leaves stored as "_n": along the spline, outward from it, or any way."""
    src = b.object_info(e.b4d_pe_spline).outputs["Geometry"]
    frame = b.new("GeometryNodeInputSceneTime").outputs["Frame"]
    step_seed = b.math("ADD", b.math("MULTIPLY", frame, 7919.0), b.math("MULTIPLY", seed, 104729.0))
    idx = b.new("GeometryNodeInputIndex").outputs[0]
    pts = b.new("GeometryNodePoints")
    b.put(pts.inputs["Count"], count)
    if e.b4d_pe_ssource == "POINTS":                                    # its points, the intermediate ones too
        c2p = b.new("GeometryNodeCurveToPoints", mode="EVALUATED")
        b.l.new(src, c2p.inputs["Curve"])
        on = b.store(c2p.outputs["Points"], "_t", "FLOAT_VECTOR", c2p.outputs["Tangent"])
        on = b.store(on, "_nm", "FLOAT_VECTOR", c2p.outputs["Normal"])
        ds = b.new("GeometryNodeAttributeDomainSize", component="POINTCLOUD")
        b.l.new(on, ds.inputs["Geometry"])
        n = ds.outputs["Point Count"]
        vi = b.math("MINIMUM", b.math("FLOOR", b.math("MULTIPLY", b.rand(idx, step_seed, 81), n)), b.math("SUBTRACT", n, 1.0))

        def at(field):
            si = b.new("GeometryNodeSampleIndex", data_type="FLOAT_VECTOR", domain="POINT")
            b.l.new(on, si.inputs["Geometry"]); b.put(si.inputs["Value"], field); b.put(si.inputs["Index"], vi)
            return si.outputs[0]
        pos = at(b.new("GeometryNodeInputPosition").outputs[0])
        tan, nrm = at(b.attr("_t", "FLOAT_VECTOR")), at(b.attr("_nm", "FLOAT_VECTOR"))
    else:                                                               # Along: by length over all its segments
        cl = b.new("GeometryNodeCurveLength")
        b.l.new(src, cl.inputs["Curve"])
        total = cl.outputs["Length"]
        if e.b4d_pe_sdist == "INTERVAL":                                # every Interval, taking turns along the spline
            iv = b.math("MAXIMUM", b.driven(e, "b4d_pe_sinterval", "var * 0.01"), 1e-4)
            spots = b.math("ADD", b.math("FLOOR", b.math("DIVIDE", total, iv)), 1.0)
            length = b.math("MULTIPLY", b.math("FLOORED_MODULO", ident, spots), iv)
        else:
            length = b.math("MULTIPLY", b.rand(idx, step_seed, 81), total)
        sc = b.new("GeometryNodeSampleCurve", mode="LENGTH", use_all_curves=True)
        b.l.new(src, sc.inputs["Curves"])
        b.put(sc.inputs["Length"], b.math("MINIMUM", length, total))
        pos, tan, nrm = sc.outputs["Position"], sc.outputs["Tangent"], sc.outputs["Normal"]
    # Thickness: off the spline, any way round it
    a = b.math("MULTIPLY", b.rand(idx, step_seed, 82), 2 * math.pi)
    side = b.vmath("NORMALIZE", b.vmath("ADD", b.vmath("SCALE", nrm, scale=b.math("COSINE", a)),
                                        b.vmath("SCALE", b.vmath("CROSS_PRODUCT", tan, nrm), scale=b.math("SINE", a))))
    thick = b.spread(b.driven(e, "b4d_pe_thick", "var * 0.01"), b.rand(idx, step_seed, 83), b.driven(e, "b4d_pe_thick_var", "var * 0.01"))
    b.put(pts.inputs["Position"], b.vmath("ADD", pos, b.vmath("SCALE", side, scale=thick)))
    return b.store(pts.outputs["Points"], "_n", "FLOAT_VECTOR", tan if e.b4d_pe_sdir == "TANGENT" else side)


def _normal_cone(b, e, ident, seed, normal):
    """Mesh and Spline Emitter: along each spot's direction, spread inside a cone of the Spread angle (or any way)."""
    u, v = b.rand(ident, seed, 21), b.rand(ident, seed, 22)
    if (e.b4d_pe_sdir if e.get("b4d_type") == "pt_splineemitter" else e.b4d_pe_mdir) == "RANDOM":
        return _unit(b, u, v)
    if e.get("b4d_type") != "pt_splineemitter" and e.b4d_pe_mdir == "CUSTOM":     # one way for all (X, Y, Z as shown)
        return b.vmath("NORMALIZE", b.xyz(b.driven(e, "b4d_pe_vector[0]"), b.driven(e, "b4d_pe_vector[2]"),
                                          b.math("ADD", b.driven(e, "b4d_pe_vector[1]"), 1e-7)))
    cos_max = b.driven(e, "b4d_pe_spread", "cos(var / 2)")
    c = b.math("SUBTRACT", 1.0, b.math("MULTIPLY", u, b.math("SUBTRACT", 1.0, cos_max)))
    sn = b.math("SQRT", b.math("MAXIMUM", b.math("SUBTRACT", 1.0, b.math("MULTIPLY", c, c)), 0.0))
    a = b.math("MULTIPLY", v, 2 * math.pi)
    cone = b.xyz(b.math("MULTIPLY", sn, b.math("COSINE", a)), c, b.math("MULTIPLY", sn, b.math("SINE", a)))
    al = b.new("FunctionNodeAlignRotationToVector", axis="Y")
    b.put(al.inputs["Vector"], normal)
    rv = b.new("FunctionNodeRotateVector")
    b.put(rv.inputs["Vector"], cone); b.put(rv.inputs["Rotation"], al.outputs[0])
    return rv.outputs[0]


def emit(b, geo, next_id, e, dt):
    """geo + the particles emitter e makes this step; returns (geo, next_id)."""
    count = _count(b, e, dt)
    if b.gate is not None:
        count = b.math("MULTIPLY", count, b.gate)
    idx = b.new("GeometryNodeInputIndex").outputs[0]
    ident = b.imath("ADD", next_id, idx)
    seed = b.driven(e, "b4d_pe_seed")
    k = e.get("b4d_type")
    from .particles import host, host_image, uv_name
    h = host(e)
    if h is not None:                                                 # a Basic Emitter under an object: emits from it
        new = _mesh_points(b, e, count, seed, src_ob=h, how=e.b4d_pe_osource, image=host_image(e, h), uv=uv_name(h))
        made = b.new("GeometryNodeAttributeDomainSize", component="POINTCLOUD")
        b.l.new(new, made.inputs["Geometry"])
        made = made.outputs["Point Count"]
        direction = _normal_cone(b, e, ident, seed, b.attr("_n", "FLOAT_VECTOR"))
    elif k in ("pt_meshemitter", "pt_splineemitter"):
        src = e.b4d_pe_object if k == "pt_meshemitter" else e.b4d_pe_spline
        if src is None or src.type != ("MESH" if k == "pt_meshemitter" else "CURVE"):
            return geo, next_id                                       # nothing to emit from yet
        new = _mesh_points(b, e, count, seed) if k == "pt_meshemitter" else _spline_points(b, e, count, seed, ident)
        made = b.new("GeometryNodeAttributeDomainSize", component="POINTCLOUD")
        b.l.new(new, made.inputs["Geometry"])
        made = made.outputs["Point Count"]
        direction = _normal_cone(b, e, ident, seed, b.attr("_n", "FLOAT_VECTOR"))
    else:
        pts = b.new("GeometryNodePoints")
        b.put(pts.inputs["Count"], count)
        oi = b.object_info(e)
        local = _shape_point(b, e, ident, seed)
        tp = b.new("FunctionNodeTransformPoint")
        b.put(tp.inputs["Vector"], local); b.put(tp.inputs["Transform"], oi.outputs["Transform"])
        b.put(pts.inputs["Position"], tp.outputs[0])
        td = b.new("FunctionNodeTransformDirection")
        b.put(td.inputs["Direction"], _direction(b, e, ident, seed, local)); b.put(td.inputs["Transform"], oi.outputs["Transform"])
        direction = td.outputs[0]
        if e.b4d_pe_direction == "CUSTOM" and e.b4d_pe_vspace == "GLOBAL":    # the scene's axes: the emitter's turn left out
            direction = _direction(b, e, ident, seed, local)
        new, made = pts.outputs["Points"], b.math("ROUND", count)
    speed = b.spread(b.driven(e, "b4d_pe_speed", "var * 0.01"), b.rand(ident, seed, 31), b.driven(e, "b4d_pe_speed_var", "var * 0.01"))
    vel = b.vmath("SCALE", b.vmath("NORMALIZE", direction), scale=speed)
    base_life = b.driven(e, "b4d_pe_life", "var / fps", (b.fps(),))
    life = b.math("MULTIPLY", b.spread(base_life, b.rand(ident, seed, 41), b.driven(e, "b4d_pe_life_var", "var / fps", (b.fps(),))),
                  b.math("GREATER_THAN", base_life, 0.0))             # a lifetime of 0 stays 0: forever
    rad = b.spread(b.driven(e, "b4d_pe_pradius", "var * 0.01"), b.rand(ident, seed, 51), b.driven(e, "b4d_pe_pradius_var", "var * 0.01"))
    if e.b4d_pe_color_mode == "RANDOM":          # any hue, kept bright and clear (three random channels came out muddy)
        col = b.new("FunctionNodeCombineColor", mode="HSV")
        b.put(col.inputs[0], b.rand(ident, seed, 61))
        b.put(col.inputs[1], b.math("MULTIPLY_ADD", b.rand(ident, seed, 62), 0.35, 0.6))
        b.put(col.inputs[2], b.math("MULTIPLY_ADD", b.rand(ident, seed, 63), 0.2, 0.8))
        sep = b.new("FunctionNodeSeparateColor")           # picked as seen on screen: into linear light, or it shows pale
        b.l.new(col.outputs[0], sep.inputs[0])
        lin = b.new("FunctionNodeCombineColor")
        for i in range(3):
            b.put(lin.inputs[i], b.math("POWER", sep.outputs[i], 2.2))
        color = lin.outputs[0]
    else:
        col = b.new("FunctionNodeCombineColor")
        for i, ch in enumerate(("Red", "Green", "Blue")):
            b.put(col.inputs[ch], b.driven(e, f"b4d_pe_color[{i}]"))
        color = col.outputs[0]
    last = b.last.get(e.name) if h is None and k == "pt_emitter" else None
    if last is not None:                     # spread along the way the emitter went since the last frame (a still
        t = b.rand(ident, seed, 71)          # emitter: no change)
        back = b.vmath("SCALE", b.vmath("SUBTRACT", last, oi.outputs["Location"]), scale=t)
        sp = b.new("GeometryNodeSetPosition")
        b.l.new(new, sp.inputs["Geometry"])
        b.put(sp.inputs["Offset"], back)
        new = sp.outputs[0]
    new = b.store(new, "velocity", "FLOAT_VECTOR", vel)
    new = b.store(new, "Color", "FLOAT_COLOR", color)
    new = b.store(new, "radius", "FLOAT", rad)
    if "birth_radius" in b.needs:
        new = b.store(new, "birth_radius", "FLOAT", rad)
    if "rotation" in b.needs:                    # born unturned (a missing rotation reads as zero, which never turns)
        st = b.new("GeometryNodeStoreNamedAttribute", data_type="QUATERNION", domain="POINT")
        b.l.new(new, st.inputs["Geometry"]); st.inputs["Name"].default_value = "rotation"
        new = st.outputs["Geometry"]
    new = b.store(new, "lifetime", "FLOAT", life)
    new = b.store(new, "age", "FLOAT", 0.0)
    new = b.store(new, "id", "INT", ident)
    if e.name in b.carriers:                                         # its particles show the objects under it
        new = b.store(new, "b4d_carry", "INT", b.carriers.index(e.name) + 1)
    if k in ("pt_meshemitter", "pt_splineemitter") or h is not None:
        rm = b.new("GeometryNodeRemoveAttribute")                # its leaving direction is used up
        b.l.new(new, rm.inputs["Geometry"]); rm.inputs["Name"].default_value = "_n"
        new = rm.outputs[0]
    join = b.new("GeometryNodeJoinGeometry")
    b.l.new(new, join.inputs[0])                  # a multi-input lists the last link first: the old particles stay first
    b.l.new(geo, join.inputs[0])
    return join.outputs[0], b.imath("ADD", next_id, made)


# --- forces ------------------------------------------------------------------------------------------------------

def _fields(b, f):
    """How strongly force f works on each particle: its Fields list (the strongest field wins), or None (fully,
    everywhere) with no fields."""
    from . import moclone_fx
    return moclone_fx.falloff(b.n, b.l, f)


def _push(b, geo, accel, dt, f=None):
    """velocity += accel * dt (times the force's fields)"""
    w = _fields(b, f) if f is not None else None
    if w is not None:
        accel = b.vmath("SCALE", accel, scale=w)
    v = b.vmath("ADD", b.attr("velocity", "FLOAT_VECTOR"), b.vmath("SCALE", accel, scale=dt))
    return b.store(geo, "velocity", "FLOAT_VECTOR", v)


def _axis(b, f, local):
    """The force object's local direction (Blender axes) in the group's space, unit length."""
    td = b.new("FunctionNodeTransformDirection")
    b.put(td.inputs["Direction"], local); b.put(td.inputs["Transform"], b.object_info(f).outputs["Transform"])
    return b.vmath("NORMALIZE", td.outputs[0])


def _centre(b, f):
    tp = b.new("FunctionNodeTransformPoint")
    b.put(tp.inputs["Vector"], (0.0, 0.0, 0.0)); b.put(tp.inputs["Transform"], b.object_info(f).outputs["Transform"])
    return tp.outputs[0]


def gravity(b, geo, f, dt):
    acc = b.vmath("SCALE", _axis(b, f, (0.0, 0.0, -1.0)), scale=b.driven(f, "b4d_pf_accel", "var * 0.01"))
    return _push(b, geo, acc, dt, f)


def wind(b, geo, f, dt):
    """Particles take on the wind's speed along its Z axis (shown), Response % of the difference each second."""
    air = b.vmath("SCALE", _axis(b, f, (0.0, 1.0, 0.0)), scale=b.driven(f, "b4d_pf_wind", "var * 0.01"))
    v = b.attr("velocity", "FLOAT_VECTOR")
    rate = b.math("SUBTRACT", 1.0, b.math("POWER", b.driven(f, "b4d_pf_response", "max(1 - var / 100, 0)"), dt))
    w = _fields(b, f)
    if w is not None:
        rate = b.math("MULTIPLY", rate, w)
    return b.store(geo, "velocity", "FLOAT_VECTOR", b.vmath("ADD", v, b.vmath("SCALE", b.vmath("SUBTRACT", air, v), scale=rate)))


def rotation(b, geo, f, dt):
    """Swirls particles round the Rotation object's Y axis (shown), counter-clockwise seen from above."""
    pos = b.new("GeometryNodeInputPosition").outputs[0]
    axis = _axis(b, f, (0.0, 0.0, 1.0))
    r = b.vmath("SUBTRACT", pos, _centre(b, f))
    tangent = b.vmath("NORMALIZE", b.vmath("CROSS_PRODUCT", axis, r))
    return _push(b, geo, b.vmath("SCALE", tangent, scale=b.driven(f, "b4d_pf_strength", "var * 0.01")), dt, f)


def vortex(b, geo, f, dt):
    """The air of a tornado (or whirlpool, dust devil), round the Vortex object's Y axis (shown), counter-clockwise
    seen from above; particles take on its speed, Response % of the difference each second (as with Wind). A
    Rankine vortex, as measured in real tornadoes: inside the core the air turns as one (faster further out), at the
    core's edge it is at Speed, outside it slows as 1/distance. The core is Core Radius wide at the bottom and Top
    Radius at Height, a funnel. Outside the core the air also spirals in (Inflow, a share of the turning speed);
    inside it rises (Updraft), less and less away from it; above Height the vortex fades out."""
    pos = b.new("GeometryNodeInputPosition").outputs[0]
    a = _axis(b, f, (0.0, 0.0, 1.0))
    d = b.vmath("SUBTRACT", pos, _centre(b, f))
    h = b.vmath("DOT_PRODUCT", d, a)
    rv = b.vmath("SUBTRACT", d, b.vmath("SCALE", a, scale=h))
    r = b.math("MAXIMUM", b.vmath("LENGTH", rv), 1e-4)
    height = b.driven(f, "b4d_vx_height", "max(var * 0.01, 1e-3)")
    up_to = b.math("MINIMUM", b.math("MAXIMUM", b.math("DIVIDE", h, height), 0.0), 1.0)
    r0, r1 = b.driven(f, "b4d_vx_core", "max(var * 0.01, 1e-3)"), b.driven(f, "b4d_vx_top", "max(var * 0.01, 1e-3)")
    core = b.math("MULTIPLY_ADD", b.math("SUBTRACT", r1, r0), up_to, r0)
    inside = b.math("LESS_THAN", r, core)
    shape = b.math("MINIMUM", b.math("DIVIDE", r, core), b.math("DIVIDE", core, r))      # r/R inside, R/r outside
    vt = b.math("MULTIPLY", shape, b.driven(f, "b4d_vx_speed", "var * 0.01"))
    turn = b.vmath("SCALE", b.vmath("NORMALIZE", b.vmath("CROSS_PRODUCT", a, rv)), scale=vt)
    inward = b.vmath("SCALE", b.vmath("NORMALIZE", rv),
                     scale=b.math("MULTIPLY", b.math("MULTIPLY", vt, b.driven(f, "b4d_vx_inflow", "-var / 100")),
                                  b.math("SUBTRACT", 1.0, inside)))
    lift = b.math("MULTIPLY", b.driven(f, "b4d_vx_updraft", "var * 0.01"), b.math("MULTIPLY", shape, shape))
    air = b.vmath("ADD", b.vmath("ADD", turn, inward), b.vmath("SCALE", a, scale=lift))
    fade = b.math("MINIMUM", b.math("MAXIMUM", b.math("DIVIDE", b.math("SUBTRACT", b.math("MULTIPLY", height, 1.25), h),
                                                                b.math("MULTIPLY", height, 0.25)), 0.0), 1.0)
    air = b.vmath("SCALE", air, scale=fade)
    v = b.attr("velocity", "FLOAT_VECTOR")
    rate = b.math("SUBTRACT", 1.0, b.math("POWER", b.driven(f, "b4d_pf_response", "max(1 - var / 100, 0)"), dt))
    w = _fields(b, f)
    if w is not None:
        rate = b.math("MULTIPLY", rate, w)
    return b.store(geo, "velocity", "FLOAT_VECTOR", b.vmath("ADD", v, b.vmath("SCALE", b.vmath("SUBTRACT", air, v), scale=rate)))


def attractor(b, geo, f, dt):
    """Pulls particles towards its centre (pushes them away with a negative Strength), no faster than Speed Limit."""
    pos = b.new("GeometryNodeInputPosition").outputs[0]
    to = b.vmath("NORMALIZE", b.vmath("SUBTRACT", _centre(b, f), pos))
    geo = _push(b, geo, b.vmath("SCALE", to, scale=b.driven(f, "b4d_pf_strength", "var * 0.01")), dt, f)
    v = b.attr("velocity", "FLOAT_VECTOR")
    lim = b.driven(f, "b4d_pf_limit", "var * 0.01 if var > 0 else 1e9")
    keep = b.math("MINIMUM", b.math("DIVIDE", lim, b.math("MAXIMUM", b.vmath("LENGTH", v), 1e-9)), 1.0)
    return b.store(geo, "velocity", "FLOAT_VECTOR", b.vmath("SCALE", v, scale=keep))


def field_force(b, geo, f, dt):
    """Pushes particles along its Z axis (shown) as hard as its fields say: the force is where its fields are."""
    acc = b.vmath("SCALE", _axis(b, f, (0.0, 1.0, 0.0)), scale=b.driven(f, "b4d_pf_strength", "var * 0.01"))
    return _push(b, geo, acc, dt, f)


def turbulence(b, geo, f, dt):
    t = b.new("GeometryNodeInputSceneTime").outputs["Seconds"]
    # 3D noise drifting through time costs about half of 4D noise for each particle (measured at 1M particles)
    noise = b.new("ShaderNodeTexNoise", noise_dimensions="3D")
    noise.inputs["Detail"].default_value = 0.0
    pos = b.new("GeometryNodeInputPosition").outputs[0]
    drift = b.vmath("SCALE", (1.0, 0.71, 1.37), scale=b.math("MULTIPLY", t, b.driven(f, "b4d_pf_frequency")))
    b.put(noise.inputs["Vector"], b.vmath("ADD", b.vmath("SCALE", pos, scale=b.driven(f, "b4d_pf_scale", "1 / max(var * 0.01, 1e-4)")), drift))
    b.put(noise.inputs["Scale"], 1.0)
    centred = b.vmath("MULTIPLY_ADD", noise.outputs["Color"], (4.0, 4.0, 4.0), c=(-2.0, -2.0, -2.0))
    acc = b.vmath("SCALE", centred, scale=b.driven(f, "b4d_pf_strength", "var * 0.01"))
    return _push(b, geo, acc, dt, f)


def _sample(b, geo, value, index, data="FLOAT_VECTOR"):
    si = b.new("GeometryNodeSampleIndex", data_type=data, domain="POINT")
    b.l.new(geo, si.inputs["Geometry"]); b.put(si.inputs["Value"], value); b.put(si.inputs["Index"], index)
    return si.outputs[0]


def flock(b, geo, f, dt):
    """Birds or fish: the three flocking rules, plus a cruising speed. As starlings do (Ballerini et al. 2008), each
    particle follows about seven neighbours: its nearest (Separation: it moves away when closer than Personal Space)
    and six more nearby, each the nearest in a random sixth of the flock (Alignment: it turns to their heading;
    Cohesion: it moves to their middle)."""
    pos = b.new("GeometryNodeInputPosition").outputs[0]
    v = b.attr("velocity", "FLOAT_VECTOR")
    ident = b.attr("id", "INT")
    near, heads, middles = None, [], []
    for j in range(7):
        ion = b.new("GeometryNodeIndexOfNearest"); b.put(ion.inputs["Position"], pos)
        if j:                                            # the nearest in a random sixth of the flock (a new sixth each time)
            rv = b.new("FunctionNodeRandomValue", data_type="INT")
            rv.inputs["Min"].default_value, rv.inputs["Max"].default_value, rv.inputs["Seed"].default_value = 0, 5, 101 * j
            b.put(rv.inputs["ID"], ident)
            b.put(ion.inputs["Group ID"], rv.outputs["Value"])
        p = _sample(b, geo, pos, ion.outputs["Index"])
        if j == 0:
            near = p
        heads.append(_sample(b, geo, v, ion.outputs["Index"])); middles.append(p)
    away = b.vmath("SUBTRACT", pos, near)
    dist = b.vmath("LENGTH", away)
    crowd = b.math("MAXIMUM", b.math("SUBTRACT", 1.0, b.math("DIVIDE", dist, b.driven(f, "b4d_fl_space", "max(var * 0.01, 1e-4)"))), 0.0)
    sep = b.vmath("SCALE", b.vmath("NORMALIZE", away), scale=b.math("MULTIPLY", crowd, b.driven(f, "b4d_fl_separate", "var * 0.01")))
    def mean(vs):
        t = vs[0]
        for x in vs[1:]:
            t = b.vmath("ADD", t, x)
        return b.vmath("SCALE", t, scale=1.0 / len(vs))
    align = b.vmath("SCALE", b.vmath("SUBTRACT", mean(heads), v), scale=b.driven(f, "b4d_fl_align", "var * 0.01"))
    cohere = b.vmath("SCALE", b.vmath("SUBTRACT", mean(middles), pos), scale=b.driven(f, "b4d_fl_cohere", "var * 0.01"))
    cruise = b.vmath("SUBTRACT", b.vmath("SCALE", b.vmath("NORMALIZE", v), scale=b.driven(f, "b4d_fl_speed", "var * 0.01")), v)
    # and a gentle pull to the whole flock's middle (a quarter of Cohesion), so a few that wander off come back
    st = b.new("GeometryNodeAttributeStatistic", data_type="FLOAT_VECTOR", domain="POINT")
    b.l.new(geo, st.inputs["Geometry"]); b.put(st.inputs["Attribute"], pos)
    whole = b.vmath("SCALE", b.vmath("SUBTRACT", st.outputs["Mean"], pos), scale=b.driven(f, "b4d_fl_cohere", "var * 0.0025"))
    acc = b.vmath("ADD", b.vmath("ADD", sep, align), b.vmath("ADD", b.vmath("ADD", cohere, whole), cruise))
    return _push(b, geo, acc, dt, f)


def follow_spline(b, geo, f, dt):
    """Particles fly along a spline: each heads along the curve's direction at its nearest point, at Speed, and is
    drawn back to the curve when it strays further than Path Radius; Steering is how quickly it turns to that."""
    sp = f.b4d_fs_spline
    if sp is None or sp.type != "CURVE":
        return geo
    c2p = b.new("GeometryNodeCurveToPoints", mode="COUNT")
    b.l.new(b.object_info(sp).outputs["Geometry"], c2p.inputs["Curve"]); c2p.inputs["Count"].default_value = 400
    path = b.store(c2p.outputs["Points"], "b4d_tangent", "FLOAT_VECTOR", c2p.outputs["Tangent"])
    v = b.attr("velocity", "FLOAT_VECTOR")
    # steer from where it will be a moment from now (path following looks ahead), so bends are met, not overshot
    pos = b.vmath("ADD", b.new("GeometryNodeInputPosition").outputs[0], b.vmath("SCALE", v, scale=0.3))
    sn = b.new("GeometryNodeSampleNearest", domain="POINT")
    b.l.new(path, sn.inputs["Geometry"]); b.put(sn.inputs["Sample Position"], pos)
    on = _sample(b, path, b.new("GeometryNodeInputPosition").outputs[0], sn.outputs["Index"])
    tan = b.vmath("NORMALIZE", _sample(b, path, b.attr("b4d_tangent", "FLOAT_VECTOR"), sn.outputs["Index"]))
    back = b.vmath("SUBTRACT", on, pos)
    dist = b.vmath("LENGTH", back)
    out = b.math("MAXIMUM", b.math("SUBTRACT", dist, b.driven(f, "b4d_fs_radius", "var * 0.01")), 0.0)
    want = b.vmath("ADD", b.vmath("SCALE", tan, scale=b.driven(f, "b4d_fs_speed", "var * 0.01")),
                   b.vmath("SCALE", b.vmath("NORMALIZE", back), scale=b.math("MULTIPLY", out, 4.0)))   # back within a quarter second
    rate = b.math("SUBTRACT", 1.0, b.math("POWER", b.driven(f, "b4d_pf_response", "max(1 - var / 100, 0)"), dt))
    w = _fields(b, f)
    if w is not None:
        rate = b.math("MULTIPLY", rate, w)
    return b.store(geo, "velocity", "FLOAT_VECTOR", b.vmath("ADD", v, b.vmath("SCALE", b.vmath("SUBTRACT", want, v), scale=rate)))


def _stick(b, geo, f, ob, dt):
    """Surface Flow, Stick: every particle lies on the surface, always, wherever it is (none caught or let go). Its
    velocity is kept as a heading in 3D and turned with the surface as it moves over it (from the normal it was on to
    the one it is on now), so what it does to that heading (a Math turning one part round) carries on over every
    face and edge; it moves only by the part along the surface, at the heading's full speed, and ends each step on
    the surface (placed so the step's move by velocity lands it there)."""
    mesh = b.object_info(solid(ob)).outputs["Geometry"]
    normal = b.new("GeometryNodeInputNormal").outputs["Normal"]

    def nearest(p):
        prox = b.new("GeometryNodeProximity", target_element="FACES")
        b.l.new(mesh, prox.inputs["Geometry"]); b.put(prox.inputs["Sample Position"], p)
        sn = b.new("GeometryNodeSampleNearestSurface", data_type="FLOAT_VECTOR")
        b.l.new(mesh, sn.inputs["Mesh"]); b.put(sn.inputs["Value"], normal); b.put(sn.inputs["Sample Position"], p)
        n = b.vmath("NORMALIZE", sn.outputs["Value"])
        side = b.math("SIGN", b.math("ADD", b.vmath("DOT_PRODUCT", b.vmath("SUBTRACT", p, prox.outputs["Position"]), n), 1e-6))
        return prox.outputs["Position"], b.vmath("SCALE", n, scale=side)

    pos = b.new("GeometryNodeInputPosition").outputs[0]
    v = b.attr("velocity", "FLOAT_VECTOR")
    _near, n = nearest(pos)
    old = b.attr("b4d_sn", "FLOAT_VECTOR")
    has_old = b.math("GREATER_THAN", b.vmath("LENGTH", old), 0.5)
    # the turn from the normal it was on to this one, applied to the heading (none on its first step)
    axis = b.vmath("CROSS_PRODUCT", old, n)
    ang = b.math("MULTIPLY", b.math("ARCCOSINE", b.math("MINIMUM", b.math("MAXIMUM", b.vmath("DOT_PRODUCT", old, n), -1.0), 1.0)), has_old)
    aa = b.new("FunctionNodeAxisAngleToRotation")
    b.put(aa.inputs["Axis"], b.vmath("NORMALIZE", b.vmath("ADD", axis, b.xyz(1e-9, 0.0, 0.0))))
    b.put(aa.inputs["Angle"], ang)
    rv = b.new("FunctionNodeRotateVector"); b.put(rv.inputs["Vector"], v); b.put(rv.inputs["Rotation"], aa.outputs[0])
    v = rv.outputs[0]
    if f.b4d_sf_square:                     # along the surface's own X or Y, whichever the heading is nearer
        sep = b.new("ShaderNodeSeparateXYZ"); b.put(sep.inputs[0], n)
        upish = b.math("GREATER_THAN", b.math("ABSOLUTE", sep.outputs[2]), 0.9)
        ref = b.xyz(0.0, upish, b.math("SUBTRACT", 1.0, upish))      # world up, or Y where the face looks up
        u = b.vmath("NORMALIZE", b.vmath("CROSS_PRODUCT", ref, n))
        w = b.vmath("CROSS_PRODUCT", n, u)
        a, c = b.vmath("DOT_PRODUCT", v, u), b.vmath("DOT_PRODUCT", v, w)
        pick = b.math("GREATER_THAN", b.math("ABSOLUTE", a), b.math("ABSOLUTE", c))
        way = b.vmath("ADD", b.vmath("SCALE", u, scale=b.math("MULTIPLY", pick, b.math("SIGN", a))),
                      b.vmath("SCALE", w, scale=b.math("MULTIPLY", b.math("SUBTRACT", 1.0, pick), b.math("SIGN", c))))
        v = b.vmath("SCALE", way, scale=b.vmath("LENGTH", v))
    along = b.vmath("SUBTRACT", v, b.vmath("SCALE", n, scale=b.vmath("DOT_PRODUCT", v, n)))
    speed = b.vmath("LENGTH", v)
    if f.b4d_sf_speed > 0.0 or f.animation_data is not None:
        speed = b.math("MAXIMUM", speed, b.driven(f, "b4d_sf_speed", "var * 0.01"))
    step = b.vmath("SCALE", b.vmath("NORMALIZE", along), scale=b.math("MULTIPLY", speed, dt))
    land, n2 = nearest(b.vmath("ADD", pos, step))
    there = b.vmath("ADD", land, b.vmath("SCALE", n2, scale=b.driven(f, "b4d_sf_offset", "var * 0.01")))
    geo = b.store(geo, "velocity", "FLOAT_VECTOR", v)
    geo = b.store(geo, "b4d_sn", "FLOAT_VECTOR", n)
    # integrate() then moves it by velocity * dt: placed that much short, it lands exactly there
    return b.store(geo, "position", "FLOAT_VECTOR", b.vmath("SUBTRACT", there, b.vmath("SCALE", v, scale=dt)))


def surface_flow(b, geo, f, dt):
    """Particles flow along a surface, wherever they came from: any particle that comes within Catch Distance of the
    Surface object (or would pass through it this step) is held on it from then on, at Height above it on the side it
    came from, and of its velocity only the part along the surface is kept, so Gravity runs it downhill, Wind and
    Turbulence push it about, and it follows the surface round curves. Surface Tension slows it as water creeps on a
    surface. Where the surface turns away more sharply than Drip Angle just ahead of it (a corner, an edge), or at an
    open edge, or under an overhang, it lets go and falls, as water drips; gentler bends it follows round. Flow Speed (if set) keeps held
    particles moving at least that fast; Grip is how firmly they are held. Particles a Spawn made (splash droplets)
    are caught only as they come back down onto it. Runs after the other forces, so it works on what they did."""
    ob = f.b4d_sf_object
    if ob is None or ob.type not in SURFACE_TYPES:
        return geo
    if f.b4d_sf_wrap:
        return _stick(b, geo, f, ob, dt)
    mesh = b.object_info(solid(ob)).outputs["Geometry"]
    normal = b.new("GeometryNodeInputNormal").outputs["Normal"]

    def normal_at(p):
        sn = b.new("GeometryNodeSampleNearestSurface", data_type="FLOAT_VECTOR")
        b.l.new(mesh, sn.inputs["Mesh"]); b.put(sn.inputs["Value"], normal); b.put(sn.inputs["Sample Position"], p)
        return b.vmath("NORMALIZE", sn.outputs["Value"])

    pos = b.new("GeometryNodeInputPosition").outputs[0]
    prox = b.new("GeometryNodeProximity", target_element="FACES")
    b.l.new(mesh, prox.inputs["Geometry"]); b.put(prox.inputs["Sample Position"], pos)
    near = prox.outputs["Position"]
    raw = normal_at(pos)
    side = b.math("SIGN", b.math("ADD", b.vmath("DOT_PRODUCT", b.vmath("SUBTRACT", pos, near), raw), 1e-6))
    n = b.vmath("SCALE", raw, scale=side)             # the normal on the particle's own side of the surface
    height = b.driven(f, "b4d_sf_offset", "var * 0.01")
    catch = b.math("ADD", b.driven(f, "b4d_sf_catch", "var * 0.01"), b.math("ADD", height, b.attr("radius", "FLOAT")))
    off = b.vmath("SUBTRACT", pos, near)
    sideways = b.vmath("LENGTH", b.vmath("SUBTRACT", off, b.vmath("SCALE", n, scale=b.vmath("DOT_PRODUCT", off, n))))
    on_face = b.math("LESS_THAN", sideways, b.math("MAXIMUM", b.math("MULTIPLY", b.vmath("LENGTH", off), 0.2), 0.002))
    v0 = b.attr("velocity", "FLOAT_VECTOR")
    # how sharply the surface turns just ahead, the way it is going: the normal a little further on (and a little in,
    # so past a corner it is the next face's) against this one's
    slide = b.vmath("SUBTRACT", v0, b.vmath("SCALE", n, scale=b.vmath("DOT_PRODUCT", v0, n)))
    look = b.math("MAXIMUM", b.math("MULTIPLY", b.vmath("LENGTH", slide), b.math("MULTIPLY", dt, 1.5)), 0.02)
    moving = b.math("GREATER_THAN", b.vmath("LENGTH", slide), 1e-4)
    probe = b.vmath("ADD", near, b.vmath("SCALE", b.vmath("SUBTRACT", b.vmath("NORMALIZE", slide),
                                                                  b.vmath("SCALE", n, scale=0.5)), scale=look))
    bend = b.math("MULTIPLY", moving, b.math("SUBTRACT", 1.0, b.vmath("DOT_PRODUCT", n, b.vmath("SCALE", normal_at(probe), scale=side))))
    drip_at = b.driven(f, "b4d_sf_drip", "1 - cos(min(var, 3.14159))")       # (bend: 1 - cos of the turn)
    sharp = b.math("GREATER_THAN", bend, drip_at)
    open_rim = b.math("MULTIPLY", b.math("SUBTRACT", 1.0, on_face), b.math("LESS_THAN", bend, 0.015))
    # under an overhang (a face turned more than 45 degrees towards the way Gravity pulls) a drop hangs and drips,
    # unless Drip Angle is 180 (never let go)
    pull = None                                       # the way Gravity pulls (Gravity objects and the project's)
    for gob in getattr(b, "gravities", []):
        gv = b.vmath("SCALE", _axis(b, gob, (0.0, 0.0, -1.0)), scale=b.driven(gob, "b4d_pf_accel", "var * 0.01"))
        pull = gv if pull is None else b.vmath("ADD", pull, gv)
    if project_gravity(b.scene):
        pull = _scene_fall(b) if pull is None else b.vmath("ADD", pull, _scene_fall(b))
    lets_go = b.math("MAXIMUM", sharp, open_rim)
    if pull is not None:
        under = b.math("MULTIPLY", b.math("GREATER_THAN", b.vmath("DOT_PRODUCT", n, b.vmath("NORMALIZE", pull)), 0.7071),
                       b.driven(f, "b4d_sf_drip", "1.0 if var < 3.14 else 0.0"))
        lets_go = b.math("MAXIMUM", lets_go, under)
    # caught when close, or when it would pass through the surface within this step (a fast drop moves further in a
    # step than Catch Distance); spawned ones (splash droplets) only as they come back down onto it
    ahead = b.vmath("DOT_PRODUCT", b.vmath("ADD", off, b.vmath("SCALE", v0, scale=dt)), n)
    through = b.math("MULTIPLY", b.math("LESS_THAN", ahead, 0.0),
                     b.math("LESS_THAN", prox.outputs["Distance"],
                            b.math("ADD", catch, b.math("MULTIPLY", b.vmath("LENGTH", v0), dt))))
    near_now = b.math("MAXIMUM", b.math("LESS_THAN", prox.outputs["Distance"], catch), through)
    rising = b.math("MULTIPLY", b.attr("b4d_spawned", "FLOAT"), b.math("GREATER_THAN", b.vmath("DOT_PRODUCT", v0, n), 0.0))
    caught = b.math("MULTIPLY", b.math("MULTIPLY", near_now, prox.outputs["Is Valid"]), b.math("SUBTRACT", 1.0, rising))
    held = b.math("MULTIPLY", b.math("MAXIMUM", b.attr("b4d_held", "FLOAT"), caught), b.math("SUBTRACT", 1.0, lets_go))
    # once it has let go it is not caught again until it has fallen clear (Catch Distance and more)
    gone = b.math("MULTIPLY", b.math("MAXIMUM", b.attr("b4d_let_go", "FLOAT"), b.math("MULTIPLY", lets_go, b.attr("b4d_held", "FLOAT"))),
                  b.math("LESS_THAN", prox.outputs["Distance"], b.math("MULTIPLY", catch, 4.0)))
    held = b.math("MULTIPLY", held, b.math("SUBTRACT", 1.0, gone))
    geo = b.store(geo, "b4d_let_go", "FLOAT", gone)
    geo = b.store(geo, "b4d_held", "FLOAT", held)
    # off a face (over a bend it follows round): the surface's direction there is the way out from the nearest point
    nn = b.vmath("NORMALIZE", b.vmath("ADD", b.vmath("SCALE", n, scale=on_face),
                                      b.vmath("SCALE", b.vmath("NORMALIZE", b.vmath("ADD", off, b.vmath("SCALE", n, scale=1e-5))),
                                              scale=b.math("SUBTRACT", 1.0, on_face))))
    v = b.attr("velocity", "FLOAT_VECTOR")
    along = b.vmath("SUBTRACT", v, b.vmath("SCALE", nn, scale=b.vmath("DOT_PRODUCT", v, nn)))
    if f.b4d_sf_cling > 0.0 or f.animation_data is not None:
        # Surface Tension: water held on a surface creeps rather than slides: a drag on its speed along the surface,
        # so it settles to a slow, steady crawl downhill
        # (a drag of up to 40 per second: at 50% a drop on a 30-degree slope creeps at about 25 cm/s, near what
        # rivulets on a window do; at 100% about 12 cm/s)
        along = b.vmath("SCALE", along, scale=b.math("EXPONENT", b.math("MULTIPLY", b.driven(f, "b4d_sf_cling", "-0.4 * var"), dt)))
    if f.b4d_sf_speed > 0.0 or f.animation_data is not None:
        ident = b.attr("id", "INT")
        wander = b.xyz(*(b.math("SUBTRACT", b.rand(ident, 7.0, k), 0.5) for k in (31, 32, 33)))
        way = b.vmath("NORMALIZE", b.vmath("ADD", along, b.vmath("SCALE", b.vmath("CROSS_PRODUCT", nn, wander), scale=1e-3)))
        speed = b.math("MAXIMUM", b.vmath("LENGTH", along), b.driven(f, "b4d_sf_speed", "var * 0.01"))
        along = b.vmath("SCALE", way, scale=speed)
    rate = b.math("SUBTRACT", 1.0, b.math("POWER", b.driven(f, "b4d_pf_response", "max(1 - var / 100, 0)"), dt))
    w = _fields(b, f)
    if w is not None:
        rate = b.math("MULTIPLY", rate, w)
    rate = b.math("MULTIPLY", rate, held)
    geo = b.store(geo, "velocity", "FLOAT_VECTOR", b.vmath("ADD", v, b.vmath("SCALE", b.vmath("SUBTRACT", along, v), scale=rate)))
    on = b.vmath("ADD", near, b.vmath("SCALE", nn, scale=height))
    return b.store(geo, "position", "FLOAT_VECTOR", b.vmath("ADD", pos, b.vmath("SCALE", b.vmath("SUBTRACT", on, pos), scale=rate)))


# --- mappers -----------------------------------------------------------------------------------------------------

def _own_group(m, key, name):
    """The mapper's own node group (its gradient or curve), or None for a new one: the one it has (a copy of it if
    another object has it too: a duplicated mapper gets its own); else, for a file from before groups were claimed,
    the one by its name; never one left over from a deleted mapper of the same name (it would bring that one's edits)."""
    g = bpy.data.node_groups.get(m.get(key, ""))
    if g is not None:
        if any(o is not m and o.get(key) == g.name for o in bpy.data.objects):
            g = g.copy()
    else:
        old = bpy.data.node_groups.get(name)
        g = old if old is not None and not old.get("b4d_claimed") else None
    return g


def ramp_group(m):
    """The Color Mapper's own gradient, kept in a small node group of its own so rebuilding the particle nodes keeps
    it. Factor 0..1 in, colour out."""
    name = f"Blenda Color Mapper [{m.name}]"
    g = _own_group(m, "b4d_ramp", name)
    if g is None:
        g = bpy.data.node_groups.new(name, "GeometryNodeTree")
        g.interface.new_socket("Factor", in_out="INPUT", socket_type="NodeSocketFloat")
        g.interface.new_socket("Color", in_out="OUTPUT", socket_type="NodeSocketColor")
        gi, go = g.nodes.new("NodeGroupInput"), g.nodes.new("NodeGroupOutput")
        ramp = g.nodes.new("ShaderNodeValToRGB")
        ramp.name = "Gradient"
        els = ramp.color_ramp.elements
        els[0].color = (1.0, 0.85, 0.25, 1.0)
        els[1].color = (0.55, 0.05, 0.6, 1.0)
        g.links.new(gi.outputs[0], ramp.inputs[0])
        g.links.new(ramp.outputs[0], go.inputs[0])
        g.use_fake_user = False
    g["b4d_claimed"] = True
    m["b4d_ramp"] = g.name
    return g


def _source(b, m):
    """The mapper's input, 0..1: Age % (0 at birth, 1 at the end of the lifetime) or Speed (1 at Maximum Speed)."""
    if m.b4d_pm_mode == "SPEED":
        f = b.math("DIVIDE", b.vmath("LENGTH", b.attr("velocity", "FLOAT_VECTOR")),
                   b.driven(m, "b4d_pm_max_speed", "max(var * 0.01, 1e-6)"))
    else:
        life = b.attr("lifetime", "FLOAT")
        f = b.math("MULTIPLY", b.math("DIVIDE", b.attr("age", "FLOAT"), b.math("MAXIMUM", life, 1e-6)),
                   b.math("GREATER_THAN", life, 0.0))
    return b.math("MINIMUM", b.math("MAXIMUM", f, 0.0), 1.0)


def _blend(b, m, old, new):
    """old -> new by the mapper's Strength."""
    return b.math("MULTIPLY_ADD", b.math("SUBTRACT", new, old), b.driven(m, "b4d_pm_strength", "var / 100"), old)


def color_mapper(b, geo, m, dt):
    """Colours particles from its gradient; with Map Into Luminance, the gradient's brightness also sets how much
    light each particle gives off (up to Luminance)."""
    grp = b.new("GeometryNodeGroup")
    grp.node_tree = ramp_group(m)
    b.put(grp.inputs[0], _source(b, m))
    grad = grp.outputs[0]
    if m.b4d_pm_into_color:
        mix = b.new("ShaderNodeMix", data_type="RGBA", blend_type="MIX")
        b.put(mix.inputs["Factor"], b.driven(m, "b4d_pm_strength", "var / 100"))
        b.put(mix.inputs["A"], b.attr("Color", "FLOAT_COLOR"))
        b.put(mix.inputs["B"], grad)
        geo = b.store(geo, "Color", "FLOAT_COLOR", mix.outputs["Result"])
    if m.b4d_pm_into_lum:
        hsv = b.new("FunctionNodeSeparateColor", mode="HSV")
        b.put(hsv.inputs[0], grad)
        lum = b.math("MULTIPLY", hsv.outputs[2], b.driven(m, "b4d_pm_lum"))
        geo = b.store(geo, "luminance", "FLOAT", _blend(b, m, b.attr("luminance", "FLOAT"), lum))
    return geo


def curve_group(m):
    """The Data Mapper's curve (0..1 in, 0..1 out), in a node group of its own so a rebuild keeps it."""
    name = f"Blenda Data Mapper [{m.name}]"
    g = _own_group(m, "b4d_curve", name)
    if g is None:
        g = bpy.data.node_groups.new(name, "GeometryNodeTree")
        g.interface.new_socket("Factor", in_out="INPUT", socket_type="NodeSocketFloat")
        g.interface.new_socket("Value", in_out="OUTPUT", socket_type="NodeSocketFloat")
        gi, go = g.nodes.new("NodeGroupInput"), g.nodes.new("NodeGroupOutput")
        c = g.nodes.new("ShaderNodeFloatCurve")
        c.name = "Curve"
        g.links.new(gi.outputs[0], c.inputs["Value"])
        g.links.new(c.outputs[0], go.inputs[0])
    g["b4d_claimed"] = True
    m["b4d_curve"] = g.name
    return g


def data_mapper(b, geo, m, dt):
    """Maps Age % or Speed through its curve into Lower..Upper, and sets that on the particles' Radius (% of the
    radius they were born with), Luminance, Opacity (%) or Speed (cm/s), by Strength."""
    grp = b.new("GeometryNodeGroup")
    grp.node_tree = curve_group(m)
    b.put(grp.inputs[0], _source(b, m))
    lo, hi = b.driven(m, "b4d_pm_lower"), b.driven(m, "b4d_pm_upper")
    val = b.math("MULTIPLY_ADD", grp.outputs[0], b.math("SUBTRACT", hi, lo), lo)
    target = m.b4d_pm_target
    if target == "RADIUS":
        r = b.math("MULTIPLY", b.attr("birth_radius", "FLOAT"), b.math("MULTIPLY", val, 0.01))
        return b.store(geo, "radius", "FLOAT", _blend(b, m, b.attr("radius", "FLOAT"), r))
    if target == "LUMINANCE":
        return b.store(geo, "luminance", "FLOAT", _blend(b, m, b.attr("luminance", "FLOAT"), val))
    if target == "OPACITY":
        clear = b.math("SUBTRACT", 1.0, b.math("MULTIPLY", val, 0.01))
        return b.store(geo, "transparency", "FLOAT", _blend(b, m, b.attr("transparency", "FLOAT"), clear))
    v = b.attr("velocity", "FLOAT_VECTOR")                 # Speed: keeps the direction, sets how fast
    sp = _blend(b, m, b.vmath("LENGTH", v), b.math("MULTIPLY", val, 0.01))
    return b.store(geo, "velocity", "FLOAT_VECTOR", b.vmath("SCALE", b.vmath("NORMALIZE", v), scale=sp))


SURFACE_TYPES = ("MESH", "FONT", "CURVE", "SURFACE", "META")   # objects with a surface particles can hit or flow on


def solid(o):
    """What particles hit or flow on for object o: o itself, or for a surface taking Hit Marks its unmarked stand-in
    (the marks read the particles, so the particles must not read the marks)."""
    p = o.get("b4d_hm_proxy")
    return p if isinstance(p, bpy.types.Object) and p.name in bpy.data.objects else o


def colliders(scene):
    """The objects particles hit, shown in the viewport: every mesh with a Collider Body (or Rigid Body) tag, and
    other objects with a surface (3D text, extruded curves) marked as particle colliders (b4d_collider, set by a
    preset dropped on them: Blender's bodies take only meshes). A preset's own floor (b4d_hidden_collider) is hit while
    out of sight: a preset shows nothing but its effect."""
    return sorted((o for o in scene.objects if ((not o.hide_viewport and o.visible_get()) or o.get("b4d_hidden_collider")) and (
        (o.type == "MESH" and o.rigid_body is not None) or (o.type in SURFACE_TYPES and o.get("b4d_collider")))),
        key=lambda o: o.name)


def pushable(o):
    """A collider that particles can move: a Rigid Body (not a Collider Body, not animated)."""
    return o.rigid_body is not None and o.rigid_body.type == "ACTIVE" and not o.rigid_body.kinematic


def collide(b, geo, c, dt):
    """Particles that would reach a collider this step bounce off it (losing Bounce's share of their speed into it and
    Friction's share along it) or die there. A ray along each particle's path, as long as this step's travel plus its
    radius, finds the hit. With Push Objects, what each hit takes from a particle (its mass times the speed it loses)
    is added up for every Rigid Body hit and handed out of the simulation, for the bodies to be pushed by it.
    c None: a group with no Collide of its own still bounces off every Collider (or Rigid Body) tag, as in C4D: each
    surface's own Bounciness and Friction (its tag's, kept in Blender's Restitution and Friction) say how."""
    hits = colliders(b.scene)
    if not hits:
        return geo
    tagged = c is None
    if not tagged and c.b4d_pc_mode == "KILL":                       # those that reached a surface last step are gone now
        gone = b.new("GeometryNodeDeleteGeometry", domain="POINT")
        b.l.new(geo, gone.inputs["Geometry"]); b.put(gone.inputs["Selection"], b.math("GREATER_THAN", b.attr("b4d_dying", "FLOAT"), 0.5))
        geo = gone.outputs[0]
    push = not tagged and c.b4d_pc_push and any(pushable(o) for o in hits)
    join = b.new("GeometryNodeJoinGeometry")
    for i, o in enumerate(hits):
        g = b.object_info(solid(o)).outputs["Geometry"]
        if push:                                        # which collider a ray hit: its number on every face
            st = b.new("GeometryNodeStoreNamedAttribute", data_type="FLOAT", domain="FACE")
            b.l.new(g, st.inputs["Geometry"]); st.inputs["Name"].default_value = "_cid"; st.inputs["Value"].default_value = float(i)
            g = st.outputs[0]
        if tagged:                                      # its tag's Bounciness and Friction on every face
            st = b.new("GeometryNodeStoreNamedAttribute", data_type="FLOAT_VECTOR", domain="FACE")
            b.l.new(g, st.inputs["Geometry"]); st.inputs["Name"].default_value = "_kbf"
            rb = o.rigid_body
            b.put(st.inputs["Value"], b.xyz(b.driven(o, "rigid_body.restitution") if rb else 0.2,
                                            b.driven(o, "rigid_body.friction") if rb else 0.2, 0.0))
            g = st.outputs[0]
        b.l.new(g, join.inputs[0])
    v = b.attr("velocity", "FLOAT_VECTOR")
    speed = b.vmath("LENGTH", v)
    way = b.vmath("NORMALIZE", v)
    rc = b.new("GeometryNodeRaycast", data_type="FLOAT_VECTOR" if tagged else "FLOAT")
    b.l.new(join.outputs[0], rc.inputs["Target Geometry"])
    b.put(rc.inputs["Source Position"], b.new("GeometryNodeInputPosition").outputs[0])
    b.put(rc.inputs["Ray Direction"], way)
    b.put(rc.inputs["Ray Length"], b.math("MULTIPLY_ADD", speed, dt, b.attr("radius", "FLOAT")))
    if push:
        b.put(rc.inputs["Attribute"], b.attr("_cid", "FLOAT"))
    elif tagged:
        b.put(rc.inputs["Attribute"], b.attr("_kbf", "FLOAT_VECTOR"))
        kbf = b.new("ShaderNodeSeparateXYZ"); b.put(kbf.inputs[0], rc.outputs["Attribute"])
    hit = b.math("MULTIPLY", rc.outputs["Is Hit"], b.math("GREATER_THAN", speed, 1e-6))
    # a particle born on the surface (an emitter sitting on a Collider floor) and leaving it by its front (the way its
    # normal faces) goes: its ray starts on the face and would hit it at once, pushing it back under the surface
    on = b.math("LESS_THAN", rc.outputs["Hit Distance"], 1e-4)
    leaving = b.math("GREATER_THAN", b.vmath("DOT_PRODUCT", v, rc.outputs["Hit Normal"]), 0.0)
    hit = b.math("MULTIPLY", hit, b.math("SUBTRACT", 1.0, b.math("MULTIPLY", on, leaving)))
    hit = b.math("MULTIPLY", hit, b.math("SUBTRACT", 1.0, b.attr("b4d_dying", "FLOAT")))   # (one hit each)
    if not tagged and c.b4d_pc_spawned == "PASS":                    # spawned particles (splash droplets) pass through: a Surface
        hit = b.math("MULTIPLY", hit, b.math("SUBTRACT", 1.0, b.attr("b4d_spawned", "FLOAT")))   # Flow takes them
    kill = not tagged and c.b4d_pc_mode == "KILL"
    events = "HIT" in b.want or (kill and "DEATH" in b.want)
    if kill:
        bounced = b.xyz(0.0, 0.0, 0.0)
    else:
        n = b.vmath("NORMALIZE", rc.outputs["Hit Normal"])
        # part of this step went on reaching the surface (took): the particle meets it at the speed it had then, not
        # with the whole step's Gravity already added, and only the rest of the step is travel after the bounce. Else
        # every bounce gains back what it loses and a dropped ball hops for ever
        took = b.math("MINIMUM", b.math("MAXIMUM", b.math("DIVIDE", b.math("SUBTRACT", rc.outputs["Hit Distance"],
                                                                         b.attr("radius", "FLOAT")),
                                                          b.math("MAXIMUM", speed, 1e-6)), 0.0), dt)
        left = b.math("SUBTRACT", dt, took)
        fall = _scene_fall(b) if project_gravity(b.scene) else None   # this step's Gravity, per second
        for gob in getattr(b, "gravities", []):
            gv = b.vmath("SCALE", _axis(b, gob, (0.0, 0.0, -1.0)), scale=b.driven(gob, "b4d_pf_accel", "var * 0.01"))
            fall = gv if fall is None else b.vmath("ADD", fall, gv)
        meet = v if fall is None else b.vmath("SUBTRACT", v, b.vmath("SCALE", fall, scale=left))
        into = b.vmath("SCALE", n, scale=b.vmath("DOT_PRODUCT", meet, n))  # the part of the velocity into the surface
        along = b.vmath("SUBTRACT", meet, into)
        keep = (b.math("MINIMUM", b.math("MAXIMUM", kbf.outputs[0], 0.0), 1.0) if tagged
                else b.driven(c, "b4d_pc_bounce", "var / 100"))
        if fall is not None:
            # resting contact: meeting the surface no faster than about one step of Gravity, it rests on it (still
            # sliding along it), rather than hopping a little every step
            rest_speed = b.math("MULTIPLY", b.math("MULTIPLY", b.vmath("LENGTH", fall), dt), 1.5)
            hops = b.math("GREATER_THAN", b.math("ABSOLUTE", b.vmath("DOT_PRODUCT", meet, n)), rest_speed)
            keep = b.math("MULTIPLY", keep, hops)
        grip = (b.math("SUBTRACT", 1.0, b.math("MINIMUM", b.math("MAXIMUM", kbf.outputs[1], 0.0), 1.0)) if tagged
                else b.driven(c, "b4d_pc_friction", "1 - var / 100"))
        bounced = b.vmath("SUBTRACT", b.vmath("SCALE", along, scale=grip),
                          b.vmath("SCALE", into, scale=keep))
        if fall is not None:                              # Gravity for the rest of the step; resting, only along the surface
            after = b.vmath("SCALE", fall, scale=left)
            press = b.vmath("SCALE", n, scale=b.vmath("DOT_PRODUCT", after, n))
            after = b.vmath("SUBTRACT", after, b.vmath("SCALE", press, scale=b.math("SUBTRACT", 1.0, hops)))
            bounced = b.vmath("ADD", bounced, after)
    rest = b.vmath("SUBTRACT", rc.outputs["Hit Position"], b.vmath("SCALE", way, scale=b.attr("radius", "FLOAT")))
    if not kill:                                          # (the step's move comes after, a whole step: start back by took)
        rest = b.vmath("SUBTRACT", rest, b.vmath("SCALE", bounced, scale=took))
    # one evaluation of the ray for every result (a field read after a change would cast it again from the new state)
    cap = b.new("GeometryNodeCaptureAttribute", domain="POINT")
    cap.capture_items.new("BOOLEAN", "hit"); cap.capture_items.new("VECTOR", "vel"); cap.capture_items.new("VECTOR", "pos")
    b.l.new(geo, cap.inputs["Geometry"])
    b.put(cap.inputs["hit"], hit); b.put(cap.inputs["vel"], bounced); b.put(cap.inputs["pos"], rest)
    if push:
        cap.capture_items.new("VECTOR", "imp"); cap.capture_items.new("FLOAT", "cid")
        mass = b.driven(c, "b4d_pc_mass", "var * 0.001")                   # grams to kg
        b.put(cap.inputs["imp"], b.vmath("SCALE", b.vmath("SUBTRACT", v, bounced), scale=mass))
        b.put(cap.inputs["cid"], rc.outputs["Attribute"])
        _hand_out(b, c, hits, cap)
    if events:
        cap.capture_items.new("VECTOR", "hp"); cap.capture_items.new("VECTOR", "hn")
        b.put(cap.inputs["hp"], rc.outputs["Hit Position"])
        hn = b.vmath("NORMALIZE", rc.outputs["Hit Normal"])          # facing the way the drop came from
        b.put(cap.inputs["hn"], b.vmath("SCALE", hn, scale=b.math("SIGN", b.math("ADD", b.math("MULTIPLY", b.vmath("DOT_PRODUCT", hn, way), -1.0), 1e-6))))
    if events:                                            # where they hit, for Spawns (and dying there, if it kills)
        ev = _events(b, cap.outputs["Geometry"], cap.outputs["hit"], pos=cap.outputs["hp"], n=cap.outputs["hn"])
        if "HIT" in b.want:
            b.events["HIT"].append(ev)
        if kill and "DEATH" in b.want:
            b.events["DEATH"].append(ev)
    if kill:
        # it ends this step where it hit (the step's move takes it there: start it back by one step), still moving
        # as it came, so a streak reaches right up to the surface; it is removed on the next step
        geo = b.store(cap.outputs["Geometry"], "b4d_dying", "FLOAT", 1.0, selection=cap.outputs["hit"])
        sp = b.new("GeometryNodeSetPosition")
        b.l.new(geo, sp.inputs["Geometry"]); b.put(sp.inputs["Selection"], cap.outputs["hit"])
        b.put(sp.inputs["Position"], b.vmath("SUBTRACT", cap.outputs["pos"], b.vmath("SCALE", v, scale=dt)))
        return sp.outputs[0]
    geo = b.store(cap.outputs["Geometry"], "velocity", "FLOAT_VECTOR", cap.outputs["vel"], selection=cap.outputs["hit"])
    sp = b.new("GeometryNodeSetPosition")
    b.l.new(geo, sp.inputs["Geometry"]); b.put(sp.inputs["Selection"], cap.outputs["hit"]); b.put(sp.inputs["Position"], cap.outputs["pos"])
    return sp.outputs[0]


def _events(b, geo, sel, pos=None, n=None):
    """The particles of geo where sel is 1, as event points for Spawns: at pos (default where they are), with their
    velocity as they came (b4d_ev_v) and the normal of the surface they hit, facing them (b4d_ev_n; none: up, and
    b4d_ev_hasn 0)."""
    mask, b.mask = b.mask, None                     # (Conditions limit the stage, not these new points)
    try:
        sep = b.new("GeometryNodeDeleteGeometry", domain="POINT")
        b.l.new(geo, sep.inputs["Geometry"]); b.put(sep.inputs["Selection"], b.math("LESS_THAN", sel, 0.5))
        ev = b.store(sep.outputs[0], "b4d_ev_v", "FLOAT_VECTOR", b.attr("velocity", "FLOAT_VECTOR"))
        ev = b.store(ev, "b4d_ev_n", "FLOAT_VECTOR", n if n is not None else b.xyz(0.0, 0.0, 1.0))
        ev = b.store(ev, "b4d_ev_hasn", "FLOAT", 1.0 if n is not None else 0.0)
        if pos is not None:
            sp = b.new("GeometryNodeSetPosition")
            b.l.new(ev, sp.inputs["Geometry"]); b.put(sp.inputs["Position"], pos)
            ev = sp.outputs[0]
        return ev
    finally:
        b.mask = mask


def _int_is(b, value, number):
    cmp_ = b.new("FunctionNodeCompare", data_type="INT", operation="EQUAL")
    a_, b_ = (next(i for i in cmp_.inputs if i.name == n and i.type == "INT" and i.enabled) for n in ("A", "B"))
    b.put(a_, value); b_.default_value = number
    return cmp_.outputs[0]


def spawn_uid(s):
    """A Spawn's own number: the particles it made carry it (b4d_spawned_by), so it never spawns from them again."""
    if not s.get("b4d_sp_uid"):
        import random
        s["b4d_sp_uid"] = random.randint(1, 2 ** 30)
    return int(s["b4d_sp_uid"])


def _cone(b, axis, width, u, v):
    """A random direction inside a cone of the given width round axis."""
    c = b.math("SUBTRACT", 1.0, b.math("MULTIPLY", u, b.math("SUBTRACT", 1.0, b.math("COSINE", b.math("MULTIPLY", width, 0.5)))))
    sn = b.math("SQRT", b.math("MAXIMUM", b.math("SUBTRACT", 1.0, b.math("MULTIPLY", c, c)), 0.0))
    a = b.math("MULTIPLY", v, 2 * math.pi)
    cone = b.xyz(b.math("MULTIPLY", sn, b.math("COSINE", a)), c, b.math("MULTIPLY", sn, b.math("SINE", a)))
    al = b.new("FunctionNodeAlignRotationToVector", axis="Y")
    b.put(al.inputs["Vector"], axis)
    rv = b.new("FunctionNodeRotateVector")
    b.put(rv.inputs["Vector"], cone); b.put(rv.inputs["Rotation"], al.outputs[0])
    return rv.outputs[0]


def spawn(b, s, ev, dt, trail=False):
    """The new particles Spawn s makes from event points ev (_events; for a trail, the moving particles themselves):
    Count each (fewer by Count Variation, each event by Chance), or for a trail Rate a second each. They leave in
    Direction (Bounce: a cone of Spread round the way the particle bounces off the surface; Up: up and out all round
    the surface's normal, from about 20 degrees up to Spread, as a splash's crown; Onward: a cone round the way it was
    going; Every Way) at Speed, carrying Inherit of the particle's own velocity, Size of its radius, living Lifetime;
    each spread by its Variation. They carry b4d_spawned (1) and b4d_spawned_by (this Spawn's number). No ids yet."""
    uid = spawn_uid(s)
    # never from particles this Spawn made itself
    own = b.new("GeometryNodeDeleteGeometry", domain="POINT")
    b.l.new(ev, own.inputs["Geometry"])
    b.put(own.inputs["Selection"], _int_is(b, b.attr("b4d_spawned_by", "INT"), uid))
    ev = own.outputs[0]
    pid = b.attr("id", "INT")
    seed = _frame_seed(b, 313.0)
    if trail:
        amount = b.math("FLOOR", b.math("MULTIPLY_ADD", b.driven(s, "b4d_sp_rate"), dt, b.rand(pid, seed, 1)))
    else:
        n = b.math("MULTIPLY", b.driven(s, "b4d_sp_count"),
                   b.math("SUBTRACT", 1.0, b.math("MULTIPLY", b.driven(s, "b4d_sp_count_var", "var / 100"), b.rand(pid, seed, 2))))
        lucky = b.math("LESS_THAN", b.rand(pid, seed, 3), b.driven(s, "b4d_sp_chance", "var / 100 + 1e-6"))
        amount = b.math("MULTIPLY", b.math("FLOOR", b.math("ADD", n, 0.5)), lucky)
    dup = b.new("GeometryNodeDuplicateElements", domain="POINT")
    b.l.new(ev, dup.inputs["Geometry"]); b.put(dup.inputs["Amount"], amount)
    new = dup.outputs["Geometry"]
    k = b.math("ADD", b.imath("MULTIPLY", pid, 131), b.new("GeometryNodeInputIndex").outputs[0])   # each new one's draws
    vin = b.attr("b4d_ev_v", "FLOAT_VECTOR") if not trail else b.attr("velocity", "FLOAT_VECTOR")
    nrm = b.attr("b4d_ev_n", "FLOAT_VECTOR") if not trail else b.xyz(0.0, 0.0, 1.0)
    hasn = b.attr("b4d_ev_hasn", "FLOAT") if not trail else 0.0
    way = b.vmath("NORMALIZE", b.vmath("ADD", vin, b.vmath("SCALE", nrm, scale=-1e-6)))
    u, v = b.rand(k, seed, 11), b.rand(k, seed, 12)
    width = b.driven(s, "b4d_sp_spread")
    mode = s.b4d_sp_dir
    if mode == "ALL":
        d = _unit(b, u, v)
    elif mode == "SURFACE":
        t = b.vmath("NORMALIZE", b.vmath("SUBTRACT", _unit(b, u, v), b.vmath("SCALE", nrm, scale=b.vmath("DOT_PRODUCT", _unit(b, u, v), nrm))))
        low = b.math("MINIMUM", 0.35, width)
        up = b.math("MULTIPLY_ADD", b.rand(k, seed, 13), b.math("SUBTRACT", width, low), low)
        d = b.vmath("ADD", b.vmath("SCALE", t, scale=b.math("COSINE", up)), b.vmath("SCALE", nrm, scale=b.math("SINE", up)))
    else:
        axis = way
        if mode == "BOUNCE":                              # the way it bounces off the surface (no surface: onward)
            refl = b.vmath("SUBTRACT", way, b.vmath("SCALE", nrm, scale=b.math("MULTIPLY", 2.0, b.vmath("DOT_PRODUCT", way, nrm))))
            axis = b.vmath("NORMALIZE", b.vmath("ADD", b.vmath("SCALE", refl, scale=hasn),
                                                b.vmath("SCALE", way, scale=b.math("SUBTRACT", 1.0, hasn))))
        d = _cone(b, axis, width, u, v)
    speed = b.math("MULTIPLY", b.driven(s, "b4d_sp_speed", "var * 0.01"),
                   b.math("MAXIMUM", b.math("MULTIPLY_ADD", b.math("SUBTRACT", b.rand(k, seed, 14), 0.5), b.driven(s, "b4d_sp_speed_var", "var / 100"), 1.0), 0.0))
    vel = b.vmath("ADD", b.vmath("SCALE", d, scale=speed), b.vmath("SCALE", vin, scale=b.driven(s, "b4d_sp_inherit", "var / 100")))
    rad = b.math("MULTIPLY", b.attr("radius", "FLOAT"), b.math("MULTIPLY", b.driven(s, "b4d_sp_size", "var / 100"),
                 b.math("MAXIMUM", b.math("MULTIPLY_ADD", b.math("SUBTRACT", b.rand(k, seed, 15), 0.5), b.driven(s, "b4d_sp_size_var", "var / 100"), 1.0), 0.0)))
    life = b.math("MULTIPLY", b.driven(s, "b4d_sp_life"),
                  b.math("MAXIMUM", b.math("MULTIPLY_ADD", b.math("SUBTRACT", b.rand(k, seed, 16), 0.5), b.driven(s, "b4d_sp_life_var", "var / 100"), 1.0), 0.01))
    # where: just off the surface it hit; a trail along the way the particle went this step
    off = b.vmath("SCALE", nrm, scale=b.math("MULTIPLY", hasn, b.math("ADD", rad, 0.002)))
    if trail:
        off = b.vmath("SCALE", vin, scale=b.math("MULTIPLY", dt, b.math("SUBTRACT", 0.0, b.rand(k, seed, 17))))
    sp = b.new("GeometryNodeSetPosition")
    b.l.new(new, sp.inputs["Geometry"]); b.put(sp.inputs["Offset"], off)
    new = sp.outputs[0]
    new = b.store(new, "velocity", "FLOAT_VECTOR", vel)
    new = b.store(new, "radius", "FLOAT", rad)
    if "birth_radius" in b.needs:
        new = b.store(new, "birth_radius", "FLOAT", rad)
    new = b.store(new, "lifetime", "FLOAT", life)
    new = b.store(new, "age", "FLOAT", 0.0)
    if s.b4d_sp_color_mode == "SET":
        col = b.new("FunctionNodeCombineColor")
        for i, ch in enumerate(("Red", "Green", "Blue")):
            b.put(col.inputs[ch], b.driven(s, f"b4d_sp_color[{i}]"))
        new = b.store(new, "Color", "FLOAT_COLOR", col.outputs[0])
    for name in ("b4d_held", "b4d_let_go", "b4d_dying"):
        new = b.store(new, name, "FLOAT", 0.0)
    new = b.store(new, "b4d_spawned", "FLOAT", 1.0)
    new = b.store(new, "b4d_spawned_by", "INT", uid)
    for name in ("b4d_ev_v", "b4d_ev_n", "b4d_ev_hasn"):
        rm = b.new("GeometryNodeRemoveAttribute")
        b.l.new(new, rm.inputs["Geometry"]); rm.inputs["Name"].default_value = name
        new = rm.outputs[0]
    return new


def _join(b, geos):
    j = b.new("GeometryNodeJoinGeometry")
    for g in reversed(geos):                            # (a multi-input lists the last link first)
        b.l.new(g, j.inputs[0])
    return j.outputs[0]


def _with_ids(b, new, next_id):
    """new particles get ids following on from next_id; returns (new, next_id)."""
    new = b.store(new, "id", "INT", b.imath("ADD", next_id, b.new("GeometryNodeInputIndex").outputs[0]))
    size = b.new("GeometryNodeAttributeDomainSize", component="POINTCLOUD")
    b.l.new(new, size.inputs["Geometry"])
    return new, b.imath("ADD", next_id, size.outputs["Point Count"])


def _hand_out(b, c, hits, cap):
    """The push on each Rigid Body this step (kg m/s), as one loose vertex each with a "b4d_push" attribute: the
    smallest thing that can leave the simulation and be read after it (loose vertices are neither drawn nor rendered)."""
    bodies = [(i, o) for i, o in enumerate(hits) if pushable(o)]
    sw = b.new("GeometryNodeIndexSwitch", data_type="VECTOR")
    while len(sw.inputs) - 2 < len(bodies):
        sw.index_switch_items.new()
    # only the few particles that hit something this step are summed: one pass over all of them, not one per body
    hitters = b.new("GeometryNodeDeleteGeometry", domain="POINT")
    b.l.new(cap.outputs["Geometry"], hitters.inputs["Geometry"])
    b.put(hitters.inputs["Selection"], b.math("SUBTRACT", 1.0, cap.outputs["hit"]))
    for k, (i, o) in enumerate(bodies):
        st = b.new("GeometryNodeAttributeStatistic", data_type="FLOAT_VECTOR", domain="POINT")
        b.l.new(hitters.outputs[0], st.inputs["Geometry"])
        b.put(st.inputs["Selection"], b.math("COMPARE", cap.outputs["cid"], float(i), 0.5))
        b.put(st.inputs["Attribute"], cap.outputs["imp"])
        b.put(sw.inputs[str(k)], st.outputs["Sum"])
    b.put(sw.inputs["Index"], b.new("GeometryNodeInputIndex").outputs[0])
    pts = b.new("GeometryNodePoints"); pts.inputs["Count"].default_value = len(bodies)
    mesh = b.new("GeometryNodePointsToVertices")
    b.l.new(pts.outputs[0], mesh.inputs["Points"])
    b.push.append((b.store(mesh.outputs["Mesh"], "b4d_push", "FLOAT_VECTOR", sw.outputs[0]), [o.name for _i, o in bodies]))


# --- the step ----------------------------------------------------------------------------------------------------

def substeps(scene):
    return max(1, int(getattr(scene, "b4d_sim_substeps", 1)))


def scene_gravity(b, geo, dt):
    """The project's Gravity (Project Settings > Simulation, shared with Dynamics; m/s per second, 0 by default):
    pulls every particle straight down, on top of any Gravity objects, as in C4D."""
    if not project_gravity(b.scene):
        return geo
    v = b.vmath("ADD", b.attr("velocity", "FLOAT_VECTOR"), b.vmath("SCALE", _scene_fall(b), scale=dt))
    return b.store(geo, "velocity", "FLOAT_VECTOR", v)


def project_gravity(scene):
    """The project's Gravity, m/s per second (0: none; things fall only by Gravity objects)."""
    return float(getattr(scene, "b4d_dyn_gravity", 0.0) or 0.0)


def _scene_fall(b):
    c = b.new("ShaderNodeCombineXYZ")
    b.put(c.inputs["Z"], b.driven(b.scene, "b4d_dyn_gravity", "-var"))
    return c.outputs[0]


FLOW = "Fluid Flow"


def fluid_flow(dom, scene):
    """The hidden Volume that reads a fluid's saved flow (the velocity in its OpenVDB cache, one file per frame),
    placed on the fluid's box; None if dom is no Fluid Domain. Mantaflow keeps velocity in cells per its own time
    unit: b4d_flow_scale turns that into metres a second (cell size x 2.5, Blender's 0.1 base step at 25 fps; checked
    against a 1 m/s inflow). The frame before is read: that flow moves them from it to this one (and in Replay it is
    saved by then)."""
    from . import fluids
    from mathutils import Matrix, Vector
    d = fluids.domain(dom)
    if d is None:
        return None
    if d.cache_data_format != "OPENVDB":
        d.cache_data_format = "OPENVDB"
    if d.use_adaptive_domain:                          # a box that shrinks saves its flow at a scale it can't be read at
        d.use_adaptive_domain = False
    name = f"{FLOW} [{dom.name}]"
    vol = bpy.data.objects.get(name)
    if vol is None or vol.type != "VOLUME":
        vd = bpy.data.volumes.new(name)
        vol = bpy.data.objects.new(name, vd)
        vol["b4d_internal"] = True
        vol.hide_select = True
        vol.hide_render = True
        vol.display_type = "BOUNDS"
        scene.collection.objects.link(vol)
        vol.hide_set(True)
    vd = vol.data
    first = d.cache_frame_start
    path = os.path.join(d.cache_directory, "data", f"fluid_data_{first:04d}.vdb")
    if vd.filepath != path:
        vd.filepath = path
    vd.is_sequence = True
    vd.frame_start = first + 1                         # scene frame f reads file f - 1
    vd.frame_duration = max(d.cache_frame_end - first + 1, 1)
    vd.frame_offset = first - 1
    vd.sequence_mode = "EXTEND"
    lo = Vector(min(c[i] for c in dom.bound_box) for i in range(3))
    m = dom.matrix_world
    loc, rot, _s = m.decompose()
    vol.matrix_world = Matrix.LocRotScale(m @ lo, rot, (1.0, 1.0, 1.0))
    longest = max(dom.dimensions)
    vol["b4d_flow_scale"] = longest / max(d.resolution_max, 1) * 2.5 * d.time_scale
    return vol


def follow_fluid(b, geo, e, k):
    """The particles tagged k (made by emitter e): their velocity turned toward the flow of e's fluid where they are,
    all the way at a Strength of 100%."""
    vol = bpy.data.objects.get(f"{FLOW} [{e.b4d_pe_fluid.name}]")
    if vol is None:
        return geo
    oi = b.object_info(vol)
    gg = b.new("GeometryNodeGetNamedGrid", data_type="VECTOR")
    b.l.new(oi.outputs["Geometry"], gg.inputs["Volume"]); gg.inputs["Name"].default_value = "velocity"
    sg = b.new("GeometryNodeSampleGrid", data_type="VECTOR")
    b.l.new(gg.outputs["Grid"], sg.inputs["Grid"])
    b.put(sg.inputs["Position"], b.new("GeometryNodeInputPosition").outputs[0])
    rv = b.new("FunctionNodeRotateVector")                # (the fluid's box may be turned)
    b.put(rv.inputs["Vector"], sg.outputs[0]); b.l.new(oi.outputs["Rotation"], rv.inputs["Rotation"])
    flow = b.vmath("SCALE", rv.outputs[0], scale=b.driven(vol, '["b4d_flow_scale"]'))
    v = b.attr("velocity", "FLOAT_VECTOR")
    s = b.driven(e, "b4d_pe_ff_strength", "min(max(var / 100, 0), 1)")
    to = b.vmath("ADD", v, b.vmath("SCALE", b.vmath("SUBTRACT", flow, v), scale=s))
    return b.store(geo, "velocity", "FLOAT_VECTOR", to, selection=_int_is(b, b.attr("b4d_ff", "INT"), k))


def integrate(b, geo, dt):
    """Move every particle by its velocity, age it, and remove those past their lifetime."""
    age = b.math("ADD", b.attr("age", "FLOAT"), dt)
    life = b.attr("lifetime", "FLOAT")
    dead = b.math("MULTIPLY", b.math("GREATER_THAN", life, 0.0), b.math("GREATER_THAN", age, life))
    if "DEATH" in b.want:
        b.events["DEATH"].append(_events(b, geo, dead))
    # (the aged value is stored after the removal: the Delete node's field reads the points before it)
    kill = b.new("GeometryNodeDeleteGeometry", domain="POINT")
    b.l.new(geo, kill.inputs["Geometry"]); b.put(kill.inputs["Selection"], dead)
    geo = b.store(kill.outputs[0], "age", "FLOAT", b.math("ADD", b.attr("age", "FLOAT"), dt))
    sp = b.new("GeometryNodeSetPosition")
    b.l.new(geo, sp.inputs["Geometry"])
    b.put(sp.inputs["Offset"], b.vmath("SCALE", b.attr("velocity", "FLOAT_VECTOR"), scale=dt))
    return sp.outputs[0]


def friction(b, geo, f, dt):
    """Slows particles down: velocity loses Friction % of itself every second."""
    keep = b.math("POWER", b.driven(f, "b4d_pf_friction", "max(1 - var / 100, 0)"), dt)
    w = _fields(b, f)
    if w is not None:                                       # where the fields are weaker, it slows them less
        keep = b.math("SUBTRACT", 1.0, b.math("MULTIPLY", w, b.math("SUBTRACT", 1.0, keep)))
    v = b.vmath("SCALE", b.attr("velocity", "FLOAT_VECTOR"), scale=keep)
    return b.store(geo, "velocity", "FLOAT_VECTOR", v)


def _frame_seed(b, salt):
    frame = b.new("GeometryNodeInputSceneTime").outputs["Frame"]
    if b.iteration is not None:
        frame = b.math("ADD", frame, b.math("MULTIPLY", b.iteration, 0.0137))
    return b.math("ADD", b.math("MULTIPLY", frame, 7919.0), float(salt))


def kill(b, geo, k, dt):
    """Removes particles: inside its area (everywhere, a ball or a box around the Kill object), each with Chance %
    per second (100: at once)."""
    pos = b.new("GeometryNodeInputPosition").outputs[0]
    inside = None
    if k.b4d_pk_area != "EVERYWHERE":
        inv = b.new("FunctionNodeInvertMatrix")
        b.put(inv.inputs["Matrix"], b.object_info(k).outputs["Transform"])
        tp = b.new("FunctionNodeTransformPoint")
        b.put(tp.inputs["Vector"], pos); b.put(tp.inputs["Transform"], inv.outputs["Matrix"])
        local = tp.outputs[0]
        if k.b4d_pk_area == "SPHERE":
            inside = b.math("LESS_THAN", b.vmath("LENGTH", local), b.driven(k, "b4d_pk_radius", "var * 0.01"))
        else:
            sep = b.new("ShaderNodeSeparateXYZ"); b.put(sep.inputs[0], local)
            inside = 1.0
            for axis, i in ((0, 0), (2, 1), (1, 2)):              # Blender X, Z, Y = shown X, Y, Z
                half = b.driven(k, f"b4d_pk_size[{i}]", "var * 0.005")
                inside = b.math("MULTIPLY", inside, b.math("LESS_THAN", b.math("ABSOLUTE", sep.outputs[axis]), half))
    p = b.driven(k, "b4d_pk_chance", "min(max(var / 100, 0), 1)")
    step = b.math("SUBTRACT", 1.0, b.math("POWER", b.math("SUBTRACT", 1.0, p), dt))     # the chance in this step
    hit = b.math("LESS_THAN", b.rand(b.attr("id", "INT"), _frame_seed(b, 0.0), 91), b.math("MAXIMUM", step, b.math("GREATER_THAN", p, 0.9999)))
    dead = hit if inside is None else b.math("MULTIPLY", hit, inside)
    if b.mask is not None:
        dead = b.math("MULTIPLY", dead, b.mask)
    if "DEATH" in b.want:
        b.events["DEATH"].append(_events(b, geo, dead))
    dg = b.new("GeometryNodeDeleteGeometry", domain="POINT")
    b.l.new(geo, dg.inputs["Geometry"]); b.put(dg.inputs["Selection"], dead)
    return dg.outputs[0]


def spin(b, geo, s, dt):
    """Turns the particles (their "rotation", which clones and instances follow): a turn every Time seconds, spread
    by Variation, slowed by Friction % per second of their age, about a random axis, their direction of travel or
    a set axis."""
    ident = b.attr("id", "INT")
    sec = b.math("MAXIMUM", b.driven(s, "b4d_ps_time"), 0.01)
    var = b.driven(s, "b4d_ps_var", "var / 100")
    rate = b.math("DIVIDE", 2 * math.pi, sec)
    rate = b.math("MULTIPLY", rate, b.math("MAXIMUM", b.math("MULTIPLY_ADD", b.math("SUBTRACT", b.rand(ident, 0.0, 95), 0.5), var, 1.0), 0.0))
    keep = b.math("POWER", b.driven(s, "b4d_ps_friction", "max(1 - var / 100, 0)"), b.attr("age", "FLOAT"))
    angle = b.math("MULTIPLY", b.math("MULTIPLY", rate, keep), dt)
    mode = s.b4d_ps_axis
    if mode == "RANDOM":
        axis = _unit(b, b.rand(ident, 0.0, 96), b.rand(ident, 0.0, 97))
    elif mode == "TRAVEL":
        axis = b.vmath("NORMALIZE", b.vmath("ADD", b.attr("velocity", "FLOAT_VECTOR"), b.xyz(0.0, 0.0, 1e-6)))
    else:                                                       # shown X, Y, Z = Blender X, Z, Y
        axis = b.vmath("NORMALIZE", b.xyz(b.driven(s, "b4d_ps_vector[0]"), b.driven(s, "b4d_ps_vector[2]"), b.driven(s, "b4d_ps_vector[1]")))
    aa = b.new("FunctionNodeAxisAngleToRotation")
    b.put(aa.inputs["Axis"], axis); b.put(aa.inputs["Angle"], angle)
    rr = b.new("FunctionNodeRotateRotation", rotation_space="GLOBAL")
    b.put(rr.inputs["Rotation"], b.attr("rotation", "QUATERNION")); b.put(rr.inputs["Rotate By"], aa.outputs[0])
    return b.store(geo, "rotation", "QUATERNION", rr.outputs[0])


def math_mod(b, geo, m, dt):
    """Math: one part of the velocity (or position) multiplied, added to or set, once a frame (on the first substep)."""
    if m.b4d_mt_op == "TURN":                                    # a quarter turn round the surface's normal
        v = b.attr("velocity", "FLOAT_VECTOR")
        sn = b.attr("b4d_sn", "FLOAT_VECTOR")
        on = b.math("GREATER_THAN", b.vmath("LENGTH", sn), 0.5)
        n = b.vmath("ADD", b.vmath("SCALE", sn, scale=on), b.xyz(b.math("SUBTRACT", 1.0, on), 0.0, 0.0))
        side = b.math("SIGN", b.math("ADD", b.driven(m, "b4d_mt_value"), 1e-9))
        turned = b.vmath("SCALE", b.vmath("NORMALIZE", b.vmath("CROSS_PRODUCT", n, v)),
                         scale=b.math("MULTIPLY", b.vmath("LENGTH", v), side))
        return b.store(geo, "velocity", "FLOAT_VECTOR", turned, selection=b.gate)
    name, typ = ("velocity", "FLOAT_VECTOR") if m.b4d_mt_part == "VELOCITY" else ("position", "FLOAT_VECTOR")
    now = b.attr("velocity", "FLOAT_VECTOR") if name == "velocity" else b.new("GeometryNodeInputPosition").outputs[0]
    sep = b.new("ShaderNodeSeparateXYZ"); b.put(sep.inputs[0], now)
    val = b.driven(m, "b4d_mt_value")
    unit = b.math("MULTIPLY", val, 0.01)                         # cm to m for Add and Set
    op = m.b4d_mt_op
    axes = {"X": (0,), "Y": (2,), "Z": (1,), "ALL": (0, 1, 2)}[m.b4d_mt_axis]   # X, Y, Z as shown = Blender X, Z, Y
    parts = []
    for i in range(3):
        v = sep.outputs[i]
        if i in axes:
            v = b.math("MULTIPLY", v, val) if op == "MULTIPLY" else b.math("ADD", v, unit) if op == "ADD" else unit
        parts.append(v)
    new = b.xyz(*parts)
    sel = b.gate                                                 # with Substeps: once a frame, not once a substep
    if name == "position":
        sp = b.new("GeometryNodeSetPosition"); b.l.new(geo, sp.inputs["Geometry"]); b.put(sp.inputs["Position"], new)
        selm = b.mask if sel is None else (sel if b.mask is None else b.math("MULTIPLY", b.mask, sel))
        if selm is not None:
            b.put(sp.inputs["Selection"], selm)
        return sp.outputs[0]
    return b.store(geo, "velocity", "FLOAT_VECTOR", new, selection=sel)


def switch_group(b, geo, s, dt):
    """Switch Group: the particles it reaches move into the Into group. The groups it joins run as one simulation
    (particles.cluster), so moving is only setting which group a particle is in (b4d_grp): it keeps its id, place,
    speed and age, and the Into group's stages act on it from the next stage on."""
    into = s.b4d_sw_into
    if into is None or not b.members or into not in b.members:
        return geo
    return b.store(geo, "b4d_grp", "INT", b.members.index(into))


# --- conditions --------------------------------------------------------------------------------------------------

CONDITIONS = ("pt_timecondition", "pt_fieldcondition")


def conditions_above(ob):
    """The Conditions ob sits under (nearest first): a stage under them acts only on the particles all of them pass."""
    out, p = [], ob.parent
    while p is not None:
        if p.get("b4d_type") in CONDITIONS:
            out.append(p)
        p = p.parent
    return out


def condition_mask(b, c):
    """1 for the particles Condition c passes, 0 for the rest."""
    if c["b4d_type"] == "pt_timecondition":
        if c.b4d_pt_mode == "AGE":                      # the particle's age, in frames
            age = b.attr("age", "FLOAT")
            lo = b.driven(c, "b4d_pt_from", "(var - 0.5) / fps", (b.fps(),))
            hi = b.driven(c, "b4d_pt_to", "(var + 0.5) / fps", (b.fps(),))
        elif c.b4d_pt_mode == "PULSE":                  # on Duration frames, off Gap frames; each pulse picks by Chance
            frame = b.math("ROUND", b.new("GeometryNodeInputSceneTime").outputs["Frame"])
            k = b.math("SUBTRACT", frame, b.driven(c, "b4d_pt_start"))
            period = b.math("ADD", b.driven(c, "b4d_pt_duration"), b.driven(c, "b4d_pt_gap"))
            period = b.math("MAXIMUM", period, 1.0)
            on = b.math("MULTIPLY", b.math("GREATER_THAN", k, -0.5),
                        b.math("LESS_THAN", b.math("FLOORED_MODULO", k, period), b.math("SUBTRACT", b.driven(c, "b4d_pt_duration"), 0.5)))
            pulse = b.math("FLOOR", b.math("DIVIDE", k, period))
            r = b.new("FunctionNodeRandomValue", data_type="FLOAT")
            b.put(r.inputs["ID"], b.attr("id", "INT"))
            b.put(r.inputs["Seed"], b.math("ADD", b.math("MULTIPLY", pulse, 7919.0), b.driven(c, "b4d_pt_seed")))
            pick = b.math("LESS_THAN", r.outputs["Value"], b.driven(c, "b4d_pt_chance", "var / 100"))
            flip = b.driven(c, "b4d_pt_invert", "1.0 if var else 0.0")      # Invert: the ones the chance did not pick
            return b.math("MULTIPLY", on, b.math("ABSOLUTE", b.math("SUBTRACT", pick, flip)))
        else:                                           # the scene's frame
            age = b.new("GeometryNodeInputSceneTime").outputs["Frame"]
            lo, hi = b.driven(c, "b4d_pt_from", "var - 0.5"), b.driven(c, "b4d_pt_to", "var + 0.5")
        ok = b.math("MULTIPLY", b.math("GREATER_THAN", age, lo), b.math("LESS_THAN", age, hi))
    else:
        w = _fields(b, c)
        ok = 1.0 if w is None else b.math("GREATER_THAN", w, b.driven(c, "b4d_pt_threshold", "var / 100 - 1e-6"))
    return b.math("ABSOLUTE", b.math("SUBTRACT", ok, b.driven(c, "b4d_pt_invert", "1.0 if var else 0.0")))


def within(b, geo, conds, run, split=False, extra=None):
    """Run a stage only on the particles every condition passes (and extra, a 0/1 field: in a cluster, that they are
    in the stage's group). Most stages only store values, so the conditions become the stores' selection (cheap); a
    stage that does more (Collide) gets them split off and joined back."""
    mask = 1.0 if extra is None else extra
    for c in conds:
        mask = b.math("MULTIPLY", mask, condition_mask(b, c))
    if not split:
        b.mask = mask
        try:
            return run(geo)
        finally:
            b.mask = None
    sep = b.new("GeometryNodeSeparateGeometry", domain="POINT")
    b.l.new(geo, sep.inputs["Geometry"]); b.put(sep.inputs["Selection"], b.math("GREATER_THAN", mask, 0.5))
    done = run(sep.outputs["Selection"])
    join = b.new("GeometryNodeJoinGeometry")
    b.l.new(done, join.inputs[0])
    b.l.new(sep.outputs["Inverted"], join.inputs[0])
    return join.outputs[0]


STAGES = {"pt_emitter": None, "pt_kill": kill, "pt_spin": spin, "pt_wind": wind, "pt_rotation": rotation,
          "pt_attractor": attractor, "pt_fieldforce": field_force, "pt_gravity": gravity, "pt_turbulence": turbulence, "pt_friction": friction, "pt_flock": flock, "pt_followspline": follow_spline, "pt_vortex": vortex, "pt_surfaceflow": surface_flow,
          "pt_colormapper": color_mapper, "pt_datamapper": data_mapper, "pt_collide": collide, "pt_math": math_mod, "pt_switchgroup": switch_group}


def needs(stages):
    """Extra attributes the stages read or write: birth_radius (a Data Mapper on Radius), luminance, transparency."""
    out = set()
    for k, o in stages:
        if k == "pt_datamapper":
            out.add({"RADIUS": "birth_radius", "LUMINANCE": "luminance", "OPACITY": "transparency"}.get(o.b4d_pm_target, ""))
        elif k == "pt_colormapper" and o.b4d_pm_into_lum:
            out.add("luminance")
        elif k == "pt_spin":
            out.add("rotation")
    out.discard("")
    return out


def _mdriven(nt, owner, path, expr="var"):
    """A Value node in a material, driven by owner.path."""
    n = nt.nodes.new("ShaderNodeValue")
    d = n.outputs[0].driver_add("default_value").driver
    d.type = "SCRIPTED"
    v = d.variables.new(); v.name = "var"; v.type = "SINGLE_PROP"
    v.targets[0].id = owner
    v.targets[0].data_path = path
    d.expression = expr
    return n.outputs[0]


def _mmath(nt, op, a, b=None):
    m = nt.nodes.new("ShaderNodeMath"); m.operation = op
    for i, x in enumerate((a, b)):
        if x is None:
            continue
        if hasattr(x, "is_output"):
            nt.links.new(x, m.inputs[i])
        else:
            m.inputs[i].default_value = x
    return m.outputs[0]


def _lit(nt, bsdf, a):
    """Luminance (0 unless a mapper sets it): the particle gives off its own colour's light."""
    lum = nt.nodes.new("ShaderNodeAttribute"); lum.attribute_name = "luminance"
    nt.links.new(a.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(lum.outputs["Fac"], bsdf.inputs["Emission Strength"])


def material(group_ob, name=None):
    """The group's own material, built for its Render mode. Each particle's colour is the Color attribute.
    Solid: plain spheres. Soft: opaque in the middle, fading to fully clear at the rim (Falloff shapes the fade,
    Opacity scales it). Glow: the same soft fade, lit by itself. Building it again keeps the simulation's cache."""
    if name is None:                                     # a look's, or one of their own (Custom), comes first
        from . import particles_lookbook
        got = particles_lookbook.material_for(group_ob)
        if got is not None:
            return got
        name = f"Blenda Particles [{group_ob.name}]"
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    a = nt.nodes.new("ShaderNodeAttribute"); a.attribute_name = "Color"
    clear_ = nt.nodes.new("ShaderNodeAttribute"); clear_.attribute_name = "transparency"   # 0 unless a Data Mapper sets it
    mode = group_ob.b4d_pg_render
    from . import particles_looks as looks
    mat.surface_render_method = "DITHERED"
    if mode in looks.LOOKS:
        looks.material_nodes(nt, out, group_ob, _mdriven, _mmath)
        mat.surface_render_method = "BLENDED" if mode != "BLOBS" else "DITHERED"
        # light itself casts no shadow (a beam's many overlapping pulses would stop a renderer's shadow rays: a dark line)
        glows = mode == "STREAKS" or (mode in looks.CARDS and group_ob.b4d_pg_shading == "GLOW")
        if group_ob.visible_shadow == glows:
            group_ob.visible_shadow = not glows
        for i, n in enumerate(nt.nodes):
            n.location = ((i % 6) * 200.0 - 1000.0, -(i // 6) * 220.0)
        return mat
    if mode == "VOLUME":
        pv = nt.nodes.new("ShaderNodeVolumePrincipled")
        pv.inputs["Density Attribute"].default_value = ""
        col = nt.nodes.new("ShaderNodeAttribute"); col.attribute_name = "color"
        den = nt.nodes.new("ShaderNodeAttribute"); den.attribute_name = "density"
        # wisps: a noise through the cloud takes density away, as much as Noise says
        tc = nt.nodes.new("ShaderNodeTexCoord")
        nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Detail"].default_value = 6.0
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        nt.links.new(_mdriven(nt, group_ob, "b4d_pg_noise_scale", "1 / max(var * 0.01, 1e-3)"), nz.inputs["Scale"])
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = 0.35, 0.65
        nt.links.new(nz.outputs["Factor"], mr.inputs["Value"])
        amt = _mdriven(nt, group_ob, "b4d_pg_noise", "var / 100")
        wisp = _mmath(nt, "ADD", _mmath(nt, "MULTIPLY", amt, mr.outputs["Result"]), _mmath(nt, "SUBTRACT", 1.0, amt))
        mask = nt.nodes.new("ShaderNodeAttribute"); mask.attribute_name = "mask"
        inside = _mmath(nt, "MULTIPLY", den.outputs["Fac"], mask.outputs["Fac"])
        total = _mmath(nt, "MULTIPLY", _mmath(nt, "MULTIPLY", inside, wisp), _mdriven(nt, group_ob, "b4d_pg_density"))
        nt.links.new(total, pv.inputs["Density"])
        nt.links.new(col.outputs["Vector"], pv.inputs["Color"])
        glow = nt.nodes.new("ShaderNodeAttribute"); glow.attribute_name = "glow"     # luminance (none if unmapped)
        # the light takes the colour's hue at full strength: a dark, sooty colour still burns bright orange (the
        # smoke's own colour decides how it scatters and soaks up light; the Fire mapper how bright it burns)
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(col.outputs["Color"], sep.inputs["Color"])
        top = _mmath(nt, "MAXIMUM", _mmath(nt, "MAXIMUM", sep.outputs[0], sep.outputs[1]), _mmath(nt, "MAXIMUM", sep.outputs[2], 1e-3))
        hue = nt.nodes.new("ShaderNodeVectorMath"); hue.operation = "DIVIDE"
        nt.links.new(col.outputs["Vector"], hue.inputs[0])
        cmb = nt.nodes.new("ShaderNodeCombineXYZ")
        for i in range(3):
            nt.links.new(top, cmb.inputs[i])
        nt.links.new(cmb.outputs[0], hue.inputs[1])
        nt.links.new(hue.outputs["Vector"], pv.inputs["Emission Color"])
        nt.links.new(_mmath(nt, "MULTIPLY", glow.outputs["Fac"], mask.outputs["Fac"]), pv.inputs["Emission Strength"])
        nt.links.new(pv.outputs[0], out.inputs["Volume"])
    elif mode == "SOLID":
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(a.outputs["Color"], bsdf.inputs["Base Color"])
        _lit(nt, bsdf, a)
        nt.links.new(_mmath(nt, "SUBTRACT", 1.0, clear_.outputs["Fac"]), bsdf.inputs["Alpha"])
        nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    else:
        # how far from the rim: 1 where the sphere faces the camera (its middle), 0 at its outline
        lw = nt.nodes.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.5
        centre = _mmath(nt, "SUBTRACT", 1.0, lw.outputs["Facing"])
        fade = _mmath(nt, "POWER", centre, _mdriven(nt, group_ob, "b4d_pg_falloff"))
        alpha = _mmath(nt, "MULTIPLY", _mmath(nt, "MULTIPLY", fade, _mdriven(nt, group_ob, "b4d_pg_opacity", "var / 100")),
                       _mmath(nt, "SUBTRACT", 1.0, clear_.outputs["Fac"]))
        if mode == "GLOW":
            surf = nt.nodes.new("ShaderNodeEmission")
            nt.links.new(a.outputs["Color"], surf.inputs["Color"])
            lum = nt.nodes.new("ShaderNodeAttribute"); lum.attribute_name = "luminance"
            nt.links.new(_mmath(nt, "ADD", _mdriven(nt, group_ob, "b4d_pg_glow"), lum.outputs["Fac"]), surf.inputs["Strength"])
        else:
            surf = nt.nodes.new("ShaderNodeBsdfPrincipled")
            nt.links.new(a.outputs["Color"], surf.inputs["Base Color"])
            _lit(nt, surf, a)
        clear = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(alpha, mix.inputs["Fac"])
        nt.links.new(clear.outputs[0], mix.inputs[1])
        nt.links.new(surf.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs["Surface"])
    for i, n in enumerate(nt.nodes):
        n.location = ((i % 6) * 200.0 - 1000.0, -(i // 6) * 220.0)
    return mat


def _in_group(b, i):
    """1 for the particles in the cluster's i-th group."""
    return _int_is(b, b.attr("b4d_grp", "INT"), i)


def _follow(b, host, i):
    """A cluster member that is not the first: its share of the first's particles (left on it as loose vertices)."""
    m2p = b.new("GeometryNodeMeshToPoints", mode="VERTICES")
    b.l.new(b.object_info(host).outputs["Geometry"], m2p.inputs["Mesh"])
    b.put(m2p.inputs["Selection"], b.math("MULTIPLY", b.attr("b4d_clu", "FLOAT"), _in_group(b, i)))
    b.put(m2p.inputs["Radius"], b.attr("b4d_hand_r", "FLOAT"))
    got = m2p.outputs[0]
    for name in ("b4d_clu", "b4d_hand_r"):
        rm = b.new("GeometryNodeRemoveAttribute")
        b.l.new(got, rm.inputs["Geometry"]); rm.inputs["Name"].default_value = name
        got = rm.outputs[0]
    return got


def build(group_ob, stages, scene, members=None):
    """The Particle Group's node tree: stages = [(kind, object)] in Object Manager order. members: its cluster
    (particles.cluster): the first simulates them all, the others show their share of its particles."""
    name = f"Blenda Particles [{group_ob.name}]"
    tree = bpy.data.node_groups.get(name)
    if tree is None:
        tree = bpy.data.node_groups.new(name, "GeometryNodeTree")
    tree.nodes.clear()
    remove_stages(tree)
    tree.interface.clear()
    tree.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    tree["b4d_owner"] = group_ob.name
    b = B(tree, scene)
    try:
        return _build(b, tree, group_ob, stages, scene, members)
    finally:
        tree["b4d_stage_groups"] = b.stage_groups


def _build(b, tree, group_ob, stages, scene, members):
    b.group = group_ob
    b.members = members
    b.followers = []
    if members and members[0] != group_ob:
        gi, go = b.new("NodeGroupInput"), b.new("NodeGroupOutput")
        return _show(b, group_ob, tree, go, _follow(b, members[0], members.index(group_ob)), None)
    b.needs = needs(stages)
    from .particles import carried, EMITTERS
    b.carriers = [o.name for k, o in stages if k in EMITTERS and carried(o)]
    b.gravities = [o for k, o in stages if k == "pt_gravity"]
    spawns = [o for k, o in stages if k == "pt_spawn"]
    b.want = {o.b4d_sp_when for o in spawns} - {"TRAIL"}
    marks = any(k == "pt_hitmarks" for k, _o in stages)   # a Hit Marks takes this group's hits
    if marks:
        b.want.add("HIT")
    gi, go = b.new("NodeGroupInput"), b.new("NodeGroupOutput")
    sim_in, sim_out = b.new("GeometryNodeSimulationInput"), b.new("GeometryNodeSimulationOutput")
    sim_in.pair_with_output(sim_out)
    sim_out.state_items.new("INT", "Next ID")
    # a Basic Emitter's place on the last frame, so a steady stream from a moving emitter is born all along the way it
    # went since then, not in one clump per frame
    from .particles import host
    for i, (kind, ob) in enumerate(stages):
        if kind == "pt_emitter" and host(ob) is None and ob.b4d_pe_mode == "CONSTANT":
            name = f"Emitter Place {i}"
            sim_out.state_items.new("VECTOR", name)
            here = b.object_info(ob).outputs["Location"]
            b.put(sim_in.inputs[name], here)              # the first frame: where it is
            b.put(sim_out.inputs[name], here)
            b.last[ob.name] = sim_in.outputs[name]
    start = b.new("GeometryNodePoints")
    start.inputs["Count"].default_value = 0
    b.l.new(start.outputs[0], sim_in.inputs["Geometry"])
    frame_dt = sim_in.outputs["Delta Time"]
    geo, next_id = sim_in.outputs["Geometry"], sim_in.outputs["Next ID"]
    from .particles import incoming
    intake = []                                         # particles another group's Spawn put into this one this frame
    for s, src in incoming(group_ob, scene):
        m2p = b.new("GeometryNodeMeshToPoints", mode="VERTICES")
        b.l.new(b.object_info(src).outputs["Geometry"], m2p.inputs["Mesh"])
        b.put(m2p.inputs["Selection"], _int_is(b, b.attr("b4d_spawn_from", "INT"), spawn_uid(s)))
        b.put(m2p.inputs["Radius"], b.attr("b4d_hand_r", "FLOAT"))
        got = m2p.outputs[0]
        for name in ("b4d_spawn_from", "b4d_hand_r", "b4d_mark", "b4d_ev_v", "b4d_ev_n", "b4d_ev_hasn"):   # (handout bookkeeping)
            rm = b.new("GeometryNodeRemoveAttribute")
            b.l.new(got, rm.inputs["Geometry"]); rm.inputs["Name"].default_value = name
            got = rm.outputs[0]
        intake.append(got)
    sub = substeps(scene)
    if sub > 1:                                         # Substeps: the frame worked out in sub smaller steps
        ri, ro = b.new("GeometryNodeRepeatInput"), b.new("GeometryNodeRepeatOutput")
        ri.pair_with_output(ro)
        ro.repeat_items.new("INT", "Next ID")
        ri.inputs["Iterations"].default_value = sub
        b.l.new(geo, ri.inputs["Geometry"]); b.l.new(next_id, ri.inputs["Next ID"])
        geo, next_id = ri.outputs["Geometry"], ri.outputs["Next ID"]
        b.iteration = ri.outputs["Iteration"]
        b.gate = b.math("LESS_THAN", b.iteration, 0.5)
        dt = b.math("DIVIDE", frame_dt, float(sub))
    else:
        dt = frame_dt
    # Collide goes last, whatever its place in the Object Manager: its ray must look along the velocity the particle
    # will really move by this step (a force after it, gravity on a small slow ball, would carry it through unseen)
    # Surface Flow after every force and the project Gravity (it keeps only the part of what they did along the
    # surface), Collide last
    # (a Collide that kills before Surface Flow: a raindrop dies (and splashes) where it lands rather than being
    # caught there)
    late = ("pt_surfaceflow", "pt_collide")
    def splashes(s):
        return s[0] == "pt_collide" and s[1].b4d_pc_mode == "KILL"
    for kind, ob in [s for s in stages if s[0] not in late] + [("scene_gravity", None)] + \
            [s for s in stages if splashes(s)] + [s for s in stages if s[0] == "pt_surfaceflow"] + \
            [s for s in stages if s[0] == "pt_collide" and not splashes(s)] + \
            ([] if any(s[0] == "pt_collide" for s in stages) else [("tag_collide", None)]):
        if kind == "scene_gravity":
            geo = scene_gravity(b, geo, dt)              # the project's Gravity: before Collide, as the forces are
            continue
        if kind == "tag_collide":                        # no Collide here: Collider tags still turn the particles back
            geo = collide(b, geo, None, dt)
            continue
        if kind == "scene_gravity":
            geo = scene_gravity(b, geo, dt)              # the project's Gravity: before Collide, as the forces are
            continue
        if kind in ("pt_emitter", "pt_meshemitter", "pt_splineemitter"):
            with b.stage(ob.name):
                gi_ = members.index(ob.b4d_pe_group) if members and ob.b4d_pe_group in members else 0
                ff = 0
                if ob.b4d_pe_ff and ob.b4d_pe_fluid is not None and fluid_flow(ob.b4d_pe_fluid, scene) is not None:
                    b.followers.append(ob)
                    ff = len(b.followers)
                if gi_ or ff:                                # its new particles get tagged: which group, which fluid
                    geo = b.store(geo, "b4d_old", "BOOLEAN", True)
                geo, next_id = emit(b, geo, next_id, ob, frame_dt)          # (a whole frame's worth, once per frame)
                new = b.math("SUBTRACT", 1.0, b.attr("b4d_old", "FLOAT")) if gi_ or ff else None
                if gi_:
                    geo = b.store(geo, "b4d_grp", "INT", gi_, selection=new)
                if ff:
                    geo = b.store(geo, "b4d_ff", "INT", ff, selection=new)
        elif STAGES.get(kind):
            with b.stage(ob.name):
                conds = conditions_above(ob)
                from .particles import _owner_group
                owner = _owner_group(ob) if members else None
                extra = _in_group(b, members.index(owner)) if owner in (members or ()) else None
                if conds or extra is not None:
                    geo = within(b, geo, conds, lambda g, kind=kind, ob=ob: STAGES[kind](b, g, ob, dt), split=kind == "pt_collide",
                                 extra=extra)
                else:
                    geo = STAGES[kind](b, geo, ob, dt)
    for k, e in enumerate(b.followers, 1):            # Follow Fluid: carried by the fluid's flow
        geo = follow_fluid(b, geo, e, k)
    geo = integrate(b, geo, dt)
    for s in spawns:                                    # the Spawns: new particles from this step's hits, deaths, trails
        if s.b4d_sp_when == "TRAIL":
            new = spawn(b, s, geo, dt, trail=True)
        elif b.events[s.b4d_sp_when]:
            new = spawn(b, s, _join(b, b.events[s.b4d_sp_when]), dt)
        else:
            continue
        if s.b4d_sp_into is None or s.b4d_sp_into == group_ob:
            new, next_id = _with_ids(b, new, next_id)
            geo = _join(b, [geo, new])
        else:                                           # into another group: they leave with this one's geometry
            b.handout.append(b.store(new, "b4d_spawn_from", "INT", spawn_uid(s)))
    if marks and b.events["HIT"]:                       # where they hit, for the surfaces' Hit Marks
        b.handout.append(b.store(_join(b, b.events["HIT"]), "b4d_mark", "FLOAT", 1.0))
    if sub > 1:
        b.l.new(geo, ro.inputs["Geometry"]); b.l.new(next_id, ro.inputs["Next ID"])
        summed = []
        for i, (g, names) in enumerate(b.push):         # each substep's push added to the frame's
            name = f"Push {i}"
            ro.repeat_items.new("GEOMETRY", name)
            acc = ri.outputs[name]
            si = b.new("GeometryNodeSampleIndex", data_type="FLOAT_VECTOR", domain="POINT")
            b.l.new(acc, si.inputs["Geometry"])
            b.put(si.inputs["Value"], b.attr("b4d_push", "FLOAT_VECTOR"))
            b.put(si.inputs["Index"], b.new("GeometryNodeInputIndex").outputs[0])
            total = b.vmath("ADD", b.attr("b4d_push", "FLOAT_VECTOR"), si.outputs[0])
            b.l.new(b.store(g, "b4d_push", "FLOAT_VECTOR", total), ro.inputs[name])
            summed.append((ro.outputs[name], names))
        b.push = summed
        if b.handout:                                   # every substep's handed-out particles, together
            ro.repeat_items.new("GEOMETRY", "Handout")
            b.l.new(_join(b, [ri.outputs["Handout"]] + b.handout), ro.inputs["Handout"])
            b.handout = [ro.outputs["Handout"]]
        b.gate = b.iteration = None
        geo, next_id = ro.outputs["Geometry"], ro.outputs["Next ID"]
    for new in intake:                                  # (they join at the end of the frame, where they were made:
        new, next_id = _with_ids(b, new, next_id)       # they move from the next one, as a Spawn's own do)
        geo = _join(b, [geo, new])
    b.l.new(geo, sim_out.inputs["Geometry"])
    bodies = []
    if b.push:                                          # the pushes leave the zone as their own state
        sim_out.state_items.new("GEOMETRY", "Push")
        pj = b.new("GeometryNodeJoinGeometry")
        for g, names in reversed(b.push):              # (a multi-input lists the last link first)
            b.l.new(g, pj.inputs[0])
        for _g, names in b.push:
            bodies += names
        b.l.new(pj.outputs[0], sim_out.inputs["Push"])
    group_ob["b4d_push_bodies"] = bodies
    if b.handout:                                       # particles for other groups leave the zone as their own state
        sim_out.state_items.new("GEOMETRY", "Handout")
        hand = _join(b, b.handout)                      # (as loose vertices the radius would be lost: carried by name)
        b.l.new(b.store(hand, "b4d_hand_r", "FLOAT", b.attr("radius", "FLOAT")), sim_out.inputs["Handout"])
    b.l.new(next_id, sim_out.inputs["Next ID"])
    sim_geo = sim_out.outputs["Geometry"]
    clu = None
    if members:                                          # the whole cluster, for the other members; this one's share
        clu = b.store(b.store(sim_geo, "b4d_clu", "BOOLEAN", True), "b4d_hand_r", "FLOAT", b.attr("radius", "FLOAT"))
        dg = b.new("GeometryNodeDeleteGeometry", domain="POINT")
        b.l.new(sim_geo, dg.inputs["Geometry"]); b.put(dg.inputs["Selection"], b.math("SUBTRACT", 1.0, _in_group(b, 0)))
        sim_geo = dg.outputs[0]
    return _show(b, group_ob, tree, go, sim_geo, sim_out, clu)


def _show(b, group_ob, tree, go, sim_geo, sim_out, clu=None):
    """What the group shows and renders, from its particles (sim_geo); sim_out: its simulation's output (None for a
    cluster member that only shows its share); clu: the whole cluster, left on as loose vertices for the others."""
    out = sim_geo
    if group_ob.b4d_pg_draw != "RADIUS" or b.carriers:  # each particle's own radius, for what reads the group (a Cloner)
        out = b.store(out, "b4d_radius", "FLOAT", b.attr("radius", "FLOAT"))
    # the viewport: Dots draws every particle at its own radius, never smaller than Draw Size (so small ones stay
    # seen); Draw Radius exactly at its own size. Renders always use the radius.
    if group_ob.b4d_pg_draw == "DOTS":
        isv = b.new("GeometryNodeIsViewport").outputs[0]
        r = b.math("MAXIMUM", b.math("MULTIPLY", isv, b.driven(group_ob, "b4d_pg_dot", "var * 0.01")),
                   b.attr("radius", "FLOAT"))
        sr = b.new("GeometryNodeSetPointRadius")
        b.l.new(out, sr.inputs["Points"]); b.put(sr.inputs["Radius"], r)
        out = sr.outputs[0]
    if group_ob.b4d_pg_draw in ("TICKS", "ARROWS", "LINES", "HANDLES"):   # drawn over the viewport by particles.mark_lines: no dot here
        sr = b.new("GeometryNodeSetPointRadius")
        b.l.new(out, sr.inputs["Points"])
        b.put(sr.inputs["Radius"], b.math("MULTIPLY", b.math("SUBTRACT", 1.0, b.new("GeometryNodeIsViewport").outputs[0]),
                                          b.attr("radius", "FLOAT")))
        out = sr.outputs[0]
    if b.carriers:                                       # particles that show objects draw no dot and render no sphere
        hide = b.new("GeometryNodeSetPointRadius")
        b.l.new(out, hide.inputs["Points"]); b.put(hide.inputs["Selection"], b.math("GREATER_THAN", b.attr("b4d_carry", "INT"), 0.5))
        hide.inputs["Radius"].default_value = 0.0
        out = hide.outputs[0]
    from . import particles_looks as looks
    if group_ob.b4d_pg_render in looks.LOOKS:
        out = looks.look(b, group_ob, sim_geo, out)
    else:
        out = smoke(b, group_ob, sim_geo, out)
    sm = b.new("GeometryNodeSetMaterial")
    b.l.new(out, sm.inputs["Geometry"])
    sm.inputs["Material"].default_value = material(group_ob)
    final = sm.outputs[0]
    if b.carriers:
        fj = b.new("GeometryNodeJoinGeometry")
        b.l.new(carried_objects(b, sim_geo), fj.inputs[0])
        b.l.new(final, fj.inputs[0])
        final = fj.outputs[0]
    if b.handout:                                       # as loose vertices: neither drawn nor rendered, read by them
        pv = b.new("GeometryNodePointsToVertices")
        b.l.new(sim_out.outputs["Handout"], pv.inputs["Points"])
        final = _join(b, [final, pv.outputs[0]])
    if clu is not None:
        pv = b.new("GeometryNodePointsToVertices")
        b.l.new(clu, pv.inputs["Points"])
        final = _join(b, [final, pv.outputs[0]])
    if b.push:
        fj = b.new("GeometryNodeJoinGeometry")
        b.l.new(sim_out.outputs["Push"], fj.inputs[0])
        b.l.new(final, fj.inputs[0])
        final = fj.outputs[0]
    b.l.new(final, go.inputs[0])
    from .node_arrange import arrange_later
    arrange_later(tree, "grid")                       # laid out when a Node Editor shows it, or before saving
    return tree


def carried_objects(b, pts):
    """Each particle of an emitter with objects under it shows one of them (in turn, by its id), as an instance: turned
    with the particle (its rotation from Spin or Rotation, else nose along its flight), sized by its radius against the
    emitter's Radius setting (the object's own size at that radius), wearing its colour where the object has no
    material. In the viewport they draw as one merged mesh (faster to draw); renders keep them as instances."""
    from . import gen_caps as gc
    from .moclone_nodes import clone_color_material
    from .particles import carried
    bare = clone_color_material()
    parts = []
    for i, name in enumerate(b.carriers):
        e = bpy.data.objects[name]
        sel = b.new("GeometryNodeDeleteGeometry", domain="POINT"); b.l.new(pts, sel.inputs["Geometry"])
        cmp_ = b.new("FunctionNodeCompare", data_type="INT", operation="NOT_EQUAL")
        b.put(cmp_.inputs[0], b.attr("b4d_carry", "INT")); cmp_.inputs[1].default_value = i + 1
        b.put(sel.inputs["Selection"], cmp_.outputs[0])         # only this emitter's particles
        g2i = b.new("GeometryNodeGeometryToInstance")
        shapes = []
        for kid in carried(e):
            own = b.new("GeometryNodeObjectInfo", transform_space="ORIGINAL"); own.inputs["Object"].default_value = kid
            shape = gc.move(b.n, b.l, own.outputs["Geometry"], rotation=own.outputs["Rotation"], scale=own.outputs["Scale"])
            if not any(sl.material for sl in getattr(kid, "material_slots", [])):
                sm = b.new("GeometryNodeSetMaterial"); b.l.new(shape, sm.inputs["Geometry"]); sm.inputs["Material"].default_value = bare
                shape = sm.outputs[0]
            shapes.append(shape)
        for g in reversed(shapes):                       # (a multi-input lists the last link first)
            b.l.new(g, g2i.inputs[0])
        vel = b.attr("velocity", "FLOAT_VECTOR")
        nose = b.new("FunctionNodeAlignRotationToVector", axis="Z", pivot_axis="AUTO"); b.put(nose.inputs["Vector"], vel)
        has = b.new("GeometryNodeInputNamedAttribute", data_type="QUATERNION"); has.inputs["Name"].default_value = "rotation"
        rot = b.new("GeometryNodeSwitch", input_type="ROTATION")
        b.l.new(has.outputs["Exists"], rot.inputs["Switch"]); b.l.new(nose.outputs[0], rot.inputs["False"]); b.l.new(has.outputs["Attribute"], rot.inputs["True"])
        size = b.math("DIVIDE", b.attr("radius", "FLOAT"), b.driven(e, "b4d_pe_pradius", "max(var * 0.01, 1e-6)"))
        inst = b.new("GeometryNodeInstanceOnPoints")
        b.l.new(sel.outputs[0], inst.inputs["Points"]); b.l.new(g2i.outputs[0], inst.inputs["Instance"])
        inst.inputs["Pick Instance"].default_value = True
        b.put(inst.inputs["Instance Index"], b.imath("MODULO", b.attr("id", "INT"), len(shapes)))
        b.l.new(rot.outputs[0], inst.inputs["Rotation"]); b.put(inst.inputs["Scale"], b.xyz(size, size, size))
        col = b.new("GeometryNodeStoreNamedAttribute", data_type="FLOAT_COLOR", domain="INSTANCE")
        b.l.new(inst.outputs["Instances"], col.inputs["Geometry"]); col.inputs["Name"].default_value = "b4d_color"
        b.put(col.inputs["Value"], b.attr("Color", "FLOAT_COLOR"))
        parts.append(col.outputs[0])
    j = b.new("GeometryNodeJoinGeometry")
    for g in reversed(parts):
        b.l.new(g, j.inputs[0])
    real = b.new("GeometryNodeRealizeInstances"); b.l.new(j.outputs[0], real.inputs["Geometry"])
    sw = b.new("GeometryNodeSwitch", input_type="GEOMETRY")
    b.l.new(b.new("GeometryNodeIsViewport").outputs[0], sw.inputs["Switch"])
    b.l.new(j.outputs[0], sw.inputs["False"]); b.l.new(real.outputs[0], sw.inputs["True"])
    return sw.outputs[0]


def smoke(b, group_ob, pts, shown):
    """Render as Volume: the particles become one cloud. Each voxel takes its density from the nearest particle:
    full at that particle's middle, fading to none at its radius (times Size), shaped by Falloff; and that particle's
    Color. Only built for renders (and the viewport if asked): the branch is skipped otherwise (a Switch evaluates
    only the side it picks), so the simulation's speed is the same."""
    size = b.driven(group_ob, "b4d_pg_vol_size", "var / 100")
    # Grow: a puff spreads as it ages, up to (1 + Grow) times its radius at the end of its life (none if it lives forever)
    life = b.attr("lifetime", "FLOAT")
    aged = b.math("MULTIPLY", b.math("MINIMUM", b.math("DIVIDE", b.attr("age", "FLOAT"), b.math("MAXIMUM", life, 1e-6)), 1.0),
                  b.math("GREATER_THAN", life, 0.0))
    radius = b.math("MULTIPLY", b.attr("radius", "FLOAT"),
                    b.math("ADD", 1.0, b.math("MULTIPLY", aged, b.driven(group_ob, "b4d_pg_vol_grow", "var / 100"))))
    p2v = b.new("GeometryNodePointsToVolume")
    b.l.new(pts, p2v.inputs["Points"])
    p2v.inputs["Resolution Mode"].default_value = "Size"
    b.put(p2v.inputs["Voxel Size"], b.driven(group_ob, "b4d_pg_voxel", "max(var * 0.01, 0.0005)"))
    b.put(p2v.inputs["Radius"], b.math("MULTIPLY", radius, size))
    get = b.new("GeometryNodeGetNamedGrid", data_type="FLOAT")
    b.l.new(p2v.outputs[0], get.inputs["Volume"]); get.inputs["Name"].default_value = "density"
    pos = b.new("GeometryNodeInputPosition").outputs[0]
    near = b.new("GeometryNodeSampleNearest", domain="POINT")
    b.l.new(pts, near.inputs["Geometry"]); b.put(near.inputs["Sample Position"], pos)

    def at(name, typ, data):
        si = b.new("GeometryNodeSampleIndex", data_type=data, domain="POINT")
        b.l.new(pts, si.inputs["Geometry"])
        b.put(si.inputs["Value"], name if not isinstance(name, str) else b.attr(name, typ) if name != "position"
              else b.new("GeometryNodeInputPosition").outputs[0])
        b.l.new(near.outputs["Index"], si.inputs["Index"])
        return si.outputs[0]
    d = b.math("DIVIDE", b.vmath("DISTANCE", pos, at("position", None, "FLOAT_VECTOR")),
               b.math("MAXIMUM", b.math("MULTIPLY", at(radius, None, "FLOAT"), size), 1e-6))
    dens = b.math("POWER", b.math("MAXIMUM", b.math("SUBTRACT", 1.0, d), 0.0), b.driven(group_ob, "b4d_pg_falloff"))
    if "transparency" in b.needs:                           # a Data Mapper on Opacity thins each puff
        dens = b.math("MULTIPLY", dens, b.math("SUBTRACT", 1.0, at("transparency", "FLOAT", "FLOAT")))

    def soften(grid):                       # blur: neighbouring puffs flow into one cloud instead of meeting at seams
        m = b.new("GeometryNodeGridMean", data_type="FLOAT")
        b.l.new(grid, m.inputs["Grid"]); m.inputs["Width"].default_value = 1; m.inputs["Iterations"].default_value = 3
        return m.outputs["Grid"]
    ftg = b.new("GeometryNodeFieldToGrid", data_type="FLOAT")    # one pass over the voxels makes both grids
    vox = b.new("GeometryNodeGridVoxelize", data_type="FLOAT")    # a grid stores whole 8x8x8 blocks as one value: split
    b.l.new(get.outputs["Grid"], vox.inputs["Grid"])                # them into voxels so each gets its own (no square puffs)
    b.l.new(vox.outputs["Grid"], ftg.inputs["Topology"])
    ftg.grid_items.new("FLOAT", "density")
    ftg.grid_items.new("VECTOR", "color")
    b.put(ftg.inputs["density"], dens)
    b.put(ftg.inputs["color"], at("Color", "FLOAT_COLOR", "FLOAT_COLOR"))
    def empty_outside(grid):                # Field to Grid also fills the space outside the puffs (its background) with a
        bg = b.new("GeometryNodeSetGridBackground", data_type="FLOAT")    # value: none there, or the blurred edge of
        b.l.new(grid, bg.inputs["Grid"])                                    # the mask shows it as a thin shell
        bg.inputs["Background"].default_value = 0.0
        bg.inputs["Update Inactive"].default_value = True
        return bg.outputs["Grid"]
    grids = [("density", "FLOAT", soften(empty_outside(ftg.outputs["density"]))), ("color", "VECTOR_FLOAT", ftg.outputs["color"]),
             ("mask", "FLOAT", soften(vox.outputs["Grid"]))]
    if "luminance" in b.needs:                              # light from inside the smoke, as fire gives
        ftg.grid_items.new("FLOAT", "glow")
        b.put(ftg.inputs["glow"], at("luminance", "FLOAT", "FLOAT"))
        grids.append(("glow", "FLOAT", empty_outside(ftg.outputs["glow"])))
    vol = p2v.outputs[0]
    # Field to Grid gives the space between particles a small density of its own (its background): "mask" (1 inside a
    # puff, 0 everywhere else) is kept so the material can clear it
    for name, data, grid in grids:
        st = b.new("GeometryNodeStoreNamedGrid", data_type=data)
        b.l.new(vol, st.inputs["Volume"]); st.inputs["Name"].default_value = name
        b.l.new(grid, st.inputs["Grid"])
        vol = st.outputs[0]
    # use it: the render mode is Volume, and this is a render (or Show in Viewport is on)
    isv = b.new("GeometryNodeIsViewport").outputs[0]
    want = b.math("MULTIPLY", b.driven(group_ob, "b4d_pg_render", "abs(var - 3) < 0.5"),
                  b.math("MAXIMUM", b.math("MAXIMUM", b.math("SUBTRACT", 1.0, isv), b.driven(group_ob, "b4d_pg_vol_view")),
                           b.driven(b.scene, "b4d_rendered_view")))      # a viewport showing the render
    sw = b.new("GeometryNodeSwitch", input_type="GEOMETRY")
    b.put(sw.inputs["Switch"], b.math("GREATER_THAN", want, 0.5))
    b.l.new(shown, sw.inputs["False"]); b.l.new(vol, sw.inputs["True"])
    return sw.outputs[0]


