# UI run of moclone_multishader.py: the sample scene from tools/try_ui.py, then a Linear Cloner of eight spheres and
# toruses with a Multi Shader of three coloured materials, Along. Screenshot: the Cloner's Multi Shader tab with the
# coloured clones in the viewport.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --window-geometry 100 60 1700 1000 \
#       --python tools/tests/moclone_multishader_ui.py
import os
import runpy

import bpy

os.environ["B4D_STEPS"] = "wait"
HERE = os.path.dirname(os.path.abspath(__file__))
ns = runpy.run_path(os.path.join(HERE, "..", "try_ui.py"))
PLAN, _shot, select, color = ns["PLAN"], ns["shot"], ns["select"], ns["_color"]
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
    from blenda4d import kinds
    kids = [bpy.data.objects["Sphere"], bpy.data.objects["Torus"]]
    for o in bpy.context.view_layer.objects:
        o.select_set(o in kids)
    bpy.context.view_layer.objects.active = kids[0]
    gen = kinds.KINDS["cloner"]["create"](bpy.context)
    setv(gen, "Mode", "Linear")
    setv(gen, "Count", 8)
    setv(gen, "Position", (150.0, 0.0, 0.0))
    mats = []
    for name, rgba in (("Coral", (0.95, 0.35, 0.3, 1)), ("Mint", (0.3, 0.85, 0.55, 1)), ("Gold", (0.95, 0.75, 0.2, 1))):
        m = bpy.data.materials.new(name)
        color(m, rgba)
        mats.append(m)
    for m in mats:
        bpy.ops.blenda4d.ms_edit(owner=gen.name, what="ADD")
        gen.b4d_ms_list[-1].material = m
    gen.b4d_ms_mode = "ALONG"
    st["gen"] = gen


def tab():
    select(st["gen"].name)
    bpy.context.window_manager.b4d_am_subject = ""
    bpy.context.window_manager.b4d_am_tab = "MULTISHADER"
    print("B4D LIST", [e.material.name for e in st["gen"].b4d_ms_list], st["gen"].b4d_ms_mode, flush=True)


PLAN += [build] + [lambda: None] * 4 + [tab, lambda: None, lambda: None, lambda: shot("ms_tab")]
PLAN += [done, lambda: bpy.ops.wm.quit_blender()]
