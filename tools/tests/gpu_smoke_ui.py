# UI run for GPU smoke and fire (gpu_smoke.py), with the Fumaris add-on installed in a scratch config: the try_ui sample
# scene; the Cube gets a Fluid Flow tag and the Floor a Fluid Effector tag from the Object Manager's tag command; a
# click on the Cube's tag icon shows its page; the domain's four tabs; the project's Simulation > Fluid tab; then Play
# (Blenda's own Play button runs the live preview), shot in Solid and Rendered, unselected and selected.
# The smoke's memory is set to 1 GB first. Run it only under a memory watchdog.
#   BLENDER_USER_CONFIG=<scratch> BLENDER_USER_EXTENSIONS=<scratch with the add-on> B4D_OUT=<folder> Blender \
#       --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 --python tools/tests/gpu_smoke_ui.py
import importlib.util
import math
import os

import addon_utils
import bpy

addon_utils.enable("bl_ext.user_default.fumaris", default_set=True)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["B4D_STEPS"] = ""
spec = importlib.util.spec_from_file_location("try_ui", os.path.join(ROOT, "tools", "try_ui.py"))
ui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ui)
done = ui.PLAN.pop()
W = lambda: bpy.context.window_manager.windows[0]          # noqa: E731
FAIL = []
N = lambda k=2: [lambda: None] * k                      # noqa: E731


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


at = {"xy": (0, 0)}


def click_tag(name, key):
    from blenda4d import managers
    ob = bpy.data.objects[name]
    k = [t[2] for t in managers._tags(ob)].index(key)
    r = ui.om_region()
    area = next(a for a in W().screen.areas if r in a.regions[:])
    with bpy.context.temp_override(window=W(), area=area, region=r):
        x0, x1 = managers.tag_cell(bpy.context, r, managers.visible_rows(bpy.context), ob, k)
    at["xy"] = (r.x + int((x0 + x1) / 2), ui.row_y(ui.row_index(name)))
    ui.ev("MOUSEMOVE", "NOTHING", *at["xy"])


def click_steps(name, key):
    return [lambda: click_tag(name, key), lambda: None, lambda: ui.ev("LEFTMOUSE", "PRESS", *at["xy"]),
            lambda: None, lambda: ui.ev("LEFTMOUSE", "RELEASE", *at["xy"])]


def domain():
    from blenda4d import gpu_smoke
    ds = gpu_smoke.domains(bpy.context.scene)
    return ds[0] if ds else None


def setup_checks():
    from blenda4d import gpu_smoke, kinds
    check(gpu_smoke.available(), "the add-on is found")
    d = domain()
    check(d is not None, "the Fluid Flow tag made a GPU domain")
    check(kinds.kind_of(d) == gpu_smoke.KIND, "the domain is Blenda's Fluid Domain kind")
    d.b4d_gs_memory = 1.0                                 # the test's own small pool
    check(not d.fumaris.simulation_memory_auto and d.fumaris.simulation_memory <= 1.0,
          f"memory guard: Auto off, {d.fumaris.simulation_memory} GB")


def am_tab(t):
    d = domain()
    ui.select(d.name)
    bpy.context.window_manager.b4d_am_tab = "GS_" + t
    redraw()


def nothing():
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = None
    redraw()


def sim_tab():
    bpy.context.window_manager.b4d_sim_tab = "FLUID"
    redraw()


def frame_view():
    from mathutils import Euler
    for a in W().screen.areas:
        if a.type == "VIEW_3D":
            r3 = a.spaces.active.region_3d
            r3.view_perspective = "PERSP"
            r3.view_location = bpy.data.objects["Cube"].matrix_world.translation + bpy.data.objects["Cube"].matrix_world.to_3x3() @ __import__("mathutils").Vector((0, 0, 1.5))
            r3.view_distance = 12.0
            r3.view_rotation = Euler((math.radians(72), 0.0, math.radians(20))).to_quaternion()


def shading(kind):
    for a in W().screen.areas:
        if a.type == "VIEW_3D":
            a.spaces.active.shading.type = kind
    redraw()


def play():
    sc = bpy.context.scene
    sc.frame_set(sc.frame_start)
    area = next(a for a in W().screen.areas if a.type == "VIEW_3D")
    with bpy.context.temp_override(window=W(), area=area):
        bpy.ops.screen.animation_play()                  # Blenda's Play: the live preview runs instead


def playing():
    sc = bpy.context.scene
    check(not W().screen.is_animation_playing, "Blender's own playback is not running alongside")
    check(sc.frame_current > sc.frame_start + 5, f"the preview plays (frame {sc.frame_current})")


def stop():
    with bpy.context.temp_override(window=W()):
        bpy.ops.blenda4d.gpu_smoke_play(stop=True)


def finish():
    print("B4D RESULT", "all passed" if not FAIL else f"{len(FAIL)} failed: {FAIL}", flush=True)


steps = [lambda: tag("Cube", "FLUID_FLOW"), *N(), setup_checks, lambda: tag("Floor", "FLUID_EFFECTOR"), *N(),
         lambda: ui.select("Cube"), *N(6), *click_steps("Cube", "FLUID_FLOW"), *N(3), lambda: ui.shot("gs_flow_tag"),
         lambda: ui.select("Floor"), *N(6), *click_steps("Floor", "FLUID_EFFECTOR"), *N(3),
         lambda: ui.shot("gs_collider_tag")]
for t in ("SIM", "FIRE", "LOOK", "CACHE"):
    steps += [lambda t=t: am_tab(t), *N(3), lambda t=t: ui.shot(f"gs_domain_{t.lower()}")]
steps += [nothing, sim_tab, *N(3), lambda: ui.shot("gs_project_fluid"),
          frame_view, shading_solid := (lambda: shading("SOLID")), *N(2), lambda: ui.shot("gs_view_before"),
          play, *N(16), playing, lambda: ui.shot("gs_play_solid"),
          lambda: shading("RENDERED"), *N(6), lambda: ui.shot("gs_play_rendered"),
          lambda: ui.select("Cube"), *N(4), lambda: ui.shot("gs_play_rendered_selected"),
          shading_solid, *N(4), lambda: ui.shot("gs_play_solid_selected"),
          stop, *N(3), lambda: ui.shot("gs_stopped"), finish]
ui.PLAN += steps + [done, lambda: bpy.ops.wm.quit_blender()]
