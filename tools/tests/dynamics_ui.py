# UI run for the simulation tags: the try_ui sample scene; the Floor gets a Collider tag, the Cube a Rigid Body, the
# Sphere a Soft Body and the Torus a Balloon, each from the Object Manager's tag command. A click on the Cube's tag icon
# in the Object Manager shows its page; every tab is shot; the Sphere's cloth tabs; the Collider's; the project's
# Simulation tabs with nothing selected; the scene played for 60 frames (the Cube falls onto the Floor); the Rigid
# Body page in the Modern style; the three presets played.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<folder> Blender --factory-startup --enable-event-simulate \
#       --window-geometry 100 60 1700 1000 --python tools/tests/dynamics_ui.py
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


def tag(name, key):
    ui.select(name)
    with bpy.context.temp_override(window=W()):
        bpy.ops.blenda4d.om_tag(key=key)
    from blenda4d import om_menu
    check(om_menu.has(bpy.data.objects[name], key), f"{name} has the {key} tag")
    redraw()


def click_tag(name, key):
    """A click on the tag's icon in the object's Object Manager row."""
    from blenda4d import managers
    ob = bpy.data.objects[name]
    k = [t[2] for t in managers._tags(ob)].index(key)
    r = ui.om_region()
    area = next(a for a in W().screen.areas if r in a.regions[:])
    with bpy.context.temp_override(window=W(), area=area, region=r):
        x0, x1 = managers.tag_cell(bpy.context, r, managers.visible_rows(bpy.context), ob, k)
    x, y = r.x + int((x0 + x1) / 2), ui.row_y(ui.row_index(name))
    at["xy"] = (x, y)
    ui.ev("MOUSEMOVE", "NOTHING", x, y)


at = {"xy": (0, 0)}


def press():
    ui.ev("LEFTMOUSE", "PRESS", *at["xy"])


def release():
    ui.ev("LEFTMOUSE", "RELEASE", *at["xy"])


def click_steps(name, key):
    """Move, press and release on separate ticks, as a hand would."""
    return [lambda: click_tag(name, key), lambda: None, press, lambda: None, release]


def subject(name, key):
    s = bpy.context.window_manager.b4d_am_subject
    check(s == f"OTAG:{name}:{key}", f"the click shows the {key} page of {name} ({s!r})")


def tab(t):
    bpy.context.window_manager.b4d_dyn_tab = t
    redraw()


def sim_tab(t):
    bpy.context.window_manager.b4d_sim_tab = t
    redraw()


def nothing():
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = None
    redraw()


play = {"z0": None}


def start_play():
    sc = bpy.context.scene
    sc.frame_set(sc.frame_start)
    from blenda4d import dynamics
    bpy.data.objects["Cube"].location.z = 4.0            # off the Floor, so it has somewhere to fall
    dynamics._restart(sc)
    bpy.context.view_layer.update()
    play["z0"] = bpy.data.objects["Cube"].matrix_world.translation.z
    check(abs(play["z0"] - 4.0) < 0.01, f"the Cube starts at 4 ({play['z0']:.2f})")


def step():
    sc = bpy.context.scene
    sc.frame_set(sc.frame_current + 1)


def played():
    z = bpy.data.objects["Cube"].evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.translation.z
    check(z < play["z0"] - 0.2, f"playing, the Cube falls ({play['z0']:.2f} -> {z:.2f})")
    check(z > -0.2, f"and stops on the Floor (z {z:.2f})")


def modern(on):
    from blenda4d import style
    style.choose("MODERN" if on else "CLASSIC")
    redraw()


def preset(pid):
    for o in list(bpy.data.objects):
        if o.type in ("MESH", "EMPTY") and o.name not in ("Camera",):
            bpy.data.objects.remove(o)
    sc = bpy.context.scene
    sc.cursor.location = (0.0, 0.0, 0.0)
    sc.frame_set(sc.frame_start)
    with bpy.context.temp_override(window=W()):
        bpy.ops.blenda4d.add_kind(kind=pid)
    redraw()


def frame_view():
    """Look at the preset from the front, a little above."""
    from mathutils import Euler
    for a in W().screen.areas:
        if a.type == "VIEW_3D":
            r3 = a.spaces.active.region_3d
            r3.view_perspective = "PERSP"
            r3.view_location = (0.0, 0.0, 1.0)
            r3.view_distance = 9.0
            r3.view_rotation = Euler((math.radians(70), 0.0, math.radians(25))).to_quaternion()
            a.spaces.active.shading.type = "SOLID"


def make_cloner():
    """A Cloner of a small cube, 3 m up, with a Rigid Body tag from the Object Manager's tag command, and a launch."""
    for o in list(bpy.data.objects):
        if o.type in ("MESH", "EMPTY") and o.name not in ("Camera",):
            bpy.data.objects.remove(o)
    with bpy.context.temp_override(window=W()):
        bpy.ops.mesh.primitive_cube_add(size=0.5)
        bpy.ops.blenda4d.add_kind(kind="cloner")
    gen = bpy.context.view_layer.objects.active
    gen.name = "Cloner"
    gen.location.z = 3.0
    tag("Cloner", "RIGID")
    b = gen.b4d_body
    b.use_velocity, b.local_velocity, b.direction, b.speed = True, False, (1.0, 0.0, 1.0), 6.0
    from blenda4d import moclone_dyn
    check(len(moclone_dyn.bodies(gen)) >= 2, "each clone is a body")
    redraw()


def cloner_fell():
    from blenda4d import moclone_dyn
    zs = [o.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.translation.z
          for o in moclone_dyn.bodies(bpy.data.objects["Cloner"])]
    check(min(zs) < 1.0, f"playing, the clones fly and fall ({[round(z, 2) for z in zs]})")


def finish():
    print("B4D RESULT", "all passed" if not FAIL else f"{len(FAIL)} failed: {FAIL}", flush=True)


N = lambda k=2: [lambda: None] * k                      # noqa: E731
TABS = ("BASIC", "DYNAMICS", "COLLIDER", "MASS", "FORCES", "CACHE")
# the second shot after a tag click comes out as the first again (the screenshot reads the window before it redraws),
# so Cache goes second (and is shot again at the end)
CLOTH = ("SURFACE", "CACHE", "SOFT", "FORCES", "MIX", "BALLOON", "CACHE")
steps = [lambda: tag("Floor", "COLLIDER"), lambda: tag("Cube", "RIGID"), lambda: tag("Sphere", "SOFT"),
         lambda: tag("Torus", "BALLOON"), *N(),
         lambda: ui.select("Cube"), *N(), *click_steps("Cube", "RIGID"), *N(), lambda: subject("Cube", "RIGID")]
for t in TABS:
    steps += [lambda t=t: tab(t), *N(), lambda t=t: ui.shot(f"dyn_rigid_{t.lower()}")]
steps += [lambda: ui.select("Sphere"), *N(12), *click_steps("Sphere", "SOFT"), *N(), lambda: subject("Sphere", "SOFT")]
for t in CLOTH:
    steps += [lambda t=t: tab(t), *N(4), lambda t=t: ui.shot(f"dyn_soft_{t.lower()}")]
steps += [lambda: ui.select("Floor"), *N(12), *click_steps("Floor", "COLLIDER"), *N(),
          lambda: subject("Floor", "COLLIDER"), lambda: tab("TAG"), *N(), lambda: ui.shot("dyn_collider"),
          nothing, lambda: sim_tab("SCENE"), *N(), lambda: ui.shot("dyn_project_scene"),
          lambda: sim_tab("SIMULATION"), *N(), lambda: ui.shot("dyn_project_simulation"),
          lambda: sim_tab("PARTICLES"), *N(), lambda: ui.shot("dyn_project_particles"),
          start_play] + [step] * 60 + [*N(), played, lambda: ui.shot("dyn_played"),
          lambda: bpy.context.scene.frame_set(bpy.context.scene.frame_start),
          lambda: ui.select("Cube"), *N(12), *click_steps("Cube", "RIGID"), *N(), lambda: tab("COLLIDER"), *N(),
          lambda: modern(True), *N(3), lambda: ui.shot("dyn_rigid_collision_modern"), lambda: modern(False), *N(),
          ]
steps += [make_cloner, frame_view, lambda: ui.select("Cloner"), *N(12), *click_steps("Cloner", "RIGID"), *N(),
          lambda: subject("Cloner", "RIGID"), lambda: tab("DYNAMICS"), *N(4), lambda: ui.shot("dyn_cloner_dynamics"),
          lambda: tab("COLLIDER"), *N(4), lambda: ui.shot("dyn_cloner_collider")] + [step] * 40 + \
    [*N(3), cloner_fell, lambda: ui.shot("dyn_cloner_played"),
     lambda: bpy.context.scene.frame_set(bpy.context.scene.frame_start)]
for pid in ("dyn_stack", "dyn_pillow", "dyn_cloth"):
    steps += [lambda pid=pid: preset(pid), frame_view, *N(3), lambda pid=pid: ui.shot(f"{pid}_start")] + [step] * 70 + \
        [*N(3), lambda pid=pid: ui.shot(f"{pid}_played")]
steps += [finish]
ui.PLAN += steps + [done, lambda: bpy.ops.wm.quit_blender()]
