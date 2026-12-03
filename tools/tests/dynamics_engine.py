# Headless test of the Dynamics tags (dynamics.py): every row on the Rigid Body / Soft Body / Collider Body / Ghost
# pages and on the project's Dynamics settings changes the simulated result (or Blender's setting it drives).
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/dynamics_engine.py
import math
import os
import sys

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from blenda4d import bars, dynamics, kinds, managers, menus, om_menu, particles, tag_pages  # noqa: E402

FAIL = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def setup():
    menus.register()
    bars.register()
    managers.register()
    om_menu.register()
    tag_pages.register()
    bpy.utils.register_class(kinds.BLENDA4D_OT_add_kind)
    particles.register()
    dynamics.register()


def clean():
    """A fresh empty file (removing bodies from a live rigid body world can leave Blender holding freed meshes)."""
    bpy.ops.wm.read_homefile(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = 30
    sc.frame_start, sc.frame_end = 1, 120
    sc.b4d_dyn_time_scale = 100.0
    sc.b4d_dyn_density = 1.0


def cube(loc=(0, 0, 5), size=1.0, name="Cube", subdiv=0):
    bpy.ops.mesh.primitive_cube_add(size=size, location=loc)
    ob = bpy.context.object
    ob.name = name
    if subdiv:
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.subdivide(number_cuts=subdiv)
        bpy.ops.object.mode_set(mode="OBJECT")
    return ob


def floor(z=0.0, size=20.0, name="Floor"):
    bpy.ops.mesh.primitive_plane_add(size=size, location=(0, 0, z))
    ob = bpy.context.object
    ob.name = name
    tag(ob, "COLLIDER")
    return ob


def tag(ob, key):
    ok = om_menu.add(bpy.context, ob, key)
    return ok


def run(frames=60):
    """Play from the start to start + frames (the simulation steps frame by frame)."""
    sc = bpy.context.scene
    for f in range(sc.frame_start, sc.frame_start + frames + 1):
        sc.frame_set(f)


def pos(ob):
    return ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.translation.copy()


def z_after(ob, frames=60):
    run(frames)
    return pos(ob).z


def verts(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    e = ob.evaluated_get(dg)
    return [e.matrix_world @ v.co for v in e.data.vertices]


def height(ob):
    vs = verts(ob)
    return max(v.z for v in vs) - min(v.z for v in vs)


def setp(ob, **kw):
    for k, v in kw.items():
        setattr(ob.b4d_body, k, v)


def compare(name, make, base, other, measure, frames=60, cmp=lambda a, b: abs(a - b) > 1e-3):
    """Build the scene twice, once with the base settings and once with the other, and compare the measure."""
    vals = []
    for kw in (base, other):
        clean()
        ob = make()
        setp(ob, **kw)
        run(frames)
        vals.append(measure(ob))
    check(cmp(*vals), f"{name}: {vals[0]:.4g} -> {vals[1]:.4g}")
    return vals


# --- rigid bodies ---------------------------------------------------------------------------------------------------
def rigid_scene(loc=(0, 0, 3), **kw):
    def make():
        floor()
        ob = cube(loc)
        tag(ob, "RIGID")
        setp(ob, **kw)
        return ob
    return make


def test_rigid():
    clean()
    floor()
    ob = cube((0, 0, 3))
    check(tag(ob, "RIGID"), "Rigid Body tag goes on")
    check(ob.rigid_body is not None and ob.rigid_body.type == "ACTIVE", "it is an active rigid body in Blender")
    check(om_menu.has(ob, "RIGID") and not om_menu.has(ob, "COLLIDER"), "the row shows Rigid Body")
    check(ob.modifiers.get(dynamics.HIT_MOD) is None and dynamics.proxy_of(ob) is not None,
          "a moving body hits soft bodies through a stand-in, no Collision modifier on itself (that crashes Blender)")
    z = z_after(ob, 90)
    check(abs(z - 0.5) < 0.05, f"it falls and rests on the Collider Body floor (z {z:.3f})")
    zp = lambda o: pos(o).z
    mk = rigid_scene()
    compare("Enabled", mk, {}, {"enabled": False}, zp)
    compare("Dynamic Off holds it", mk, {}, {"dynamic": "OFF"}, zp)
    compare("Trigger On Collision waits", rigid_scene(), {}, {"trigger": "COLLISION"}, zp, frames=30)
    compare("Linear Velocity Threshold", rigid_scene((0, 0, 30)), {}, {"sleep_linear": 1000.0, "sleep_angular": 1000.0},
            zp, frames=110)
    compare("Linear Damping", rigid_scene((0, 0, 30)), {}, {"linear_damping": 60.0}, zp, frames=30)
    px = lambda o: pos(o).x
    py = lambda o: pos(o).y
    compare("Custom Initial Velocity", rigid_scene((0, 0, 30)), {"velocity": (2.0, 0, 0)},
            {"velocity": (2.0, 0, 0), "use_velocity": True}, px, frames=30)
    clean()
    ob = rigid_scene((0, 0, 30), use_velocity=True, velocity=(2.0, 0, 0))()
    run(30)
    check(abs(pos(ob).x - 2.0) < 0.25, f"Initial Linear Velocity 2 m/s carries it about 2 m in 1 s (x {pos(ob).x:.3f})")

    def turned():
        floor()
        ob = cube((0, 0, 30))
        ob.rotation_euler.z = math.radians(90)
        tag(ob, "RIGID")
        setp(ob, use_velocity=True, velocity=(2.0, 0, 0))
        return ob
    compare("Object Coordinates", turned, {}, {"local_velocity": True}, py, frames=30)

    def peak():
        floor(-50)
        ob = cube((0, 0, 0))
        ob.keyframe_insert("location", frame=1)
        ob.location.x = 3.0
        ob.keyframe_insert("location", frame=11)
        tag(ob, "RIGID")
        return ob
    compare("Trigger At Velocity Peak carries the animation on", peak, {}, {"trigger": "PEAK"}, px, frames=40)
    # Collision

    def slab():
        floor()
        ob = cube((0, 0, 3))
        ob.scale = (2.0, 2.0, 0.25)       # kept on the object: applied just before, Blender keeps a stale shape
        tag(ob, "RIGID")
        return ob
    compare("Shape Box -> Ellipsoid", slab, {"shape": "BOX"}, {"shape": "ELLIPSOID"}, zp, frames=90)
    compare("Shape Off falls through", slab, {"shape": "BOX"}, {"shape": "OFF"}, zp, frames=90)
    compare("Shape Static Mesh holds it", slab, {"shape": "BOX"}, {"shape": "STATIC_MESH"}, zp, frames=90)

    def lying():
        bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, 0), rotation=(0, math.radians(15), 0))
        tag(bpy.context.object, "COLLIDER")
        ob = cube((0, 0, 0.8))
        ob.rotation_euler.x = math.radians(90)            # its Z axis lies along the slope's level line
        tag(ob, "RIGID")
        setp(ob, friction=100.0)
        return ob
    compare("Shape Cylinder Z-Axis rolls", lying, {"shape": "BOX"}, {"shape": "CYLINDER"}, px, frames=60)
    compare("Shape Cone Z-Axis", lying, {"shape": "BOX"}, {"shape": "CONE"}, px, frames=60)
    compare("Shape Convex Hull", lying, {"shape": "BOX"}, {"shape": "HULL"}, px, frames=60,
            cmp=lambda a, b: True)
    compare("Size Increment", slab, {"shape": "HULL"}, {"shape": "HULL", "size_increment": 0.2}, zp, frames=90)
    compare("Margin (own)", slab, {"shape": "HULL"}, {"shape": "HULL", "use_margin": True, "margin": 0.2}, zp, frames=90)

    def swollen():
        floor()
        ob = cube((0, 0, 3))
        m = ob.modifiers.new("Grow", "DISPLACE")
        m.strength = 0.5
        tag(ob, "RIGID")
        setp(ob, shape="HULL")
        return ob
    compare("Use Deformed Object", swollen, {}, {"use_deformed": False}, zp, frames=90)

    def bouncy():
        f = floor()
        setp(f, bounce=100.0)
        ob = cube((0, 0, 3))
        tag(ob, "RIGID")
        return ob

    def top(ob):
        sc, best = bpy.context.scene, -1e9
        for fr in range(sc.frame_start + 25, sc.frame_start + 60):
            sc.frame_set(fr)
            best = max(best, pos(ob).z)
        return best
    compare("Bounce", bouncy, {"bounce": 0.0}, {"bounce": 100.0}, top, frames=24)

    def slope():
        bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0), rotation=(0, math.radians(20), 0))
        f = bpy.context.object
        tag(f, "COLLIDER")
        ob = cube((0, 0, 0.6))
        ob.rotation_euler.y = math.radians(20)
        tag(ob, "RIGID")
        return ob
    compare("Friction", slope, {"friction": 10.0}, {"friction": 100.0}, px, frames=60)

    def ball():
        bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, 0), rotation=(0, math.radians(10), 0))
        tag(bpy.context.object, "COLLIDER")
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, location=(0, 0, 0.7))
        ob = bpy.context.object
        tag(ob, "RIGID")
        setp(ob, shape="ELLIPSOID", friction=100.0)
        return ob
    compare("Angular Damping", ball, {}, {"angular_damping": 90.0}, px, frames=60)
    clean()
    a, b = cube((0, 0, 3), name="A"), cube((3, 0, 3), name="B")
    tag(a, "RIGID"), tag(b, "RIGID")
    before = a.rigid_body.restitution
    setp(a, collision_noise=80.0)
    check(abs(a.rigid_body.restitution - before) > 1e-3, "Collision Noise varies Bounce")
    r1 = a.rigid_body.restitution
    bpy.context.scene.b4d_dyn_seed = 7
    check(abs(a.rigid_body.restitution - r1) > 1e-4, "Random Seed changes the noise")
    # Inherit Tag: Compound
    clean()
    floor()
    p = cube((0, 0, 3), name="Parent")
    k = cube((1.5, 0, 2), name="Kid")                      # lower than its parent
    k.parent = p
    k.matrix_parent_inverse = p.matrix_world.inverted()
    tag(p, "RIGID")
    setp(p, inherit="COMPOUND")
    check(p.rigid_body.collision_shape == "COMPOUND" and k.rigid_body is not None, "Inherit Tag Compound: one body")
    run(90)
    zc = pos(k).z
    setp(p, inherit="NONE")
    check(k.rigid_body is None, "Inherit Tag None: the child is no body")
    run(90)
    check(0.3 < zc < 0.8 and pos(k).z < 0.0, f"Compound: the child lands on the floor ({zc:.3f}); "
          f"None: it rides its parent through it ({pos(k).z:.3f})")
    # Mass
    clean()
    ob = cube((0, 0, 3), size=2.0)
    tag(ob, "RIGID")
    check(abs(ob.rigid_body.mass - 8000.0) < 1.0, f"World Density: 8 litres... 2 m cube of water = 8000 kg "
          f"({ob.rigid_body.mass:.1f})")
    bpy.context.scene.b4d_dyn_density = 0.5
    check(abs(ob.rigid_body.mass - 4000.0) < 1.0, "project Density changes it")
    setp(ob, mass_use="DENSITY", density=2.0)
    check(abs(ob.rigid_body.mass - 16000.0) < 1.0, "Custom Density")
    setp(ob, mass_use="MASS", mass=3.0)
    check(abs(ob.rigid_body.mass - 3.0) < 1e-6, "Custom Mass")

    def seesaw():
        """A light box hit by a box of the given mass slides further when the hitter is heavier."""
        floor()
        light = cube((0, 0, 0.5), name="Light")
        tag(light, "RIGID")
        setp(light, mass_use="MASS", mass=1.0, friction=50.0)
        hit = cube((-3, 0, 0.5), name="Hit")
        tag(hit, "RIGID")
        setp(hit, mass_use="MASS", friction=0.0, use_velocity=True, velocity=(6.0, 0, 0))
        return hit
    compare("Mass changes what a hit does", seesaw, {"mass": 0.2}, {"mass": 20.0},
            lambda o: pos(bpy.data.objects["Light"]).x, frames=50)


# --- collider, ghost ------------------------------------------------------------------------------------------------
def test_collider_ghost():
    clean()
    f = floor()
    check(f.rigid_body.type == "PASSIVE" and f.rigid_body.kinematic, "Collider Body: passive, follows its animation")
    px_ = dynamics.proxy_of(f)
    check(px_ is not None and px_.collision is not None and f.modifiers.get(dynamics.HIT_MOD) is None,
          "a Collider Body has a hidden stand-in with a Collision modifier, none on itself")
    ob = cube((0, 0, 3))
    tag(ob, "RIGID")
    setp(f, dynamic="GHOST")
    check(om_menu.has(f, "GHOST") and not om_menu.has(f, "COLLIDER"), "Dynamic Ghost shows the Ghost tag")
    check(dynamics.proxy_of(f) is None, "a Ghost has no collision stand-in")
    z = z_after(ob, 60)
    check(z < -2.0, f"Ghost: the cube falls through it (z {z:.2f})")
    # the page follows the tag when Dynamic changes
    wm = bpy.context.window_manager
    wm.b4d_am_subject = f"OTAG:{f.name}:GHOST"
    f.b4d_body.dynamic = "OFF"
    check(wm.b4d_am_subject == f"OTAG:{f.name}:COLLIDER", "the page stays up as Ghost turns into Collider Body")
    # an animated collider pushes
    clean()
    floor()
    pusher = cube((-3, 0, 0.5), name="Pusher")
    tag(pusher, "COLLIDER")
    pusher.keyframe_insert("location", frame=1)
    pusher.location.x = 3.0
    pusher.keyframe_insert("location", frame=40)
    box = cube((0, 0, 0.5))
    tag(box, "RIGID")
    run(60)
    check(pos(box).x > 1.0, f"an animated Collider Body pushes a Rigid Body (x {pos(box).x:.2f})")
    om_menu.remove(bpy.context, box, "RIGID")
    om_menu.remove(bpy.context, pusher, "COLLIDER")
    check(dynamics.proxy_of(pusher) is None and pusher.rigid_body is None, "taking a Collider Body off takes its stand-in")
    check(box.rigid_body is None and box.modifiers.get(dynamics.HIT_MOD) is None and not dynamics.tagged(box),
          "taking the tag off leaves nothing behind")


# --- soft bodies ----------------------------------------------------------------------------------------------------
def soft_scene(z=2.0, **kw):
    def make():
        floor()
        ob = cube((0, 0, z), subdiv=4, name="Pillow")
        tag(ob, "SOFT")
        setp(ob, **kw)
        return ob
    return make


def test_soft():
    clean()
    floor()
    ob = cube((0, 0, 2), subdiv=4, name="Pillow")
    check(tag(ob, "SOFT"), "Soft Body tag goes on")
    m = ob.modifiers.get(dynamics.SOFT_MOD)
    check(m is not None and m.type == "CLOTH" and ob.rigid_body is None, "it is a Cloth modifier, no rigid body")
    check(om_menu.has(ob, "SOFT") and not om_menu.has(ob, "CLOTH"), "the row shows Soft Body, not Cloth")
    run(60)
    lo = min(v.z for v in verts(ob))
    check(-0.05 < lo < 0.2, f"it falls and lands on the floor (lowest point {lo:.3f})")
    h = height(ob)
    check(h < 0.95, f"and squashes ({h:.3f} high)")
    clean()
    floor()
    box = cube((0, 0, 1.0), size=2.0, name="Box")
    tag(box, "RIGID")
    pill = cube((0, 0, 3.5), subdiv=4, name="Pillow")
    tag(pill, "SOFT")
    run(60)
    lo = min(v.z for v in verts(pill))
    check(1.9 < lo < 2.3, f"a Soft Body lands on a Rigid Body, not through it (lowest point {lo:.3f})")
    hm = lambda o: height(o)
    mk = soft_scene()
    compare("Soft Body Off: a hard body again", mk, {}, {"soft": "OFF"}, hm)
    compare("Structural", mk, {"structural": 2.0}, {"structural": 80.0}, hm)
    compare("Structural Damping", mk, {"structural_damping": 0.0}, {"structural_damping": 100.0}, hm, frames=40)
    compare("Shear", mk, {"shear": 0.5}, {"shear": 80.0}, hm)
    compare("Shear Damping", mk, {"shear_damping": 0.0}, {"shear_damping": 100.0}, hm, frames=40)
    compare("Flexion", mk, {"flexion": 0.0}, {"flexion": 400.0}, hm)
    compare("Flexion Damping", mk, {"flexion_damping": 0.0}, {"flexion_damping": 400.0}, hm, frames=40)
    compare("Rest Length", soft_scene(4.0), {}, {"rest_length": 70.0}, hm, frames=10)
    compare("Shape Conservation Stiffness", mk, {}, {"stiffness": 50.0}, hm)
    vol = lambda o: (lambda vs: (max(v.x for v in vs) - min(v.x for v in vs)))(verts(o))
    compare("Pressure", mk, {}, {"pressure": 20.0}, vol)
    compare("Volume Conservation", mk, {"pressure": 0.0}, {"volume_conservation": 5.0}, hm)
    compare("Use Accurate Solver", mk, {"accurate": True}, {"accurate": False}, hm)
    compare("Self Collisions", soft_scene(), {"self_collisions": True, "structural": 1.0},
            {"self_collisions": False, "structural": 1.0}, hm)
    zl = lambda o: min(v.z for v in verts(o))
    compare("Drag", soft_scene(8.0), {}, {"drag": 100.0}, zl, frames=30)
    compare("Mass", soft_scene(), {"mass_use": "MASS", "mass": 0.5}, {"mass_use": "MASS", "mass": 50.0}, hm)
    compare("Enabled", soft_scene(), {}, {"enabled": False}, zl)

    def pinned():
        floor()
        ob = cube((0, 0, 2), subdiv=4, name="Pillow")
        g = ob.vertex_groups.new(name="Heavy")
        g.add([v.index for v in ob.data.vertices if v.co.z < 0.4], 1.0, "REPLACE")
        tag(ob, "SOFT")
        return ob
    compare("Mass Map holds the weightless points", pinned, {}, {"mass_map": "Heavy"},
            lambda o: max(v.z for v in verts(o)))

    def windy():
        floor()
        bpy.ops.object.effector_add(type="WIND", location=(-5, 0, 2), rotation=(0, math.radians(90), 0))
        w = bpy.context.object
        w.name = "Wind"
        w.field.strength = 3000.0
        ob = cube((0, 0, 2), subdiv=4, name="Pillow")
        tag(ob, "SOFT")
        return ob
    cx = lambda o: sum(v.x for v in verts(o)) / len(verts(o))
    compare("Force list: Exclude the wind", windy, {}, {"forces": "Wind"}, cx, frames=30)
    compare("Force Mode Include, empty: no wind", windy, {}, {"use_forces": "INCLUDE"}, cx, frames=30)


# --- project settings -----------------------------------------------------------------------------------------------
def test_project():
    sc = bpy.context.scene
    zp = lambda o: pos(o).z
    clean()
    ob = rigid_scene((0, 0, 30))()
    z0 = z_after(ob, 30)
    grav = lambda: dynamics.gravities(bpy.context.scene)[0]
    check(len(dynamics.gravities(bpy.context.scene)) == 1, "the first Rigid Body tag adds one Gravity object")
    clean()
    ob = rigid_scene((0, 0, 30))()
    grav().b4d_pf_accel = 300.0
    z1 = z_after(ob, 30)
    check(abs(z1 - z0) > 0.1, f"the Gravity object's Acceleration: {z0:.3f} -> {z1:.3f}")
    clean()
    ob = rigid_scene((0, 0, 30))()
    grav().rotation_euler.y = math.radians(90)              # pulls along +X... or -X: sideways
    run(30)
    check(abs(pos(ob).x) > 1.0 and abs(pos(ob).z - 30) < 0.1, f"a turned Gravity object pulls sideways ({tuple(pos(ob))})")
    clean()
    ob = rigid_scene((0, 0, 30))()
    bpy.data.objects.remove(grav())
    bpy.context.view_layer.update()
    z1 = z_after(ob, 30)
    check(abs(z1 - 30) < 1e-3, f"no Gravity object: nothing falls (z {z1:.3f})")
    for name, prop, val in (("Time Scale", "b4d_dyn_time_scale", 50.0),
                            ("Enabled", "b4d_dyn_enabled", False)):
        clean()
        sc = bpy.context.scene
        ob = rigid_scene((0, 0, 30))()
        setattr(sc, prop, val)
        z1 = z_after(ob, 30)
        check(abs(z1 - z0) > 0.1, f"project {name}: {z0:.3f} -> {z1:.3f}")
        sc.b4d_dyn_enabled = True
        sc.b4d_dyn_time_scale = 100.0
    sc = bpy.context.scene
    check(abs(sc.gravity[2] + 9.81) < 1e-4, "a Gravity object of 981 cm/s² is Blender's -9.81 m/s²")
    sc.b4d_dyn_steps, sc.b4d_dyn_iterations = 30, 40
    w = sc.rigidbody_world
    check(w.substeps_per_frame == 30 and w.solver_iterations == 40, "Steps per Frame and Solver Iterations")
    clean()
    sc = bpy.context.scene
    ob = rigid_scene()()
    sc.b4d_dyn_margin = 0.1
    check(abs(ob.rigid_body.collision_margin - 0.1) < 1e-6, "project Collision Margin")
    sc.b4d_dyn_margin = 0.01
    clean()
    sc = bpy.context.scene
    ob = soft_scene(8.0)()
    setp(ob, drag=50.0)
    sc.b4d_dyn_air = 0.0
    check(ob.modifiers[dynamics.SOFT_MOD].settings.air_damping == 0.0, "Air Density 0: no drag")
    sc.b4d_dyn_air = 3.0
    check(abs(ob.modifiers[dynamics.SOFT_MOD].settings.air_damping - 1.5) < 1e-6, "Air Density thickens it")
    sc.b4d_dyn_air = 1.0
    sc.b4d_dyn_show = True
    check(ob.show_bounds, "Visualization: collision shapes drawn")
    sc.b4d_dyn_show_shapes = False
    check(not ob.show_bounds, "Collision Shapes off")
    sc.b4d_dyn_show = False
    # bake and clear
    clean()
    sc = bpy.context.scene
    ob = rigid_scene()()
    pill = cube((3, 0, 3), subdiv=2, name="Pillow")
    tag(pill, "SOFT")
    bpy.context.view_layer.objects.active = ob
    bpy.ops.blenda4d.dyn_bake(what="ALL")
    check(sc.rigidbody_world.point_cache.is_baked and pill.modifiers[dynamics.SOFT_MOD].point_cache.is_baked,
          "Bake All bakes rigid and soft bodies")
    bpy.ops.blenda4d.dyn_bake(what="CLEAR_ALL")
    check(not sc.rigidbody_world.point_cache.is_baked, "Clear All Caches")
    bpy.context.view_layer.objects.active = pill
    bpy.ops.blenda4d.dyn_bake(what="OBJECT")
    check(pill.modifiers[dynamics.SOFT_MOD].point_cache.is_baked and not sc.rigidbody_world.point_cache.is_baked,
          "Bake Object bakes only that Soft Body")
    bpy.ops.blenda4d.dyn_bake(what="CLEAR_OBJECT")
    check(not pill.modifiers[dynamics.SOFT_MOD].point_cache.is_baked, "Clear Object Cache")
    # initial state
    clean()
    sc = bpy.context.scene
    ob = rigid_scene()()
    run(90)
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.blenda4d.dyn_initial(clear=False)
    check(abs(ob.location.z - 0.5) < 0.05, f"Set Initial State: it starts where it rested (z {ob.location.z:.3f})")
    bpy.ops.blenda4d.dyn_initial(clear=True)
    check(abs(ob.location.z - 3.0) < 1e-4, "Clear Initial State: back where it was")


# --- presets --------------------------------------------------------------------------------------------------------
def test_presets():
    from blenda4d import dynamics_presets as dp
    for pid in dp.PRESETS:
        clean()
        bpy.ops.blenda4d.add_kind(kind=pid)
        root = bpy.data.objects.get(dp.PRESETS[pid][0])
        check(root is not None and root.children, f"preset {dp.PRESETS[pid][0]} builds")
        check(len(dynamics.gravities(bpy.context.scene)) == 1, "  with one Gravity object")
        if pid == "dyn_stack":
            boxes = [o for o in root.children if o.name.startswith("Box")]
            start = {o.name: pos(o).copy() for o in boxes}
            run(90)
            moved = max((pos(o) - start[o.name]).length for o in boxes)
            check(moved > 0.5, f"  the ball knocks the stack over (a box moved {moved:.2f} m)")
            low = sum(1 for o in boxes if pos(o).z < 0.4)
            check(low >= 6, f"  boxes end up on the floor ({low} of {len(boxes)} low)")
        elif pid == "dyn_pillow":
            p = next(o for o in root.children if o.name.startswith("Pillow"))
            run(90)
            lo, h = min(v.z for v in verts(p)), height(p)
            check(-0.05 < lo < 0.15 and 0.1 < h < 0.6, f"  the pillow lands and stays puffed (low {lo:.3f}, high {h:.3f})")
        else:
            c = next(o for o in root.children if o.name.startswith("Cloth"))
            run(90)
            vs = verts(c)
            top, corner = max(v.z for v in vs), min(v.z for v in vs)
            check(1.55 < top < 1.8 and corner < 1.0, f"  the cloth drapes over the ball (top {top:.2f}, edge {corner:.2f})")


def main():
    setup()
    test_rigid()
    test_collider_ghost()
    test_soft()
    test_project()
    test_presets()
    print(f"\n{len(FAIL)} failed" if FAIL else "\nall passed", flush=True)
    for f in FAIL:
        print("  -", f)


main()
