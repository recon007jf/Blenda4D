# SPDX-License-Identifier: GPL-3.0-or-later
"""The Rope tag (a spline that falls, swings and lands), the Rope Belt tag (rope points held to an object) and the
Cloth Belt tag (cloth points held to an object).

All of it is Blender's own physics, so the file plays the same in plain Blender:
  - The rope is Blender cloth on a thin ribbon that follows the spline (a hidden mesh, two points across: Blender's
    cloth needs faces to meet colliders). The spline's "Blenda Rope" modifier (a short node graph) rebuilds the spline
    along the middle of the ribbon as it plays: its inputs are the ribbon and the number of points.
  - Fixed points are Blender's cloth pin group; a belt is a Hook modifier to the belt object ahead of the cloth, with
    the belted points pinned, so they go where the object goes.
The rope's rows are the cloth tag's own (dynamics.py), shown under the Rope tag's names."""
import bpy
from mathutils import Vector
from mathutils.geometry import interpolate_bezier

KEY, BELT, CLOTH_BELT = "ROPE", "ROPE_BELT", "CLOTH_BELT"
RIBBON_OF = "b4d_rope_of"
FIXED = "b4d rope fixed"          # the ribbon's pin group
BELTED = "b4d belt"               # the belted points (a hook's group)
HOOK = "Belt"
GN = "Blenda Rope"
MOD = "Rope"
TABS = [("BASIC", "Basic", ""), ("ROPE", "Tag", ""), ("FORCES", "Forces", ""), ("CACHE", "Cache", "")]
_busy = [False]


# --- the spline's points ---------------------------------------------------------------------------------------------
def rest_points(ob):
    """[(curve index, world point)] along each spline of the curve, as it is drawn (its own points, without the rope)."""
    out, mw = [], ob.matrix_world
    for ci, sp in enumerate(ob.data.splines):
        if sp.type == "BEZIER":
            bp = sp.bezier_points
            res = max(sp.resolution_u, 1)
            segs = list(zip(bp, bp[1:])) + ([(bp[-1], bp[0])] if sp.use_cyclic_u and len(bp) > 1 else [])
            pts = []
            for a, b in segs:
                seg = interpolate_bezier(a.co, a.handle_right, b.handle_left, b.co, res + 1)
                pts += seg[:-1]
            if not sp.use_cyclic_u and len(bp):
                pts.append(bp[-1].co)
        else:
            pts = [Vector(p.co[:3]) for p in sp.points]
        out += [(ci, mw @ Vector(p)) for p in pts]
    return out


def control_index(ob, ci, k):
    """The ribbon point of control point k of spline ci (Bezier splines have several points per segment)."""
    start = 0
    for i, sp in enumerate(ob.data.splines):
        per = max(sp.resolution_u, 1) if sp.type == "BEZIER" else 1
        if i == ci:
            return start + k * per
        n = len(sp.bezier_points) if sp.type == "BEZIER" else len(sp.points)
        start += (n - 1) * per + 1 if sp.type == "BEZIER" and not sp.use_cyclic_u else n * per
    return start


def selected_points(ob):
    """Ribbon point numbers of the spline's selected points."""
    out = []
    for ci, sp in enumerate(ob.data.splines):
        if sp.type == "BEZIER":
            out += [control_index(ob, ci, k) for k, p in enumerate(sp.bezier_points) if p.select_control_point]
        else:
            out += [control_index(ob, ci, k) for k, p in enumerate(sp.points) if p.select]
    return out


# --- the ribbon ------------------------------------------------------------------------------------------------------
def ribbon(ob):
    return next((o for o in bpy.data.objects if o.get(RIBBON_OF) == ob.name), None)


def _signature(ob):
    return [round(c, 5) for _ci, p in rest_points(ob) for c in p] + [ob.b4d_body.thickness]


def _build(ob, scene):
    """The ribbon laid along the spline (world space): two rows of points, one each side, one face between each step."""
    pts = rest_points(ob)
    n = len(pts)
    w = max(ob.b4d_body.thickness, 0.001)
    vs, fs = [], []
    for k, (ci, p) in enumerate(pts):
        nxt = pts[k + 1][1] if k + 1 < n and pts[k + 1][0] == ci else None
        prv = pts[k - 1][1] if k and pts[k - 1][0] == ci else None
        d = ((nxt or p) - (prv or p))
        side = d.cross(Vector((0, 0, 1)))
        if side.length < 1e-6:
            side = d.cross(Vector((1, 0, 0)))
        side = side.normalized() * w if side.length > 1e-9 else Vector((0, w, 0))
        vs.append(p - side)
    for k, (ci, p) in enumerate(pts):
        vs.append(p + (p - vs[k]))
    for k in range(n - 1):
        if pts[k][0] == pts[k + 1][0]:
            fs.append((k, k + 1, n + k + 1, n + k))
    r = ribbon(ob)
    me = bpy.data.meshes.new(f"{ob.name} rope")
    me.from_pydata(vs, [], fs)
    a = me.attributes.new("rope_curve", "INT", "POINT")
    a.data.foreach_set("value", [ci for ci, _p in pts] * 2)
    if r is None:
        r = bpy.data.objects.new(f"{ob.name} rope", me)
        r[RIBBON_OF], r["b4d_internal"] = ob.name, True
        r.hide_select = True
        r.hide_render = True
        r.display_type = "WIRE"
        (ob.users_collection[0] if ob.users_collection else scene.collection).objects.link(r)
    else:
        r.data = me        # the old mesh is left unused, not freed here (inside an update): Blender does not save it
    r.matrix_world = r.matrix_world.Identity(4)
    r.hide_viewport = True             # not drawn (nor its belt's hook line); still simulated, as the spline reads it
    ob["b4d_rope_sig"] = _signature(ob)
    return r, n


def _node_group():
    """Spline from ribbon: N points, each halfway across the ribbon, joined into curves by their spline number."""
    g = bpy.data.node_groups.get(GN)
    if g is not None:
        return g
    g = bpy.data.node_groups.new(GN, "GeometryNodeTree")
    g.description = "Lays the spline along the middle of its rope (a cloth ribbon)"
    io = g.interface
    io.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    s = io.new_socket("Rope", in_out="INPUT", socket_type="NodeSocketObject")
    s.description = "The cloth ribbon the rope is simulated as"
    s = io.new_socket("Points", in_out="INPUT", socket_type="NodeSocketInt")
    s.description = "How many points along the rope (the ribbon has this many on each side)"
    s.min_value = 0
    io.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = g.nodes, g.links
    gi, go = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    info = N.new("GeometryNodeObjectInfo")
    info.transform_space = "RELATIVE"
    pts = N.new("GeometryNodePoints")
    idx = N.new("GeometryNodeInputIndex")
    pos = N.new("GeometryNodeInputPosition")
    add = N.new("FunctionNodeIntegerMath")
    add.operation = "ADD"
    a = N.new("GeometryNodeSampleIndex")
    a.data_type, a.domain = "FLOAT_VECTOR", "POINT"
    b = N.new("GeometryNodeSampleIndex")
    b.data_type, b.domain = "FLOAT_VECTOR", "POINT"
    mid = N.new("ShaderNodeVectorMath")
    mid.operation = "MULTIPLY_ADD"
    sub = N.new("ShaderNodeVectorMath")
    sub.operation = "SUBTRACT"
    cid = N.new("GeometryNodeInputNamedAttribute")
    cid.data_type = "INT"
    cid.inputs["Name"].default_value = "rope_curve"
    c = N.new("GeometryNodeSampleIndex")
    c.data_type, c.domain = "INT", "POINT"
    setp = N.new("GeometryNodeSetPosition")
    p2c = N.new("GeometryNodePointsToCurves")
    L.new(gi.outputs["Rope"], info.inputs["Object"])
    L.new(gi.outputs["Points"], pts.inputs["Count"])
    L.new(idx.outputs[0], add.inputs[0])
    L.new(gi.outputs["Points"], add.inputs[1])
    for s_, i_ in ((a, idx.outputs[0]), (b, add.outputs[0]), (c, idx.outputs[0])):
        L.new(info.outputs["Geometry"], s_.inputs["Geometry"])
        L.new(i_, s_.inputs["Index"])
    L.new(pos.outputs[0], a.inputs["Value"])
    L.new(pos.outputs[0], b.inputs["Value"])
    L.new(cid.outputs["Attribute"], c.inputs["Value"])
    # middle = a + (b - a) * 0.5
    L.new(b.outputs[0], sub.inputs[0])
    L.new(a.outputs[0], sub.inputs[1])
    L.new(sub.outputs[0], mid.inputs[0])
    mid.inputs[1].default_value = (0.5, 0.5, 0.5)
    L.new(a.outputs[0], mid.inputs[2])
    L.new(pts.outputs[0], setp.inputs["Geometry"])
    L.new(mid.outputs[0], setp.inputs["Position"])
    L.new(setp.outputs[0], p2c.inputs["Points"])
    L.new(c.outputs[0], p2c.inputs["Curve Group ID"])
    L.new(p2c.outputs[0], go.inputs[0])
    for i, nd in enumerate((gi, info, idx, pos, add, cid, a, b, c, sub, mid, pts, setp, p2c, go)):
        nd.location = (i * 180, 0)
    return g


def _hook(r, belt, idx, scene):
    """Belted points go where the belt object goes: a Hook to it, ahead of the cloth."""
    g = r.vertex_groups.get(BELTED) or r.vertex_groups.new(name=BELTED)
    g.remove(list(range(len(r.data.vertices))))
    if idx:
        g.add(idx, 1.0, "REPLACE")
    m = r.modifiers.get(HOOK)
    if belt is None or not idx:
        if m is not None:
            r.modifiers.remove(m)
        return
    if m is None:
        m = r.modifiers.new(HOOK, "HOOK")
    m.object = belt
    m.vertex_group = BELTED
    m.matrix_inverse = belt.matrix_world.inverted() @ r.matrix_world     # held as they are now, then moved with it
    m.center = r.matrix_world.inverted() @ belt.matrix_world.translation
    while r.modifiers[0] != m:
        with bpy.context.temp_override(object=r):
            bpy.ops.object.modifier_move_up(modifier=m.name)


def _pins(r, idx, n):
    """Fixed and belted points: both rows of the ribbon at each, in the cloth's pin group."""
    g = r.vertex_groups.get(FIXED) or r.vertex_groups.new(name=FIXED)
    g.remove(list(range(len(r.data.vertices))))
    both = sorted({i for i in idx if 0 <= i < n} | {i + n for i in idx if 0 <= i < n})
    if both:
        g.add(both, 1.0, "REPLACE")
    return FIXED if both else ""


def fixed(ob):
    return list(ob.get("b4d_rope_fixed", []))


def belt_of(ob):
    """(object, ribbon point numbers) of the spline's Rope Belt tag, or (None, [])."""
    d = ob.get("b4d_rope_belt")
    if d is None:
        return None, []
    return bpy.data.objects.get(d.get("object", "")), list(d.get("points", []))


def sync(ob, scene=None):
    """The rope as the tag's rows say: its ribbon, the ribbon's cloth, pins and belt, and the spline's modifier."""
    from . import dynamics
    scene = scene or bpy.context.scene
    b = ob.b4d_body
    r = ribbon(ob)
    if r is None or ob.get("b4d_rope_sig") != _signature(ob):
        r, n = _build(ob, scene)
    else:
        n = len(r.data.vertices) // 2
    r.b4d_body.forces = b.forces
    m = dynamics._sync_cloth(r, b, scene)
    s = m.settings
    s.bending_model = "LINEAR"                         # a ribbon two points wide: bends along its length
    s.shear_stiffness = s.tension_stiffness
    belt, belted = belt_of(ob)
    both = sorted({i for i in belted if 0 <= i < n} | {i + n for i in belted if 0 <= i < n})   # both rows of the ribbon
    _hook(r, belt, both if belt else [], scene)
    s.vertex_group_mass = _pins(r, fixed(ob) + (belted if belt else []), n)
    s.pin_stiffness = 50.0
    m.collision_settings.use_self_collision = False
    mod = next((x for x in ob.modifiers if x.type == "NODES" and x.node_group and x.node_group.name.startswith(GN)),
               None)
    if mod is None:
        mod = ob.modifiers.new(MOD, "NODES")
        mod.node_group = _node_group()
    mod.show_viewport = mod.show_render = b.enabled
    from .primitives import set_input
    set_input(mod, "Rope", r)
    set_input(mod, "Points", n)
    return r


def clear(ob):
    r = ribbon(ob)
    if r is not None:
        me = r.data
        bpy.data.objects.remove(r)
        if me.users == 0:
            bpy.data.meshes.remove(me)
    for m in [m for m in ob.modifiers if m.type == "NODES" and m.node_group and m.node_group.name.startswith(GN)]:
        ob.modifiers.remove(m)
    for k in ("b4d_rope_sig", "b4d_rope_fixed", "b4d_rope_belt"):
        ob.pop(k, None)


# --- the tags --------------------------------------------------------------------------------------------------------
def has(ob, key):
    from . import dynamics
    if key == KEY:
        return ob.type == "CURVE" and dynamics.tagged(ob) and ob.b4d_body.role == "ROPE"
    if key == BELT:
        return ob.get("b4d_rope_belt") is not None
    return ob.get("b4d_cloth_belt") is not None


def add(context, ob, key):
    from . import dynamics
    if has(ob, key):
        return False
    if key == KEY:
        if ob.type != "CURVE":
            return False
        b = ob.b4d_body
        dynamics._busy[0] = True
        try:
            b.tagged = True
            dynamics._preset(b, "CLOTH")
            b.role = "ROPE"
            b.thickness = 0.005                            # Radius: half a centimetre, as a fresh Rope tag
        finally:
            dynamics._busy[0] = False
        dynamics.ensure_gravity(context)
        dynamics.sync(ob, context.scene)
        return True
    if key == BELT:
        if not has(ob, KEY):
            return False
        ob["b4d_rope_belt"] = {"object": "", "points": []}
        return True
    if ob.type != "MESH" or dynamics.key_of(ob) not in dynamics.CLOTHS:
        return False
    ob["b4d_cloth_belt"] = {"object": "", "points": []}
    return True


def remove(context, ob, key):
    from . import dynamics
    if not has(ob, key):
        return False
    if key == KEY:
        clear(ob)
        ob.b4d_body.tagged = False
        dynamics._restart(context.scene)
        return True
    ob.pop("b4d_rope_belt" if key == BELT else "b4d_cloth_belt", None)
    if key == BELT:
        dynamics.sync(ob, context.scene)
    else:
        _hook(ob, None, [], context.scene)
        g = ob.vertex_groups.get(BELTED)
        if g is not None:
            ob.vertex_groups.remove(g)
        dynamics.sync(ob, context.scene)
    return True


def cloth_belt(ob):
    """(object, points) of a cloth's Cloth Belt tag, or (None, [])."""
    d = ob.get("b4d_cloth_belt")
    if d is None:
        return None, []
    return bpy.data.objects.get(d.get("object", "")), list(d.get("points", []))


def sync_cloth_belt(ob, scene):
    """Called after the cloth is set up (dynamics._sync_cloth): the belted points hooked to the object and pinned."""
    belt, pts = cloth_belt(ob)
    m = ob.modifiers.get("Soft Body")
    if m is None:
        return
    _hook(ob, belt, pts if belt else [], scene)
    if belt and pts:
        s = m.settings
        g = ob.vertex_groups.get(s.vertex_group_mass) if s.vertex_group_mass else None
        if g is None:
            g = ob.vertex_groups.get(BELTED)
            s.vertex_group_mass = BELTED
            s.pin_stiffness = 50.0
        else:
            g.add(pts, 1.0, "REPLACE")


# --- the buttons -----------------------------------------------------------------------------------------------------
class BLENDA4D_OT_rope_points(bpy.types.Operator):
    """Fix or free the selected points"""
    bl_idname = "blenda4d.rope_points"
    bl_label = "Rope Points"
    bl_options = {"REGISTER", "UNDO"}
    name: bpy.props.StringProperty(options={"SKIP_SAVE"})
    what: bpy.props.EnumProperty(items=[("SET", "Set", ""), ("RELEASE", "Release", ""), ("CLEAR", "Clear", ""),
                                        ("BELT_SET", "Set", ""), ("BELT_CLEAR", "Clear", ""),
                                        ("CLOTH_SET", "Set", ""), ("CLOTH_CLEAR", "Clear", "")],
                                 options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        return {"SET": "The selected points are held where they are", "RELEASE": "The selected points are let go",
                "CLEAR": "Every point is let go", "BELT_SET": "The selected points go where the belt object goes",
                "BELT_CLEAR": "No point is held to the belt object",
                "CLOTH_SET": "The selected points go where the belt object goes",
                "CLOTH_CLEAR": "No point is held to the belt object"}.get(props.what, "")

    def execute(self, context):
        from . import dynamics
        ob = bpy.data.objects.get(self.name)
        if ob is None:
            return {"CANCELLED"}
        edit = ob.mode == "EDIT"
        if edit:
            bpy.ops.object.mode_set(mode="OBJECT")
        try:
            if self.what.startswith("CLOTH"):
                d = dict(ob.get("b4d_cloth_belt") or {})
                d["points"] = [v.index for v in ob.data.vertices if v.select] if self.what == "CLOTH_SET" else []
                ob["b4d_cloth_belt"] = d
            elif self.what.startswith("BELT"):
                d = dict(ob.get("b4d_rope_belt") or {})
                d["points"] = selected_points(ob) if self.what == "BELT_SET" else []
                ob["b4d_rope_belt"] = d
            else:
                have = set(fixed(ob))
                sel = set(selected_points(ob))
                have = (have | sel) if self.what == "SET" else (have - sel) if self.what == "RELEASE" else set()
                ob["b4d_rope_fixed"] = sorted(have)
        finally:
            if edit:
                bpy.ops.object.mode_set(mode="EDIT")
        dynamics.sync(ob, context.scene)
        return {"FINISHED"}


def _belt_object_items(self, context):
    return [("", "None", "")] + [(o.name, o.name, "") for o in context.scene.objects
                                 if o.type == "MESH" and not o.get("b4d_internal")]


class BLENDA4D_OT_belt_object(bpy.types.Operator):
    """The object the belted points are held to"""
    bl_idname = "blenda4d.belt_object"
    bl_label = "Object"
    bl_options = {"REGISTER", "UNDO"}
    bl_property = "object"
    name: bpy.props.StringProperty(options={"SKIP_SAVE"})
    key: bpy.props.StringProperty(options={"SKIP_SAVE"})
    object: bpy.props.EnumProperty(items=_belt_object_items)

    def execute(self, context):
        from . import dynamics
        ob = bpy.data.objects.get(self.name)
        prop = "b4d_rope_belt" if self.key == BELT else "b4d_cloth_belt"
        if ob is None or ob.get(prop) is None:
            return {"CANCELLED"}
        d = dict(ob[prop])
        d["object"] = self.object
        ob[prop] = d
        dynamics.sync(ob, context.scene)
        return {"FINISHED"}

    def invoke(self, context, event):
        context.window_manager.invoke_search_popup(self)
        return {"RUNNING_MODAL"}


# --- the pages -------------------------------------------------------------------------------------------------------
def page_rows(col, ob, b, sc, tab):
    """The Rope tag's own tab (the others are the cloth tag's)."""
    from . import dynamics as D
    if tab == "ROPE":
        D._row(col, b, "bendiness")
        D._row(col, b, "stretchiness")
        D._row(col, b, "c_friction", text="Friction")
        D._row(col, b, "target")
        D._row(col, b, "thickness", text="Radius")
        D._row(col, b, "c_mass", text="Mass")
        D._heading(col, "Damping")
        D._row(col, b, "c_damp_override")
        D._row(col, b, "c_damp", active=b.c_damp_override)
        D._heading(col, "Fixed")
        r = col.row()
        k = len(fixed(ob))
        r.label(text=f"{k} point{'s' if k > 1 else ''} held" if k else "No points held")
        r = col.row(align=True)
        for what, text in (("SET", "Set"), ("RELEASE", "Release"), ("CLEAR", "Clear")):
            op = r.operator("blenda4d.rope_points", text=text)
            op.name, op.what = ob.name, what
    elif tab == "FORCES":
        D._row(col, b, "c_drag")
        col.separator()
        D._forces_rows(col, ob, b, "c_use_forces")
    elif tab == "CACHE":
        D._cache_rows(col, ob, b, False)


def _belt_page(col, ob, key):
    belt, pts = (belt_of(ob) if key == BELT else cloth_belt(ob))
    r = col.row(align=True)
    r.label(text="Object")
    op = r.operator("blenda4d.belt_object", text=belt.name if belt else "None", icon="OBJECT_DATA")
    op.name, op.key = ob.name, key
    col.label(text=f"{len(pts)} point{'s' if len(pts) > 1 else ''} belted" if pts else "No points belted")
    r = col.row(align=True)
    pre = "BELT_" if key == BELT else "CLOTH_"
    for what, text in (("SET", "Set"), ("CLEAR", "Clear")):
        op = r.operator("blenda4d.rope_points", text=text)
        op.name, op.what = ob.name, pre + what


TAGS = {KEY: ("Simulation", "Rope", "CURVE_DATA", "Cloth on a ribbon along the spline"),
        BELT: ("Simulation", "Rope Belt", "HOOK", "Rope points held to an object (a Hook)"),
        CLOTH_BELT: ("Simulation", "Cloth Belt", "HOOK", "Cloth points held to an object (a Hook)")}
classes = (BLENDA4D_OT_rope_points, BLENDA4D_OT_belt_object)


def _follow(name):
    ob = bpy.data.objects.get(name)
    if ob is not None and has(ob, KEY):
        from . import dynamics
        dynamics.sync(ob)
    _pending.discard(name)
    return None


_pending = set()


@bpy.app.handlers.persistent
def _on_update(scene, depsgraph=None):
    """A rope's spline moved or reshaped at the start frame: its ribbon is laid again (from a timer, after)."""
    from . import dynamics
    if _busy[0] or dynamics._busy[0] or depsgraph is None or scene.frame_current > dynamics.frame_range(scene)[0]:
        return
    for u in depsgraph.updates:
        ob = u.id.original if isinstance(u.id, bpy.types.Object) else None
        if ob is None and isinstance(u.id, bpy.types.Curve):
            ob = next((o for o in scene.objects if o.data == u.id.original), None)
        if ob is not None and ob.name not in _pending and has(ob, KEY) and ob.get("b4d_rope_sig") != _signature(ob):
            _pending.add(ob.name)
            bpy.app.timers.register(lambda n=ob.name: _follow(n), first_interval=0.0)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    if _on_update not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_update)


def unregister():
    if _on_update in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_update)
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
