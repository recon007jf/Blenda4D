# UI run of moclone_cache.py on the generators other than the Cloner: the sample scene from tools/try_ui.py, then a
# Fracture of the cube and a MoText, each with a Plain effector whose lift is keyframed over frames 1 to 40. Each gets
# its Cache switched on and baked through the Bake button's operator; the effector is then switched off, so what still
# rises comes from the cache. Screenshots: the Fracture's and the MoText's Cache tab after baking (frame 30).
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --window-geometry 100 60 1700 1000 \
#       --python tools/tests/moclone_gens_cache_ui.py
import os
import runpy

import bpy

os.environ["B4D_STEPS"] = "wait"
HERE = os.path.dirname(os.path.abspath(__file__))
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
PLAN, _shot, select = ns["PLAN"], ns["shot"], ns["select"]
done = PLAN.pop()
st = {}


def shot(name):
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
        bpy.ops.wm.redraw_timer(type="DRAW_WIN_SWAP", iterations=2)   # else the shot shows the frame before
    _shot(name)


def make(kind, source):
    def run():
        from blenda4d import kinds, moclone_fx_ui as ui
        sc = bpy.context.scene
        sc.frame_start, sc.frame_end = 1, 60
        sc.frame_set(1)
        src = bpy.data.objects.get(source) if source else None
        for o in bpy.context.view_layer.objects:
            o.select_set(o == src)
        bpy.context.view_layer.objects.active = src
        gen = kinds.KINDS[kind]["create"](bpy.context)
        select(gen.name)
        eff = ui.create(bpy.context, "fx_plain")
        for f, v in ((1, 0.0), (40, 150.0)):
            eff.b4d_fx_pos = (0.0, v, 0.0)
            eff.keyframe_insert("b4d_fx_pos", index=1, frame=f)
        gen.b4d_cache_on = True
        st[kind] = (gen, eff)
    return run


def tab(kind):
    def run():
        select(st[kind][0].name)
        bpy.context.window_manager.b4d_am_subject = ""
        bpy.context.window_manager.b4d_am_tab = "CACHE"
    return run


def bake(kind):
    def run():
        gen, eff = st[kind]
        w = bpy.context.window_manager.windows[0]
        with bpy.context.temp_override(window=w, screen=w.screen):
            r = bpy.ops.blenda4d.clone_cache_bake(owner=gen.name)
        eff.b4d_fx_pos_on = False                          # live, nothing would rise now
        bpy.context.scene.frame_set(30)
        from blenda4d import moclone_cache as C
        print("B4D BAKE", kind, r, C.cached(gen), [b.node.name for b in C.bakes_of(gen)[1]], flush=True)
        from mathutils import Vector
        for f in (1, 30):                                  # the baked lift, with the effector off
            bpy.context.scene.frame_set(f)
            ev = gen.evaluated_get(bpy.context.evaluated_depsgraph_get())
            print("B4D TOP", kind, f, round(max((ev.matrix_world @ Vector(c)).z for c in ev.bound_box), 3), flush=True)
    return run


def hide(kind):
    def run():
        st[kind][0].hide_set(True)
    return run


N = lambda k: [lambda: None] * k
PLAN += [make("fracture", "Cube"), *N(4), bake("fracture"), *N(1), tab("fracture"), *N(2), lambda: shot("gens_cache_fracture")]
PLAN += [hide("fracture"), make("motext", None), *N(4), bake("motext"), *N(1), tab("motext"), *N(2), lambda: shot("gens_cache_motext")]
PLAN += [done, lambda: bpy.ops.wm.quit_blender()]
