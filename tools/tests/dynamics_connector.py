# Headless test of the Connector object (connectors.py): each joint type holds Rigid Body objects as it should, the
# joints are Blender's own rigid body constraints (the saved file plays the same in plain Blender), chains are made by
# list order and by distance, a joint breaks, a Blender-made joint shows as a Connector, and deleting one takes its
# joints with it.
#   BLENDER_USER_CONFIG=<scratch> Blender -b --factory-startup --python tools/tests/dynamics_connector.py
import math
import os
import subprocess
import sys
import tempfile

import bpy
from mathutils import Euler, Vector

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


def fresh():
    bpy.ops.wm.read_homefile(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = 30
    sc.frame_start, sc.frame_end = 1, 120
    return sc


def cube(name, loc, size=0.4, key="RIGID"):
    from blenda4d import om_menu
    bpy.ops.mesh.primitive_cube_add(size=size, location=loc)
    ob = bpy.context.object
    ob.name = name
    if key:
        om_menu.add(bpy.context, ob, key)
    return ob


def select(*obs):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[-1]


def connector(ctype, *obs):
    select(*obs)
    bpy.ops.blenda4d.connector_add(ctype=ctype)
    return bpy.context.view_layer.objects.active


def pendulum():
    """A still block at 3 m and a bar 1 m to its side, joined by a hinge whose axis is the world's Y."""
    sc = fresh()
    post = cube("Post", (0, 0, 3), key="COLLIDER")
    bob = cube("Bob", (1, 0, 3))
    c = connector("ANGULAR", post, bob)
    c.location = (0, 0, 3)
    c.rotation_euler = Euler((math.radians(90), 0, 0))       # its Z along the world's Y
    bpy.context.view_layer.update()
    from blenda4d import connectors
    connectors.sync(c, sc)
    return sc, post, bob, c


def main():
    blenda4d.register()
    from blenda4d import switch
    switch._register_mode()
    from blenda4d import connectors, kinds

    # Hinge: the bar swings round the post and keeps its distance
    sc, post, bob, c = pendulum()
    rc = c.rigid_body_constraint
    check(kinds.kind_of(c) == connectors.KIND and rc is not None and rc.type == "HINGE",
          "Angular > Hinge is Blender's own Hinge, on the Connector itself")
    check(rc.object1 == post and rc.object2 == bob, "Objects A and B are the selected two")
    check(c.name in sc.rigidbody_world.constraints.objects, "the joint is in the scene's rigid body constraints")
    run(20)
    p = wpos(bob)
    d = (p - Vector((0, 0, 3))).length
    check(p.z < 2.6 and abs(d - 1.0) < 0.05, f"Hinge: the bar swings down, 1 m from the hinge ({p.z:.2f}, {d:.3f})")
    check(abs(p.y) < 0.02, f"  and stays in the plane the hinge allows (y {p.y:.3f})")
    sc.frame_set(1)
    c.b4d_conn.use_ang, c.b4d_conn.ang_from, c.b4d_conn.ang_to = True, math.radians(-20), math.radians(20)
    check(rc.use_limit_ang_z and abs(rc.limit_ang_z_upper - math.radians(20)) < 1e-6, "Angular Limit reaches the hinge")
    run(40)
    p = wpos(bob)
    fall = math.degrees(math.atan2(3.0 - p.z, p.x))
    check(fall < 26, f"  and holds the swing within it ({fall:.1f} degrees down)")

    # interop: the same file plays in plain Blender, without Blenda
    sc.frame_set(1)
    c.b4d_conn.use_ang = False
    path = os.path.join(tempfile.mkdtemp(), "pendulum.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    plain = ("import bpy\nsc=bpy.context.scene\n"
             "for f in range(sc.frame_start, sc.frame_start+21): sc.frame_set(f)\n"
             "b=bpy.data.objects['Bob'].evaluated_get(bpy.context.evaluated_depsgraph_get())\n"
             "p=b.matrix_world.translation\nprint('PLAIN', p.x, p.y, p.z)\n")
    out = subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", path, "--python-expr", plain],
                         capture_output=True, text=True, env={**os.environ, "BLENDER_USER_SCRIPTS": tempfile.mkdtemp()})
    line = next((ln for ln in out.stdout.splitlines() if ln.startswith("PLAIN")), "")
    q = Vector([float(x) for x in line.split()[1:]]) if line else None
    run(20)
    p = wpos(bob)
    check(q is not None and (q - p).length < 0.02,
          f"plain Blender plays the saved file the same ({None if q is None else tuple(round(x, 2) for x in q)})")

    # Fixed: the cube hangs off the post as one piece
    sc = fresh()
    post = cube("Post", (0, 0, 3), key="COLLIDER")
    box = cube("Box", (0.6, 0, 3))
    c = connector("FIXED", post, box)
    check(c.rigid_body_constraint.type == "FIXED", "Fixed is Blender's Fixed")
    run(30)
    check((wpos(box) - Vector((0.6, 0, 3))).length < 0.02, "Fixed: it does not move")

    # Breaking: pulled harder than Force, the joint gives and it falls
    sc.frame_set(1)
    c.b4d_conn.use_break, c.b4d_conn.break_force = True, 1.0
    check(c.rigid_body_constraint.use_breaking, "Breaking Force makes it breakable")
    run(30)
    check(wpos(box).z < 2.0, f"  and it breaks and falls ({wpos(box).z:.2f})")

    # one object: held to the world where the Connector is
    sc = fresh()
    lone = cube("Lone", (1, 0, 3))
    c = connector("FIXED", lone)
    run(20)
    check(abs(wpos(lone).z - 3.0) < 0.02, "one object: held still to the world")

    # Linear > Slider: it slides down the Connector's Z only, and stops at the lower limit
    sc = fresh()
    post = cube("Post", (0, 0, 3), key="COLLIDER")
    car = cube("Car", (0, 0, 2))
    c = connector("LINEAR", post, car)
    c.location = (0, 0, 2)
    c.rotation_euler = Euler((0, math.radians(30), 0))      # a slope: Z leans 30 degrees
    bpy.context.view_layer.update()
    connectors.sync(c, sc)
    rc = c.rigid_body_constraint
    check(rc.type == "GENERIC" and not rc.use_limit_lin_z and rc.use_limit_lin_x and rc.use_limit_ang_z,
          "Slider: only the Z movement is free")
    run(20)
    p = wpos(car)
    axis = Vector((math.sin(math.radians(30)), 0, math.cos(math.radians(30))))
    along = (p - Vector((0, 0, 2))).dot(axis)
    off = ((p - Vector((0, 0, 2))) - axis * along).length
    check(along < -0.3 and off < 0.02, f"  it slides down the slope along Z ({along:.2f} along, {off:.3f} off)")
    sc.frame_set(1)
    c.b4d_conn.use_lz, c.b4d_conn.lz_from, c.b4d_conn.lz_to = True, -0.25, 0.25
    run(30)
    along = (wpos(car) - Vector((0, 0, 2))).dot(axis)
    check(abs(along + 0.25) < 0.03, f"  and stops at the lower limit ({along:.3f})")

    # the other modes become the right Blender joints
    for ctype, field, mode, want in (("ANGULAR", "angular", "CARDAN", "GENERIC"), ("LINEAR", "linear", "TWIST", "GENERIC"),
                                     ("LINEAR", "linear", "PLANAR", "GENERIC"), ("LINEAR", "linear", "BOX", "GENERIC"),
                                     ("SPHERICAL", "spherical", "BALL", "POINT"),
                                     ("SPHERICAL", "spherical", "RAGDOLL", "GENERIC")):
        c.b4d_conn.ctype = ctype
        setattr(c.b4d_conn, field, mode)
        check(c.rigid_body_constraint.type == want, f"{mode.title()} is Blender's {want.title()}")
    rc = c.rigid_body_constraint
    c.b4d_conn.cone = math.radians(30)
    check(abs(rc.limit_ang_x_upper - math.radians(30)) < 1e-6 and abs(rc.limit_ang_y_lower + math.radians(30)) < 1e-6,
          "Ragdoll: Cone Radius limits the lean both ways")
    c.b4d_conn.ellipse, c.b4d_conn.cone_y = True, math.radians(10)
    check(abs(rc.limit_ang_y_upper - math.radians(10)) < 1e-6, "  Ellipse: Cone Radius Y for Y")
    c.b4d_conn.ctype = "WHEEL"
    c.b4d_conn.stiffness, c.b4d_conn.damping = 50.0, 40.0
    check(rc.type == "GENERIC_SPRING" and rc.use_spring_y and abs(rc.spring_stiffness_y - 50.0) < 1e-6 and
          abs(rc.spring_damping_y - 0.4) < 1e-6 and not rc.use_limit_ang_x and not rc.use_limit_lin_y,
          "Wheel Suspension: sprung along Y, the axle free round X")

    # three or more: a joint per pair, by list order (with Loop) or by distance
    sc = fresh()
    links = [cube(f"Link {i}", (i * 0.5, 0, 3), size=0.3) for i in range(4)]
    c = connector("SPHERICAL", *links)
    js = connectors.joints(c)
    check(len(js) == 3 and c.rigid_body_constraint is None, f"Index: four objects, three joints ({len(js)})")
    check(all(j.get(connectors.JOINT_OF) == c.name and j.get("b4d_internal") for j in js),
          "  the joints are the Connector's, not listed")
    m = (links[0].matrix_world.translation + links[1].matrix_world.translation) / 2
    check((js[0].matrix_world.translation - m).length < 1e-4, "  Center: each halfway between its two")
    c.b4d_conn.loop = True
    check(len(connectors.joints(c)) == 4, "  Loop joins the last to the first")
    c.b4d_conn.loop = False
    c.b4d_conn.create, c.b4d_conn.radius = "DISTANCE", 1.1
    check(len(connectors.joints(c)) == 5, f"Distance: every pair closer than 1.1 m ({len(connectors.joints(c))})")
    c.b4d_conn.use_max, c.b4d_conn.max_links = True, 1
    check(len(connectors.joints(c)) == 2, f"  Limit Connections: one each ({len(connectors.joints(c))})")
    c.b4d_conn.use_max, c.b4d_conn.create = False, "INDEX"
    c.b4d_conn.position = "LOCAL_A"
    check((connectors.joints(c)[0].matrix_world.translation - links[0].matrix_world.translation).length < 1e-4,
          "  Local Space A: at the first one's centre")
    c.b4d_conn.position, c.b4d_conn.offset = "NEXT_POINT", 0.0
    check(abs(connectors.joints(c)[0].matrix_world.translation.x - 0.25) < 1e-3, "  Next Point: between their faces")
    c.b4d_conn.position = "CENTER"
    links[0].rigid_body.type = "PASSIVE"
    run(40)
    gaps = [(wpos(a) - wpos(b)).length for a, b in zip(links, links[1:])]
    zs = [wpos(o).z for o in links]
    check(min(zs) > 2.0 and max(gaps) < 0.52 and gaps[0] < 0.45,
          f"  the chain folds down from its still end and holds together ({[round(g, 2) for g in gaps]})")
    sc.frame_set(1)
    bpy.ops.blenda4d.connector_list(name=c.name, action="CLEAR")
    check(not connectors.joints(c), "Clear takes the joints away")
    bpy.ops.blenda4d.connector_list(name=c.name, action="CREATE")
    check(len(connectors.joints(c)) == 3, "Create places them again")

    # the page: every type draws, with its own rows
    class Rec:
        def __init__(self):
            self.props = []

        def __getattr__(self, n):
            return lambda *a, **k: self

        def row(self, *a, **k):
            r = Rec()
            r.props = self.props
            return r
        column = split = row

        def prop(self, data, name, *a, **k):
            self.props.append(name)
            return self

        def operator(self, *a, **k):
            return type("Op", (), {})()
    for ctype in ("FIXED", "ANGULAR", "LINEAR", "SPHERICAL", "WHEEL"):
        c.b4d_conn.ctype = ctype
        r = Rec()
        connectors.page(r, c)
        check("ctype" in r.props and "ignore_collisions" in r.props and "use_break" in r.props and "break_force" in r.props
              and ("cone" in r.props) == (ctype == "SPHERICAL" and c.b4d_conn.spherical == "RAGDOLL")
              and ("stiffness" in r.props) == (ctype == "WHEEL") and "create" in r.props,
              f"page: {ctype.title()} draws its rows")

    # deleting the Connector takes its joints
    name = c.name
    bpy.data.objects.remove(c)
    connectors._on_delete()
    check(not [o for o in bpy.data.objects if o.get(connectors.JOINT_OF) == name], "deleted: its joints go too")

    # a joint made in plain Blender shows as a Connector with its own rows
    sc = fresh()
    a, b = cube("A", (0, 0, 3), key=None), cube("B", (1, 0, 3), key=None)
    bpy.ops.rigidbody.world_add()
    bpy.ops.object.empty_add(location=(0.5, 0, 3))
    e = bpy.context.object
    with bpy.context.temp_override(object=e, active_object=e, selected_objects=[e]):
        bpy.ops.rigidbody.constraint_add(type="HINGE")
    check(kinds.kind_of(e) == connectors.NATIVE, "a Blender-made joint shows as a Connector")
    r = Rec()
    connectors.page_native(r, e)
    check("type" in r.props and "object1" in r.props and "use_limit_ang_z" in r.props, "  with its own rows")

    print("RESULT", "all passed" if not FAIL else f"{len(FAIL)} failed: {FAIL}", flush=True)


try:
    main()
except Exception:
    import traceback
    traceback.print_exc()
    print("RESULT crashed", flush=True)
