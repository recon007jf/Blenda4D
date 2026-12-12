# UI run for the particle Bake button: particles knock over a wall of Rigid Body blocks (Push Objects on). The Particle
# Group's page is shot before the bake, the Bake button is pressed in the window, and the page is shot again (it now
# says Baked); the Rigid Body World must be baked with it, so the file plays the same in plain Blender. The scene is
# then played: the blocks are shot falling, from the baked caches.
#   BLENDER_USER_CONFIG=<scratch> C4DKIT_NO_SESSION=1 B4D_OUT=<folder> Blender --factory-startup --enable-event-simulate \
#       --window-geometry 100 60 1700 1000 --python tools/tests/particles_bake_ui.py
import importlib.util
import os

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["B4D_STEPS"] = ""
spec = importlib.util.spec_from_file_location("try_ui", os.path.join(ROOT, "tools", "try_ui.py"))
ui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ui)
done = ui.PLAN.pop()
W = lambda: bpy.context.window_manager.windows[0]          # noqa: E731
OUT = ui.OUT
FAIL = []
G = {}


def check(cond, what):
    print(("B4D ok   " if cond else "B4D FAIL ") + what, flush=True)
    if not cond:
        FAIL.append(what)


def redraw():
    for a in W().screen.areas:
        a.tag_redraw()


def build():
    from blenda4d import particles
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    sc = bpy.context.scene
    sc.render.fps = 30
    sc.frame_start, sc.frame_end = 1, 60
    with bpy.context.temp_override(window=W()):
        bpy.ops.mesh.primitive_plane_add(size=20.0)
        bpy.ops.rigidbody.object_add(type="PASSIVE")
        for i in range(3):
            for j in range(3):
                bpy.ops.mesh.primitive_cube_add(size=0.5, location=(0, (j - 1) * 0.52, 0.25 + i * 0.5))
                bpy.ops.rigidbody.object_add(type="ACTIVE")
                bpy.context.view_layer.objects.active.rigid_body.mass = 0.3
        before = set(bpy.data.objects)
        bpy.ops.blenda4d.add_kind(kind="pt_emitter")
        em = next(o for o in bpy.data.objects if o not in before and o.get("b4d_type") == "pt_emitter")
        G["group"] = next(o for o in bpy.data.objects if o not in before and o.get("b4d_type") == "pt_group").name
        em.location, em.rotation_euler = (-2.5, 0.0, 0.75), (0.0, 0.0, -1.5708)
        em.b4d_pe_shape, em.b4d_pe_size = "RECTANGLE", (100.0, 100.0, 100.0)
        em.b4d_pe_rate, em.b4d_pe_speed, em.b4d_pe_life = 600.0, 600.0, 0.0
        before = set(bpy.data.objects)
        bpy.ops.blenda4d.add_kind(kind="pt_collide")
        col = next(o for o in bpy.data.objects if o not in before and o.get("b4d_type") == "pt_collide")
        col.b4d_pc_mass, col.b4d_pc_push = 50.0, True
        particles.sync(sc)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "bake_ui.blend"))
    sc.frame_set(1)
    ui.select(G["group"])
    redraw()


def hover(x, y):
    """The pointer brought to (x, y) first: a tab takes a click once the pointer has come to rest on it."""
    return lambda: ui.ev("MOUSEMOVE", "NOTHING", x, W().height - y)


def click(x, y):
    """A left click at (x, y) in screenshot pixels (from the window's top left), as the pointer gives it."""
    def go():
        h = W().height
        ui.ev("MOUSEMOVE", "NOTHING", x, h - y)
        ui.ev("LEFTMOUSE", "PRESS", x, h - y)
        ui.ev("LEFTMOUSE", "RELEASE", x, h - y)
    return go


GROUP_TAB = (1571, 573)                                 # (the Group tab, in the harness's 1700 x 1000 window)
BAKE = tuple(int(v) for v in os.environ.get("B4D_BAKE_AT", "1541,749").split(","))   # (the Bake button)


def bake():
    if BAKE != (0, 0):                                  # (the press, the pointer having come to rest on it)
        h = W().height
        ui.ev("LEFTMOUSE", "PRESS", BAKE[0], h - BAKE[1])
        ui.ev("LEFTMOUSE", "RELEASE", BAKE[0], h - BAKE[1])
    else:
        with bpy.context.temp_override(window=W()):
            bpy.ops.blenda4d.pt_bake("INVOKE_DEFAULT", group=G["group"])
    redraw()


def after_bake():
    g = bpy.data.objects[G["group"]]
    sc = bpy.context.scene
    check(g.get("b4d_baked"), "the group is marked Baked")
    check(sc.rigidbody_world.point_cache.is_baked, "the Rigid Body World was baked with it")
    redraw()


def play(f):
    def go():
        bpy.context.scene.frame_set(f)
        redraw()
    return go


def finish():
    with bpy.context.temp_override(window=W()):
        bpy.ops.wm.save_mainfile()
    x = max(bpy.data.objects[n].matrix_world.translation.x for n in bpy.data.objects.keys() if n.startswith("Cube"))
    check(x > 1.0, f"played from the caches, the blocks are knocked over ({x:.2f} m)")
    print("B4D RESULT", "all passed" if not FAIL else f"{len(FAIL)} failed: {FAIL}", flush=True)


ui.PLAN += [build] + [lambda: None] * 3 + [hover(*GROUP_TAB)] + [lambda: None] * 2 + [click(*GROUP_TAB)] + [lambda: None] * 2 + [lambda: ui.shot("bake_1_page_before")]
ui.PLAN += [lambda: ui.ev("MOUSEMOVE", "NOTHING", BAKE[0], W().height - BAKE[1]) if BAKE != (0, 0) else None]
ui.PLAN += [lambda: None] * 2 + [bake] + [lambda: None] * 12 + [after_bake] + [lambda: None] * 2 + [lambda: ui.shot("bake_2_page_after")]
ui.PLAN += [play(f) for f in range(1, 46)] + [lambda: None] + [lambda: ui.shot("bake_3_frame45")]
ui.PLAN += [finish, done]
if os.environ.get("B4D_QUIT"):
    ui.PLAN += [lambda: bpy.ops.wm.quit_blender()]
