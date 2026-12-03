# UI run of moclone_modify.py: the sample scene from tools/try_ui.py, then a Linear Cloner of eight clones over the
# sphere and the torus, Clones set to Blend, a Plain effector with only Modify Clone on, and a Linear field along the
# line. Screenshots: the Cloner's Object page (Clones: Blend) and the effector's Parameter page, scrolled down to
# its Modify Clone rows.
#   BLENDER_USER_CONFIG=<scratch> B4D_OUT=<scratch> Blender --factory-startup --window-geometry 100 60 1700 1000 \
#       --python tools/tests/moclone_modify_ui.py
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
    kids = [bpy.data.objects["Sphere"], bpy.data.objects["Torus"]]
    for o in bpy.context.view_layer.objects:
        o.select_set(o in kids)
    bpy.context.view_layer.objects.active = kids[0]
    gen = kinds.KINDS["cloner"]["create"](bpy.context)
    st["gen"] = gen
    setv(gen, "Mode", "Linear")
    setv(gen, "Count", 8)
    setv(gen, "Position", (150.0, 0.0, 0.0))        # along Blenda's X, across the view
    setv(gen, "Clones", "Blend")
    select(gen.name)
    eff = ui.create(bpy.context, "fx_plain")
    eff.b4d_fx_pos_on = False
    eff.b4d_fx_modclone_on = True
    eff.b4d_fx_modclone = 100.0
    st["eff"] = eff
    select(eff.name)
    field = ui.create(bpy.context, "fd_linear")
    field.location = (5.25, 0.0, 0.0)
    field.rotation_euler = (0.0, 0.0, -1.5708)      # its ramp (along its own Y, Blenda's Z) along the line of clones
    field.b4d_fd_length = 900.0


def cloner_page():
    select(st["gen"].name)
    bpy.context.window_manager.b4d_am_subject = ""
    bpy.context.window_manager.b4d_am_tab = "OBJECT"


def effector_page():
    select(st["eff"].name)
    bpy.context.window_manager.b4d_am_tab = "PARAMETER"


def scroll_down():
    from blenda4d import roles
    w = bpy.context.window_manager.windows[0]
    a = roles.areas(w.screen, "ATTRIBUTES")[0]
    r = next(r for r in a.regions if r.type == "WINDOW")
    with bpy.context.temp_override(window=w, area=a, region=r):
        bpy.ops.view2d.scroll_down(page=True)


def report():
    dg = bpy.context.evaluated_depsgraph_get()
    seen = [(round(i.matrix_world.translation.x, 2), len(i.object.data.vertices), round(i.matrix_world.to_scale().x, 2))
            for i in dg.object_instances if i.is_instance and i.parent is not None and i.parent.original == st["gen"]]
    print("B4D CLONES", sorted(seen), flush=True)


PLAN += [build] + [lambda: None] * 4 + [cloner_page, lambda: None, lambda: None, report, lambda: shot("mc_cloner")]
PLAN += [effector_page, lambda: None, lambda: None, lambda: shot("mc_effector"), scroll_down, lambda: None,
         lambda: shot("mc_effector_rows")]
PLAN += [done, lambda: bpy.ops.wm.quit_blender()]
