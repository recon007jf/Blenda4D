# SPDX-License-Identifier: GPL-3.0-or-later
"""Dynamics: the Rigid Body, Soft Body, Collider Body and Ghost tags, and the project's Dynamics settings.

The four tags are one simulation tag in four starting states. Its Dynamic setting says what the object does: On, it
moves with the simulation; Off, it follows its own animation and other bodies hit it (a Collider Body); Ghost, nothing
hits it. Soft Body (on the Soft Body tab) makes an object that moves bend and squash instead of staying rigid.

Blender does the simulating; the tag only sets Blender's own physics up from its settings, so a saved file plays the
same with the add-on switched off:
- a rigid body (and a Collider Body, a Ghost) is a body in the scene's Rigid Body World;
- a Soft Body is a Cloth modifier named "Soft Body" (springs, pressure, inner springs that keep the shape);
- a Collider Body gets a hidden stand-in with a Collision modifier, so Soft Bodies and Blender's particles hit it;
- a starting speed is a push from a hidden Wind field of the body's own, keyed on for the one frame the body starts.

The tag's settings live on the object (b4d_body); sync() writes them into Blender's settings whenever one changes."""
import math
import random

import bpy
from mathutils import Matrix, Vector

KEYS = ("RIGID", "SOFT", "COLLIDER", "GHOST")
SOFT_MOD = "Soft Body"
HIT_MOD = "Dynamics Collision"
PIN = "b4d soft pin"                           # the Mass Map turned round: Blender's cloth holds points by weight
KICK = "Blenda Kick"
GHOST_LAYER = 18                               # a collision layer only ghosts and switched-off bodies are in
_busy = [False]

# --- the settings ---------------------------------------------------------------------------------------------------
DYNAMIC = [("OFF", "Off", "Follows its own animation; bodies that move hit it (a Collider Body)"),
           ("ON", "On", "Moves with the simulation"),
           ("GHOST", "Ghost", "Nothing hits it and it does not move")]
TRIGGER = [("IMMEDIATELY", "Immediately", "Starts moving on the first frame"),
           ("PEAK", "At Velocity Peak", "Follows its own animation until it moves fastest, then carries on with that "
                                         "speed under the simulation"),
           ("COLLISION", "On Collision", "Waits where it is until something hits it (starts asleep in Blender)")]
INHERIT = [("NONE", "None", "Only this object is a body; its children ride along"),
           ("COMPOUND", "Compound Collision Shape", "This object and its children are one body (Compound shape in "
                                                     "Blender)")]
SHAPES = [("AUTO", "Automatic", "A tight wrap around a moving body, the exact surface of one that does not move"),
          ("BOX", "Box", "The object's bounding box: the fastest"),
          ("ELLIPSOID", "Ellipsoid", "A ball fitted into the bounding box (Sphere shape in Blender)"),
          ("CYLINDER", "Cylinder Z-Axis", "A cylinder standing along the object's Z axis: wheels and cans"),
          ("CONE", "Cone Z-Axis", "A cone along the object's Z axis"),
          ("HULL", "Convex Hull", "A tight wrap with no hollows or holes"),
          ("MOVING_MESH", "Moving Mesh", "The exact surface, following deformers as it moves: slow"),
          ("STATIC_MESH", "Static Mesh", "The exact surface, held still: for bowls and floors that do not move"),
          ("OFF", "Off", "Collides with nothing")]
BLENDER_SHAPE = {"AUTO": "CONVEX_HULL", "BOX": "BOX", "ELLIPSOID": "SPHERE", "CYLINDER": "CYLINDER", "CONE": "CONE",
                 "HULL": "CONVEX_HULL", "MOVING_MESH": "MESH", "STATIC_MESH": "MESH", "OFF": "CONVEX_HULL"}
MASS_USE = [("WORLD", "World Density", "Its volume times the project's Density"),
            ("DENSITY", "Custom Density", "Its volume times its own Density"),
            ("MASS", "Custom Mass", "A mass of its own, whatever its size")]
SOFT = [("OFF", "Off", "A hard body: it never bends"),
        ("POLYS", "Made of Polygons/Lines", "Its points are held by springs, so it bends, squashes and swings "
                                            "(a Cloth modifier in Blender)")]
TABS = [("DYNAMICS", "Dynamics", ""), ("COLLISION", "Collision", ""), ("MASS", "Mass", ""), ("FORCE", "Force", ""),
        ("SOFT", "Soft Body", ""), ("CACHE", "Cache", "")]


def _changed(self, context):
    ob = self.id_data
    if isinstance(ob, bpy.types.Object) and not _busy[0]:
        sync(ob, context.scene)
        _keep_page(context, ob)


def _vgroups(self, context, edit_text):
    ob = self.id_data
    return [g.name for g in getattr(ob, "vertex_groups", ()) if not g.name.startswith("b4d ")]


class B4DBody(bpy.types.PropertyGroup):
    P = bpy.props
    u = dict(update=_changed)
    tagged: P.BoolProperty(default=False)
    # Dynamics
    enabled: P.BoolProperty(name="Enabled", default=True, **u,
                            description="Off: the object is left out of the simulation, as if it had no tag")
    dynamic: P.EnumProperty(name="Dynamic", items=DYNAMIC, default="ON", **u,
                            description="What the object does in the simulation")
    trigger: P.EnumProperty(name="Trigger", items=TRIGGER, default="IMMEDIATELY", **u,
                            description="When the simulation takes the object over")
    use_velocity: P.BoolProperty(name="Custom Initial Velocity", default=False, **u,
                                 description="Give the object a speed of its own as it starts")
    velocity: P.FloatVectorProperty(name="Initial Linear Velocity", size=3, subtype="VELOCITY", unit="VELOCITY",
                                    default=(0.0, 0.0, 0.0), **u,
                                    description="Its speed as it starts, along X, Y and Z (per second)")
    local_velocity: P.BoolProperty(name="Object Coordinates", default=False, **u,
                                   description="The speed runs along the object's own axes, not the world's")
    sleep_linear: P.FloatProperty(name="Linear Velocity Threshold", default=0.1, min=0.0, soft_max=5.0, unit="VELOCITY",
                                  **u, description="Slower than this for a while, the object rests until something "
                                                   "hits it, which saves time (Deactivation in Blender)")
    sleep_angular: P.FloatProperty(name="Angular Velocity Threshold", default=math.radians(10.0), min=0.0,
                                   soft_max=math.pi, subtype="ANGLE", **u,
                                   description="Turning slower than this (per second) for a while, the object rests")
    # Collision
    inherit: P.EnumProperty(name="Inherit Tag", items=INHERIT, default="NONE", **u,
                            description="How the object's children take part")
    self_collisions: P.BoolProperty(name="Self Collisions", default=False, **u,
                                    description="A Soft Body's parts push each other apart instead of passing through. "
                                                "Slower: turn it on for cloth that folds onto itself")
    use_deformed: P.BoolProperty(name="Use Deformed Object", default=True, **u,
                                 description="Collide with the shape as it shows, after its deformers (Final source "
                                             "in Blender); off, the shape before them")
    shape: P.EnumProperty(name="Shape", items=SHAPES, default="AUTO", **u,
                          description="The stand-in shape used for collisions: simpler is faster")
    size_increment: P.FloatProperty(name="Size Increment", default=0.0, unit="LENGTH", soft_min=-0.1, soft_max=0.1,
                                    step=0.1, **u, description="Grows (or shrinks) the collision shape by this much all "
                                                               "round")
    use_margin: P.BoolProperty(name="Use", default=False, **u,
                               description="A collision margin of its own instead of the project's")
    margin: P.FloatProperty(name="Margin", default=0.01, min=0.0, soft_max=0.1, unit="LENGTH", step=0.1, **u,
                            description="A thin skin round the shape that keeps the simulation steady")
    bounce: P.FloatProperty(name="Bounce", default=50.0, min=0.0, soft_max=100.0, max=1000.0, subtype="PERCENTAGE", **u,
                            description="How much it bounces off what it hits (Restitution in Blender)")
    friction: P.FloatProperty(name="Friction", default=30.0, min=0.0, soft_max=100.0, max=1000.0, subtype="PERCENTAGE",
                              **u, description="How much it grips what it touches: higher slides less")
    collision_noise: P.FloatProperty(name="Collision Noise", default=0.0, min=0.0, max=90.0, subtype="PERCENTAGE", **u,
                                     description="Varies Bounce and Friction from body to body, so a crowd of bodies "
                                                 "does not all move alike (seeded by the project's Random Seed)")
    # Mass
    mass_use: P.EnumProperty(name="Use", items=MASS_USE, default="WORLD", **u, description="Where its mass comes from")
    density: P.FloatProperty(name="Density", default=1.0, min=0.0, soft_max=20.0, **u,
                             description="Mass per litre (water is 1)")
    mass: P.FloatProperty(name="Mass", default=1.0, min=0.0, soft_max=1000.0, **u, description="Its mass in kilograms")
    # Force
    linear_damping: P.FloatProperty(name="Linear Damping", default=0.0, min=0.0, max=100.0, subtype="PERCENTAGE", **u,
                                    description="Slows its movement down over time, like thick air")
    angular_damping: P.FloatProperty(name="Angular Damping", default=0.0, min=0.0, max=100.0, subtype="PERCENTAGE", **u,
                                     description="Slows its turning down over time: a rolling ball comes to a stop")
    use_forces: P.EnumProperty(name="Force Mode", items=[
        ("EXCLUDE", "Exclude", "Every force field in the scene except those in the list pushes it"),
        ("INCLUDE", "Include", "Only the force fields in the list push it")], default="EXCLUDE", **u,
        description="Which force fields push a Soft Body")
    forces: P.StringProperty(default="", **u)       # force field names, "\n"-separated (the list on the Force tab)
    drag: P.FloatProperty(name="Drag", default=0.0, min=0.0, soft_max=100.0, max=1000.0, subtype="PERCENTAGE", **u,
                          description="Air holds a Soft Body back as it moves (Air Viscosity in Blender, times the "
                                      "project's Air Density)")
    # Soft Body
    soft: P.EnumProperty(name="Soft Body", items=SOFT, default="OFF", **u, description="Hard or soft")
    mass_map: P.StringProperty(name="Mass Map", default="", search=_vgroups, **u,
                               description="A vertex group: points with no weight have no mass and stay where they "
                                           "are (Pin Group in Blender, the other way round)")
    accurate: P.BoolProperty(name="Use Accurate Solver", default=False, **u,
                             description="Twice the steps for each frame: steadier for stiff or fast bodies, "
                                         "half the playback speed (Quality Steps in Blender)")
    structural: P.FloatProperty(name="Structural", default=20.0, min=0.0, soft_max=100.0, **u,
                                description="Stiffness of the springs along its edges: keeps it from stretching")
    structural_damping: P.FloatProperty(name="Damping", default=20.0, min=0.0, soft_max=100.0, subtype="PERCENTAGE",
                                        **u, description="How fast stretching swings die away")
    shear: P.FloatProperty(name="Shear", default=20.0, min=0.0, soft_max=100.0, **u,
                           description="Stiffness of the springs across each face: keeps squares from skewing")
    shear_damping: P.FloatProperty(name="Damping", default=20.0, min=0.0, soft_max=100.0, subtype="PERCENTAGE", **u,
                                   description="How fast skewing swings die away")
    flexion: P.FloatProperty(name="Flexion", default=20.0, min=0.0, soft_max=100.0, **u,
                             description="Stiffness against bending and folding")
    flexion_damping: P.FloatProperty(name="Damping", default=20.0, min=0.0, soft_max=100.0, subtype="PERCENTAGE", **u,
                                     description="How fast bending swings die away")
    rest_length: P.FloatProperty(name="Rest Length", default=100.0, min=1.0, soft_max=200.0, subtype="PERCENTAGE", **u,
                                 description="The springs' resting length: below 100% it shrinks, above it swells "
                                             "(Shrink in Blender)")
    stiffness: P.FloatProperty(name="Stiffness", default=0.0, min=0.0, soft_max=100.0, **u,
                               description="Holds the body in its first shape as a whole (Internal Springs in "
                                           "Blender, for closed shapes)")
    pressure: P.FloatProperty(name="Pressure", default=0.0, soft_min=-10.0, soft_max=100.0, **u,
                              description="Pushes from inside a closed body outwards, like air in a ball")
    volume_conservation: P.FloatProperty(name="Volume Conservation", default=0.0, min=0.0, soft_max=10.0, **u,
                                         description="Pushes back as the body is squashed below its first volume")


# --- Blender's settings from the tag --------------------------------------------------------------------------------
def tagged(ob):
    return ob is not None and getattr(ob, "b4d_body", None) is not None and ob.b4d_body.tagged


def key_of(ob):
    """Which of the four tags the object shows (None: no tag). An object Blender gave a rigid body itself shows
    Rigid Body or Collider Body."""
    if tagged(ob):
        b = ob.b4d_body
        if b.dynamic == "GHOST":
            return "GHOST"
        if b.dynamic == "OFF":
            return "COLLIDER"
        return "SOFT" if b.soft == "POLYS" else "RIGID"
    rb = getattr(ob, "rigid_body", None)
    if rb is not None:
        return "RIGID" if rb.type == "ACTIVE" else "COLLIDER"
    return None


def world(scene):
    if scene.rigidbody_world is None:
        with bpy.context.temp_override(scene=scene):
            bpy.ops.rigidbody.world_add()
    w = scene.rigidbody_world
    if w.collection is None:
        w.collection = bpy.data.collections.get("RigidBodyWorld") or bpy.data.collections.new("RigidBodyWorld")
    return w


GRAVITY = "pt_gravity"                        # the Gravity object (Create > Particles > Gravity, particles.py)


def gravities(scene):
    return [o for o in scene.objects if o.get("b4d_type") == GRAVITY and not o.hide_viewport]


def gravity_vector(scene):
    """Every Gravity object in the scene pulls every body: its Acceleration (cm/s per second) down its own axis
    (Blender's -Z, as particles take it). Blender's bodies feel one gravity for the whole scene, so a Gravity
    object's fields do not limit where it pulls bodies. No Gravity object: nothing falls."""
    g = Vector((0.0, 0.0, 0.0))
    for o in gravities(scene):
        down = (o.matrix_world.to_3x3().normalized() @ Vector((0.0, 0.0, -1.0))).normalized()
        g += down * getattr(o, "b4d_pf_accel", 981.0) / 100.0
    return g


def sync_gravity(scene):
    g = gravity_vector(scene)
    if not scene.use_gravity:
        scene.use_gravity = True
    if (Vector(scene.gravity) - g).length > 1e-6:
        scene.gravity = g


def ensure_gravity(context):
    """A body that should fall needs a Gravity object, as particles do: the first Rigid or Soft Body tag in a scene
    without one adds one to the Object Manager (the selection stays as it was)."""
    sc = context.scene
    from . import kinds
    if gravities(sc) or GRAVITY not in kinds.KINDS:
        return None
    from . import particles
    vl = context.view_layer
    active, sel = vl.objects.active, [o for o in vl.objects if o.select_get()]
    g = particles._new_empty(context, GRAVITY)
    g.location = (0.0, 0.0, 0.0)
    for o in vl.objects:
        o.select_set(o in sel)
    vl.objects.active = active
    particles.sync(sc)
    return g


def sync_world(scene):
    """The project's Dynamics settings into Blender's Rigid Body World and every Soft Body."""
    sync_gravity(scene)
    w = world(scene)
    w.enabled = scene.b4d_dyn_enabled
    w.time_scale = scene.b4d_dyn_time_scale / 100.0
    w.substeps_per_frame = scene.b4d_dyn_steps
    w.solver_iterations = scene.b4d_dyn_iterations
    pc = w.point_cache
    if not pc.is_baked and (pc.frame_start, pc.frame_end) != (scene.frame_start, scene.frame_end):
        pc.frame_start, pc.frame_end = scene.frame_start, scene.frame_end


def _volume(ob):
    """The object's volume in cubic metres, in world scale (its bounding box when the mesh is not closed). It reads the
    evaluated mesh as it is: to_mesh() / to_mesh_clear() here freed a mesh the rigid body world still pointed at."""
    import bmesh
    me = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    v = 0.0
    if me is not None and len(me.polygons):
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.transform(Matrix.Diagonal(ob.matrix_world.to_scale()).to_4x4())
        closed = all(e.is_manifold for e in bm.edges)
        v = abs(bm.calc_volume()) if closed else 0.0
        bm.free()
    if v <= 1e-9:
        d = ob.dimensions
        v = max(d.x, 1e-3) * max(d.y, 1e-3) * max(d.z, 1e-3)
    return v


def mass_of(ob, scene):
    b = ob.b4d_body
    if b.mass_use == "MASS":
        return max(b.mass, 0.001)
    dens = b.density if b.mass_use == "DENSITY" else scene.b4d_dyn_density
    return max(_volume(ob) * dens * 1000.0, 0.001)


def _noise(ob, scene, value):
    n = ob.b4d_body.collision_noise / 100.0
    if n <= 0:
        return value
    r = random.Random(f"{scene.b4d_dyn_seed}:{ob.name}").uniform(-1.0, 1.0)
    return max(value * (1.0 + n * r), 0.0)


def _rb_add(ob, scene):
    w = world(scene)
    if ob.rigid_body is None:
        vl = bpy.context.view_layer if bpy.context.scene == scene else scene.view_layers[0]
        with bpy.context.temp_override(scene=scene, view_layer=vl, object=ob, active_object=ob, selected_objects=[ob],
                                       selected_editable_objects=[ob]):
            bpy.ops.rigidbody.object_add()
    if ob.name not in w.collection.objects:
        w.collection.objects.link(ob)
    return ob.rigid_body


def _rb_remove(ob, scene):
    if ob.rigid_body is None:
        return
    vl = bpy.context.view_layer if bpy.context.scene == scene else scene.view_layers[0]
    with bpy.context.temp_override(scene=scene, view_layer=vl, object=ob, active_object=ob, selected_objects=[ob],
                                   selected_editable_objects=[ob]):
        bpy.ops.rigidbody.object_remove()


def _mod(ob, name, kind):
    m = ob.modifiers.get(name)
    if m is None or m.type != kind:
        m = ob.modifiers.new(name, kind)
    return m


def _drop_mod(ob, name):
    m = ob.modifiers.get(name)
    if m is not None:
        ob.modifiers.remove(m)


def _kids(ob):
    return [c for c in ob.children if c.type == "MESH" and not c.get("b4d_internal")]


def _speed(ob, frame, fps):
    """World velocity (m/s) of the object's own animation at a frame, from its keys."""
    from . import moclone_dyn
    a = moclone_dyn.matrix_at(ob, frame - 0.5).translation
    b = moclone_dyn.matrix_at(ob, frame + 0.5).translation
    return (b - a) * fps


def _peak(ob, scene):
    """The frame the object's own animation is fastest at, and its speed there; None when it is not animated."""
    from . import moclone_dyn
    if not moclone_dyn._fcurves(ob):
        return None
    fps = scene.render.fps / scene.render.fps_base
    best = max(range(scene.frame_start, scene.frame_end + 1), key=lambda f: _speed(ob, f, fps).length)
    v = _speed(ob, best, fps)
    return (best, v) if v.length > 1e-6 else None


def _kick_field(ob, scene):
    name = f"{KICK} [{ob.name}]"
    f = bpy.data.objects.get(name)
    if f is None:
        from .particles import _new_field
        f = _new_field(scene)
        f.name = name
        f.empty_display_size = 0.01
        f["b4d_internal"] = True
        f.field.type = "WIND"
        f.field.shape = "POINT"
        f.field.flow = 0.0
        f.field.use_max_distance = True
        f.field.distance_max = 0.01
        f.hide_set(True)
        f.hide_render = True
        f.hide_select = True
    f["b4d_kick_body"] = ob.name
    return f


def _drop_kick(ob):
    f = bpy.data.objects.get(f"{KICK} [{ob.name}]")
    if f is not None:
        bpy.data.objects.remove(f)


def _sync_start(ob, b, scene, rb, mass):
    """When it starts and with what speed: kinematic keys (At Velocity Peak), sleeping (On Collision) and the push."""
    _drop_fcurve(ob, "rigid_body.kinematic")
    rb.use_start_deactivated = b.trigger == "COLLISION"
    start, v = scene.frame_start, Vector((0.0, 0.0, 0.0))
    if b.trigger == "PEAK" and b.dynamic == "ON":
        p = _peak(ob, scene)
        if p is not None:
            start, v = p
            rb.kinematic = True
            rb.keyframe_insert("kinematic", frame=scene.frame_start)
            rb.keyframe_insert("kinematic", frame=start)
            rb.kinematic = False
            rb.keyframe_insert("kinematic", frame=start + 1)
            _constant(ob, "rigid_body.kinematic")
    if b.use_velocity:
        u = Vector(b.velocity)
        if b.local_velocity:
            from . import moclone_dyn
            u = moclone_dyn.matrix_at(ob, start).to_quaternion() @ u
        v = v + u
    if v.length < 1e-6 or b.dynamic != "ON":
        _drop_kick(ob)
        return
    f = _kick_field(ob, scene)
    from . import moclone_dyn
    f.location = moclone_dyn.matrix_at(ob, start).translation
    f.rotation_euler = v.normalized().to_track_quat("Z", "Y").to_euler()
    fps = scene.render.fps / scene.render.fps_base
    # the field reaches as far as the body travels in that frame (it would drop out of reach between substeps), but
    # not as far as a neighbour's centre
    reach = v.length / fps * 1.5 + 0.02
    f.field.distance_max = max(min(reach, 0.45 * min(ob.dimensions)), 0.01)
    if f.animation_data is not None:
        f.animation_data_clear()
    # the frame after the start is the first one the simulation steps into: the push is on for that step only
    for frame, s in ((start, 0.0), (start + 1, mass * v.length * fps * fps), (start + 2, 0.0)):
        f.field.strength = s
        f.field.keyframe_insert("strength", frame=frame)
    _constant(f, "field.strength")


def _drop_fcurve(ob, path):
    ad = ob.animation_data
    if ad is None or ad.action is None:
        return
    try:
        from bpy_extras import anim_utils
        bag = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
    except Exception:
        bag = None
    fcs = bag.fcurves if bag is not None else getattr(ad.action, "fcurves", None)
    if fcs is None:
        return
    for fc in [f for f in fcs if f.data_path == path]:
        fcs.remove(fc)


def _constant(ob, path):
    from . import moclone_dyn
    for fc in moclone_dyn._fcurves(ob):
        if fc.data_path == path:
            for k in fc.keyframe_points:
                k.interpolation = "CONSTANT"


def _sync_rigid(ob, b, scene):
    _drop_mod(ob, SOFT_MOD)
    rb = _rb_add(ob, scene)
    off = not b.enabled or b.dynamic == "GHOST" or b.shape == "OFF"
    moving = b.enabled and b.dynamic == "ON" and b.shape != "STATIC_MESH"
    rb.type = "ACTIVE" if moving else "PASSIVE"
    rb.kinematic = not moving                               # one that does not move follows its own animation
    shape = BLENDER_SHAPE[b.shape]
    if b.shape == "AUTO" and not moving:
        shape = "MESH"
    if b.inherit == "COMPOUND" and _kids(ob):
        shape = "COMPOUND"
    rb.collision_shape = shape
    # Final, not Deform: Blenda's primitives are built by nodes (their own mesh is empty), and in Blender 5.2 the
    # Deform source with a Collision modifier on the object reads a freed mesh now and then and crashes
    base_ok = len(ob.data.vertices) > 0
    rb.mesh_source = "FINAL" if (b.use_deformed or b.shape == "MOVING_MESH" or not base_ok) else "BASE"
    rb.use_margin = True
    rb.collision_margin = max((b.margin if b.use_margin else scene.b4d_dyn_margin) + b.size_increment, 0.0)
    mass = mass_of(ob, scene)
    rb.mass = mass
    rb.restitution = min(_noise(ob, scene, b.bounce / 100.0), 1.0)
    rb.friction = _noise(ob, scene, b.friction / 100.0)
    rb.linear_damping = min(b.linear_damping / 100.0, 1.0)
    rb.angular_damping = min(b.angular_damping / 100.0, 1.0)
    rb.use_deactivation = True
    rb.deactivate_linear_velocity = b.sleep_linear
    rb.deactivate_angular_velocity = b.sleep_angular
    rb.collision_collections = [i == (GHOST_LAYER if off else 0) for i in range(20)]
    # the children of a compound body: part of its shape, nothing more
    for k in _kids(ob):
        if b.inherit == "COMPOUND" and b.enabled:
            krb = _rb_add(k, scene)
            krb.type = rb.type
            krb.collision_shape = BLENDER_SHAPE[b.shape] if b.shape not in ("AUTO", "OFF") else "CONVEX_HULL"
            krb.collision_collections = rb.collision_collections[:]
            k["b4d_body_part"] = ob.name
        elif k.get("b4d_body_part") == ob.name:
            _rb_remove(k, scene)
            del k["b4d_body_part"]
    _sync_start(ob, b, scene, rb, mass)
    return rb


def _pin_group(ob, b):
    """The Mass Map turned round (Blender's cloth holds points with weight): a Vertex Weight Edit before the cloth
    writes 1 - weight into a group of its own."""
    name = "Soft Mass Map"
    if not b.mass_map or b.mass_map not in ob.vertex_groups:
        _drop_mod(ob, name)
        return ""
    g = ob.vertex_groups.get(PIN) or ob.vertex_groups.new(name=PIN)
    g.add(range(len(ob.data.vertices)), 0.0, "ADD")
    m = _mod(ob, name, "VERTEX_WEIGHT_MIX")
    m.vertex_group_a = PIN
    m.vertex_group_b = b.mass_map
    m.mix_mode = "SET"
    m.mix_set = "ALL"
    m.normalize = False
    inv = _mod(ob, name + " Invert", "VERTEX_WEIGHT_EDIT")
    inv.vertex_group = PIN
    inv.use_remove = False
    inv.falloff_type = "LINEAR"
    inv.invert_falloff = True
    return PIN


def _drop_pin(ob):
    for n in ("Soft Mass Map", "Soft Mass Map Invert"):
        _drop_mod(ob, n)
    g = ob.vertex_groups.get(PIN)
    if g is not None:
        ob.vertex_groups.remove(g)


def _sync_soft(ob, b, scene):
    _rb_remove(ob, scene)
    _drop_kick(ob)
    pin = _pin_group(ob, b)
    if not pin:
        _drop_pin(ob)
    m = _mod(ob, SOFT_MOD, "CLOTH")
    order = [x.name for x in ob.modifiers]                  # the weight edits go just before the cloth
    for n in ("Soft Mass Map", "Soft Mass Map Invert"):
        if n in order:
            i = [x.name for x in ob.modifiers].index(n)
            j = [x.name for x in ob.modifiers].index(SOFT_MOD)
            if i > j:
                ob.modifiers.move(i, j)
    m.show_viewport = m.show_render = b.enabled
    s, c = m.settings, m.collision_settings
    dg = bpy.context.evaluated_depsgraph_get()
    n = max(len(ob.evaluated_get(dg).data.vertices), 1)
    s.mass = mass_of(ob, scene) / n
    s.quality = 10 if b.accurate else 5
    s.time_scale = scene.b4d_dyn_time_scale / 100.0
    s.tension_stiffness = s.compression_stiffness = b.structural
    s.tension_damping = s.compression_damping = b.structural_damping / 4.0
    s.shear_stiffness = b.shear
    s.shear_damping = b.shear_damping / 4.0
    s.bending_stiffness = b.flexion / 40.0
    s.bending_damping = b.flexion_damping / 40.0
    s.shrink_min = 1.0 - b.rest_length / 100.0
    s.use_internal_springs = b.stiffness > 0.0
    s.internal_tension_stiffness = s.internal_compression_stiffness = b.stiffness
    s.use_pressure = b.pressure != 0.0 or b.volume_conservation > 0.0
    s.uniform_pressure_force = b.pressure
    s.use_pressure_volume = b.volume_conservation > 0.0
    if s.use_pressure_volume:
        s.target_volume = _volume(ob) if s.target_volume <= 0 or not ob.get("b4d_soft_volume") else ob["b4d_soft_volume"]
        ob["b4d_soft_volume"] = s.target_volume
    s.pressure_factor = max(b.volume_conservation, 1.0) if s.use_pressure_volume else 1.0
    s.air_damping = b.drag / 100.0 * scene.b4d_dyn_air
    s.vertex_group_mass = pin
    s.effector_weights.collection = _forces(ob, b, scene)
    c.use_collision = b.shape != "OFF"
    c.use_self_collision = b.self_collisions
    c.distance_min = max((b.margin if b.use_margin else scene.b4d_dyn_margin) + b.size_increment, 0.001)
    c.self_distance_min = c.distance_min
    c.self_friction = b.friction / 100.0 * 5.0
    pc = m.point_cache
    if not pc.is_baked and (pc.frame_start, pc.frame_end) != (scene.frame_start, scene.frame_end):
        pc.frame_start, pc.frame_end = scene.frame_start, scene.frame_end
    return m


def forces_list(ob):
    return [n for n in ob.b4d_body.forces.split("\n") if n and bpy.data.objects.get(n) is not None]


def _forces(ob, b, scene):
    """The collection of force fields that push this Soft Body (None: every one)."""
    names = forces_list(ob)
    cname = f"b4d forces [{ob.name}]"
    if b.use_forces == "EXCLUDE" and not names:
        c = bpy.data.collections.get(cname)
        if c is not None:
            bpy.data.collections.remove(c)
        return None
    c = bpy.data.collections.get(cname) or bpy.data.collections.new(cname)
    want = [bpy.data.objects[n] for n in names] if b.use_forces == "INCLUDE" else \
        [o for o in scene.objects if o.field is not None and o.field.type != "NONE" and o.name not in names
         and not o.get("b4d_kick_body")]
    for o in list(c.objects):
        if o not in want:
            c.objects.unlink(o)
    for o in want:
        if o.name not in c.objects:
            c.objects.link(o)
    return c


PROXY = "Blenda Collider"
PROXY_NODES = "Blenda Collider Shape"


def _proxy_nodes():
    """A node group that shows another object's finished shape where that object is (Object Info, Relative)."""
    ng = bpy.data.node_groups.get(PROXY_NODES)
    if ng is not None:
        return ng
    ng = bpy.data.node_groups.new(PROXY_NODES, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Object", in_out="INPUT", socket_type="NodeSocketObject")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    gi = ng.nodes.new("NodeGroupInput")
    go = ng.nodes.new("NodeGroupOutput")
    info = ng.nodes.new("GeometryNodeObjectInfo")
    info.transform_space = "RELATIVE"
    ng.links.new(gi.outputs["Object"], info.inputs["Object"])
    ng.links.new(info.outputs["Geometry"], go.inputs["Geometry"])
    return ng


def proxy_of(ob):
    return bpy.data.objects.get(f"{PROXY} [{ob.name}]")


def _drop_proxy(ob):
    p = proxy_of(ob)
    if p is not None:
        me = p.data
        bpy.data.objects.remove(p)
        if me is not None and me.users == 0:
            bpy.data.meshes.remove(me)


def _sync_hit(ob, b, scene):
    """Soft Bodies (and Blender's particles) meet a rigid body or Collider Body through a hidden stand-in that copies
    its shape where it is (moving with the simulation) and carries a Collision modifier. (Not the body itself: in Blender 5.2 a Collision modifier on a rigid body object
    now and then makes the rigid body world read a freed mesh and crash.)"""
    soft = b.soft == "POLYS" and b.dynamic == "ON"
    if not b.enabled or b.dynamic == "GHOST" or b.shape == "OFF" or soft:
        _drop_proxy(ob)
        return
    p = proxy_of(ob)
    if p is None:
        p = bpy.data.objects.new(f"{PROXY} [{ob.name}]", bpy.data.meshes.new(f"{PROXY} [{ob.name}]"))
        p["b4d_internal"] = True
        p.hide_select = True
        p.hide_render = True
        p.display_type = "WIRE"
        g = p.modifiers.new("Shape", "NODES")
        g.node_group = _proxy_nodes()
        p.modifiers.new("Collision", "COLLISION")
    if p.name not in scene.collection.objects:
        scene.collection.objects.link(p)
    p.hide_set(True)
    g = p.modifiers["Shape"]
    from .primitives import input_slot, set_input
    owner, attr = input_slot(g, "Object")
    if (getattr(owner, attr, None) if attr == "value" else None) != ob:
        set_input(g, g.node_group.interface.items_tree["Object"].identifier, ob)
    p["b4d_collider_of"] = ob.name
    c = p.collision
    c.use = True
    c.thickness_outer = max((b.margin if b.use_margin else scene.b4d_dyn_margin) + b.size_increment, 0.001)
    c.cloth_friction = min(b.friction / 100.0 * 10.0, 80.0)
    c.damping = max(0.0, min(1.0, 1.0 - b.bounce / 100.0))
    _drop_mod(ob, HIT_MOD)                                 # an older Blenda put the modifier on the body itself


def _sync_view(ob, b, scene):
    """Visualization: the collision shape drawn round each body."""
    show = scene.b4d_dyn_show and scene.b4d_dyn_show_shapes and b.enabled and b.shape != "OFF"
    ob.show_bounds = show
    if show:
        bt = {"BOX": "BOX", "ELLIPSOID": "SPHERE", "CYLINDER": "CYLINDER", "CONE": "CONE"}.get(b.shape, "CAPSULE")
        ob.display_bounds_type = bt if bt != "CAPSULE" else "BOX"


def sync(ob, scene=None):
    """Write the tag's settings into Blender's physics for this object."""
    if not tagged(ob) or ob.type != "MESH":
        return
    scene = scene or bpy.context.scene
    if _busy[0]:
        return
    _busy[0] = True
    try:
        b = ob.b4d_body
        sync_world(scene)
        if b.soft == "POLYS" and b.dynamic == "ON":
            _sync_soft(ob, b, scene)
        else:
            _drop_mod(ob, SOFT_MOD)
            _drop_pin(ob)
            _sync_rigid(ob, b, scene)
        _sync_hit(ob, b, scene)
        _sync_view(ob, b, scene)
        _restart(scene)
    finally:
        _busy[0] = False


def _restart(scene):
    """Settings changed: the simulation works itself out again from the start."""
    w = scene.rigidbody_world
    if w is not None and not w.point_cache.is_baked:
        w.point_cache.frame_start = w.point_cache.frame_start
    for o in scene.objects:
        m = o.modifiers.get(SOFT_MOD) if o.type == "MESH" else None
        if m is not None and m.type == "CLOTH" and not m.point_cache.is_baked:
            m.point_cache.frame_start = m.point_cache.frame_start


# --- tags ------------------------------------------------------------------------------------------------------------
PRESET = {"RIGID": ("ON", "OFF"), "SOFT": ("ON", "POLYS"), "COLLIDER": ("OFF", "OFF"), "GHOST": ("GHOST", "OFF")}


def has(ob, key):
    if ob.get("b4d_type") == "cloner":
        return key in ("RIGID", "COLLIDER") and ob.get("b4d_dyn") == ("ACTIVE" if key == "RIGID" else "PASSIVE")
    return key_of(ob) == key


def add(context, ob, key):
    if ob.get("b4d_type") == "cloner":
        if key not in ("RIGID", "COLLIDER") or has(ob, key):
            return False
        from . import moclone_dyn
        moclone_dyn.tag(context, ob, "ACTIVE" if key == "RIGID" else "PASSIVE")
        return True
    if ob.type != "MESH" or key_of(ob) == key:
        return False
    b = ob.b4d_body
    _busy[0] = True
    try:
        if not b.tagged:                          # adopt a rigid body Blender made: keep its numbers
            rb = ob.rigid_body
            if rb is not None:
                b.bounce, b.friction = rb.restitution * 100.0, rb.friction * 100.0
                b.mass_use, b.mass = "MASS", rb.mass
        b.tagged = True
        b.dynamic, b.soft = PRESET[key]
    finally:
        _busy[0] = False
    if key in ("RIGID", "SOFT"):
        ensure_gravity(context)
    sync(ob, context.scene)
    return True


def remove(context, ob, key):
    if ob.get("b4d_type") == "cloner":
        from . import moclone_dyn
        moclone_dyn.clear(ob)
        return True
    if not has(ob, key):
        return False
    scene = context.scene
    _rb_remove(ob, scene)
    for n in (SOFT_MOD, HIT_MOD):
        _drop_mod(ob, n)
    _drop_proxy(ob)
    _drop_pin(ob)
    _drop_kick(ob)
    for k in _kids(ob):
        if k.get("b4d_body_part") == ob.name:
            _rb_remove(k, scene)
            del k["b4d_body_part"]
    c = bpy.data.collections.get(f"b4d forces [{ob.name}]")
    if c is not None:
        bpy.data.collections.remove(c)
    ob.show_bounds = False
    ob.b4d_body.tagged = False
    return True


# Blender's Cloth / Collision modifiers that are a Soft Body's or a body's own do not show as Cloth tags too
def _cloth_has(ob, key):
    mods = [m for m in ob.modifiers if m.type == key and m.name not in (SOFT_MOD, HIT_MOD)]
    return bool(mods)


def _cloth_add(context, ob, key):
    if ob.type != "MESH" or _cloth_has(ob, key):
        return False
    ob.modifiers.new("Cloth" if key == "CLOTH" else "Collision", key)
    return True


def _cloth_remove(context, ob, key):
    for m in [m for m in ob.modifiers if m.type == key and m.name not in (SOFT_MOD, HIT_MOD)]:
        ob.modifiers.remove(m)
    return True


def _keep_page(context, ob):
    """The tag's page stays up when its Dynamic or Soft Body setting turns it into another of the four."""
    wm = context.window_manager
    s = getattr(wm, "b4d_am_subject", "")
    if s.startswith(f"OTAG:{ob.name}:"):
        k = s.rpartition(":")[2]
        now = key_of(ob)
        if k in KEYS and now and now != k:
            wm.b4d_am_subject = f"OTAG:{ob.name}:{now}"


# --- the tag's page --------------------------------------------------------------------------------------------------
def _row(col, data, prop, text=None, active=True, **kw):
    r = col.row()
    r.active = active
    r.prop(data, prop, text=text if text is not None else data.bl_rna.properties[prop].name, **kw)
    return r


def page(col, ob, key):
    if ob.get("b4d_type") == "cloner":
        from . import moclone_dyn
        moclone_dyn.page(col, ob)
        return
    if not tagged(ob):                            # a rigid body Blender made: show it as ours from now on
        col.operator("blenda4d.dyn_adopt", text="Use the Full Settings", icon="RIGID_BODY").name = ob.name
        return
    b, wm, sc = ob.b4d_body, bpy.context.window_manager, bpy.context.scene
    tabs = col.row(align=True)
    tabs.use_property_split = False                       # tab buttons across the page, as on other tags
    tabs.prop(wm, "b4d_dyn_tab", expand=True)
    col.separator()
    tab = wm.b4d_dyn_tab
    soft = b.soft == "POLYS"
    moving = b.dynamic == "ON"
    if tab == "DYNAMICS":
        col.prop(b, "enabled")
        col.prop(b, "dynamic")
        r = col.row(align=True)
        r.operator("blenda4d.dyn_initial", text="Set Initial State").clear = False
        r.operator("blenda4d.dyn_initial", text="Clear Initial State").clear = True
        col.separator()
        _row(col, b, "trigger", active=moving and not soft)
        _row(col, b, "use_velocity", active=moving and not soft)
        _row(col, b, "velocity", active=moving and not soft and b.use_velocity)
        _row(col, b, "local_velocity", active=moving and not soft and b.use_velocity)
        col.separator()
        _row(col, b, "sleep_linear", active=moving and not soft)
        _row(col, b, "sleep_angular", active=moving and not soft)
    elif tab == "COLLISION":
        _row(col, b, "inherit", active=not soft)
        _row(col, b, "self_collisions", active=soft)
        _row(col, b, "use_deformed", active=not soft)
        col.prop(b, "shape")
        col.prop(b, "size_increment")
        r = col.row(align=True)
        r.prop(b, "use_margin", text="")
        sub = r.row()
        sub.active = b.use_margin
        sub.prop(b, "margin")
        col.prop(b, "bounce", slider=True)
        col.prop(b, "friction", slider=True)
        col.prop(b, "collision_noise", slider=True)
    elif tab == "MASS":
        col.prop(b, "mass_use")
        if b.mass_use == "DENSITY":
            col.prop(b, "density")
        elif b.mass_use == "MASS":
            col.prop(b, "mass")
        col.label(text=f"Mass now: {mass_of(ob, sc):,.2f} kg")
    elif tab == "FORCE":
        _row(col, b, "linear_damping", active=not soft, slider=True)
        _row(col, b, "angular_damping", active=not soft, slider=True)
        col.separator()
        col.label(text="Forces")
        _row(col, b, "use_forces", active=soft)
        box = col.column(align=True)
        box.active = soft
        for n in forces_list(ob):
            r = box.row(align=True)
            r.label(text=n, icon="FORCE_WIND")
            op = r.operator("blenda4d.dyn_force", text="", icon="X", emboss=False)
            op.name, op.field, op.drop = ob.name, n, True
        r = box.row()
        r.operator_menu_enum("blenda4d.dyn_force_add", "field", text="Add Force", icon="ADD")
        if not soft:
            col.label(text="Force fields push every Rigid Body", icon="INFO")
        col.separator()
        col.label(text="Aerodynamics")
        _row(col, b, "drag", active=soft, slider=True)
    elif tab == "SOFT":
        col.prop(b, "soft")
        body = col.column()
        body.active = soft
        body.prop_search(b, "mass_map", ob, "vertex_groups") if ob.vertex_groups else body.prop(b, "mass_map")
        body.prop(b, "accurate")
        body.separator()
        body.label(text="Springs")
        for p, d in (("structural", "structural_damping"), ("shear", "shear_damping"), ("flexion", "flexion_damping")):
            body.prop(b, p)
            body.prop(b, d)
        body.prop(b, "rest_length")
        body.separator()
        body.label(text="Shape Conservation")
        body.prop(b, "stiffness")
        body.separator()
        body.label(text="Pressure")
        body.prop(b, "pressure")
        body.prop(b, "volume_conservation")
    elif tab == "CACHE":
        baked = _baked(ob, sc)
        r = col.row(align=True)
        r.operator("blenda4d.dyn_bake", text="Bake Object", icon="FILE_TICK").what = "OBJECT"
        r.operator("blenda4d.dyn_bake", text="Clear Object Cache", icon="TRASH").what = "CLEAR_OBJECT"
        r = col.row(align=True)
        r.operator("blenda4d.dyn_bake", text="Bake All", icon="FILE_TICK").what = "ALL"
        r.operator("blenda4d.dyn_bake", text="Clear All Caches", icon="TRASH").what = "CLEAR_ALL"
        col.label(text="Baked: plays from the cache" if baked else "Not baked: worked out as it plays",
                  icon="CHECKMARK" if baked else "INFO")


def _baked(ob, scene):
    m = ob.modifiers.get(SOFT_MOD)
    if m is not None and m.type == "CLOTH":
        return m.point_cache.is_baked
    w = scene.rigidbody_world
    return bool(w and w.point_cache.is_baked)


# --- the project's Dynamics settings ---------------------------------------------------------------------------------
def _world_changed(self, context):
    sc = context.scene
    if _busy[0]:
        return
    sync_world(sc)
    for ob in sc.objects:
        if tagged(ob):
            sync(ob, sc)


def page_project(layout, context):
    """The Dynamics part of the Project page (nothing selected)."""
    sc = context.scene
    if not hasattr(sc, "b4d_dyn_enabled"):
        return False
    c = layout.column()
    c.separator()
    c.label(text="Dynamics")
    c.prop(sc, "b4d_dyn_enabled")
    body = c.column()
    body.active = sc.b4d_dyn_enabled
    body.prop(sc, "b4d_dyn_time_scale")
    n = len(gravities(sc))
    body.label(text=f"Gravity: {n} Gravity object{'s' if n != 1 else ''} in the scene" if n else
               "No Gravity object: bodies float (Create > Particles > Gravity)", icon="FORCE_FORCE")
    body.prop(sc, "b4d_dyn_density")
    body.prop(sc, "b4d_dyn_air")
    body.separator()
    body.label(text="Cache")
    r = body.row(align=True)
    r.operator("blenda4d.dyn_bake", text="Bake", icon="FILE_TICK").what = "ALL"
    r.operator("blenda4d.dyn_bake", text="Clear Cache", icon="TRASH").what = "CLEAR_ALL"
    body.separator()
    body.label(text="Expert")
    body.prop(sc, "b4d_dyn_margin")
    body.prop(sc, "b4d_dyn_seed")
    body.prop(sc, "b4d_dyn_steps")
    body.prop(sc, "b4d_dyn_iterations")
    body.separator()
    body.label(text="Visualization")
    body.prop(sc, "b4d_dyn_show")
    r = body.row()
    r.active = sc.b4d_dyn_show
    r.prop(sc, "b4d_dyn_show_shapes")
    return True


# --- operators -------------------------------------------------------------------------------------------------------
class BLENDA4D_OT_dyn_bake(bpy.types.Operator):
    """Save the simulation's frames so it plays (and renders) from them, or throw them away"""
    bl_idname = "blenda4d.dyn_bake"
    bl_label = "Bake Dynamics"
    bl_options = {"REGISTER"}
    what: bpy.props.EnumProperty(items=[("ALL", "Bake All", ""), ("CLEAR_ALL", "Clear All Caches", ""),
                                        ("OBJECT", "Bake Object", ""), ("CLEAR_OBJECT", "Clear Object Cache", "")],
                                 options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        return {"ALL": "Work every body out over the scene's frames and keep them (Bake All Dynamics in Blender)",
                "CLEAR_ALL": "Throw every kept frame away, so the simulation is worked out again as it plays",
                "OBJECT": "Keep this Soft Body's frames (rigid bodies are kept all together)",
                "CLEAR_OBJECT": "Throw this Soft Body's kept frames away"}.get(props.what, "")

    def execute(self, context):
        sc = context.scene
        sync_world(sc)
        ob = context.object
        m = ob.modifiers.get(SOFT_MOD) if ob is not None and self.what in ("OBJECT", "CLEAR_OBJECT") else None
        if self.what in ("OBJECT", "CLEAR_OBJECT") and (m is None or m.type != "CLOTH"):
            self.what = "ALL" if self.what == "OBJECT" else "CLEAR_ALL"
        frame = sc.frame_current
        if self.what == "ALL":
            bpy.ops.ptcache.bake_all(bake=True)
        elif self.what == "CLEAR_ALL":
            bpy.ops.ptcache.free_bake_all()
        else:
            with context.temp_override(point_cache=m.point_cache):
                if self.what == "OBJECT":
                    bpy.ops.ptcache.bake(bake=True)
                else:
                    bpy.ops.ptcache.free_bake()
        sc.frame_set(frame)
        return {"FINISHED"}


class BLENDA4D_OT_dyn_initial(bpy.types.Operator):
    """Set: the selected bodies start where the simulation has them now (a stack that has settled, say).
    Clear: back to where they started before"""
    bl_idname = "blenda4d.dyn_initial"
    bl_label = "Initial State"
    bl_options = {"REGISTER", "UNDO"}
    clear: bpy.props.BoolProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        sc = context.scene
        obs = [o for o in context.selected_objects if tagged(o)]
        for o in obs:
            if self.clear:
                old = o.get("b4d_dyn_initial")
                if old is not None:
                    o.matrix_basis = Matrix([list(old[i * 4:i * 4 + 4]) for i in range(4)])
                    del o["b4d_dyn_initial"]
            elif o.get("b4d_dyn_initial") is None:
                o["b4d_dyn_initial"] = [v for r in o.matrix_basis for v in r]
        if obs and not self.clear:                        # the place the simulation has them now becomes their own
            with context.temp_override(selected_objects=obs, selected_editable_objects=obs, active_object=obs[0],
                                       object=obs[0]):
                bpy.ops.object.visual_transform_apply()
        for o in obs:
            sync(o, sc)
        sc.frame_set(sc.frame_start)
        return {"FINISHED"}


class BLENDA4D_OT_dyn_adopt(bpy.types.Operator):
    """Show this rigid body with the tag's full settings (it keeps its mass, bounce and friction)"""
    bl_idname = "blenda4d.dyn_adopt"
    bl_label = "Use the Full Settings"
    bl_options = {"REGISTER", "UNDO"}
    name: bpy.props.StringProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        ob = bpy.data.objects.get(self.name)
        if ob is None or ob.rigid_body is None:
            return {"CANCELLED"}
        key = key_of(ob)
        rb = ob.rigid_body
        b = ob.b4d_body
        _busy[0] = True
        b.bounce, b.friction, b.mass_use, b.mass = rb.restitution * 100.0, rb.friction * 100.0, "MASS", rb.mass
        b.tagged, b.dynamic, b.soft = True, *PRESET[key]
        _busy[0] = False
        sync(ob, context.scene)
        return {"FINISHED"}


def _field_items(self, context):
    ob = context.object
    have = set(forces_list(ob)) if tagged(ob) else set()
    out = [(o.name, o.name, "") for o in context.scene.objects
           if o.field is not None and o.field.type != "NONE" and not o.get("b4d_internal") and o.name not in have]
    return out or [("", "No force fields in the scene", "")]


class BLENDA4D_OT_dyn_force(bpy.types.Operator):
    """Take this force field out of the list"""
    bl_idname = "blenda4d.dyn_force"
    bl_label = "Force List"
    bl_options = {"REGISTER", "UNDO"}
    name: bpy.props.StringProperty(options={"SKIP_SAVE"})
    field: bpy.props.StringProperty(options={"SKIP_SAVE"})
    drop: bpy.props.BoolProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        ob = bpy.data.objects.get(self.name)
        if not tagged(ob):
            return {"CANCELLED"}
        names = forces_list(ob)
        if self.drop and self.field in names:
            names.remove(self.field)
        elif not self.drop and self.field and self.field not in names:
            names.append(self.field)
        ob.b4d_body.forces = "\n".join(names)
        sync(ob, context.scene)
        return {"FINISHED"}


class BLENDA4D_OT_dyn_force_add(bpy.types.Operator):
    """Put a force field from the scene in the list"""
    bl_idname = "blenda4d.dyn_force_add"
    bl_label = "Add Force"
    bl_options = {"REGISTER", "UNDO"}
    field: bpy.props.EnumProperty(items=_field_items)

    def execute(self, context):
        ob = context.object
        if not self.field or not tagged(ob):
            return {"CANCELLED"}
        return bpy.ops.blenda4d.dyn_force(name=ob.name, field=self.field, drop=False)


# --- registration ----------------------------------------------------------------------------------------------------
NEW_TAGS = {"RIGID": ("Simulation", "Rigid Body", "RIGID_BODY", "Rigid body, active"),
            "SOFT": ("Simulation", "Soft Body", "MOD_SOFT", "Cloth modifier with pressure and inner springs"),
            "COLLIDER": ("Simulation", "Collider Body", "RIGID_BODY_CONSTRAINT", "Rigid body, passive and animated"),
            "GHOST": ("Simulation", "Ghost", "GHOST_ENABLED", "Rigid body that nothing collides with")}
_saved_tags = {}

classes = (B4DBody, BLENDA4D_OT_dyn_bake, BLENDA4D_OT_dyn_initial, BLENDA4D_OT_dyn_adopt, BLENDA4D_OT_dyn_force,
           BLENDA4D_OT_dyn_force_add)

SCENE_PROPS = ("b4d_dyn_enabled", "b4d_dyn_time_scale", "b4d_dyn_density", "b4d_dyn_air",
               "b4d_dyn_margin", "b4d_dyn_seed", "b4d_dyn_steps", "b4d_dyn_iterations", "b4d_dyn_show",
               "b4d_dyn_show_shapes")


@bpy.app.handlers.persistent
def _on_update(scene, depsgraph=None):
    """A Gravity object added, turned, changed or deleted: the bodies' gravity follows."""
    if _busy[0] or scene.rigidbody_world is None and not any(tagged(o) for o in scene.objects):
        return
    g = gravity_vector(scene)
    if (Vector(scene.gravity) - g).length > 1e-6 or not scene.use_gravity:
        _busy[0] = True
        try:
            sync_gravity(scene)
            _restart(scene)
        finally:
            _busy[0] = False


@bpy.app.handlers.persistent
def _on_load(*_args):
    for sc in bpy.data.scenes:
        for ob in sc.objects:
            if tagged(ob):
                _sync_view(ob, ob.b4d_body, sc)


def register():
    from . import om_menu, tag_pages
    for c in classes:
        bpy.utils.register_class(c)
    P, Sc = bpy.props, bpy.types.Scene
    bpy.types.Object.b4d_body = P.PointerProperty(type=B4DBody)
    w = dict(update=_world_changed)
    Sc.b4d_dyn_enabled = P.BoolProperty(name="Enabled", default=True, **w,
                                        description="Off: nothing moves under the simulation")
    Sc.b4d_dyn_time_scale = P.FloatProperty(name="Time Scale", default=100.0, min=0.0, soft_max=200.0,
                                            subtype="PERCENTAGE", **w,
                                            description="Below 100% the simulation runs in slow motion")
    Sc.b4d_dyn_density = P.FloatProperty(name="Density", default=1.0, min=0.0, soft_max=20.0, **w,
                                         description="Mass per litre of every body that uses World Density")
    Sc.b4d_dyn_air = P.FloatProperty(name="Air Density", default=1.0, min=0.0, soft_max=10.0, **w,
                                     description="How thick the air is: Soft Bodies with Drag are held back by it")
    Sc.b4d_dyn_margin = P.FloatProperty(name="Collision Margin", default=0.01, min=0.0, soft_max=0.1, unit="LENGTH",
                                        step=0.1, **w, description="The skin round every body's collision shape that "
                                                                   "keeps the simulation steady")
    Sc.b4d_dyn_seed = P.IntProperty(name="Random Seed", default=0, min=0, **w,
                                    description="Another number gives every body's Collision Noise another value")
    Sc.b4d_dyn_steps = P.IntProperty(name="Steps per Frame", default=10, min=1, max=1000, soft_max=100, **w,
                                     description="Steps worked out within each frame: more for fast, small or many "
                                                 "bodies (Substeps in Blender)")
    Sc.b4d_dyn_iterations = P.IntProperty(name="Maximum Solver Iterations per Step", default=10, min=1, max=1000,
                                          soft_max=100, **w, description="More: stacks and contacts hold more firmly, "
                                                                         "slower (Solver Iterations in Blender)")
    Sc.b4d_dyn_show = P.BoolProperty(name="Enable", default=False, **w, description="Draw the simulation's helpers")
    Sc.b4d_dyn_show_shapes = P.BoolProperty(name="Collision Shapes", default=True, **w,
                                            description="Draw each body's collision shape round it (Bounds in Blender)")
    bpy.types.WindowManager.b4d_dyn_tab = P.EnumProperty(items=TABS, default="DYNAMICS", options={"SKIP_SAVE"},
                                                         name="Page", description="The page of the tag's settings that is shown")
    _saved_tags.clear()
    _saved_tags.update(om_menu.TAGS)
    tags = {}
    for k, t in _saved_tags.items():              # Soft Body after Rigid Body, Ghost after Collider Body
        if k in NEW_TAGS:
            continue
        if k == "CLOTH":
            for n in KEYS:
                tags[n] = NEW_TAGS[n]
        tags[k] = t
    om_menu.TAGS.clear()
    om_menu.TAGS.update(tags)
    for k in KEYS:
        om_menu.HOOKS[k] = (has, add, remove)
        tag_pages.EXTRA_PAGES[k] = (lambda k: lambda col, ob: page(col, ob, k))(k)
    for k in ("CLOTH", "COLLISION"):
        om_menu.HOOKS[k] = (_cloth_has, _cloth_add, _cloth_remove)
    if _on_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load)
    if _on_update not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_update)
    from . import dynamics_presets
    dynamics_presets.register()


def unregister():
    from . import dynamics_presets, om_menu, tag_pages
    dynamics_presets.unregister()
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    if _on_update in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_update)
    for k in KEYS + ("CLOTH", "COLLISION"):
        om_menu.HOOKS.pop(k, None)
        tag_pages.EXTRA_PAGES.pop(k, None)
    if _saved_tags:
        om_menu.TAGS.clear()
        om_menu.TAGS.update(_saved_tags)
    for n in SCENE_PROPS:
        if hasattr(bpy.types.Scene, n):
            delattr(bpy.types.Scene, n)
    if hasattr(bpy.types.WindowManager, "b4d_dyn_tab"):
        del bpy.types.WindowManager.b4d_dyn_tab
    if hasattr(bpy.types.Object, "b4d_body"):
        del bpy.types.Object.b4d_body
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
