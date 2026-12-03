# UI run of moclone_field_layers.py: the sample scene from tools/try_ui.py, then a Linear Cloner of eight spheres, a
# Plain effector lifting them, a Linear field along the row, and on top of it a Step layer and a Curve layer.
# Screenshots of the effector's Fields page: the Curve layer's curve widget, then the Step layer's settings.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --window-geometry 100 60 1700 1000 \
#       --python tools/tests/moclone_field_layers_ui.py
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
    eff.b4d_fx_pos = (0.0, 200.0, 0.0)
    select(eff.name)
    field = ui.create(bpy.context, "fd_linear")
    field.location = (5.25, 0.0, 0.0)
    field.rotation_euler = (0.0, 0.0, -1.5708)
    field.b4d_fd_length = 1050.0
    select(eff.name)
    bpy.ops.blenda4d.field_layer_add(owner=eff.name, kind="STEP")
    eff.b4d_field_list[0].b4d_steps = 3
    bpy.ops.blenda4d.field_layer_add(owner=eff.name, kind="CURVE")
    cm = eff.b4d_field_list[0].b4d_curve.nodes["Curve"].mapping
    p = cm.curves[0].points.new(0.5, 0.15)
    cm.update()
    st["eff"] = eff
    bpy.context.window_manager.b4d_am_tab = "FIELDS"


def show(i):
    def run():
        eff = st["eff"]
        select(eff.name)
        eff.b4d_field_index = i
        bpy.context.window_manager.b4d_am_tab = "FIELDS"
        print("B4D LIST", [(it.b4d_kind, it.b4d_blend, it.obj.name if it.obj else None) for it in eff.b4d_field_list], flush=True)
    return run


PLAN += [build] + [lambda: None] * 4 + [show(0), lambda: None, lambda: None, lambda: shot("fl_curve")]
PLAN += [show(1), lambda: None, lambda: None, lambda: shot("fl_step")]
PLAN += [done, lambda: bpy.ops.wm.quit_blender()]
