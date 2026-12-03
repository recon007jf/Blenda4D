# UI run of moclone_cache.py: the sample scene from tools/try_ui.py, then a Linear Cloner of eight spheres and a Plain
# effector whose lift is keyframed over frames 1 to 40. The Cache is switched on and baked through the Bake button's
# operator; the effector is then switched off, so the clones that still rise come from the cache. Screenshots: the
# Cache tab before baking (live) and after (cached, frame 30).
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --window-geometry 100 60 1700 1000 \
#       --python tools/tests/moclone_cache_ui.py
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


def setv(gen, name, value):
    from blenda4d import generators as G
    owner, attr = G.slot(gen, name)
    setattr(owner, attr, value)
    gen.update_tag()


def build():
    from blenda4d import kinds, moclone_fx_ui as ui
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, 60
    sphere = bpy.data.objects["Sphere"]
    for o in bpy.context.view_layer.objects:
        o.select_set(o == sphere)
    bpy.context.view_layer.objects.active = sphere
    gen = kinds.KINDS["cloner"]["create"](bpy.context)
    setv(gen, "Mode", "Linear")
    setv(gen, "Count", 8)
    setv(gen, "Position", (150.0, 0.0, 0.0))
    select(gen.name)
    eff = ui.create(bpy.context, "fx_plain")
    for f, v in ((1, 0.0), (40, 300.0)):
        eff.b4d_fx_pos = (0.0, v, 0.0)
        eff.keyframe_insert("b4d_fx_pos", index=1, frame=f)
    gen.b4d_cache_on = True
    st.update(gen=gen, eff=eff)


def tab():
    select(st["gen"].name)
    bpy.context.window_manager.b4d_am_subject = ""
    bpy.context.window_manager.b4d_am_tab = "CACHE"


def bake():
    w = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=w, screen=w.screen):
        r = bpy.ops.blenda4d.clone_cache_bake(owner=st["gen"].name)
    st["eff"].b4d_fx_pos_on = False                      # live, nothing would rise now
    bpy.context.scene.frame_set(30)
    from blenda4d import moclone_cache as C
    print("B4D BAKE", r, C.cached(st["gen"]), flush=True)


PLAN += [build] + [lambda: None] * 4 + [tab, lambda: bpy.context.scene.frame_set(30), lambda: None, lambda: shot("cache_live")]
PLAN += [bake, lambda: None, tab, lambda: None, lambda: shot("cache_baked")]
PLAN += [done, lambda: bpy.ops.wm.quit_blender()]
