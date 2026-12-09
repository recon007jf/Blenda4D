# Headless test of the simulation tags on a Cloner (moclone_dyn.py with dynamics.py): a Rigid Body tag on a Cloner
# makes each clone a body set up from the tag's full settings (the same page and rows as on any object), with the
# Cloner's own Trigger; settings changed on the page reach every body; old Cloner tags keep their numbers; the launch
# arrow is drawn for each clone; the tag comes off clean.
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/dynamics_cloner.py
import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import blenda4d  # noqa: E402

FAIL = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def run(frames):
    sc = bpy.context.scene
    for f in range(sc.frame_start, sc.frame_start + frames + 1):
        sc.frame_set(f)


def wpos(ob):
    return ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.translation.copy()


def scene():
    """A fresh file: a Collider floor and a Cloner of three cubes in a row, 3 m up."""
    from blenda4d import om_menu
    bpy.ops.wm.read_homefile(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = 30
    sc.frame_start, sc.frame_end = 1, 120
    bpy.ops.mesh.primitive_plane_add(size=30.0)
    fl = bpy.context.object
    fl.name = "Floor"
    om_menu.add(bpy.context, fl, "COLLIDER")
    bpy.ops.mesh.primitive_cube_add(size=0.5)
    cube = bpy.context.object
    bpy.ops.blenda4d.add_kind(kind="cloner")
    gen = bpy.context.view_layer.objects.active
    gen.location.z = 3.0
    bpy.context.view_layer.update()
    return gen, cube


def main():
    blenda4d.register()
    from blenda4d import switch
    switch._register_mode()                     # what Blenda mode registers (the window's part is not needed here)
    from blenda4d import dynamics, moclone_dyn, om_menu
    gen, cube = scene()
    check(gen.get("b4d_type") == "cloner" and cube.parent == gen, "a Cloner with the cube under it")
    check(om_menu.add(bpy.context, gen, "RIGID"), "Rigid Body tag goes on the Cloner")
    bs = moclone_dyn.bodies(gen)
    check(len(bs) >= 2, f"each clone is a body ({len(bs)})")
    check(om_menu.has(gen, "RIGID") and dynamics.is_cloner(gen), "the row shows Rigid Body")
    b = gen.b4d_body
    check(b.role == "RIGID" and gen.get("b4d_dyn_adopted"), "the tag's settings start as a fresh Rigid Body tag")
    rb = bs[0].rigid_body
    check(rb.type == "ACTIVE" and abs(rb.friction - b.friction) < 1e-6 and abs(rb.restitution - b.bounce) < 1e-6,
          "each body takes the tag's Friction and Bounciness")
    check(rb.collision_shape == "CONVEX_HULL", f"Collision Shapes Auto: a tight wrap ({rb.collision_shape})")

    # rows changed on the page reach every body
    b.bounce = 0.7
    check(all(abs(o.rigid_body.restitution - 0.7) < 1e-6 for o in bs), "Bounciness reaches every body")
    b.shape = "SPHERE"
    check(all(o.rigid_body.collision_shape == "SPHERE" for o in bs), "Collision Shapes reaches every body")
    b.mass_use, b.density = "DENSITY", 2.0
    m = bs[0].rigid_body.mass
    check(abs(m - 0.125 * 2000.0) < 5.0, f"Mass from Density: a 0.5 m cube at 2 is 250 kg ({m:.1f})")
    b.damping_override, b.linear_damping = True, 40.0
    check(abs(bs[0].rigid_body.linear_damping - 0.4) < 1e-6, "Damping Override reaches the bodies")
    b.damping_override, b.bounce, b.shape = False, 0.0, "AUTO"

    # they fall onto the floor
    z0 = [o.matrix_world.translation.z for o in bs]
    run(70)
    z1 = [wpos(o).z for o in bs]
    check(all(a - z > 1.5 for a, z in zip(z0, z1)) and 0.2 < min(z1) < 0.3,
          f"the clones fall and land on the floor, one on another ({[round(z, 2) for z in z1]})")

    # Custom Initial Velocity: a push for each clone, and its arrow at the start frame
    sc = bpy.context.scene
    sc.frame_set(sc.frame_start)
    b.use_velocity, b.local_velocity, b.direction, b.speed = True, False, (1.0, 0.0, 0.0), 6.0
    arrows = dynamics.launches(sc)
    check(len(arrows) == len(bs) and abs((arrows[0][1] - arrows[0][0]).length - 1.5) < 1e-3,
          f"Draw: an arrow for each clone, a quarter second of the launch ({len(arrows)})")
    x0 = [o.matrix_world.translation.x for o in bs]
    run(12)
    dx = [wpos(o).x - a for o, a in zip(bs, x0)]
    check(all(d > 1.0 for d in dx), f"each clone is launched along X ({[round(d, 2) for d in dx]})")
    b.draw = False
    sc.frame_set(sc.frame_start)
    check(not dynamics.launches(sc), "Draw off: no arrows")
    b.use_velocity = False
    b.use_spin = True
    check(all(bpy.data.objects.get(f"{dynamics.SPIN} [{o.name}]") for o in bs),
          "Custom Initial Angular Velocity: a motor spins up each clone")
    sc.frame_set(sc.frame_start)
    q0 = [o.matrix_world.to_quaternion() for o in bs]
    run(5)
    turned = [(wq.inverted() @ o.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.to_quaternion()).angle
              for o, wq in zip(bs, q0)]
    check(all(t > 0.3 for t in turned), f"  and they turn ({[round(t, 2) for t in turned]})")
    b.use_spin = False
    check(not any(bpy.data.objects.get(f"{dynamics.SPIN} [{o.name}]") for o in bs), "  off: the motors go")

    # the Cloner's Trigger
    gen.b4d_dyn_start = "COLLISION"
    check(all(o.rigid_body.use_start_deactivated for o in moclone_dyn.bodies(gen)), "Trigger On Collision: they wait")
    gen.b4d_dyn_start = "IMMEDIATELY"
    check(not any(o.rigid_body.use_start_deactivated for o in moclone_dyn.bodies(gen)), "Trigger Immediately")
    b.enabled = False
    check(all(o.rigid_body.type == "PASSIVE" for o in moclone_dyn.bodies(gen)), "Enable off: the clones are not simulated")
    b.enabled = True

    # the page: the Rigid Body tag's tabs, the Cloner's Trigger in place of Trigger, rows with no meaning left out
    class Rec:
        def __init__(self):
            self.props = []

        def __getattr__(self, n):
            return lambda *a, **k: self

        def row(self, *a, **k):
            r = Rec()
            r.props = self.props
            return r
        column = grid_flow = split = row

        def prop(self, data, name, *a, **k):
            self.props.append(name)
            return self
        prop_search = prop
    wm = bpy.context.window_manager
    seen = []
    for t, _l, _d in dynamics.RIGID_TABS:
        wm.b4d_dyn_tab = t
        r = Rec()
        dynamics.page(r, gen, "RIGID")
        seen += r.props
    check("b4d_dyn_start" in seen and "trigger" not in seen, "Dynamics tab: the Cloner's Trigger stands in for Trigger")
    check(all(n in seen for n in ("friction", "bounce", "shape", "mass_use", "use_velocity", "drag", "use_forces")),
          "the Rigid Body tag's rows are there")
    check(not any(n in seen for n in dynamics.CLONER_HIDE), "rows with no meaning per clone are left out")

    # an old Cloner tag (before the full settings) keeps its numbers
    del gen["b4d_dyn_adopted"]
    # as a saved file holds them (all four there when it opens: no update on the way in)
    moclone_dyn._busy[0] = True
    gen.b4d_dyn_mass, gen.b4d_dyn_friction, gen.b4d_dyn_bounce, gen.b4d_dyn_shape = 7.0, 0.9, 0.3, "BOX"
    moclone_dyn._busy[0] = False
    moclone_dyn.refresh(gen)
    o = moclone_dyn.bodies(gen)[0].rigid_body
    check(b.mass_use == "MASS" and abs(o.mass - 7.0) < 1e-6 and abs(o.friction - 0.9) < 1e-6 and
          abs(o.restitution - 0.3) < 1e-6 and o.collision_shape == "BOX", "an old Cloner tag keeps its numbers")

    # a Collider tag on a Cloner
    om_menu.remove(bpy.context, gen, "RIGID")
    check(not moclone_dyn.bodies(gen) and not [x for x in bpy.data.objects if x.name.startswith(dynamics.KICK)],
          "the tag comes off: no bodies, no pushes left")
    check(om_menu.add(bpy.context, gen, "COLLIDER"), "Collider tag goes on the Cloner")
    bs = moclone_dyn.bodies(gen)
    check(bs and all(o.rigid_body.type == "PASSIVE" for o in bs) and gen.b4d_body.role == "COLLIDER",
          "each clone is a still collider")
    gen.b4d_body.k_friction = 0.8
    check(abs(bs[0].rigid_body.friction - 0.8) < 1e-6, "Collider Friction reaches the clones")
    r = Rec()
    wm.b4d_dyn_tab = "TAG"
    dynamics.page(r, gen, "COLLIDER")
    check("k_friction" in r.props and "k_side" not in r.props, "Collider page, without the cloth-only rows")

    print("RESULT", "all passed" if not FAIL else f"{len(FAIL)} failed: {FAIL}", flush=True)


try:
    main()
except Exception:
    import traceback
    traceback.print_exc()
    print("RESULT crashed", flush=True)
