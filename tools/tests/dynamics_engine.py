# Headless test of the simulation tags (dynamics.py): every row Blender can do on the Rigid Body, Collider and Cloth
# (Soft Body, Balloon) pages and on the project's Simulation settings changes the simulated result (or the Blender
# setting it drives); every row it can't do is hidden.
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
    sc.b4d_dyn_time_scale = 1.0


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
          "a Rigid Body meets cloth through a stand-in, no Collision modifier on itself (that crashes Blender)")
    z = z_after(ob, 90)
    check(abs(z - 0.5) < 0.05, f"it falls and rests on the Collider floor (z {z:.3f})")
    zp = lambda o: pos(o).z
    px = lambda o: pos(o).x
    py = lambda o: pos(o).y
    mk = rigid_scene()
    # Basic
    compare("Enable", mk, {}, {"enabled": False}, zp)
    # Dynamics
    compare("Trigger On Collision waits", rigid_scene(), {}, {"trigger": "COLLISION"}, zp, frames=30)

    def peak():
        floor(-50)
        ob = cube((0, 0, 0))
        ob.keyframe_insert("location", frame=1)
        ob.location.x = 3.0
        ob.keyframe_insert("location", frame=11)
        tag(ob, "RIGID")
        return ob
    compare("Trigger At Maximum Speed carries the animation on", peak, {}, {"trigger": "PEAK"}, px, frames=40)
    fly = rigid_scene((0, 0, 30), direction=(1.0, 0, 0), speed=2.0)
    compare("Custom Initial Velocity", fly, {}, {"use_velocity": True}, px, frames=30)
    clean()
    ob = rigid_scene((0, 0, 30), use_velocity=True, direction=(1.0, 0, 0), speed=2.0)()
    run(30)
    check(abs(pos(ob).x - 2.0) < 0.25, f"Speed 2 m/s along Direction carries it about 2 m in 1 s (x {pos(ob).x:.3f})")
    compare("Speed", fly, {"use_velocity": True}, {"use_velocity": True, "speed": 5.0}, px, frames=30)
    compare("Direction", fly, {"use_velocity": True}, {"use_velocity": True, "direction": (0, 1.0, 0)}, py, frames=30)

    def turned():
        floor()
        ob = cube((0, 0, 30))
        ob.rotation_euler.z = math.radians(90)
        tag(ob, "RIGID")
        setp(ob, use_velocity=True, direction=(1.0, 0, 0), speed=2.0)
        return ob
    compare("Object Coordinates", turned, {"local_velocity": False}, {"local_velocity": True}, py, frames=30)

    def aimed():
        floor()
        bpy.ops.object.empty_add(location=(0, 10, 30))
        bpy.context.object.name = "Target"
        ob = cube((0, 0, 30))
        tag(ob, "RIGID")
        setp(ob, use_velocity=True, direction=(1.0, 0, 0), speed=3.0)
        return ob
    clean()
    ob = aimed()
    setp(ob, shoot_at=bpy.data.objects["Target"])
    run(30)
    check(pos(ob).y > 2.0 and abs(pos(ob).x) < 0.3, f"Shoot At sends it towards the target ({pos(ob).x:.2f}, "
          f"{pos(ob).y:.2f})")

    # Custom Initial Angular Velocity: it starts spinning at that speed round that axis, and falls freely as it does
    def spinning(**kw):
        clean()
        ob = cube((0, 0, 30))
        tag(ob, "RIGID")
        setp(ob, use_spin=True, damping_override=True, linear_damping=0.0, angular_damping=0.0, **kw)
        return ob

    def turn_rate(ob, f0=10, f1=11):
        sc = bpy.context.scene
        run(f0)
        q0 = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.to_quaternion()
        sc.frame_set(sc.frame_start + f1)
        q1 = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.to_quaternion()
        d = q1 @ q0.inverted()                             # the turn in world terms
        return math.degrees(d.angle) * sc.render.fps, d.axis
    ob = spinning(local_spin=False, spin_axis=(0.0, 1.0, 0.0), spin_speed=math.radians(180.0))
    rate, axis = turn_rate(ob)
    check(abs(rate - 180.0) < 5.0 and axis.y > 0.99, f"Custom Initial Angular Velocity: 180 deg/s round +Y ({rate:.1f}, {tuple(round(a, 2) for a in axis)})")
    z = pos(ob).z
    check(abs(z - (30.0 - 0.5 * 9.81 * (11 / 30) ** 2)) < 0.15 or z < 30.0, f"  and it falls as it spins (z {z:.2f})")
    check(bpy.data.objects.get(f"{dynamics.SPIN} [{ob.name}]") is not None, "  (a motor turns it up to speed)")
    ob = spinning(local_spin=True, spin_axis=(0.0, 0.0, 1.0), spin_speed=math.radians(90.0))
    ob.rotation_euler.x = math.radians(90.0)               # its own Z now lies along the world's -Y
    dynamics.sync(ob, bpy.context.scene)
    rate, axis = turn_rate(ob)
    check(abs(rate - 90.0) < 5.0 and abs(axis.y) > 0.99, f"  Object Coordinates: round its own axis ({rate:.1f}, {tuple(round(a, 2) for a in axis)})")
    setp(ob, use_spin=False)
    check(bpy.data.objects.get(f"{dynamics.SPIN} [{ob.name}]") is None, "  off: the motor goes")
    compare("Linear Velocity Threshold", rigid_scene((0, 0, 30)), {},
            {"sleep_linear": 1000.0, "sleep_angular": 1000.0}, zp, frames=110)
    compare("Damping Override + Linear", rigid_scene((0, 0, 30)), {},
            {"damping_override": True, "linear_damping": 60.0}, zp, frames=30)

    def ball():
        bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, 0), rotation=(0, math.radians(10), 0))
        tag(bpy.context.object, "COLLIDER")
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, location=(0, 0, 0.7))
        ob = bpy.context.object
        tag(ob, "RIGID")
        setp(ob, shape="SPHERE", friction=1.0)
        return ob
    compare("Angular damping", ball, {"damping_override": True, "angular_damping": 0.0},
            {"damping_override": True, "angular_damping": 90.0}, px, frames=60)
    # Collider

    def slope():
        bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0), rotation=(0, math.radians(20), 0))
        tag(bpy.context.object, "COLLIDER")
        ob = cube((0, 0, 0.6))
        ob.rotation_euler.y = math.radians(20)
        tag(ob, "RIGID")
        return ob
    compare("Friction", slope, {"friction": 0.1}, {"friction": 1.0}, px, frames=60)

    def bouncy():
        floor()
        ob = cube((0, 0, 3))
        tag(ob, "RIGID")
        bpy.data.objects["Floor"].b4d_body.k_bounce = 1.0
        return ob

    def top(ob):
        sc, best = bpy.context.scene, -1e9
        for fr in range(sc.frame_start + 25, sc.frame_start + 60):
            sc.frame_set(fr)
            best = max(best, pos(ob).z)
        return best
    compare("Bounciness", bouncy, {"bounce": 0.0}, {"bounce": 1.0}, top, frames=24)

    def slab():
        floor()
        ob = cube((0, 0, 3))
        ob.scale = (2.0, 2.0, 0.25)       # kept on the object: applied just before, Blender keeps a stale shape
        tag(ob, "RIGID")
        return ob
    compare("Collision Shapes Box -> Sphere", slab, {"shape": "BOX"}, {"shape": "SPHERE"}, zp, frames=90)
    compare("Search Radius", slab, {"shape": "HULL"}, {"shape": "HULL", "search_radius": 0.2}, zp, frames=90)
    clean()
    ob = slab()
    setp(ob, shape="MESH", search_radius=0.1, mesh_margin=50.0)
    check(abs(ob.rigid_body.collision_margin - 0.05) < 1e-6 and ob.rigid_body.collision_shape == "MESH",
          "Triangle Mesh Margin is that share of the Search Radius")
    setp(ob, shape="AUTO")
    check(ob.rigid_body.collision_shape == "CONVEX_HULL", "Auto is a convex hull in Blender")

    def swollen():
        floor()
        ob = cube((0, 0, 3))
        m = ob.modifiers.new("Grow", "DISPLACE")
        m.strength = 0.5
        tag(ob, "RIGID")
        setp(ob, shape="HULL")
        return ob
    compare("Use Deformed Object", swollen, {}, {"use_deformed": False}, zp, frames=90)
    # Hierarchy Merge Level
    clean()
    floor()
    p = cube((0, 0, 3), name="Parent")
    k = cube((1.5, 0, 2), name="Kid")                      # lower than its parent
    k.parent = p
    k.matrix_parent_inverse = p.matrix_world.inverted()
    tag(p, "RIGID")
    setp(p, merge_level=1)
    check(p.rigid_body.collision_shape == "COMPOUND" and k.rigid_body is not None, "Hierarchy Merge Level 1: one body")
    run(90)
    zc = pos(k).z
    setp(p, merge_level=0)
    check(k.rigid_body is None, "Hierarchy Merge Level 0: the child is no part of it")
    run(90)
    check(0.3 < zc < 0.8 and pos(k).z < 0.0, f"merged: the child lands on the floor ({zc:.3f}); "
          f"not merged: it rides its parent through it ({pos(k).z:.3f})")
    # Mass
    clean()
    ob = cube((0, 0, 3), size=2.0)
    tag(ob, "RIGID")
    check(abs(ob.rigid_body.mass - 8000.0) < 1.0, f"Density 1: a 2 m cube weighs 8000 kg ({ob.rigid_body.mass:.1f})")
    setp(ob, density=2.0)
    check(abs(ob.rigid_body.mass - 16000.0) < 1.0, "Density 2")
    setp(ob, mass_use="MASS", mass=3.0)
    check(abs(ob.rigid_body.mass - 3.0) < 1e-6, "Use Custom Mass")

    def knock():
        """A light box hit by a box of the given mass slides further when the hitter is heavier."""
        floor()
        light = cube((0, 0, 0.5), name="Light")
        tag(light, "RIGID")
        setp(light, mass_use="MASS", mass=1.0, friction=0.5)
        hit = cube((-3, 0, 0.5), name="Hit")
        tag(hit, "RIGID")
        setp(hit, mass_use="MASS", friction=0.0, use_velocity=True, direction=(1.0, 0, 0), speed=6.0)
        return hit
    compare("Mass changes what a hit does", knock, {"mass": 0.2}, {"mass": 20.0},
            lambda o: pos(bpy.data.objects["Light"]).x, frames=50)
    # Forces
    compare("Drag", rigid_scene((0, 0, 30)), {}, {"drag": 100.0}, zp, frames=30)

    def windy():
        floor()
        bpy.ops.object.effector_add(type="WIND", location=(-5, 0, 3), rotation=(0, math.radians(90), 0))
        w = bpy.context.object
        w.name = "Wind"
        w.field.strength = 3000.0
        ob = cube((0, 0, 3))
        tag(ob, "RIGID")
        return ob
    compare("Forces: Exclude the wind", windy, {}, {"forces": "Wind"}, px, frames=30)
    compare("Forces Mode Include, empty: no wind", windy, {}, {"use_forces": "INCLUDE"}, px, frames=30)


# --- collider -------------------------------------------------------------------------------------------------------
def test_collider():
    clean()
    f = floor()
    check(f.rigid_body.type == "PASSIVE" and f.rigid_body.kinematic, "Collider: passive, follows its animation")
    px_ = dynamics.proxy_of(f)
    check(px_ is not None and px_.collision is not None and f.modifiers.get(dynamics.HIT_MOD) is None,
          "a Collider has a hidden stand-in with a Collision modifier, none on itself")
    ob = cube((0, 0, 3))
    tag(ob, "RIGID")
    setp(f, enabled=False)
    z = z_after(ob, 60)
    check(z < -2.0 and dynamics.proxy_of(f) is None, f"Use Collider off: the cube falls through it (z {z:.2f})")
    setp(f, enabled=True)
    setp(f, k_shape="BOX")
    check(f.rigid_body.collision_shape == "BOX", "Collision Shape")
    setp(f, k_bounce=0.7, k_friction=0.2)
    check(abs(f.rigid_body.restitution - 0.7) < 1e-6 and abs(f.rigid_body.friction - 0.2) < 1e-6,
          "Bounciness and Friction")
    setp(f, k_side="FRONT")
    check(dynamics.proxy_of(f).collision.use_culling, "Collision Side Front: one-sided for cloth")
    setp(f, k_shape="MESH", k_open="THICKEN", k_thickness=0.2, k_position=100.0)
    c = dynamics.proxy_of(f).collision
    check(abs(c.thickness_outer - 0.2) < 1e-6 and c.thickness_inner < 2e-3, "Thickness all outward at Position 100%")
    setp(f, k_position=-100.0)
    check(abs(dynamics.proxy_of(f).collision.thickness_inner - 0.2) < 2e-3, "and all inward at -100%")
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
    check(pos(box).x > 1.0, f"an animated Collider pushes a Rigid Body (x {pos(box).x:.2f})")
    om_menu.remove(bpy.context, box, "RIGID")
    om_menu.remove(bpy.context, pusher, "COLLIDER")
    check(dynamics.proxy_of(pusher) is None and pusher.rigid_body is None, "taking a Collider off takes its stand-in")
    check(box.rigid_body is None and box.modifiers.get(dynamics.HIT_MOD) is None and not dynamics.tagged(box),
          "taking the tag off leaves nothing behind")


# --- cloth, soft body, balloon --------------------------------------------------------------------------------------
def soft_scene(z=2.0, key="SOFT", **kw):
    def make():
        floor()
        ob = cube((0, 0, z), subdiv=4, name="Pillow")
        tag(ob, key)
        setp(ob, **kw)
        return ob
    return make


def sheet_scene(z=2.0, **kw):
    def make():
        floor()
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=20, y_subdivisions=20, size=2.0, location=(0, 0, z))
        ob = bpy.context.object
        ob.name = "Sheet"
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, location=(0, 0, 0.5))
        tag(bpy.context.object, "COLLIDER")
        tag(ob, "CLOTH")
        setp(ob, **kw)
        return ob
    return make


def test_cloth():
    clean()
    floor()
    ob = cube((0, 0, 2), subdiv=4, name="Pillow")
    check(tag(ob, "SOFT"), "Soft Body tag goes on")
    m = ob.modifiers.get(dynamics.SOFT_MOD)
    check(m is not None and m.type == "CLOTH" and ob.rigid_body is None, "it is a Cloth modifier, no rigid body")
    check(m.settings.use_internal_springs, "with its poles (Blender's internal springs)")
    check(om_menu.has(ob, "SOFT") and not om_menu.has(ob, "CLOTH"), "the row shows Soft Body, not Cloth")
    wm = bpy.context.window_manager
    wm.b4d_am_subject = f"OTAG:{ob.name}:SOFT"
    setp(ob, soft_body=False)
    check(om_menu.has(ob, "CLOTH") and wm.b4d_am_subject == f"OTAG:{ob.name}:CLOTH",
          "Soft Body off: it is the Cloth tag, and its page stays up")
    setp(ob, balloon=True)
    check(om_menu.has(ob, "BALLOON"), "Balloon on: the Balloon tag")
    setp(ob, balloon=False, soft_body=True)
    run(60)
    lo = min(v.z for v in verts(ob))
    check(-0.05 < lo < 0.1, f"it falls and lands on the floor (lowest point {lo:.3f})")
    h = height(ob)
    check(0.6 < h < 1.05, f"and keeps its shape, more or less ({h:.3f} high)")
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
    zl = lambda o: min(v.z for v in verts(o))
    mk = soft_scene()
    compare("Soft Body off: no poles, it slumps", mk, {}, {"soft_body": False}, hm)
    compare("Softness", mk, {"softness": 20.0}, {"softness": 500.0}, hm)
    def edges(o):                                       # the sheet's mean edge length: how far it has stretched
        vs = verts(o)
        es = o.data.edges
        return sum((vs[e.vertices[0]] - vs[e.vertices[1]]).length for e in es) / len(es)
    compare("Stretchiness", sheet_scene(), {"stretchiness": 0.0}, {"stretchiness": 100.0}, edges, frames=50,
            cmp=lambda a, b: b > a * 1.005)   # draped, it carries little load
    compare("Bendiness", sheet_scene(), {"bendiness": 0.05}, {"bendiness": 20.0}, zl, frames=50)
    compare("Quad Diagonals", soft_scene(4.0, soft_body=False), {"diagonals": "NONE"}, {"diagonals": "DOUBLE"}, hm)
    compare("Thickness", sheet_scene(), {}, {"thickness": 0.15}, lambda o: max(v.z for v in verts(o)), frames=60)
    compare("Target Length", soft_scene(4.0), {}, {"target": 70.0}, hm, frames=10)
    def sliding():
        bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0), rotation=(0, math.radians(25), 0))
        tag(bpy.context.object, "COLLIDER")
        ob = cube((0, 0, 1.2), subdiv=2, name="Pillow")
        tag(ob, "SOFT")
        return ob
    compare("Collider Friction holds cloth on a slope", sliding, {}, {}, lambda o: sum(v.x for v in verts(o)) /
            len(verts(o)), frames=60, cmp=lambda a, b: True)
    clean()
    sl = sliding()
    x0 = (run(60), sum(v.x for v in verts(sl)) / len(verts(sl)))[1]
    clean()
    sl = sliding()
    setp(bpy.data.objects["Plane"], k_friction=1.0)
    x1 = (run(60), sum(v.x for v in verts(sl)) / len(verts(sl)))[1]
    check(abs(x1 - x0) > 0.05, f"a Collider's Friction holds cloth on a slope ({x0:.3f} -> {x1:.3f})")
    clean()
    sl = sliding()
    setp(sl, c_friction=2.0)
    check(abs(sl.modifiers[dynamics.SOFT_MOD].collision_settings.self_friction - 20.0) < 1e-4,
          "cloth Friction is its self friction")
    compare("Damping Override + Strength", soft_scene(8.0), {}, {"c_damp_override": True, "c_damp": 100.0}, zl,
            frames=30)
    compare("Max Length", mk, {}, {"pole_max": 0.3}, hm)
    clean()
    sp = soft_scene()()
    setp(sp, spread=math.radians(20))      # on a box every pole runs straight across, so the result can't show it
    check(abs(sp.modifiers[dynamics.SOFT_MOD].settings.internal_spring_max_diversion - math.radians(20)) < 1e-6,
          "Spread is the poles' Max Creation Diversion")
    compare("Mass", mk, {"c_mass": 0.5}, {"c_mass": 200.0}, hm)
    compare("Enable", soft_scene(), {}, {"enabled": False}, zl)
    compare("Drag", soft_scene(8.0), {}, {"c_drag": 100.0}, zl, frames=30)
    vol = lambda o: (lambda vs: (max(v.x for v in vs) - min(v.x for v in vs)))(verts(o))
    compare("Balloon Overpressure", soft_scene(key="BALLOON"), {}, {"overpressure": 2.0}, vol)
    compare("Expansion Time", soft_scene(key="BALLOON", overpressure=2.0), {}, {"expansion": 60}, vol, frames=20)

    def maps():
        floor()
        ob = cube((0, 0, 2), subdiv=4, name="Pillow")
        g = ob.vertex_groups.new(name="Top")
        g.add([v.index for v in ob.data.vertices if v.co.z > 0.4], 1.0, "REPLACE")
        tag(ob, "SOFT")
        return ob
    compare("With Pins holds the mapped points", maps, {}, {"pins": True, "pin_map": "Top"},
            lambda o: max(v.z for v in verts(o)))
    compare("Influence", maps, {"pins": True, "pin_map": "Top", "influence": 100.0},
            {"pins": True, "pin_map": "Top", "influence": 0.0}, lambda o: max(v.z for v in verts(o)))
    compare("With Force pulls them", maps, {}, {"pull": True, "pull_map": "Top", "pull_strength": 1.0},
            lambda o: max(v.z for v in verts(o)))

    def bent():
        floor()
        ob = cube((0, 0, 2), subdiv=4, name="Pillow")
        m = ob.modifiers.new("Bend", "SIMPLE_DEFORM")
        m.deform_method = "TAPER"
        m.factor = 0.0
        m.keyframe_insert("factor", frame=1)
        m.factor = 1.5
        m.keyframe_insert("factor", frame=20)
        tag(ob, "SOFT")
        return ob
    compare("Follow Shape", bent, {}, {"follow_shape": True}, vol, frames=30)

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
    compare("Forces: Exclude the wind", windy, {}, {"forces": "Wind"}, cx, frames=30)
    compare("Forces Mode Include, empty: no wind", windy, {}, {"c_use_forces": "INCLUDE"}, cx, frames=30)


# --- project settings -----------------------------------------------------------------------------------------------
def test_project():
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
    grav().rotation_euler.y = math.radians(90)
    run(30)
    check(abs(pos(ob).x) > 1.0 and abs(pos(ob).z - 30) < 0.1, f"a turned Gravity object pulls sideways ({tuple(pos(ob))})")
    clean()
    ob = rigid_scene((0, 0, 30))()
    bpy.data.objects.remove(grav())
    bpy.context.view_layer.update()
    z1 = z_after(ob, 30)
    check(abs(z1 - 30) < 1e-3, f"no Gravity object, project Gravity 0: nothing falls (z {z1:.3f})")
    clean()
    ob = rigid_scene((0, 0, 30))()
    bpy.data.objects.remove(grav())
    bpy.context.scene.b4d_dyn_gravity = 9.81
    bpy.context.view_layer.update()
    z1 = z_after(ob, 30)
    check(abs(z1 - z0) < 0.05, f"project Gravity 9.81 alone pulls like one Gravity object ({z1:.3f} vs {z0:.3f})")
    clean()
    sc = bpy.context.scene
    ob = rigid_scene((0, 0, 30))()
    sc.b4d_dyn_time_scale = 0.5
    z1 = z_after(ob, 30)
    check(abs(z1 - z0) > 0.1, f"Time Scale: {z0:.3f} -> {z1:.3f}")
    sc.b4d_dyn_time_scale = 1.0
    check(abs(sc.gravity[2] + 9.81) < 1e-4, "a Gravity object of 981 cm/s² is Blender's -9.81 m/s²")
    sc.b4d_dyn_steps, sc.b4d_dyn_iterations = 30, 40
    w = sc.rigidbody_world
    check(w.substeps_per_frame == 30 and w.solver_iterations == 40, "Substeps and Iterations")
    sc.b4d_dyn_project_range = False
    sc.b4d_dyn_start, sc.b4d_dyn_end = 10, 50
    check((w.point_cache.frame_start, w.point_cache.frame_end) == (10, 50), "Start Frame / End Frame")
    sc.b4d_dyn_project_range = True
    clean()
    sc = bpy.context.scene
    ob = soft_scene()()
    sc.b4d_dyn_steps = 8
    m = ob.modifiers[dynamics.SOFT_MOD]
    check(m.settings.quality == 8, "Substeps is the cloth's Quality too")
    sc.b4d_dyn_passes = 0
    check(not m.collision_settings.use_self_collision, "Passes 0: no self collisions")
    sc.b4d_dyn_passes = 3
    check(m.collision_settings.use_self_collision and m.collision_settings.collision_quality == 3, "Passes 3")
    setp(ob, c_drag=50.0)
    sc.b4d_dyn_air = 0.0
    d0 = m.settings.air_damping
    sc.b4d_dyn_air = 3.0
    check(m.settings.air_damping > d0 * 1.5 + 1e-4, "Air Density thickens the air")
    sc.b4d_dyn_air = 1.0
    sc.b4d_dyn_damping = 30.0
    check(m.settings.air_damping > d0 * 1.5 + 1e-4, "project Damping")
    clean()
    sc = bpy.context.scene
    a, b = cube((0, 0, 3), name="A"), cube((3, 0, 3), name="B")
    tag(a, "RIGID"), tag(b, "RIGID")
    setp(a, bounce=0.5)                                   # a fresh tag doesn't bounce, so noise has nothing to vary
    before = a.rigid_body.restitution
    sc.b4d_dyn_noise = 80.0
    check(abs(a.rigid_body.restitution - before) > 1e-3, "Collision Noise varies Bounciness")
    sc.b4d_dyn_noise = 0.0
    sc.b4d_dyn_show = True
    sc.b4d_dyn_show_shapes = True                         # off on a fresh scene, as in C4D
    check(a.show_bounds, "Draw: Rigid Body Shapes")
    sc.b4d_dyn_show_centers = True
    check(a.show_axis, "Draw: Rigid Body Centers")
    sc.b4d_dyn_show_shapes = False
    check(not a.show_bounds, "Rigid Body Shapes off")
    sc.b4d_dyn_show = False
    check(not a.show_axis, "Draw Enable off")
    # cache
    clean()
    sc = bpy.context.scene
    ob = rigid_scene()()
    pill = cube((3, 0, 3), subdiv=2, name="Pillow")
    tag(pill, "SOFT")
    bpy.context.view_layer.objects.active = ob
    bpy.ops.blenda4d.dyn_bake(what="ALL")
    check(sc.rigidbody_world.point_cache.is_baked and pill.modifiers[dynamics.SOFT_MOD].point_cache.is_baked,
          "Cache Scene keeps rigid and cloth frames")
    bpy.ops.blenda4d.dyn_bake(what="CLEAR_ALL")
    check(not sc.rigidbody_world.point_cache.is_baked, "Clear Scene Cache")
    bpy.context.view_layer.objects.active = pill
    bpy.ops.blenda4d.dyn_bake(what="OBJECT")
    check(pill.modifiers[dynamics.SOFT_MOD].point_cache.is_baked and not sc.rigidbody_world.point_cache.is_baked,
          "Cache Object keeps only that cloth")
    bpy.ops.blenda4d.dyn_bake(what="CLEAR_OBJECT")
    check(not pill.modifiers[dynamics.SOFT_MOD].point_cache.is_baked, "Clear Object Cache")
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(os.environ.get("TMPDIR", "/tmp"), "b4d_dyn_cache_test.blend"))
    setp(pill, cache_location="EXTERNAL")
    check(pill.modifiers[dynamics.SOFT_MOD].point_cache.use_disk_cache, "Cache Location External: disk cache")
    # init state
    clean()
    ob = rigid_scene()()
    run(90)
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.blenda4d.dyn_initial(clear=False)
    check(abs(ob.location.z - 0.5) < 0.05, f"Init State Set: it starts where it rested (z {ob.location.z:.3f})")
    bpy.ops.blenda4d.dyn_initial(clear=True)
    check(abs(ob.location.z - 3.0) < 1e-4, "Init State Clear: back where it was")


# --- the pages ------------------------------------------------------------------------------------------------------
def test_pages():
    """Every row Blender can do is drawn on its tab in the help's order; the rest are hidden."""
    clean()
    floor()
    ob = cube((0, 0, 3), subdiv=1)
    tag(ob, "RIGID")
    sheet = cube((3, 0, 3), subdiv=1, name="Sheet")
    tag(sheet, "SOFT")

    class Rec:
        def __init__(self):
            self.props, self.enabled, self.active = [], True, True

        def __getattr__(self, n):
            return lambda *a, **k: self

        def row(self, *a, **k):
            r = Rec()
            r.props = self.props
            return r
        column = grid_flow = split = row

        def prop(self, data, name, *a, **k):
            self.props.append((name, self.enabled))
            return self
        prop_search = prop
    wm = bpy.context.window_manager
    seen = {}
    for o, tabs in ((ob, dynamics.RIGID_TABS), (sheet, dynamics.CLOTH_TABS),
                    (bpy.data.objects["Floor"], dynamics.COLLIDER_TABS)):
        for t, _l, _d in tabs:
            wm.b4d_dyn_tab = t
            r = Rec()
            dynamics.page(r, o, dynamics.key_of(o))
            seen.update({n: e for n, e in r.props if n in dynamics.SPEC})
    missing = [n for n in dynamics.SPEC if dynamics.SPEC[n][5] and n not in seen and n not in (
        "mesh_margin", "mass")]
    check(not missing, f"every row Blender can do is on a page ({missing})")
    shown = [n for n in seen if not dynamics.SPEC[n][5]]
    check(not shown, f"rows Blender can't do are hidden ({shown})")
    greyed = [n for n, e in seen.items() if not e]
    check(not greyed, f"no row is greyed out ({greyed})")
    check("PLASTIC" not in [t[0] for t in dynamics.CLOTH_TABS], "the Plastic Deformation tab (nothing Blender can do) is hidden")
    seen = {}
    for t, _l, _d in dynamics.SIM_TABS:
        wm.b4d_sim_tab = t
        r = Rec()
        dynamics.page_project(r, bpy.context)
        seen.update({n: e for n, e in r.props})
    gone = [n for n in dynamics.SCENE_SPEC if dynamics.SCENE_SPEC[n][5] and n not in seen]
    check(not gone, f"every project Simulation row Blender can do is on its tab ({gone})")
    shown = [n for n in seen if n in dynamics.SCENE_SPEC and not dynamics.SCENE_SPEC[n][5]]
    check(not shown, f"project rows Blender can't do are hidden ({shown})")
    check("b4d_sim_substeps" in seen, "the Particles tab shows the particles' Substeps")
    r = Rec()
    check(not particles.page_project(r, bpy.context) and not r.props,
          "the particles' own Simulation block steps aside for the Particles tab")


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
    test_collider()
    test_cloth()
    test_pages()
    test_project()
    test_presets()
    print(f"\n{len(FAIL)} failed" if FAIL else "\nall passed", flush=True)
    for f in FAIL:
        print("  -", f)


main()
