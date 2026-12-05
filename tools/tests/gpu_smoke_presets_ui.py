# UI run for GPU smoke and fire presets and Bake (gpu_smoke.py), with the Fumaris add-on installed in a scratch config:
# each Smoke & Fire preset dropped into empty space (its stand-in comes with it), played with Blenda's Play and shot in
# Solid and Rendered; then a short Bake of the Campfire, its Cache page and the baked frame rendered in the viewport.
# Each preset's smoke memory is set to 1 GB before it plays. Run it only under a memory watchdog.
#   BLENDER_USER_CONFIG=<scratch> BLENDER_USER_EXTENSIONS=<scratch with the add-on> B4D_OUT=<folder> Blender \
#       --factory-startup --enable-event-simulate --window-geometry 100 60 1700 1000 --python tools/tests/gpu_smoke_presets_ui.py
import importlib.util
import math
import os

import addon_utils
import bpy

addon_utils.enable("bl_ext.user_default.fumaris", default_set=True)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.environ.get("B4D_OUT", "/tmp")
os.environ["B4D_STEPS"] = ""
spec = importlib.util.spec_from_file_location("try_ui", os.path.join(ROOT, "tools", "try_ui.py"))
ui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ui)
done = ui.PLAN.pop()
W = lambda: bpy.context.window_manager.windows[0]          # noqa: E731
FAIL = []
N = lambda k=2: [lambda: None] * k                      # noqa: E731
PRESETS = tuple(os.environ.get("B4D_GS_PRESETS", "fire_campfire,fire_torch,fire_explosion,fire_smoke_plume,fire_rocket_launch").split(","))
state = {}


def check(cond, what):
    print(("B4D ok   " if cond else "B4D FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def redraw():
    for a in W().screen.areas:
        a.tag_redraw()


def domain():
    from blenda4d import gpu_smoke
    ds = gpu_smoke.domains(bpy.context.scene)
    return ds[-1] if ds else None


def clear():
    stop()
    for o in list(bpy.data.objects):
        if o.name != "Camera":
            bpy.data.objects.remove(o)
    sc = bpy.context.scene
    sc.cursor.location = (0.0, 0.0, 0.0)
    sc.frame_set(sc.frame_start)


def drop(pid):
    from blenda4d import particles_presets, gpu_smoke
    clear()
    out = particles_presets.place(bpy.context, {"id": pid, "type": "presets"}, location=(0.0, 0.0, 0.0))
    d = domain()
    check(d is not None and gpu_smoke.is_domain(out), f"{pid}: a GPU domain")
    if d is not None:
        d.b4d_gs_memory = 1.0
        check(not d.fumaris.simulation_memory_auto and d.fumaris.simulation_memory <= 1.0, f"{pid}: memory guarded")
        state["dom"] = d.name
    em = [o for o in bpy.data.objects if gpu_smoke.role(o) == "emitter"]
    state["at"] = em[0].matrix_world.translation.copy() if em else None
    state["size"] = max(em[0].dimensions) if em else 1.0
    redraw()


def frame_view(scale=8.0):
    from mathutils import Euler, Vector
    at = state.get("at") or Vector((0, 0, 0))
    s = max(state.get("size", 1.0), 0.3)
    for a in W().screen.areas:
        if a.type == "VIEW_3D":
            r3 = a.spaces.active.region_3d
            r3.view_perspective = "PERSP"
            r3.view_location = at + Vector((0, 0, 1.5 * s))
            r3.view_distance = scale * s
            r3.view_rotation = Euler((math.radians(78), 0.0, math.radians(20))).to_quaternion()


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
        bpy.ops.screen.animation_play()


def playing(pid):
    sc = bpy.context.scene
    check(sc.frame_current > sc.frame_start + 5, f"{pid}: the preview plays (frame {sc.frame_current})")
    movers = [o for o in bpy.data.objects if o.animation_data and o.animation_data.action]
    for o in movers:
        z = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).matrix_world.translation.z
        print(f"B4D info {o.name} z={z:.2f} at frame {sc.frame_current}", flush=True)


def stop():
    with bpy.context.temp_override(window=W()):
        bpy.ops.blenda4d.gpu_smoke_play(stop=True)


def bake_setup():
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, 40
    d = bpy.data.objects[state["dom"]]
    d.fumaris.output_dir = os.path.join(OUT, "bake") + os.sep
    ui.select(d.name)
    bpy.context.window_manager.b4d_am_tab = "GS_CACHE"
    with bpy.context.temp_override(window=W()):
        bpy.ops.blenda4d.gpu_smoke_bake(name=d.name)
    redraw()


def baked():
    d = bpy.data.objects[state["dom"]]
    s = d.fumaris
    check(s.simulation_state == "baked", f"the bake finished ({s.simulation_state}, {s.baked_frames} frames)")
    vols = [o for o in bpy.data.objects if o.type == "VOLUME"]
    check(bool(vols), f"the bake brought a volume object in ({[o.name for o in vols]})")
    bpy.context.scene.frame_set(30)
    redraw()


def finish():
    print("B4D RESULT", "all passed" if not FAIL else f"{len(FAIL)} failed: {FAIL}", flush=True)


steps = []
for pid in PRESETS:
    steps += [lambda pid=pid: drop(pid), frame_view, lambda: shading("SOLID"), *N(3),
              lambda pid=pid: ui.shot(f"gp_{pid}_start"), play, *N(int(os.environ.get("B4D_GS_WAIT", "14"))), lambda pid=pid: playing(pid),
              lambda pid=pid: ui.shot(f"gp_{pid}_solid"), lambda: shading("RENDERED"), *N(5),
              lambda pid=pid: ui.shot(f"gp_{pid}_rendered"), stop, lambda: shading("SOLID"), *N(3)]
steps += [lambda: drop("fire_campfire"), frame_view, *N(3), bake_setup, *N(10), lambda: ui.shot("gp_baking"),
          *N(110), baked, lambda: ui.shot("gp_baked_cache"), lambda: shading("RENDERED"), *N(10),
          lambda: ui.shot("gp_baked_rendered"), finish]
ui.PLAN += steps + [done, lambda: bpy.ops.wm.quit_blender()]
