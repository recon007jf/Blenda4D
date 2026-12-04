# UI run for the Connector: two cubes get a Collider and a Rigid Body tag from the Object Manager's tag command, a
# Connector is made from Simulate > Connectors with them selected, its page is shot for every Type, a chain of four
# links gets a Connector of its own (the Create and Placement rows), and the scene is played.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<folder> Blender --factory-startup --enable-event-simulate \
#       --window-geometry 100 60 1700 1000 --python tools/tests/connector_ui.py
import importlib.util
import math
import os

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["B4D_STEPS"] = ""
spec = importlib.util.spec_from_file_location("try_ui", os.path.join(ROOT, "tools", "try_ui.py"))
ui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ui)
done = ui.PLAN.pop()
W = lambda: bpy.context.window_manager.windows[0]          # noqa: E731
FAIL = []


def check(cond, what):
    print(("B4D ok   " if cond else "B4D FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def redraw():
    for a in W().screen.areas:
        a.tag_redraw()


def clear():
    for o in list(bpy.data.objects):
        if o.type in ("MESH", "EMPTY"):
            bpy.data.objects.remove(o)


def cube(name, loc, key, size=0.4):
    with bpy.context.temp_override(window=W()):
        bpy.ops.mesh.primitive_cube_add(size=size, location=loc)
    ob = bpy.context.object
    ob.name = name
    ui.select(name)
    with bpy.context.temp_override(window=W()):
        bpy.ops.blenda4d.om_tag(key=key)
    return ob


def pick(*names):
    for o in bpy.context.view_layer.objects:
        o.select_set(o.name in names)
    bpy.context.view_layer.objects.active = bpy.data.objects[names[-1]]


def make_hinge():
    clear()
    bpy.context.scene.frame_set(1)
    cube("Post", (0, 0, 3), "COLLIDER")
    cube("Door", (1, 0, 3), "RIGID")
    pick("Post", "Door")
    with bpy.context.temp_override(window=W()):
        bpy.ops.blenda4d.connector_add(ctype="ANGULAR")
    c = bpy.context.view_layer.objects.active
    c.location = (0.2, 0, 3)
    c.rotation_euler = (math.radians(90), 0, 0)
    from blenda4d import connectors, kinds
    connectors.sync(c, bpy.context.scene)
    check(kinds.kind_of(c) == connectors.KIND and c.rigid_body_constraint.type == "HINGE",
          "Simulate > Connectors > Angular makes a Hinge joining the two selected")
    ui.select(c.name)
    redraw()


def menu():
    from blenda4d import menus
    subs = [it for it in menus.MAIN["Simulate"] if it[0] == "menu"]
    check(any(it[2] == "BLENDA4D_MT_sim_connectors" for it in subs) and
          hasattr(bpy.types, "BLENDA4D_MT_sim_connectors"), "the Simulate menu has Connectors")


def object_tab():
    bpy.context.window_manager.b4d_am_tab = "OBJECT"
    redraw()


def ctype(t, mode=None):
    c = bpy.data.objects["Connector"]
    c.b4d_conn.ctype = t
    if mode:
        setattr(c.b4d_conn, {"ANGULAR": "angular", "LINEAR": "linear", "SPHERICAL": "spherical"}[t], mode)
    redraw()


def frame_view():
    from mathutils import Euler
    for a in W().screen.areas:
        if a.type == "VIEW_3D":
            r3 = a.spaces.active.region_3d
            r3.view_perspective = "PERSP"
            r3.view_location = (0.5, 0.0, 2.5)
            r3.view_distance = 6.0
            r3.view_rotation = Euler((math.radians(80), 0.0, math.radians(10))).to_quaternion()


def make_chain():
    clear()
    bpy.context.scene.frame_set(1)
    links = [cube(f"Link {i}", (i * 0.5, 0, 3), "COLLIDER" if i == 0 else "RIGID", size=0.3).name for i in range(5)]
    pick(*links)
    with bpy.context.temp_override(window=W()):
        bpy.ops.blenda4d.connector_add(ctype="SPHERICAL")
    from blenda4d import connectors
    c = bpy.context.view_layer.objects.active
    check(len(connectors.joints(c)) == 4, "a Connector on five links: four joints")
    ui.select(c.name)
    redraw()


def step():
    sc = bpy.context.scene
    sc.frame_set(sc.frame_current + 1)


def hung():
    z = [o.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.translation.z
         for o in bpy.data.objects if o.name.startswith("Link ")]
    check(min(z) > 1.0 and max(z) <= 3.01, f"playing, the chain swings down from its still end ({min(z):.2f})")


def finish():
    print("B4D RESULT", "all passed" if not FAIL else f"{len(FAIL)} failed: {FAIL}", flush=True)


N = lambda k=2: [lambda: None] * k                      # noqa: E731
steps = [make_hinge, *N(12), frame_view, object_tab, *N(4), lambda: ui.shot("conn_angular_hinge"), menu]
for t, m in (("ANGULAR", "CARDAN"), ("FIXED", None), ("LINEAR", "SLIDER"), ("LINEAR", "BOX"),
             ("SPHERICAL", "RAGDOLL"), ("WHEEL", None)):
    steps += [lambda t=t, m=m: ctype(t, m), *N(4), lambda t=t, m=m: ui.shot(f"conn_{(m or t).lower()}")]
steps += [lambda: ctype("ANGULAR", "HINGE"), *N(2)] + [step] * 30 + [*N(3), lambda: ui.shot("conn_hinge_played")]
steps += [make_chain, *N(12), frame_view, object_tab, *N(4), lambda: ui.shot("conn_chain")] + [step] * 40 + \
    [*N(3), hung, lambda: ui.shot("conn_chain_played"), finish]
ui.PLAN += steps + [done, lambda: bpy.ops.wm.quit_blender()]
