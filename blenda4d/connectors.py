# SPDX-License-Identifier: GPL-3.0-or-later
"""The Connector object (Simulate > Connectors): holds Rigid Body objects together with a joint.

All of it is Blender's own rigid body constraint, so a file made here plays the same in plain Blender:
  - Two objects in the list: the Connector itself is the joint (an Empty with a rigid body constraint), at its own
    place and turned as it is turned. One object: the joint holds it to a still point in the world.
  - Three or more: one joint per pair (Create: by list order or by distance), each a small Empty of the Connector's
    (left out of the Object Manager), placed and turned by the Placement rows.
Type and Mode pick the joint; the Hinge turns round the Connector's Z, the Slider moves along its Z.
Blender files' own constraint Empties show as a Connector too, with their own rows (page_native)."""
import math

import bpy
from mathutils import Matrix, Vector

KIND = "dyn_connector"
JOINT_OF = "b4d_joint_of"

TYPES = [("FIXED", "Fixed", "Holds the two together as one (Fixed in Blender)"),
         ("ANGULAR", "Angular", "Lets them turn about the joint"),
         ("LINEAR", "Linear", "Lets them slide along the joint"),
         ("SPHERICAL", "Spherical", "Lets them turn every way round one point"),
         ("WHEEL", "Wheel Suspension", "A wheel on a sprung axle (Generic Spring in Blender)")]
ANGULAR = [("HINGE", "Hinge", "Turns round the Connector's Z only (Hinge in Blender)"),
           ("CARDAN", "Cardan", "Turns round its Z and X, not its Y (Generic in Blender)")]
LINEAR = [("SLIDER", "Slider", "Slides along the Connector's Z only (Generic in Blender)"),
          ("TWIST", "Twist Slider", "Slides along its Z and turns round it (Generic in Blender)"),
          ("PLANAR", "Planar", "Moves in its XY plane and turns round its Z (Generic in Blender)"),
          ("BOX", "Box", "Moves every way, without turning (Generic in Blender)")]
SPHERICAL = [("BALL", "Ball and Socket", "Turns every way round one point (Point in Blender)"),
             ("RAGDOLL", "Ragdoll", "Turns within a cone round its Z (Generic in Blender, the cone drawn as a box)")]
CREATE = [("INDEX", "Index", "Joins each object to the next in the list"),
          ("DISTANCE", "Distance", "Joins objects closer than the Search Radius")]
POSITION = [("CENTER", "Center", "Halfway between the two objects' centres"),
            ("LOCAL_A", "Local Space A", "At the first object's centre"),
            ("LOCAL_B", "Local Space B", "At the second object's centre"),
            ("NEXT_POINT", "Next Point", "Halfway between the nearest points of their surfaces")]
ORIENT = [("WORLD", "World", "Turned as the world is"),
          ("OBJECT_A", "Object A", "Turned as the first object is"),
          ("OBJECT_B", "Object B", "Turned as the second object is"),
          ("AUTO", "Auto-Align", "X points from one object to the other")]

_busy = [False]


def _changed(self, context):
    if not _busy[0]:
        sync(self.id_data, context.scene)


def _replace(self, context):
    if not _busy[0]:
        sync(self.id_data, context.scene, place=True)


class B4DConnItem(bpy.types.PropertyGroup):
    ob: bpy.props.PointerProperty(type=bpy.types.Object, name="Object", update=_replace,
                                  poll=lambda self, o: o.type == "MESH" and not o.get("b4d_internal"))


P = bpy.props


def _lim(axis, unit):
    kw = dict(unit="LENGTH") if unit == "L" else dict(subtype="ANGLE")
    return (P.BoolProperty(name=f"Limit {axis}", default=False, update=_changed,
                           description="Keep the movement between From and To"),
            P.FloatProperty(name="From", default=(-0.5 if unit == "L" else -math.radians(45)), update=_changed, **kw),
            P.FloatProperty(name="To", default=(0.5 if unit == "L" else math.radians(45)), update=_changed, **kw))


class B4DConn(bpy.types.PropertyGroup):
    ctype: P.EnumProperty(name="Type", items=TYPES, default="ANGULAR", update=_changed)
    angular: P.EnumProperty(name="Mode", items=ANGULAR, default="HINGE", update=_changed)
    linear: P.EnumProperty(name="Mode", items=LINEAR, default="SLIDER", update=_changed)
    spherical: P.EnumProperty(name="Mode", items=SPHERICAL, default="BALL", update=_changed)
    ignore_collisions: P.BoolProperty(name="Ignore Collisions", default=True, update=_changed,
                                      description="Joined objects pass through each other (Disable Collisions)")
    cone: P.FloatProperty(name="Cone Radius", subtype="ANGLE", default=math.radians(45), min=0.0,
                          max=math.radians(89), update=_changed, description="How far it can lean from the Z axis")
    ellipse: P.BoolProperty(name="Ellipse", default=False, update=_changed,
                            description="A different lean for Y than for X")
    cone_y: P.FloatProperty(name="Cone Radius Y", subtype="ANGLE", default=math.radians(45), min=0.0,
                            max=math.radians(89), update=_changed)
    steering: P.FloatProperty(name="Steering Angle", subtype="ANGLE", default=0.0, update=_changed,
                              description="Turns the wheel's axle round the suspension")
    stiffness: P.FloatProperty(name="Suspension Stiffness", default=20.0, min=0.0, update=_changed,
                               description="How hard the spring pushes back (Stiffness in Blender)")
    damping: P.FloatProperty(name="Suspension Damping", subtype="PERCENTAGE", default=30.0, min=0.0, soft_max=100.0,
                             update=_changed, description="How fast the bounce dies away (Damping in Blender)")
    use_lx: _lim("X", "L")[0]
    lx_from: _lim("X", "L")[1]
    lx_to: _lim("X", "L")[2]
    use_ly: _lim("Y", "L")[0]
    ly_from: _lim("Y", "L")[1]
    ly_to: _lim("Y", "L")[2]
    use_lz: _lim("Z", "L")[0]
    lz_from: _lim("Z", "L")[1]
    lz_to: _lim("Z", "L")[2]
    use_ang: _lim("", "A")[0]
    ang_from: _lim("", "A")[1]
    ang_to: _lim("", "A")[2]
    use_ang2: _lim("2", "A")[0]
    ang2_from: _lim("2", "A")[1]
    ang2_to: _lim("2", "A")[2]
    use_break: P.BoolProperty(name="Breaking Force", default=False, update=_changed,
                              description="The joint breaks when pulled harder than Force (Breakable in Blender)")
    break_force: P.FloatProperty(name="Force", default=1000.0, min=0.0, update=_changed,
                                 description="Newtons; Blender's Threshold is this force over one step")
    objects: P.CollectionProperty(type=B4DConnItem)
    create: P.EnumProperty(name="Mode", items=CREATE, default="INDEX", update=_replace)
    loop: P.BoolProperty(name="Loop", default=False, update=_replace, description="Joins the last object to the first")
    radius: P.FloatProperty(name="Search Radius", unit="LENGTH", default=1.0, min=0.0, update=_replace)
    use_max: P.BoolProperty(name="Limit Connections", default=False, update=_replace)
    max_links: P.IntProperty(name="Max", default=2, min=1, update=_replace)
    position: P.EnumProperty(name="Position Reference", items=POSITION, default="CENTER", update=_replace)
    offset: P.FloatProperty(name="Offset", subtype="PERCENTAGE", default=0.0, update=_replace,
                            description="Moves the joint along the line from the first object to the second")
    orient: P.EnumProperty(name="Orientation", items=ORIENT, default="AUTO", update=_replace)
    auto: P.BoolProperty(name="Auto Create", default=True, update=_replace,
                         description="The joints are placed again whenever a row changes")


# --- the joints ------------------------------------------------------------------------------------------------------
def is_connector(ob):
    return ob is not None and ob.get("b4d_type") == KIND


def objects(conn):
    return [i.ob for i in conn.b4d_conn.objects if i.ob is not None and i.ob.name in bpy.context.scene.objects]


def joints(conn):
    return sorted((o for o in bpy.data.objects if o.get(JOINT_OF) == conn.name), key=lambda o: o.get("b4d_joint_i", 0))


def pairs(conn):
    obs = objects(conn)
    c = conn.b4d_conn
    if len(obs) < 3:
        return [tuple(obs)] if obs else []
    if c.create == "INDEX":
        out = list(zip(obs, obs[1:]))
        if c.loop:
            out.append((obs[-1], obs[0]))
        return out
    out, count = [], {o.name: 0 for o in obs}
    for i, a in enumerate(obs):
        for b in obs[i + 1:]:
            if (a.matrix_world.translation - b.matrix_world.translation).length > c.radius:
                continue
            if c.use_max and (count[a.name] >= c.max_links or count[b.name] >= c.max_links):
                continue
            count[a.name] += 1
            count[b.name] += 1
            out.append((a, b))
    return out


def _nearest(ob, point):
    """The point of ob's surface nearest a world point."""
    if ob.type != "MESH":
        return ob.matrix_world.translation.copy()
    inv = ob.matrix_world.inverted()
    ok, loc, _n, _i = ob.closest_point_on_mesh(inv @ point)
    return ob.matrix_world @ loc if ok else ob.matrix_world.translation.copy()


def placement(conn, a, b):
    c = conn.b4d_conn
    pa, pb = a.matrix_world.translation, b.matrix_world.translation
    if c.position == "LOCAL_A":
        p = pa.copy()
    elif c.position == "LOCAL_B":
        p = pb.copy()
    elif c.position == "NEXT_POINT":
        p = (_nearest(a, pb) + _nearest(b, pa)) / 2.0
    else:
        p = (pa + pb) / 2.0
    p = p + (pb - pa) * (c.offset / 100.0)
    d = pb - pa
    if c.orient == "OBJECT_A":
        q = a.matrix_world.to_quaternion()
    elif c.orient == "OBJECT_B":
        q = b.matrix_world.to_quaternion()
    elif c.orient == "AUTO" and d.length > 1e-9:
        q = d.normalized().to_track_quat("X", "Z")
    else:
        q = Matrix().to_quaternion()
    return Matrix.LocRotScale(p, q, None)


def _constraint(ob, scene):
    from . import dynamics
    w = dynamics.world(scene)
    if ob.rigid_body_constraint is None:
        with bpy.context.temp_override(scene=scene, object=ob, active_object=ob, selected_objects=[ob]):
            bpy.ops.rigidbody.constraint_add(type="FIXED")
    if w.constraints is not None and ob.name not in w.constraints.objects:
        w.constraints.objects.link(ob)
    return ob.rigid_body_constraint


def _drop_constraint(ob, scene):
    if ob.rigid_body_constraint is not None:
        with bpy.context.temp_override(scene=scene, object=ob, active_object=ob, selected_objects=[ob]):
            bpy.ops.rigidbody.constraint_remove()


def _locks(rc, free_lin, free_ang):
    """A Generic joint: every axis held, but the free ones (with their limits when set: (axis, use, lo, hi))."""
    for ax in "xyz":
        setattr(rc, f"use_limit_lin_{ax}", True)
        setattr(rc, f"limit_lin_{ax}_lower", 0.0)
        setattr(rc, f"limit_lin_{ax}_upper", 0.0)
        setattr(rc, f"use_limit_ang_{ax}", True)
        setattr(rc, f"limit_ang_{ax}_lower", 0.0)
        setattr(rc, f"limit_ang_{ax}_upper", 0.0)
    for kind, free in (("lin", free_lin), ("ang", free_ang)):
        for ax, use, lo, hi in free:
            setattr(rc, f"use_limit_{kind}_{ax}", use)
            if use:
                setattr(rc, f"limit_{kind}_{ax}_lower", lo)
                setattr(rc, f"limit_{kind}_{ax}_upper", hi)


def blender_type(c):
    if c.ctype == "FIXED":
        return "FIXED"
    if c.ctype == "ANGULAR":
        return "HINGE" if c.angular == "HINGE" else "GENERIC"
    if c.ctype == "SPHERICAL":
        return "POINT" if c.spherical == "BALL" else "GENERIC"
    if c.ctype == "WHEEL":
        return "GENERIC_SPRING"
    return "GENERIC"


def _settings(rc, c, a, b, scene):
    from . import moclone_dyn
    rc.type = blender_type(c)
    rc.object1 = a
    rc.object2 = b if b is not None else moclone_dyn._anchor(scene)
    rc.enabled = True
    rc.disable_collisions = c.ignore_collisions
    rc.use_breaking = c.use_break
    if c.use_break:
        w = scene.rigidbody_world
        steps = (scene.render.fps / scene.render.fps_base) * (w.substeps_per_frame if w else 10)
        rc.breaking_threshold = c.break_force / max(steps, 1.0)
    ang = (c.use_ang, c.ang_from, c.ang_to)
    ang2 = (c.use_ang2, c.ang2_from, c.ang2_to)
    lz = (c.use_lz, c.lz_from, c.lz_to)
    if rc.type == "HINGE":
        rc.use_limit_ang_z = c.use_ang
        rc.limit_ang_z_lower, rc.limit_ang_z_upper = c.ang_from, c.ang_to
    elif c.ctype == "ANGULAR":                                          # Cardan
        _locks(rc, [], [("z",) + ang, ("x",) + ang2])
    elif c.ctype == "SPHERICAL" and c.spherical == "RAGDOLL":
        cy = c.cone_y if c.ellipse else c.cone
        _locks(rc, [], [("x", True, -c.cone, c.cone), ("y", True, -cy, cy), ("z",) + ang])
    elif c.ctype == "LINEAR":
        if c.linear == "SLIDER":
            _locks(rc, [("z",) + lz], [])
        elif c.linear == "TWIST":
            _locks(rc, [("z",) + lz], [("z",) + ang])
        elif c.linear == "PLANAR":
            _locks(rc, [("x", c.use_lx, c.lx_from, c.lx_to), ("y", c.use_ly, c.ly_from, c.ly_to)], [("z",) + ang])
        else:
            _locks(rc, [("x", c.use_lx, c.lx_from, c.lx_to), ("y", c.use_ly, c.ly_from, c.ly_to), ("z",) + lz], [])
    elif rc.type == "GENERIC_SPRING":                                  # Wheel Suspension: sprung along Y, axle X
        rc.spring_type = "SPRING2"
        for ax in "xyz":
            setattr(rc, f"use_spring_{ax}", False)
            setattr(rc, f"use_spring_ang_{ax}", False)
            setattr(rc, f"use_limit_lin_{ax}", ax != "y")
            setattr(rc, f"limit_lin_{ax}_lower", 0.0)
            setattr(rc, f"limit_lin_{ax}_upper", 0.0)
            setattr(rc, f"use_limit_ang_{ax}", ax != "x")
            setattr(rc, f"limit_ang_{ax}_lower", 0.0)
            setattr(rc, f"limit_ang_{ax}_upper", 0.0)
        rc.use_limit_lin_y = c.use_ly
        rc.limit_lin_y_lower, rc.limit_lin_y_upper = c.ly_from, c.ly_to
        rc.use_spring_y = True
        rc.spring_stiffness_y = c.stiffness
        rc.spring_damping_y = c.damping / 100.0


def _joint_matrix(conn, m):
    c = conn.b4d_conn
    if c.ctype == "WHEEL" and c.steering:
        m = m @ Matrix.Rotation(c.steering, 4, "Y")
    return m


def _new_joint(conn, i, scene):
    j = bpy.data.objects.new(f"{conn.name} joint {i}", None)
    j[JOINT_OF], j["b4d_joint_i"], j["b4d_internal"] = conn.name, i, True
    j.empty_display_type = "ARROWS"
    j.empty_display_size = 0.15
    j.hide_select = True
    (conn.users_collection[0] if conn.users_collection else scene.collection).objects.link(j)
    return j


def _drop_joint(j, scene):
    _drop_constraint(j, scene)
    bpy.data.objects.remove(j)


def sync(conn, scene=None, place=False):
    """The joints as the rows say. place: put the joints where Placement says (Create, or a row with Auto Create on)."""
    if not is_connector(conn) or _busy[0]:
        return
    scene = scene or bpy.context.scene
    c = conn.b4d_conn
    _busy[0] = True
    try:
        ps = pairs(conn)
        many = len(ps) > 1 or len(objects(conn)) >= 3
        if not many:
            for j in joints(conn):
                _drop_joint(j, scene)
            if not ps:
                _drop_constraint(conn, scene)
            else:
                a, b = (ps[0] + (None,))[:2]
                _settings(_constraint(conn, scene), c, a, b, scene)
        else:
            _drop_constraint(conn, scene)
            have = joints(conn)
            for j in have[len(ps):]:
                _drop_joint(j, scene)
            have = have[:len(ps)]
            for i, (a, b) in enumerate(ps):
                j = have[i] if i < len(have) else _new_joint(conn, i, scene)
                if place or c.auto or i >= len(have) or j.get("b4d_pair") != [a.name, b.name]:
                    j.matrix_world = _joint_matrix(conn, placement(conn, a, b))
                    j["b4d_pair"] = [a.name, b.name]
                _settings(_constraint(j, scene), c, a, b, scene)
        conn.empty_display_type = "ARROWS" if not many else "PLAIN_AXES"
    finally:
        _busy[0] = False
    from . import dynamics
    dynamics._restart(scene)


def clear(conn, scene=None):
    scene = scene or bpy.context.scene
    for j in joints(conn):
        _drop_joint(j, scene)


# --- making one ------------------------------------------------------------------------------------------------------
def create(context, ctype="ANGULAR"):
    """A Connector at the 3D cursor; the selected Rigid Body objects (up to the active one) go in its list."""
    from .primitives import tidy_name
    picked = [o for o in context.selected_objects if o.type == "MESH" and not o.get("b4d_internal")]
    act = context.view_layer.objects.active
    if act in picked:                                                     # the active one last: A is the other
        picked.remove(act)
        picked.append(act)
    ob = bpy.data.objects.new("Connector", None)
    ob["b4d_type"] = KIND
    ob.empty_display_type = "ARROWS"
    ob.empty_display_size = 0.5
    context.collection.objects.link(ob)
    tidy_name(ob)
    _busy[0] = True
    try:
        ob.b4d_conn.ctype = ctype
        for o in picked:
            ob.b4d_conn.objects.add().ob = o
    finally:
        _busy[0] = False
    if len(picked) >= 2:
        ob.location = sum((o.matrix_world.translation for o in picked), Vector()) / len(picked)
    else:
        ob.location = context.scene.cursor.location
    sync(ob, context.scene, place=True)
    return ob


class BLENDA4D_OT_connector_add(bpy.types.Operator):
    """Make a Connector of this type; the selected objects are joined by it"""
    bl_idname = "blenda4d.connector_add"
    bl_label = "Connector"
    bl_options = {"REGISTER", "UNDO"}
    ctype: P.EnumProperty(items=TYPES, default="ANGULAR")

    @classmethod
    def description(cls, context, props):
        return next(t[2] for t in TYPES if t[0] == props.ctype) + ". The selected objects are joined by it"

    def execute(self, context):
        ob = create(context, self.ctype)
        for o in context.view_layer.objects.selected:
            o.select_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        return {"FINISHED"}


class BLENDA4D_OT_connector_list(bpy.types.Operator):
    """Change the Connector's list of objects"""
    bl_idname = "blenda4d.connector_list"
    bl_label = "Objects"
    bl_options = {"REGISTER", "UNDO"}
    name: P.StringProperty(options={"SKIP_SAVE"})
    action: P.EnumProperty(items=[("ADD", "Add Selected", "Puts the selected objects in the list"),
                                  ("DROP", "Remove", "Takes it out of the list"),
                                  ("CREATE", "Create", "Places every joint as the Placement rows say"),
                                  ("CLEAR", "Clear", "Takes every joint away (the list stays)")], options={"SKIP_SAVE"})
    index: P.IntProperty(options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        return {"ADD": "Puts the selected objects in the list", "DROP": "Takes it out of the list",
                "CREATE": "Places every joint as the Placement rows say",
                "CLEAR": "Takes every joint away; the list stays"}.get(props.action, "")

    def execute(self, context):
        conn = bpy.data.objects.get(self.name)
        if not is_connector(conn):
            return {"CANCELLED"}
        c = conn.b4d_conn
        if self.action == "CLEAR":
            clear(conn, context.scene)
            _drop_constraint(conn, context.scene)
            from . import dynamics
            dynamics._restart(context.scene)
            return {"FINISHED"}
        _busy[0] = True
        try:
            if self.action == "ADD":
                have = set(objects(conn))
                for o in context.selected_objects:
                    if o.type == "MESH" and o not in have and not o.get("b4d_internal"):
                        c.objects.add().ob = o
            elif self.action == "DROP" and 0 <= self.index < len(c.objects):
                c.objects.remove(self.index)
        finally:
            _busy[0] = False
        sync(conn, context.scene, place=True)
        return {"FINISHED"}


# --- the page --------------------------------------------------------------------------------------------------------
def _pair_rows(col, c, use, lo, hi, label, names=("From", "To")):
    """A switch with its two numbers under it (each on its own row, so no label is cut short)."""
    col.prop(c, use, text=label)
    sub = col.column()
    sub.active = getattr(c, use)
    sub.prop(c, lo, text=names[0])
    if hi:
        sub.prop(c, hi, text=names[1])


def page(col, ob):
    c = ob.b4d_conn
    col.prop(c, "ctype")
    mode = {"ANGULAR": "angular", "LINEAR": "linear", "SPHERICAL": "spherical"}.get(c.ctype)
    if mode:
        col.prop(c, mode)
    col.prop(c, "ignore_collisions")
    rag = c.ctype == "SPHERICAL" and c.spherical == "RAGDOLL"
    if rag:
        col.prop(c, "cone")
        col.prop(c, "ellipse")
        r = col.row()
        r.active = c.ellipse
        r.prop(c, "cone_y")
    if c.ctype == "WHEEL":
        col.prop(c, "steering")
        col.prop(c, "stiffness")
        col.prop(c, "damping")
    lin = {"SLIDER": "z", "TWIST": "z", "PLANAR": "xy", "BOX": "xyz"}.get(c.linear, "") if c.ctype == "LINEAR" else \
        ("y" if c.ctype == "WHEEL" else "")
    angs = 0
    if c.ctype == "ANGULAR":
        angs = 1 if c.angular == "HINGE" else 2
    elif c.ctype == "LINEAR" and c.linear in ("TWIST", "PLANAR"):
        angs = 1
    elif rag:
        angs = 1
    if lin or angs:
        col.separator()
        col.label(text="Limits")
        for ax in lin:
            _pair_rows(col, c, f"use_l{ax}", f"l{ax}_from", f"l{ax}_to", f"Lower/Upper Limit {ax.upper()}")
        if angs:
            _pair_rows(col, c, "use_ang", "ang_from", "ang_to", "Angular Limit")
        if angs > 1:
            _pair_rows(col, c, "use_ang2", "ang2_from", "ang2_to", "Angular Limit 2")
    col.separator()
    col.label(text="Breaking")
    _pair_rows(col, c, "use_break", "break_force", None, "Breaking Force", ("Force", ""))
    col.separator()
    col.label(text="Objects")
    box = col.column(align=True)
    two = len(c.objects) == 2
    for i, it in enumerate(c.objects):
        r = box.row(align=True)
        name = it.ob.name if it.ob else "(gone)"
        r.label(text=(("A: ", "B: ")[i] + name) if two else name, icon="OBJECT_DATA")
        op = r.operator("blenda4d.connector_list", text="", icon="X", emboss=False)
        op.name, op.action, op.index = ob.name, "DROP", i
    op = box.operator("blenda4d.connector_list", text="Add Selected", icon="ADD")
    op.name, op.action = ob.name, "ADD"
    if len(c.objects) >= 3:
        col.separator()
        col.label(text="Create")
        col.prop(c, "create")
        if c.create == "INDEX":
            col.prop(c, "loop")
        else:
            col.prop(c, "radius")
            r = col.row(align=True)
            r.prop(c, "use_max")
            s = r.row(align=True)
            s.active = c.use_max
            s.prop(c, "max_links")
        col.separator()
        col.label(text="Placement")
        col.prop(c, "position")
        col.prop(c, "offset")
        col.prop(c, "orient")
        col.prop(c, "auto")
        r = col.row(align=True)
        op = r.operator("blenda4d.connector_list", text="Create")
        op.name, op.action = ob.name, "CREATE"
        op = r.operator("blenda4d.connector_list", text="Clear")
        op.name, op.action = ob.name, "CLEAR"


# Blender's own constraint Empties (files made in plain Blender): their own rows, named as the Connector names them
NATIVE_TYPES = {"FIXED": "Fixed", "POINT": "Ball and Socket", "HINGE": "Hinge", "SLIDER": "Slider",
                "PISTON": "Twist Slider", "GENERIC": "Generic", "GENERIC_SPRING": "Generic Spring", "MOTOR": "Motor"}


def page_native(col, ob):
    rc = ob.rigid_body_constraint
    if rc is None:
        return
    col.prop(rc, "type", text="Type")
    col.prop(rc, "enabled", text="Enabled")
    col.prop(rc, "disable_collisions", text="Ignore Collisions")
    col.prop(rc, "object1", text="Object A")
    col.prop(rc, "object2", text="Object B")
    t = rc.type
    if t in ("HINGE", "SLIDER", "PISTON", "GENERIC", "GENERIC_SPRING"):
        col.separator()
        col.label(text="Limits")
        lin = {"SLIDER": "x", "PISTON": "x"}.get(t, "xyz" if t.startswith("GENERIC") else "")
        ang = {"HINGE": "z", "PISTON": "x"}.get(t, "xyz" if t.startswith("GENERIC") else "")
        for ax in lin:
            _pair_rows(col, rc, f"use_limit_lin_{ax}", f"limit_lin_{ax}_lower", f"limit_lin_{ax}_upper",
                       f"Lower/Upper Limit {ax.upper()}")
        for ax in ang:
            _pair_rows(col, rc, f"use_limit_ang_{ax}", f"limit_ang_{ax}_lower", f"limit_ang_{ax}_upper",
                       f"Angular Limit {ax.upper()}")
    if t == "GENERIC_SPRING":
        col.separator()
        col.label(text="Springs")
        for ax in "xyz":
            _pair_rows(col, rc, f"use_spring_{ax}", f"spring_stiffness_{ax}", f"spring_damping_{ax}",
                       f"Spring {ax.upper()}", ("Stiffness", "Damping"))
    if t == "MOTOR":
        col.separator()
        col.label(text="Motor")
        _pair_rows(col, rc, "use_motor_ang", "motor_ang_target_velocity", "motor_ang_max_impulse", "Angular",
                   ("Speed", "Max Impulse"))
        _pair_rows(col, rc, "use_motor_lin", "motor_lin_target_velocity", "motor_lin_max_impulse", "Linear",
                   ("Speed", "Max Impulse"))
    col.separator()
    col.label(text="Breaking")
    _pair_rows(col, rc, "use_breaking", "breaking_threshold", None, "Breakable", ("Threshold", ""))


NATIVE = "dyn_connector_native"


def _resolve(ob):
    if ob.get("b4d_type") or ob.get("b4d_internal"):
        return None
    return NATIVE if ob.type == "EMPTY" and ob.rigid_body_constraint is not None else None


class BLENDA4D_MT_sim_connectors(bpy.types.Menu):
    bl_idname = "BLENDA4D_MT_sim_connectors"
    bl_label = "Connectors"
    bl_description = "Joints that hold Rigid Body objects together"

    def draw(self, context):
        for key, label, _d in TYPES:
            self.layout.operator("blenda4d.connector_add", text=label, icon=ICONS[key]).ctype = key


ICONS = {"FIXED": "PINNED", "ANGULAR": "CON_ROTLIKE", "LINEAR": "CON_LOCLIKE", "SPHERICAL": "SPHERE",
         "WHEEL": "MESH_CYLINDER"}
classes = (B4DConnItem, B4DConn, BLENDA4D_OT_connector_add, BLENDA4D_OT_connector_list, BLENDA4D_MT_sim_connectors)


def _on_delete():
    """A Connector deleted: its joints go too."""
    for o in [o for o in bpy.data.objects if o.get(JOINT_OF) and o.get(JOINT_OF) not in bpy.data.objects]:
        bpy.data.objects.remove(o)
    return None


def _follow(name):
    """Auto Create: the joints are placed again after their objects moved (at the start frame)."""
    conn = bpy.data.objects.get(name)
    if is_connector(conn):
        conn["b4d_conn_sig"] = _sig(conn)
        sync(conn, place=True)
    return None


def _sig(conn):
    return [round(x, 5) for o in objects(conn) for x in o.matrix_world.translation]


_pending = set()


@bpy.app.handlers.persistent
def _on_update(scene, depsgraph=None):
    """Blender's update handlers must not change the scene: the work is done from a timer, right after."""
    if _busy[0] or depsgraph is None:
        return
    if not any(isinstance(u.id, bpy.types.Object) for u in depsgraph.updates):
        return
    if any(o.get(JOINT_OF) and o.get(JOINT_OF) not in bpy.data.objects for o in scene.objects):
        bpy.app.timers.register(_on_delete, first_interval=0.0)
    w = scene.rigidbody_world
    if w is not None and scene.frame_current > w.point_cache.frame_start:
        return
    for conn in scene.objects:
        if is_connector(conn) and conn.b4d_conn.auto and conn.name not in _pending and joints(conn) and \
                conn.get("b4d_conn_sig") != _sig(conn):
            _pending.add(conn.name)

            def run(n=conn.name):
                _pending.discard(n)
                return _follow(n)
            bpy.app.timers.register(run, first_interval=0.0)


def register():
    from . import kinds
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Object.b4d_conn = bpy.props.PointerProperty(type=B4DConn)
    kinds.add(KIND, "Connector", "CON_ROTLIKE", create=lambda context: create(context, "ANGULAR"),
              tabs=[("OBJECT", "Object")], pages={"OBJECT": page}, titles={"OBJECT": "Connector"},
              describe="Joins Rigid Body objects with a joint (a rigid body constraint in Blender)")
    kinds.add(NATIVE, "Connector", "CON_ROTLIKE", create=None, tabs=[("OBJECT", "Object")],
              pages={"OBJECT": page_native}, titles={"OBJECT": "Connector"},
              describe="A joint made in Blender (a rigid body constraint)")
    kinds.resolver(_resolve)
    if _on_update not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_update)


def unregister():
    from . import kinds
    if _on_update in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_update)
    if _resolve in kinds.RESOLVERS:
        kinds.RESOLVERS.remove(_resolve)
    kinds.KINDS.pop(KIND, None)
    kinds.KINDS.pop(NATIVE, None)
    if hasattr(bpy.types.Object, "b4d_conn"):
        del bpy.types.Object.b4d_conn
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
